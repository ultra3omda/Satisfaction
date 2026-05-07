"""APScheduler tick — checks decisions due, sends invitations, handles reminders + expirations.

Single ticker every minute. For multi-instance deployments, use Postgres
advisory_lock to ensure only one worker runs the tick.
"""
from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import async_session_maker
from app.models.contact import Contact
from app.models.contract import contract_contacts
from app.models.enums import DecisionStatus, Frequency, InvitationStatus
from app.models.survey import (
    SurveyCycle,
    SurveyDecision,
    SurveyInvitation,
    SurveyTemplate,
)
from app.services.matcher import annual_next_send
from app.services.email_templates import EmailBuildContext, build_email_for_template
from app.services.sender import send_email

logger = logging.getLogger(__name__)
_scheduler: AsyncIOScheduler | None = None


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def build_prefilled_url(template: SurveyTemplate, token: str) -> str:
    base = template.google_form_url
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}usp=pp_url&{template.token_entry_id}={token}"


async def _send_invitations_for_decision(
    db: AsyncSession,
    decision: SurveyDecision,
    template: SurveyTemplate,
) -> int:
    settings = get_settings()
    today = now_utc().date()
    cycle_label = (
        f"{today.year}-annual"
        if decision.frequency != Frequency.ONESHOT
        else f"oneshot-{decision.contract_id[:8]}"
    )
    cycle = SurveyCycle(decision_id=decision.id, cycle_label=cycle_label)
    db.add(cycle)
    await db.flush()

    # Resolve contacts of this contract — exclude unsubscribed / hard_bounced
    contacts_res = await db.execute(
        select(Contact)
        .join(contract_contacts, Contact.id == contract_contacts.c.contact_id)
        .where(
            contract_contacts.c.contract_id == decision.contract_id,
            Contact.unsubscribed.is_(False),
            Contact.hard_bounced.is_(False),
        )
    )
    contacts = list(contacts_res.scalars())

    sent_count = 0
    for contact in contacts:
        token = secrets.token_urlsafe(24)
        prefilled = build_prefilled_url(template, token)
        invitation = SurveyInvitation(
            cycle_id=cycle.id,
            contact_id=contact.id,
            template_id=template.id,
            contract_id=decision.contract_id,
            token=token,
            prefilled_form_url=prefilled,
            status=InvitationStatus.QUEUED,
        )
        db.add(invitation)
        await db.flush()

        pixel_url = f"{settings.app_base_url}/api/track/{token}.png"
        unsubscribe_url = f"{settings.app_base_url}/api/unsubscribe/{token}"

        # Look up the contract to get a project label (raw_label = the Odoo "Nom complet")
        from app.models.contract import Contract
        project_label: str | None = None
        if decision.contract_id:
            cres = await db.execute(select(Contract).where(Contract.id == decision.contract_id))
            contract = cres.scalar_one_or_none()
            if contract:
                project_label = contract.raw_label or contract.external_ref

        ctx = EmailBuildContext(
            civility=None,
            last_name=contact.last_name or (contact.full_name.split()[-1] if contact.full_name else None),
            first_name=contact.first_name,
            project_label=project_label,
            project_url=None,
            survey_url=prefilled,
            pixel_url=pixel_url,
            unsubscribe_url=unsubscribe_url,
        )
        subject, html, txt = build_email_for_template(
            template.code, template.language.value if hasattr(template.language, "value") else "fr", ctx,
        )

        result = await send_email(
            to=contact.email_normalized,
            subject=subject,
            html_body=html,
            text_body=txt,
        )
        if result.success:
            invitation.status = InvitationStatus.SENT
            invitation.sent_at = now_utc()
            invitation.email_provider_id = result.provider_id
            sent_count += 1
        else:
            invitation.status = InvitationStatus.ERROR
            invitation.bounce_reason = result.error or "send failed"

    cycle.total_invited = sent_count
    decision.last_send_at = now_utc()
    if decision.frequency == Frequency.YEARLY:
        decision.next_send_at = annual_next_send(template.code, today)
    elif decision.frequency == Frequency.ONESHOT:
        decision.status = DecisionStatus.DONE
        decision.next_send_at = None

    if decision.status == DecisionStatus.PENDING:
        decision.status = DecisionStatus.ACTIVE

    return sent_count


