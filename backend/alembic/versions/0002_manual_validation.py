"""manual validation + sheet linking

Revision ID: 0002_manual_validation
Revises: 0001_initial
Create Date: 2026-05-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_manual_validation"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # --- Add 'draft' value to invitation_status enum ---
    # Postgres ALTER TYPE ADD VALUE — needs to be outside a transaction in some versions,
    # but Alembic+asyncpg handle it fine in a normal migration block.
    op.execute("ALTER TYPE invitation_status ADD VALUE IF NOT EXISTS 'draft' BEFORE 'queued'")

    # --- Cycles: add status, approved_at, approved_by, cancelled_at ---
    op.add_column(
        "survey_cycles",
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
    )
    op.add_column("survey_cycles", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("survey_cycles", sa.Column("approved_by", sa.String(length=36), nullable=True))
    op.add_column("survey_cycles", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_survey_cycles_status", "survey_cycles", ["status"]
    )

    # --- Templates: add linked_sheet_id + sheet_last_polled_at ---
    op.add_column(
        "survey_templates",
        sa.Column("linked_sheet_id", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "survey_templates",
        sa.Column("sheet_last_polled_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_index("ix_survey_cycles_status", table_name="survey_cycles")
    op.drop_column("survey_cycles", "cancelled_at")
    op.drop_column("survey_cycles", "approved_by")
    op.drop_column("survey_cycles", "approved_at")
    op.drop_column("survey_cycles", "status")
    op.drop_column("survey_templates", "linked_sheet_id")
    op.drop_column("survey_templates", "sheet_last_polled_at")
    # Note: removing an enum value in Postgres requires recreating the enum type;
    # we leave 'draft' in place on downgrade for safety.
