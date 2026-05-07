"""Survey templates CRUD + secret rotation + Apps Script generator."""
from __future__ import annotations

import re
import secrets
from urllib.parse import parse_qs, urlparse

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_admin
from app.models.enums import UserRole
from app.models.survey import SurveyTemplate
from app.models.user import User
from app.schemas import (
    TemplateCreateBody,
    TemplatePublic,
    TemplateUpdateBody,
    TemplateWithSecret,
)

router = APIRouter(prefix="/api/templates", tags=["templates"])


def _extract_form_id_from_url(url: str) -> str | None:
    """Extract /forms/d/e/<formId>/viewform or /forms/d/<formId>/edit"""
    m = re.search(r"/forms/d/(?:e/)?([A-Za-z0-9_-]+)", url)
    return m.group(1) if m else None


def _parse_token_entry(prefilled_url: str) -> str | None:
    """Find entry.NNNN whose value is the token placeholder PLACEHOLDER_TOKEN."""
    qs = parse_qs(urlparse(prefilled_url).query)
    for k, vs in qs.items():
        if k.startswith("entry.") and any("PLACEHOLDER_TOKEN" in v for v in vs):
            return k
    # Fallback: last entry parameter
    entries = [k for k in qs if k.startswith("entry.")]
    return entries[-1] if entries else None


def _build_apps_script(template_id: str, secret: str, webhook_base: str) -> str:
    return f"""const WEBHOOK_URL = '{webhook_base}/api/webhook/{template_id}';
const SECRET      = '{secret}';

function onFormSubmit(e) {{
  const responses = e.response.getItemResponses();
  const payload = {{
    form_id     : e.source.getId(),
    response_id : e.response.getId(),
    submitted_at: new Date().toISOString(),
    answers     : responses.map(r => ({{
      title : r.getItem().getTitle(),
      entry : r.getItem().getId().toString(),
      value : r.getResponse()
    }}))
  }};
  const body = JSON.stringify(payload);
  const sig  = Utilities.computeHmacSha256Signature(body, SECRET)
    .map(b => ((b < 0 ? b + 256 : b) | 256).toString(16).slice(1)).join('');
  UrlFetchApp.fetch(WEBHOOK_URL, {{
    method: 'post',
    contentType: 'application/json',
    headers: {{ 'X-Survey-Signature': sig }},
    payload: body,
    muteHttpExceptions: true
  }});
}}
"""


@router.get("", response_model=list[TemplatePublic])
async def list_templates(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(SurveyTemplate)
    if user.role == UserRole.CHEF_DEPT and user.department_code:
        stmt = stmt.where(SurveyTemplate.department_code == user.department_code)
    stmt = stmt.order_by(SurveyTemplate.code)
    res = await db.execute(stmt)
    return [TemplatePublic.model_validate(t, from_attributes=True) for t in res.scalars()]


@router.post("", response_model=TemplateWithSecret, dependencies=[Depends(require_admin)])
async def create_template(body: TemplateCreateBody, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    existing = await db.execute(select(SurveyTemplate).where(SurveyTemplate.code == body.code))
    if existing.scalar_one_or_none():
        raise HTTPException(409, "Template code already used")
    form_id = body.google_form_id or _extract_form_id_from_url(body.google_form_url)
    if not form_id:
        raise HTTPException(400, "Cannot extract Google Form id from URL")
    secret = secrets.token_urlsafe(48)
    tmpl = SurveyTemplate(
        code=body.code,
        label=body.label,
        description=body.description,
        language=body.language,
        department_code=body.department_code,
        google_form_id=form_id,
        google_form_url=body.google_form_url,
        token_entry_id=body.token_entry_id,
        question_map=body.question_map,
        webhook_secret=secret,
    )
    db.add(tmpl)
    await db.flush()
    apps_script = _build_apps_script(tmpl.id, secret, settings.app_base_url)
    return TemplateWithSecret(
        **TemplatePublic.model_validate(tmpl, from_attributes=True).model_dump(),
        webhook_secret=secret,
        webhook_url=f"{settings.app_base_url}/api/webhook/{tmpl.id}",
        apps_script_template=apps_script,
    )


@router.patch("/{template_id}", response_model=TemplatePublic, dependencies=[Depends(require_admin)])
async def update_template(template_id: str, body: TemplateUpdateBody, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(SurveyTemplate).where(SurveyTemplate.id == template_id))
    tmpl = res.scalar_one_or_none()
    if not tmpl:
        raise HTTPException(404, "template not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(tmpl, k, v)
    return TemplatePublic.model_validate(tmpl, from_attributes=True)


@router.post("/{template_id}/rotate-secret", response_model=TemplateWithSecret, dependencies=[Depends(require_admin)])
async def rotate_secret(template_id: str, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    res = await db.execute(select(SurveyTemplate).where(SurveyTemplate.id == template_id))
    tmpl = res.scalar_one_or_none()
    if not tmpl:
        raise HTTPException(404, "template not found")
    new_secret = secrets.token_urlsafe(48)
    tmpl.webhook_secret = new_secret
    apps_script = _build_apps_script(tmpl.id, new_secret, settings.app_base_url)
    return TemplateWithSecret(
        **TemplatePublic.model_validate(tmpl, from_attributes=True).model_dump(),
        webhook_secret=new_secret,
        webhook_url=f"{settings.app_base_url}/api/webhook/{tmpl.id}",
        apps_script_template=apps_script,
    )


@router.post("/{template_id}/link-sheet", dependencies=[Depends(require_admin)])
async def link_sheet(
    template_id: str,
    payload: dict,
    db: AsyncSession = Depends(get_db),
):
    """Link a Google Sheet to this template for direct response polling.

    Body: { "sheet_id": "1abc..." } — the ID extracted from the Sheet URL
    (the long token between /d/ and /edit). The Sheet must be shared with
    the service account email configured in GOOGLE_SERVICE_ACCOUNT_JSON.
    """
    res = await db.execute(select(SurveyTemplate).where(SurveyTemplate.id == template_id))
    tmpl = res.scalar_one_or_none()
    if not tmpl:
        raise HTTPException(404, "template not found")

    sheet_id = (payload.get("sheet_id") or "").strip()
    if not sheet_id:
        raise HTTPException(400, "missing sheet_id")
    # Allow pasting full URL — extract the id
    m = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", sheet_id)
    if m:
        sheet_id = m.group(1)
    tmpl.linked_sheet_id = sheet_id
    return {"ok": True, "template_code": tmpl.code, "linked_sheet_id": sheet_id}
