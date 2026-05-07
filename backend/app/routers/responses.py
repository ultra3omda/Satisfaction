"""Routes pour l'ingestion des réponses : upload XLSX + déclenchement poll Sheet."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.enums import UserRole
from app.models.survey import SurveyTemplate
from app.models.user import User
from app.services.response_upload import ingest_responses_xlsx

router = APIRouter(prefix="/api/responses", tags=["responses"])


@router.post("/upload")
async def upload_responses_xlsx(
    file: UploadFile = File(..., description="XLSX export of Google Form responses"),
    template_id: str = Form(..., description="Template these responses belong to"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Upload a Sheet-export XLSX of survey responses (e.g. file from the rar archive)."""
    res = await db.execute(select(SurveyTemplate).where(SurveyTemplate.id == template_id))
    template = res.scalar_one_or_none()
    if not template:
        raise HTTPException(404, "template not found")
    if user.role == UserRole.CHEF_DEPT and user.department_code != template.department_code:
        raise HTTPException(403, "this template is not in your department")

    blob = await file.read()
    if not blob:
        raise HTTPException(400, "empty file")

    result = await ingest_responses_xlsx(
        db, blob, file.filename or "responses.xlsx", template,
    )
    return {
        "rows_total":     result.rows_total,
        "rows_matched":   result.rows_matched,
        "rows_unmatched": result.rows_unmatched,
        "rows_duplicate": result.rows_duplicate,
        "errors":         result.errors,
    }


@router.post("/poll-sheet/{template_id}")
async def trigger_sheet_poll(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Trigger an immediate poll of the linked Google Sheet for a template (admin only)."""
    if user.role not in {UserRole.SUPER_ADMIN, UserRole.ADMIN}:
        raise HTTPException(403, "admin access required")
    res = await db.execute(select(SurveyTemplate).where(SurveyTemplate.id == template_id))
    template = res.scalar_one_or_none()
    if not template:
        raise HTTPException(404, "template not found")
    if not template.linked_sheet_id:
        raise HTTPException(400, "this template has no linked Sheet (set linked_sheet_id first)")

    from app.services.sheet_poller import poll_one_template
    counters = await poll_one_template(template)
    return {"ok": True, "template_code": template.code, **counters}
