"""Survey models — templates, decisions (matcher output), cycles, invitations, responses."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import (
    DecisionStatus,
    Frequency,
    InvitationStatus,
    Language,
)


class SurveyTemplate(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "survey_templates"

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[Language] = mapped_column(
        SAEnum(Language, name="language", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    department_code: Mapped[str | None] = mapped_column(
        String(50), ForeignKey("departments.code", ondelete="SET NULL"), nullable=True, index=True
    )
    google_form_id: Mapped[str] = mapped_column(String(150), nullable=False)
    google_form_url: Mapped[str] = mapped_column(String(500), nullable=False)
    token_entry_id: Mapped[str] = mapped_column(String(50), nullable=False)
    question_map: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    webhook_secret: Mapped[str] = mapped_column(String(100), nullable=False)
    linked_sheet_id: Mapped[str | None] = mapped_column(String(150), nullable=True)
    sheet_last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SurveyDecision(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "survey_decisions"
    __table_args__ = (UniqueConstraint("contract_id", "template_id", name="uq_decision_contract_template"),)

    contract_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    template_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("survey_templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    frequency: Mapped[Frequency] = mapped_column(
        SAEnum(Frequency, name="frequency", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    rrule: Mapped[str | None] = mapped_column(String(500), nullable=True)
    next_send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    status: Mapped[DecisionStatus] = mapped_column(
        SAEnum(DecisionStatus, name="decision_status", values_callable=lambda x: [e.value for e in x]),
        default=DecisionStatus.PENDING,
        nullable=False,
        index=True,
    )
    reason_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SurveyCycle(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "survey_cycles"

    decision_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("survey_decisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cycle_label: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_invited: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_opened: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_responded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class SurveyInvitation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "survey_invitations"

    cycle_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("survey_cycles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    template_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("survey_templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contract_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True
    )
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    prefilled_form_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[InvitationStatus] = mapped_column(
        SAEnum(InvitationStatus, name="invitation_status", values_callable=lambda x: [e.value for e in x]),
        default=InvitationStatus.QUEUED,
        nullable=False,
        index=True,
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    open_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bounce_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email_provider_id: Mapped[str | None] = mapped_column(String(150), nullable=True)


class SurveyResponse(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "survey_responses"

    invitation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("survey_invitations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    template_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("survey_templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    answers: Mapped[dict] = mapped_column(JSON, nullable=False)
    score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
