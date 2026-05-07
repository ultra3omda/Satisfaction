"""APScheduler tick — manual or auto mode.

manual mode (default):
  - Decisions due → create CYCLE in status='draft' with INVITATIONS in status='draft'
                    (no e-mail sent; the user must approve from the UI)
  - last_send_at is updated and next_send_at moved forward, so the same draft is
    not re-created next tick. Cancelling a draft moves next_send_at back to today.
  - Reminders & expirations only target SENT invitations, not DRAFTs.

auto mode:
  - Decisions due → cycle in status='active', invitations sent immediately.

The actual e-mail sending is in `dispatch_cycle()` — usable both by the scheduler
(in auto mode) and by the UI's `POST /api/cycles/{id}/approve` endpoint.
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
from app.models.contract import Contract, contract_contacts
from app.models.enums import DecisionStatus, Frequency, InvitationStatus
from app.models.survey import (
    SurveyCycle,
    SurveyDecision,
    SurveyInvitation,
    SurveyTemplate,
)
from app.services.email_templates import EmailBuildContext, build_email_for_template
from app.services.matcher import annual_next_send
from app.services.sender import send_email

logger = logging.getLogger(__name__)
_scheduler: AsyncIOScheduler | None = None


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def build_prefilled_url(template: SurveyTemplate, token: str) -> str:
    base = template.google_form_url
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}usp=pp_url&{template.token_entry_id}={token}"


# ──────────────────────────────────────────────────────────────────────
# Cycle preparation (creates DRAFT — no e-mail yet)
# ──────────────────────────────────────────────────────────────────────


async def prepare_cycle_draft(
    db: AsyncSession,
    decision: SurveyDecision,
    template: SurveyTemplate,
) -> SurveyCycle:
    """Create a cycle in DRAFT status with invitations in DRAFT — no e-mail sent."""
    today = now_utc().date()
    cycle_label = (
        f"{today.year}-annual"
        if decision.frequency != Frequency.ONESHOT
        else f"oneshot-{decision.contract_id[:8]}"
    )
    cycle = SurveyCycle(decision_id=decision.id, cycle_label=cycle_label, status="draft")
    db.add(cycle)
    await db.flush()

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
            status=InvitationStatus.DRAFT,
        )
        db.add(invitation)

    cycle.total_invited = len(contacts)
    return cycle


async def dispatch_cycle(db: AsyncSession, cycle: SurveyCycle) -> int:
    """Send e-mails for all DRAFT invitations in this cycle."""
    settings = get_settings()
    inv_res = await db.execute(
        select(SurveyInvitation).where(
            SurveyInvitation.cycle_id == cycle.id,
            SurveyInvitation.status == InvitationStatus.DRAFT,
        )
    )
    invitations = list(inv_res.scalars())
    if not invitations:
        return 0

    tmpl_res = await db.execute(
        select(SurveyTemplate).where(SurveyTemplate.id == invitations[0].template_id)
    )
    template = tmpl_res.scalar_one()

    sent_count = 0
    for inv in invitations:
        contact_res = await db.execute(select(Contact).where(Contact.id == inv.contact_id))
        contact = contact_res.scalar_one_or_none()
        if not contact:
            inv.status = InvitationStatus.ERROR
            inv.bounce_reason = "contact deleted"
            continue

        project_label = None
        if inv.contract_id:
            cres = await db.execute(select(Contract).where(Contract.id == inv.contract_id))
            contract = cres.scalar_one_or_none()
            if contract:
                project_label = contract.raw_label or contract.external_ref

        pixel_url = f"{settings.app_base_url}/api/track/{inv.token}.png"
        unsubscribe_url = f"{settings.app_base_url}/api/unsubscribe/{inv.token}"

        ctx = EmailBuildContext(
            civility=None,
            last_name=contact.last_name or (contact.full_name.split()[-1] if contact.full_name else None),
            first_name=contact.first_name,
            project_label=project_label,
            project_url=None,
            survey_url=inv.prefilled_form_url,
            pixel_url=pixel_url,
            unsubscribe_url=unsubscribe_url,
        )
        subject, html, txt = build_email_for_template(
            template.code,
            template.language.value if hasattr(template.language, "value") else "fr",
            ctx,
        )
        result = await send_email(
            to=contact.email_normalized, subject=subject, html_body=html, text_body=txt,
        )
        if result.success:
            inv.status = InvitationStatus.SENT
            inv.sent_at = now_utc()
            inv.email_provider_id = result.provider_id
            sent_count += 1
        else:
            inv.status = InvitationStatus.ERROR
            inv.bounce_reason = result.error or "send failed"

    cycle.status = "active"
    cycle.total_invited = sent_count
    return sent_count


# ──────────────────────────────────────────────────────────────────────
# Tick
# ──────────────────────────────────────────────────────────────────────


async def _process_due_decisions(db: AsyncSession) -> dict[str, int]:
    settings = get_settings()
    now = now_utc()
    today = now.date()

    res = await db.execute(
        select(SurveyDecision)
        .where(
            SurveyDecision.next_send_at.isnot(None),
            SurveyDecision.next_send_at <= now,
            SurveyDecision.status.in_([DecisionStatus.PENDING, DecisionStatus.ACTIVE]),
        )
        .limit(50)
    )
    decisions = list(res.scalars())
    drafts = 0
    sent = 0

    for decision in decisions:
        existing = await db.execute(
            select(SurveyCycle).where(
                SurveyCycle.decision_id == decision.id,
                SurveyCycle.status == "draft",
            )
        )
        if existing.scalar_one_or_none() is not None:
            continue

        tmpl_res = await db.execute(
            select(SurveyTemplate).where(SurveyTemplate.id == decision.template_id)
        )
        template = tmpl_res.scalar_one_or_none()
        if template is None or not template.active:
            continue

        cycle = await prepare_cycle_draft(db, decision, template)
        drafts += 1

        if settings.scheduler_mode == "auto":
            sent += await dispatch_cycle(db, cycle)
            decision.last_send_at = now
        else:
            decision.last_send_at = now

        if decision.frequency == Frequency.YEARLY:
            decision.next_send_at = annual_next_send(template.code, today)
        elif decision.frequency == Frequency.ONESHOT:
            decision.next_send_at = None
            if settings.scheduler_mode == "auto":
                decision.status = DecisionStatus.DONE

        if decision.status == DecisionStatus.PENDING:
            decision.status = DecisionStatus.ACTIVE

    return {"drafts": drafts, "sent": sent}


async def _process_reminders(db: AsyncSession) -> int:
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
        contact_res = await db.execute(select(Contact).where(Contact.id == invitation.contact_id))
        contact = contact_res.scalar_one_or_none()
        tmpl_res = await db.execute(
            select(SurveyTemplate).where(SurveyTemplate.id == invitation.template_id)
        )
        template = tmpl_res.scalar_one_or_none()
        if not contact or not template:
            continue

        project_label = None
        if invitation.contract_id:
            cres = await db.execute(select(Contract).where(Contract.id == invitation.contract_id))
            c = cres.scalar_one_or_none()
            if c:
                project_label = c.raw_label or c.external_ref

        pixel_url = f"{settings.app_base_url}/api/track/{invitation.token}.png"
        unsub = f"{settings.app_base_url}/api/unsubscribe/{invitation.token}"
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
            SurveyInvitation.status.in_([InvitationStatus.SENT, InvitationStatus.OPENED]),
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
    async with async_session_maker() as db:
        try:
            stats = await _process_due_decisions(db)
            reminded = await _process_reminders(db)
            expired = await _process_expirations(db)
            await db.commit()
            if stats["drafts"] or stats["sent"] or reminded or expired:
                logger.info(
                    "tick: drafts=%d sent=%d reminded=%d expired=%d",
                    stats["drafts"], stats["sent"], reminded, expired,
                )
        except Exception:
            await db.rollback()
            logger.exception("scheduler tick failed")


def start_scheduler() -> AsyncIOScheduler | None:
    global _scheduler
    settings = get_settings()
    if not settings.scheduler_enabled:
        logger.info("scheduler disabled (SCHEDULER_ENABLED=false)")
        return None
    if _scheduler is not None:
        return _scheduler
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(tick, "interval", seconds=settings.scheduler_tick_seconds, id="survey_tick")

    if settings.google_service_account_json:
        try:
            from app.services.sheet_poller import poll_all_linked_sheets
            _scheduler.add_job(
                poll_all_linked_sheets, "interval",
                minutes=settings.sheet_poll_interval_minutes, id="sheet_poll",
            )
            logger.info("sheet polling scheduled every %d min", settings.sheet_poll_interval_minutes)
        except Exception as exc:
            logger.warning("sheet polling NOT scheduled: %s", exc)

    _scheduler.start()
    logger.info(
        "scheduler started in '%s' mode — tick every %ds",
        settings.scheduler_mode, settings.scheduler_tick_seconds,
    )
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
