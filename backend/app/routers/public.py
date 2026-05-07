"""Public endpoints (no JWT) — pixel tracking, unsubscribe, webhook."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.contact import Contact
from app.models.enums import InvitationStatus
from app.models.survey import (
    SurveyCycle,
    SurveyInvitation,
    SurveyResponse,
    SurveyTemplate,
)
from app.services.scoring import compute_score

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["public"])

# 1×1 transparent PNG
_PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


@router.get("/track/{token}.png")
async def track_pixel(token: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(SurveyInvitation).where(SurveyInvitation.token == token))
    inv = res.scalar_one_or_none()
    if inv:
        if inv.opened_at is None:
            inv.opened_at = datetime.now(timezone.utc)
        inv.open_count = (inv.open_count or 0) + 1
        if inv.status == InvitationStatus.SENT:
            inv.status = InvitationStatus.OPENED
        # bump cycle counter
        cyc_res = await db.execute(select(SurveyCycle).where(SurveyCycle.id == inv.cycle_id))
        cyc = cyc_res.scalar_one_or_none()
        if cyc and inv.opened_at and inv.open_count == 1:
            cyc.total_opened = (cyc.total_opened or 0) + 1
    return Response(content=_PIXEL, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/unsubscribe/{token}", response_class=HTMLResponse)
async def unsubscribe(token: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(SurveyInvitation).where(SurveyInvitation.token == token))
    inv = res.scalar_one_or_none()
    if not inv:
        return HTMLResponse(
            "<p>Lien de désabonnement invalide ou expiré.</p>",
            status_code=404,
        )
    contact_res = await db.execute(select(Contact).where(Contact.id == inv.contact_id))
    contact = contact_res.scalar_one_or_none()
    if contact and not contact.unsubscribed:
        contact.unsubscribed = True
        contact.unsubscribed_at = datetime.now(timezone.utc)
    inv.status = InvitationStatus.UNSUBSCRIBED
    return HTMLResponse(
        "<html><body style='font-family:sans-serif;padding:48px;text-align:center'>"
        "<h2>Vous êtes désabonné</h2>"
        "<p>Vous ne recevrez plus d'enquête de notre part. Merci.</p>"
        "</body></html>"
    )


@router.post("/webhook/{template_id}", status_code=204)
async def webhook(
    template_id: str,
    request: Request,
    x_survey_signature: str = Header(..., alias="X-Survey-Signature"),
    db: AsyncSession = Depends(get_db),
):
    body = await request.body()
    res = await db.execute(select(SurveyTemplate).where(SurveyTemplate.id == template_id))
    tmpl = res.scalar_one_or_none()
    if not tmpl:
        raise HTTPException(404, "template not found")

    expected = hmac.new(
        tmpl.webhook_secret.encode(), body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, x_survey_signature):
        logger.warning("webhook bad signature on template %s", template_id)
        raise HTTPException(401, "invalid signature")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(400, "invalid JSON")

    # The token should arrive as the value of the entry whose id matches
    # tmpl.token_entry_id (e.g., 'entry.123456789')
    token_id = (tmpl.token_entry_id or "").split(".")[-1]
    token_value: str | None = None
    answers: dict[str, str] = {}
    for ans in payload.get("answers", []) or []:
        entry = str(ans.get("entry") or "")
        value = str(ans.get("value") or "")
        if entry == token_id and value:
            token_value = value
        # store answer keyed by entry id for scoring
        if entry:
            answers[f"entry.{entry}"] = value

    if not token_value:
        # no token → still 204 to avoid Apps Script retries; just log
        logger.info("webhook no token in payload for template %s", template_id)
        return Response(status_code=204)

    inv_res = await db.execute(
        select(SurveyInvitation).where(SurveyInvitation.token == token_value)
    )
    inv = inv_res.scalar_one_or_none()
    if inv is None:
        logger.info("webhook unknown token for template %s", template_id)
        return Response(status_code=204)

    if inv.responded_at is not None:
        return Response(status_code=204)  # idempotent

    submitted_str = payload.get("submitted_at") or datetime.now(timezone.utc).isoformat()
    try:
        submitted_at = datetime.fromisoformat(submitted_str.replace("Z", "+00:00"))
    except ValueError:
        submitted_at = datetime.now(timezone.utc)
    score = compute_score(answers)

    response_row = SurveyResponse(
        invitation_id=inv.id,
        template_id=tmpl.id,
        raw_payload=payload,
        answers=answers,
        score=score,
        submitted_at=submitted_at,
    )
    db.add(response_row)
    inv.status = InvitationStatus.RESPONDED
    inv.responded_at = datetime.now(timezone.utc)

    # bump cycle counter
    cyc_res = await db.execute(select(SurveyCycle).where(SurveyCycle.id == inv.cycle_id))
    cyc = cyc_res.scalar_one_or_none()
    if cyc:
        cyc.total_responded = (cyc.total_responded or 0) + 1
    return Response(status_code=204)
