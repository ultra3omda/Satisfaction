"""Direct Google Sheets polling — alternative to Apps Script webhook + XLSX upload.

For each `survey_templates.linked_sheet_id`, fetch the response rows via the
Google Sheets API using a service account, convert each row to a
SurveyResponse, link to its invitation, and bump the cycle counters.

Requires:
  - GOOGLE_SERVICE_ACCOUNT_JSON in env (path to JSON key, OR raw JSON string).
  - The service account email must be granted at least Viewer on each linked Sheet.
  - Optional dependency: google-api-python-client (lazy-imported).

Disabled if GOOGLE_SERVICE_ACCOUNT_JSON is empty (default).
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import async_session_maker
from app.models.contact import Contact
from app.models.contract import Contract
from app.models.enums import InvitationStatus
from app.models.survey import (
    SurveyCycle,
    SurveyInvitation,
    SurveyResponse,
    SurveyTemplate,
)
from app.services.scoring import compute_score

logger = logging.getLogger(__name__)


def _load_service():
    """Lazy import google-api-python-client and build a Sheets service.

    Returns None if dependency missing or no service account configured.
    """
    settings = get_settings()
    sa_value = settings.google_service_account_json.strip()
    if not sa_value:
        return None

    try:
        from google.oauth2 import service_account  # type: ignore
        from googleapiclient.discovery import build  # type: ignore
    except ImportError:
        logger.warning(
            "Sheet polling requested but google-api-python-client is not installed. "
            "Add it to requirements.txt (google-api-python-client + google-auth) to enable."
        )
        return None

    info = None
    if os.path.exists(sa_value):
        with open(sa_value) as f:
            info = json.load(f)
    else:
        try:
            info = json.loads(sa_value)
        except json.JSONDecodeError:
            logger.error("GOOGLE_SERVICE_ACCOUNT_JSON is neither a valid path nor JSON")
            return None

    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"]
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


async def poll_one_template(template: SurveyTemplate) -> dict[str, int]:
    """Poll the linked Sheet for a single template. Returns counters."""
    counters = {"rows": 0, "matched": 0, "unmatched": 0, "skipped": 0}
    if not template.linked_sheet_id:
        return counters

    service = _load_service()
    if service is None:
        return counters

    try:
        # Read the entire first sheet (assumes Forms always uses the first tab)
        result = service.spreadsheets().values().get(
            spreadsheetId=template.linked_sheet_id,
            range="A1:ZZ",  # arbitrary wide range
        ).execute()
    except Exception as exc:
        logger.error("Sheet read failed for template %s: %s", template.code, exc)
        return counters

    values = result.get("values", [])
    if len(values) < 2:
        return counters

    headers = [str(h or "").strip() for h in values[0]]
    headers_lower = [h.lower() for h in headers]

    email_idx = next(
        (i for i, h in enumerate(headers_lower)
         if h in {"adresse e-mail", "adresse e-mail 2", "email address", "email", "e-mail"}),
        None,
    )
    ts_idx = next(
        (i for i, h in enumerate(headers_lower) if h in {"horodateur", "timestamp", "date"}),
        None,
    )
    client_id_idx = next(
        (i for i, h in enumerate(headers_lower) if h in {"client_id", "client id"}),
        None,
    )

    async with async_session_maker() as db:
        for row_index, row in enumerate(values[1:], start=2):
            counters["rows"] += 1

            email = None
            if email_idx is not None and email_idx < len(row):
                v = (row[email_idx] or "").strip().lower()
                if re.match(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$", v):
                    email = v

            client_id = (row[client_id_idx] if client_id_idx is not None and client_id_idx < len(row) else "").strip()
            ts_raw = row[ts_idx] if ts_idx is not None and ts_idx < len(row) else None

            try:
                from dateutil.parser import parse as parse_date
                submitted_at = parse_date(str(ts_raw)) if ts_raw else datetime.now(timezone.utc)
                if submitted_at.tzinfo is None:
                    submitted_at = submitted_at.replace(tzinfo=timezone.utc)
            except Exception:
                submitted_at = datetime.now(timezone.utc)

            invitation = None
            if email:
                cres = await db.execute(select(Contact).where(Contact.email_normalized == email))
                contact = cres.scalar_one_or_none()
                if contact:
                    ires = await db.execute(
                        select(SurveyInvitation).where(
                            SurveyInvitation.contact_id == contact.id,
                            SurveyInvitation.template_id == template.id,
                        ).order_by(SurveyInvitation.sent_at.desc().nullslast()).limit(1)
                    )
                    invitation = ires.scalar_one_or_none()
            elif client_id:
                m = re.search(r"\bP\d{2,5}\b", client_id, re.IGNORECASE)
                if m:
                    cnt_res = await db.execute(
                        select(Contract).where(Contract.external_ref == m.group(0).upper())
                    )
                    contract = cnt_res.scalar_one_or_none()
                    if contract:
                        ires = await db.execute(
                            select(SurveyInvitation).where(
                                SurveyInvitation.contract_id == contract.id,
                                SurveyInvitation.template_id == template.id,
                            ).order_by(SurveyInvitation.sent_at.desc().nullslast()).limit(1)
                        )
                        invitation = ires.scalar_one_or_none()

            if invitation and invitation.responded_at:
                counters["skipped"] += 1
                continue

            answers = {f"col.{i}": (cell if cell != "" else None) for i, cell in enumerate(row)}
            score = compute_score(answers)

            existing = None
            if invitation:
                existing_res = await db.execute(
                    select(SurveyResponse).where(SurveyResponse.invitation_id == invitation.id)
                )
                existing = existing_res.scalar_one_or_none()
            if existing:
                counters["skipped"] += 1
                continue

            response = SurveyResponse(
                invitation_id=invitation.id if invitation else None,
                template_id=template.id,
                raw_payload={"source": "sheet_poll", "row_index": row_index, "row": row},
                answers=answers,
                score=score,
                submitted_at=submitted_at,
            )
            db.add(response)

            if invitation:
                invitation.status = InvitationStatus.RESPONDED
                invitation.responded_at = datetime.now(timezone.utc)
                cyc_res = await db.execute(
                    select(SurveyCycle).where(SurveyCycle.id == invitation.cycle_id)
                )
                cyc = cyc_res.scalar_one_or_none()
                if cyc:
                    cyc.total_responded = (cyc.total_responded or 0) + 1
                counters["matched"] += 1
            else:
                counters["unmatched"] += 1

        template_in_db = (await db.execute(
            select(SurveyTemplate).where(SurveyTemplate.id == template.id)
        )).scalar_one()
        template_in_db.sheet_last_polled_at = datetime.now(timezone.utc)
        await db.commit()

    return counters


async def poll_all_linked_sheets() -> None:
    """Iterate over all templates with a linked Sheet and poll each."""
    settings = get_settings()
    if not settings.google_service_account_json:
        return
    async with async_session_maker() as db:
        res = await db.execute(
            select(SurveyTemplate).where(
                SurveyTemplate.active.is_(True),
                SurveyTemplate.linked_sheet_id.isnot(None),
            )
        )
        templates = list(res.scalars())

    for template in templates:
        try:
            counters = await poll_one_template(template)
            if any(counters.values()):
                logger.info(
                    "sheet_poll[%s]: rows=%d matched=%d unmatched=%d skipped=%d",
                    template.code, counters["rows"], counters["matched"],
                    counters["unmatched"], counters["skipped"],
                )
        except Exception:
            logger.exception("sheet_poll failed for %s", template.code)
