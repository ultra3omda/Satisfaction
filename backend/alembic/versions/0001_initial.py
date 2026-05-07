"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSON

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- ENUMS ---
    user_role = sa.Enum("super_admin", "admin", "chef_dept", name="user_role")
    contract_status = sa.Enum("New", "In Progress", "To Renew", "Closed", name="contract_status")
    source_system = sa.Enum("BD_Client", "RUN_SERVICES", name="source_system")
    frequency = sa.Enum("oneshot", "yearly", "quarterly", "custom_rrule", name="frequency")
    decision_status = sa.Enum(
        "pending", "active", "paused", "done", "unsendable", name="decision_status"
    )
    invitation_status = sa.Enum(
        "queued", "sent", "opened", "responded", "expired", "bounced", "unsubscribed", "error",
        name="invitation_status",
    )
    language = sa.Enum("fr", "en", name="language")

    for e in (user_role, contract_status, source_system, frequency, decision_status,
              invitation_status, language):
        e.create(op.get_bind(), checkfirst=True)

    # --- departments ---
    op.create_table(
        "departments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(50), nullable=False, unique=True, index=True),
        sa.Column("label", sa.String(150), nullable=False),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- users ---
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True, index=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("role", user_role, nullable=False),
        sa.Column("department_code", sa.String(50),
                  sa.ForeignKey("departments.code", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("last_login", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- clients ---
    op.create_table(
        "clients",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("name_normalized", sa.String(255), nullable=False, unique=True, index=True),
        sa.Column("account_manager", sa.String(150), nullable=True),
        sa.Column("source_systems", ARRAY(sa.String(50)), nullable=False, server_default="{}"),
        sa.Column("external_ref", sa.String(100), nullable=True),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- contacts ---
    op.create_table(
        "contacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("client_id", sa.String(36),
                  sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("full_name", sa.String(255), nullable=True),
        sa.Column("first_name", sa.String(150), nullable=True),
        sa.Column("last_name", sa.String(150), nullable=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("email_normalized", sa.String(320), nullable=False, unique=True, index=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.Column("language", language, nullable=False, server_default="fr"),
        sa.Column("language_source", sa.String(20), nullable=False, server_default="auto"),
        sa.Column("unsubscribed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("unsubscribed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bounce_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("hard_bounced", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- contracts ---
    op.create_table(
        "contracts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("client_id", sa.String(36),
                  sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("external_ref", sa.String(100), nullable=False, unique=True, index=True),
        sa.Column("contract_type", sa.String(150), nullable=False),
        sa.Column("contract_type_norm", sa.String(150), nullable=False, index=True),
        sa.Column("department_code", sa.String(50),
                  sa.ForeignKey("departments.code", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("status", contract_status, nullable=False),
        sa.Column("start_date", sa.Date, nullable=True),
        sa.Column("expiration_date", sa.Date, nullable=True),
        sa.Column("source_system", source_system, nullable=False),
        sa.Column("raw_label", sa.String(500), nullable=True),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- contract_contacts ---
    op.create_table(
        "contract_contacts",
        sa.Column("contract_id", sa.String(36),
                  sa.ForeignKey("contracts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("contact_id", sa.String(36),
                  sa.ForeignKey("contacts.id", ondelete="CASCADE"), primary_key=True),
    )

    # --- contract_type_mappings ---
    op.create_table(
        "contract_type_mappings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("contract_type_norm", sa.String(150), nullable=False, unique=True, index=True),
        sa.Column("department_code", sa.String(50),
                  sa.ForeignKey("departments.code", ondelete="SET NULL"), nullable=True),
        sa.Column("default_template_code", sa.String(50), nullable=True),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- survey_templates ---
    op.create_table(
        "survey_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(50), nullable=False, unique=True, index=True),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("language", language, nullable=False),
        sa.Column("department_code", sa.String(50),
                  sa.ForeignKey("departments.code", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("google_form_id", sa.String(150), nullable=False),
        sa.Column("google_form_url", sa.String(500), nullable=False),
        sa.Column("token_entry_id", sa.String(50), nullable=False),
        sa.Column("question_map", JSON, nullable=False, server_default="[]"),
        sa.Column("webhook_secret", sa.String(100), nullable=False),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- survey_decisions ---
    op.create_table(
        "survey_decisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("contract_id", sa.String(36),
                  sa.ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("template_id", sa.String(36),
                  sa.ForeignKey("survey_templates.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("frequency", frequency, nullable=False),
        sa.Column("rrule", sa.String(500), nullable=True),
        sa.Column("next_send_at", sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column("status", decision_status, nullable=False, server_default="pending", index=True),
        sa.Column("reason_code", sa.String(100), nullable=True),
        sa.Column("last_send_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("contract_id", "template_id", name="uq_decision_contract_template"),
    )

    # --- survey_cycles ---
    op.create_table(
        "survey_cycles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("decision_id", sa.String(36),
                  sa.ForeignKey("survey_decisions.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("cycle_label", sa.String(100), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_invited", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_opened", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_responded", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- survey_invitations ---
    op.create_table(
        "survey_invitations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("cycle_id", sa.String(36),
                  sa.ForeignKey("survey_cycles.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("contact_id", sa.String(36),
                  sa.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("template_id", sa.String(36),
                  sa.ForeignKey("survey_templates.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("contract_id", sa.String(36),
                  sa.ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("token", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("prefilled_form_url", sa.String(1000), nullable=False),
        sa.Column("status", invitation_status, nullable=False, server_default="queued", index=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("open_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bounce_reason", sa.String(500), nullable=True),
        sa.Column("email_provider_id", sa.String(150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- survey_responses ---
    op.create_table(
        "survey_responses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("invitation_id", sa.String(36),
                  sa.ForeignKey("survey_invitations.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("template_id", sa.String(36),
                  sa.ForeignKey("survey_templates.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("raw_payload", JSON, nullable=False),
        sa.Column("answers", JSON, nullable=False),
        sa.Column("score", sa.Numeric(5, 2), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- ingestion_runs ---
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_label", sa.String(100), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False, index=True),
        sa.Column("rows_total", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_new", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rows_updated", sa.Integer, nullable=False, server_default="0"),
        sa.Column("errors", JSON, nullable=False, server_default="[]"),
        sa.Column("summary", JSON, nullable=False, server_default="{}"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("triggered_by", sa.String(36), nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ingestion_runs")
    op.drop_table("survey_responses")
    op.drop_table("survey_invitations")
    op.drop_table("survey_cycles")
    op.drop_table("survey_decisions")
    op.drop_table("survey_templates")
    op.drop_table("contract_type_mappings")
    op.drop_table("contract_contacts")
    op.drop_table("contracts")
    op.drop_table("contacts")
    op.drop_table("clients")
    op.drop_table("users")
    op.drop_table("departments")
    for name in (
        "user_role", "contract_status", "source_system", "frequency",
        "decision_status", "invitation_status", "language",
    ):
        sa.Enum(name=name).drop(op.get_bind(), checkfirst=True)
