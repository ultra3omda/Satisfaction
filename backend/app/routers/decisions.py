"""Survey decisions — list, update, manual recompute."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_admin
from app.core.dept_scope import scope_decisions_by_user
from app.models.enums import DecisionStatus
from app.models.survey import SurveyDecision
from app.models.user import User
from app.schemas import DecisionPublic, DecisionUpdateBody
from app.services.decision_recompute import recompute_decisions

router = APIRouter(prefix="/api/decisions", tags=["decisions"])


@router.get("", response_model=list[DecisionPublic])
async def list_decisions(
    status: DecisionStatus | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(SurveyDecision)
    stmt = scope_decisions_by_user(stmt, user)
    if status:
        stmt = stmt.where(SurveyDecision.status == status)
    stmt = stmt.order_by(SurveyDecision.next_send_at.asc().nullslast()).limit(500)
    res = await db.execute(stmt)
    return [DecisionPublic.model_validate(d, from_attributes=True) for d in res.scalars()]


@router.patch("/{decision_id}", response_model=DecisionPublic)
async def update_decision(
    decision_id: str,
    body: DecisionUpdateBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    res = await db.execute(select(SurveyDecision).where(SurveyDecision.id == decision_id))
    decision = res.scalar_one_or_none()
    if not decision:
        raise HTTPException(404, "decision not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(decision, k, v)
    return DecisionPublic.model_validate(decision, from_attributes=True)


@router.post("/recompute", dependencies=[Depends(require_admin)])
async def trigger_recompute(db: AsyncSession = Depends(get_db)):
    stats = await recompute_decisions(db)
    return {"ok": True, "stats": stats}
