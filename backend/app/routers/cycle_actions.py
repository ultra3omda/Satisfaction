"""Cycle approval workflow — preview, approve, cancel a draft cycle."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.contact import Contact
from app.models.contract import Contract
from app.models.enums import UserRole
from app.models.survey import (
    SurveyCycle,
    SurveyDecision,
    SurveyInvitation,
    SurveyTemplate,
)
from app.models.user import User
from app.services.email_templates import EmailBuildContext, build_email_for_template
from app.services.scheduler import dispatch_cycle

router = APIRouter(prefix="/api/cycles", tags=["cycle-actions"])


def _can_view_template(user: User, template: SurveyTemplate) -> bool:
    if user.role in {UserRole.SUPER_ADMIN, UserRole.ADMIN}:
        return True
    return user.department_code == template.department_code


@router.get("/{cycle_id}/preview")
async def preview_cycle(
    cycle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Render every email that WOULD be sent if the cycle is approved.
    Used by the chef de département to validate the matching before sending.
    """
    cyc_res = await db.execute(select(SurveyCycle).where(SurveyCycle.id == cycle_id))
    cycle = cyc_res.scalar_one_or_none()
    if not cycle:
        raise HTTPException(404, "cycle not found")

    inv_res = await db.execute(
        select(SurveyInvitation).where(SurveyInvitation.cycle_id == cycle_id)
    )
    invitations = list(inv_res.scalars())
    if not invitations:
        return {"cycle": cycle.cycle_label, "previews": []}

    tmpl_res = await db.execute(
        select(SurveyTemplate).where(SurveyTemplate.id == invitations[0].template_id)
    )
    template = tmpl_res.scalar_one()
    if not _can_view_template(user, template):
        raise HTTPException(403, "outside your department scope")

    previews = []
    for inv in invitations:
        contact_res = await db.execute(select(Contact).where(Contact.id == inv.contact_id))
        contact = contact_res.scalar_one_or_none()
        if not contact:
            continue

        project_label = None
        if inv.contract_id:
            cres = await db.execute(select(Contract).where(Contract.id == inv.contract_id))
            c = cres.scalar_one_or_none()
            if c:
                project_label = c.raw_label or c.external_ref

        ctx = EmailBuildContext(
            civility=None,
            last_name=contact.last_name or (contact.full_name.split()[-1] if contact.full_name else None),
            first_name=contact.first_name,
            project_label=project_label,
            project_url=None,
            survey_url=inv.prefilled_form_url,
            pixel_url="https://example/track/PREVIEW.png",
            unsubscribe_url="https://example/unsubscribe/PREVIEW",
        )
        subject, html, txt = build_email_for_template(
            template.code,
            template.language.value if hasattr(template.language, "value") else "fr",
            ctx,
        )
        previews.append({
            "invitation_id": inv.id,
            "contact_id": contact.id,
            "to": contact.email_normalized,
            "to_name": contact.full_name or contact.first_name,
            "language": contact.language.value if hasattr(contact.language, "value") else "fr",
            "project_label": project_label,
            "subject": subject,
            "html": html,
            "text": txt,
        })

    return {
        "cycle": {
            "id": cycle.id,
            "label": cycle.cycle_label,
            "status": cycle.status,
            "total_invited": cycle.total_invited,
        },
        "template": {
            "code": template.code,
            "label": template.label,
            "language": template.language.value if hasattr(template.language, "value") else "fr",
        },
        "previews": previews,
    }


@router.post("/{cycle_id}/approve")
async def approve_cycle(
    cycle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Send all DRAFT invitations of a cycle. Only allowed if cycle.status='draft'."""
    cyc_res = await db.execute(select(SurveyCycle).where(SurveyCycle.id == cycle_id))
    cycle = cyc_res.scalar_one_or_none()
    if not cycle:
        raise HTTPException(404, "cycle not found")
    if cycle.status != "draft":
        raise HTTPException(409, f"cycle is in status '{cycle.status}', not 'draft'")

    # scope check
    inv_res = await db.execute(
        select(SurveyInvitation).where(SurveyInvitation.cycle_id == cycle_id).limit(1)
    )
    inv = inv_res.scalar_one_or_none()
    if inv:
        tmpl_res = await db.execute(
            select(SurveyTemplate).where(SurveyTemplate.id == inv.template_id)
        )
        template = tmpl_res.scalar_one()
        if not _can_view_template(user, template):
            raise HTTPException(403, "outside your department scope")

    sent = await dispatch_cycle(db, cycle)
    cycle.approved_at = datetime.now(timezone.utc)
    cycle.approved_by = user.id
    return {"ok": True, "cycle_id": cycle.id, "sent": sent}


@router.post("/{cycle_id}/cancel")
async def cancel_cycle(
    cycle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Discard a DRAFT cycle and reset the decision so a fresh draft can be created."""
    cyc_res = await db.execute(select(SurveyCycle).where(SurveyCycle.id == cycle_id))
    cycle = cyc_res.scalar_one_or_none()
    if not cycle:
        raise HTTPException(404, "cycle not found")
    if cycle.status != "draft":
        raise HTTPException(409, f"cannot cancel a {cycle.status} cycle")

    cycle.status = "cancelled"
    cycle.cancelled_at = datetime.now(timezone.utc)

    # Reset the decision so the scheduler will re-create a draft on the next tick
    dec_res = await db.execute(
        select(SurveyDecision).where(SurveyDecision.id == cycle.decision_id)
    )
    decision = dec_res.scalar_one_or_none()
    if decision:
        decision.next_send_at = datetime.now(timezone.utc)

    return {"ok": True, "cycle_id": cycle.id}


@router.delete("/invitations/{invitation_id}")
async def remove_invitation_from_draft(
    invitation_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Allow editing the recipient list of a DRAFT cycle by removing one invitation."""
    res = await db.execute(select(SurveyInvitation).where(SurveyInvitation.id == invitation_id))
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(404, "invitation not found")
    cyc_res = await db.execute(select(SurveyCycle).where(SurveyCycle.id == inv.cycle_id))
    cycle = cyc_res.scalar_one_or_none()
    if not cycle or cycle.status != "draft":
        raise HTTPException(409, "can only edit recipients on a draft cycle")
    await db.delete(inv)
    cycle.total_invited = max(0, cycle.total_invited - 1)
    return {"ok": True}