async def _process_due_decisions(db: AsyncSession) -> int:
    """Pick decisions whose next_send_at <= now and process them."""
    now = now_utc()
    res = await db.execute(
        select(SurveyDecision)
        .where(
            SurveyDecision.next_send_at.isnot(None),
            SurveyDecision.next_send_at <= now,
            SurveyDecision.status.in_(
                [DecisionStatus.PENDING, DecisionStatus.ACTIVE]
            ),
        )
        .limit(50)
    )
    decisions = list(res.scalars())
    total = 0
    for decision in decisions:
        tmpl_res = await db.execute(
            select(SurveyTemplate).where(SurveyTemplate.id == decision.template_id)
        )
        template = tmpl_res.scalar_one_or_none()
        if template is None or not template.active:
            continue
        total += await _send_invitations_for_decision(db, decision, template)
    return total


async def _process_reminders(db: AsyncSession) -> int:
    """Send reminders for invitations sent more than reminder_after_days ago."""
    settings = get_settings()
    now = now_utc()
    threshold = now - timedelta(days=settings.default_reminder_after_days)

    res = await db.execute(
        select(SurveyInvitation).where(
            SurveyInvitation.status.in_([InvitationStatus.SENT, InvitationStatus.OPENED]),
            SurveyInvitation.sent_at.isnot(None),
            SurveyInvitation.sent_at <= threshold,
            SurveyInvitation.reminder_sent_at.is_(None),
        ).limit(50)
    )
    count = 0
    for invitation in res.scalars():
        # Build reminder content
        contact_res = await db.execute(select(Contact).where(Contact.id == invitation.contact_id))
        contact = contact_res.scalar_one_or_none()
        tmpl_res = await db.execute(
            select(SurveyTemplate).where(SurveyTemplate.id == invitation.template_id)
        )
        template = tmpl_res.scalar_one_or_none()
        if not contact or not template:
            continue

        pixel_url = f"{settings.app_base_url}/api/track/{invitation.token}.png"
        unsub = f"{settings.app_base_url}/api/unsubscribe/{invitation.token}"

        from app.models.contract import Contract
        project_label: str | None = None
        if invitation.contract_id:
            cres = await db.execute(select(Contract).where(Contract.id == invitation.contract_id))
            c = cres.scalar_one_or_none()
            if c:
                project_label = c.raw_label or c.external_ref

        ctx = EmailBuildContext(
            civility=None,
            last_name=contact.last_name or (contact.full_name.split()[-1] if contact.full_name else None),
            first_name=contact.first_name,
            project_label=project_label,
            project_url=None,
            survey_url=invitation.prefilled_form_url,
            pixel_url=pixel_url,
            unsubscribe_url=unsub,
        )
        subject, html, txt = build_email_for_template(
            template.code, template.language.value if hasattr(template.language, "value") else "fr", ctx,
        )
        result = await send_email(
            to=contact.email_normalized,
            subject=f"[Rappel] {subject.replace('[MEDIANET] ', '')}",
            html_body=html,
            text_body=txt,
        )
        if result.success:
            invitation.reminder_sent_at = now
            count += 1
    return count


async def _process_expirations(db: AsyncSession) -> int:
    settings = get_settings()
    threshold = now_utc() - timedelta(days=settings.default_response_window_days)
    res = await db.execute(
        select(SurveyInvitation).where(
            SurveyInvitation.status.in_([
                InvitationStatus.SENT, InvitationStatus.OPENED, InvitationStatus.QUEUED,
            ]),
            SurveyInvitation.sent_at.isnot(None),
            SurveyInvitation.sent_at <= threshold,
        ).limit(200)
    )
    count = 0
    for invitation in res.scalars():
        invitation.status = InvitationStatus.EXPIRED
        invitation.expired_at = now_utc()
        count += 1
    return count


async def tick() -> None:
    """Single tick — orchestrates the three flows."""
    async with async_session_maker() as db:
        try:
            sent = await _process_due_decisions(db)
            reminded = await _process_reminders(db)
            expired = await _process_expirations(db)
            await db.commit()
            if sent or reminded or expired:
                logger.info(
                    "tick: sent=%d reminded=%d expired=%d", sent, reminded, expired
                )
        except Exception:
            await db.rollback()
            logger.exception("scheduler tick failed")


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    settings = get_settings()
    if not settings.scheduler_enabled:
        logger.info("scheduler disabled by env (SCHEDULER_ENABLED=false)")
        return None  # type: ignore[return-value]
    if _scheduler is not None:
        return _scheduler
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(tick, "interval", seconds=settings.scheduler_tick_seconds, id="survey_tick")
    _scheduler.start()
    logger.info("scheduler started — tick every %ds", settings.scheduler_tick_seconds)
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
