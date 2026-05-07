"""Odoo XLSX import endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_admin
from app.models.ingestion import IngestionRun
from app.models.user import User
from app.schemas import IngestionResponse, IngestionRunPublic
from app.services.decision_recompute import recompute_decisions
from app.services.ingestion import ingest_bd_client, ingest_run_services

router = APIRouter(prefix="/api/imports", tags=["imports"])


@router.post("/odoo", response_model=IngestionResponse)
async def upload_odoo_xlsx(
    file: UploadFile = File(..., description="XLSX export from Odoo"),
    source: str = Form(..., description="'BD_Client' or 'RUN_SERVICES'"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    if source not in {"BD_Client", "RUN_SERVICES"}:
        raise HTTPException(400, "source must be BD_Client or RUN_SERVICES")
    blob = await file.read()
    if not blob:
        raise HTTPException(400, "empty file")
    fn = file.filename or "upload.xlsx"
    if source == "BD_Client":
        result = await ingest_bd_client(db, blob, fn, triggered_by=user.id)
    else:
        result = await ingest_run_services(db, blob, fn, triggered_by=user.id)
    # Trigger recompute right after a successful ingest
    if not result.errors:
        await recompute_decisions(db)
    return IngestionResponse(
        success=not result.errors,
        rows_total=result.rows_total,
        rows_new=result.rows_new,
        clients_created=result.clients_created,
        contacts_created=result.contacts_created,
        contracts_created=result.contracts_created,
        contacts_linked=result.contacts_linked,
        errors=result.errors,
    )


@router.get("", response_model=list[IngestionRunPublic], dependencies=[Depends(require_admin)])
async def list_runs(db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(50)
    )
    return [IngestionRunPublic.model_validate(r, from_attributes=True) for r in res.scalars()]
