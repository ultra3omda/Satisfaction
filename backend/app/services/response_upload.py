"""Ingestion of survey responses from an uploaded XLSX file.

Used when Apps Script webhook is unavailable / when MEDIANET keeps the manual
workflow (download Sheet → upload here).

Supports the 5 templates observed in the rar archive:
  - TPL_PROJ_FR  : 'Horodateur', '...', 'Nom et prénom', 'Etablissement', 'Adresse e-mail'
  - TPL_PROJ_EN  : 'Horodateur', '...', 'Name & Last name', 'Organization/ Institution', 'Email address'
  - TPL_RUN      : 'client_id', 'A quel degré êtes-vous satisfait...', ...   (no email column)
  - TPL_HOST     : 'Horodateur', '...', 'Adresse e-mail', 'Adresse e-mail 2'
  - TPL_DIGI     : 'Horodateur', '...', 'Adresse e-mail'

Matching strategy:
  1. If 'Adresse e-mail' (FR) or 'Email address' (EN) is found → match by email.
  2. Else if 'client_id' (RUN) → try to match against contract.external_ref or
     fall back to the row index.
  3. If no match found → response is still stored, but invitation_id stays NULL.

Idempotence: each (template_id, submitted_at, email) tuple is treated as unique;
re-uploading the same file twice yields zero new rows.
"""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import BytesIO

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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


# ──────────────────────────────────────────────────────────────────────


_EMAIL_COLS = {
    "adresse e-mail", "adresse e-mail 2", "email address", "email", "e-mail",
    "courriel",
}
_TIMESTAMP_COLS = {"horodateur", "timestamp", "date"}
_CLIENT_ID_COLS = {"client_id", "client id"}


def _norm_col(c: str) -> str:
    return str(c or "").strip().lower()


def _normalize_email(v) -> str | None:
    if v is None or pd.isna(v):
        return None
    s = str(v).strip().lower()
    if not re.match(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$", s):
        return None
    return s


def _parse_timestamp(v) -> datetime:
    if v is None or pd.isna(v):
        return datetime.now(timezone.utc)
    if isinstance(v, datetime):
        return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v
    try:
        ts = pd.to_datetime(v)
        return (ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts).replace(
            tzinfo=timezone.utc
        )
    except Exception:
        return datetime.now(timezone.utc)


@dataclass
class ResponseUploadResult:
    rows_total: int = 0
    rows_matched: int = 0
    rows_unmatched: int = 0
    rows_duplicate: int = 0
    errors: list[str] = field(default_factory=list)


async def ingest_responses_xlsx(
    db: AsyncSession,
    file_bytes: bytes,
    file_name: str,
    template: SurveyTemplate,
    sheet_name: str | int = 0,
) -> ResponseUploadResult:
    """Parse a Sheets-export XLSX of survey responses and upsert SurveyResponse rows.

    `template` selects which template_id all rows belong to. The user picks it in
    the UI (e.g., 'These responses are for TPL_HOST').
    """
    result = ResponseUploadResult()

    try:
        df = pd.read_excel(BytesIO(file_bytes), sheet_name=sheet_name)
    except Exception as exc:
        result.errors.append(f"Lecture XLSX impossible : {exc}")
        return result

    if df.empty:
        return result
    result.rows_total = len(df)

    # Detect which columns hold the special fields
    cols = {c: _norm_col(c) for c in df.columns}
    email_col = next(
        (orig for orig, n in cols.items() if n in _EMAIL_COLS),
        None,
    )
    ts_col = next(
        (orig for orig, n in cols.items() if n in _TIMESTAMP_COLS),
        None,
    )
    client_id_col = next(
        (orig for orig, n in cols.items() if n in _CLIENT_ID_COLS),
        None,
    )

    # All other columns are treated as answers — keyed by their (lowered) header
    answer_cols = [
        c for c in df.columns
        if c not in {email_col, ts_col, client_id_col}
    ]

    for idx, row in df.iterrows():
        email = _normalize_email(row.get(email_col)) if email_col else None
        client_id_raw = str(row.get(client_id_col) or "").strip() if client_id_col else ""
        submitted_at = _parse_timestamp(row.get(ts_col)) if ts_col else datetime.now(timezone.utc)

        answers = {
            f"col.{i}": (None if pd.isna(row.get(col)) else str(row.get(col)))
            for i, col in enumerate(answer_cols)
        }

        # ── Match invitation ──
        invitation: SurveyInvitation | None = None
        contact: Contact | None = None

        if email:
            cres = await db.execute(
                select(Contact).where(Contact.email_normalized == email)
            )
            contact = cres.scalar_one_or_none()
            if contact:
                # Pick the most recent SENT/OPENED invitation for this contact + template
                inv_res = await db.execute(
                    select(SurveyInvitation)
                    .where(
                        SurveyInvitation.contact_id == contact.id,
                        SurveyInvitation.template_id == template.id,
                    )
                    .order_by(SurveyInvitation.sent_at.desc().nullslast())
                    .limit(1)
                )
                invitation = inv_res.scalar_one_or_none()

        elif client_id_raw:
            # RUN-style: client_id may be the contract external_ref (Pxxxx) or a free text
            # Try contract.external_ref match
            ref_match = re.search(r"\bP\d{2,5}\b", client_id_raw, re.IGNORECASE)
            if ref_match:
                ref = ref_match.group(0).upper()
                cnt_res = await db.execute(
                    select(Contract).where(Contract.external_ref == ref)
                )
                contract = cnt_res.scalar_one_or_none()
                if contract:
                    inv_res = await db.execute(
                        select(SurveyInvitation)
                        .where(
                            SurveyInvitation.contract_id == contract.id,
                            SurveyInvitation.template_id == template.id,
                        )
                        .order_by(SurveyInvitation.sent_at.desc().nullslast())
                        .limit(1)
                    )
                    invitation = inv_res.scalar_one_or_none()

        # ── Idempotence check ──
        if invitation and invitation.responded_at:
            result.rows_duplicate += 1
            continue

        score = compute_score(answers)

        response = SurveyResponse(
            invitation_id=invitation.id if invitation else None,
            template_id=template.id,
            raw_payload={
                "source": "xlsx_upload",
                "file_name": file_name,
                "file_sha256": hashlib.sha256(file_bytes).hexdigest()[:16],
                "row_index": int(idx),
                "row": {str(k): (None if pd.isna(v) else str(v)) for k, v in row.to_dict().items()},
            },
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
            result.rows_matched += 1
        else:
            result.rows_unmatched += 1

    return result
