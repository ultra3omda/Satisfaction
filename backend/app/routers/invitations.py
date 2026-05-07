"""Invitations listing (scoped)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.dept_scope import scope_invitations_by_user
from app.models.enums import InvitationStatus
from app.models.survey import SurveyInvitation
from app.models.user import User
from app.schemas import InvitationPublic

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


@router.get("", response_model=list[InvitationPublic])
async def list_invitations(
    cycle_id: str | None = Query(None),
    status: InvitationStatus | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(SurveyInvitation)
    stmt = scope_invitations_by_user(stmt, user)
    if cycle_id:
        stmt = stmt.where(SurveyInvitation.cycle_id == cycle_id)
    if status:
        stmt = stmt.where(SurveyInvitation.status == status)
    stmt = stmt.order_by(SurveyInvitation.created_at.desc()).limit(500)
    res = await db.execute(stmt)
    return [InvitationPublic.model_validate(i, from_attributes=True).model_dump() for i in res.scalars()]
