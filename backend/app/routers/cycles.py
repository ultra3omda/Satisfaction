"""Survey cycles — detail, KPIs, CSV export."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.enums import InvitationStatus
from app.models.survey import SurveyCycle, SurveyInvitation, SurveyResponse
from app.models.user import User
from app.schemas import CycleKPIs, CyclePublic, InvitationPublic

router = APIRouter(prefix="/api/cycles", tags=["cycles"])


@router.get("/{cycle_id}", response_model=dict)
async def get_cycle(
    cycle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    res = await db.execute(select(SurveyCycle).where(SurveyCycle.id == cycle_id))
    cycle = res.scalar_one_or_none()
    if not cycle:
        raise HTTPException(404, "cycle not found")
    inv_res = await db.execute(
        select(SurveyInvitation).where(SurveyInvitation.cycle_id == cycle_id)
    )
    invitations = list(inv_res.scalars())
    sent = sum(1 for i in invitations if i.sent_at)
    opened = sum(1 for i in invitations if i.opened_at)
    responded = sum(1 for i in invitations if i.responded_at)
    inv_ids = [i.id for i in invitations]
    avg_score = None
    if inv_ids:
        sc_res = await db.execute(
            select(func.avg(SurveyResponse.score)).where(
                SurveyResponse.invitation_id.in_(inv_ids)
            )
        )
        v = sc_res.scalar()
        avg_score = float(v) if v is not None else None
    return {
        "cycle": CyclePublic.model_validate(cycle, from_attributes=True).model_dump(),
        "invitations": [
            InvitationPublic.model_validate(i, from_attributes=True).model_dump()
            for i in invitations
        ],
        "kpis": CycleKPIs(
            total_invited=len(invitations),
            total_sent=sent,
            total_opened=opened,
            total_responded=responded,
            open_rate=round(opened / sent * 100, 1) if sent else 0,
            response_rate=round(responded / sent * 100, 1) if sent else 0,
            avg_score=avg_score,
        ).model_dump(),
    }


@router.get("/{cycle_id}/export.csv")
async def export_cycle_csv(
    cycle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    inv_res = await db.execute(
        select(SurveyInvitation).where(SurveyInvitation.cycle_id == cycle_id)
    )
    invitations = list(inv_res.scalars())
    inv_ids = [i.id for i in invitations]
    resp_map: dict[str, SurveyResponse] = {}
    if inv_ids:
        rs = await db.execute(
            select(SurveyResponse).where(SurveyResponse.invitation_id.in_(inv_ids))
        )
        for r in rs.scalars():
            if r.invitation_id:
                resp_map[r.invitation_id] = r
    output = io.StringIO()
    w = csv.writer(output)
    w.writerow([
        "invitation_id", "contact_id", "status", "sent_at",
        "opened_at", "responded_at", "score",
    ])
    for i in invitations:
        r = resp_map.get(i.id)
        w.writerow([
            i.id, i.contact_id, i.status.value if hasattr(i.status, "value") else i.status,
            i.sent_at.isoformat() if i.sent_at else "",
            i.opened_at.isoformat() if i.opened_at else "",
            i.responded_at.isoformat() if i.responded_at else "",
            float(r.score) if r and r.score is not None else "",
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="cycle_{cycle_id}.csv"'},
    )
