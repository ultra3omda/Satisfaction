"""Configurable mapping: contract_type_norm → department_code → default template_code.
Editable in the admin UI; seeded with the 7 known Odoo contract types.
"""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class ContractTypeMapping(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "contract_type_mappings"

    contract_type_norm: Mapped[str] = mapped_column(
        String(150), unique=True, nullable=False, index=True
    )
    department_code: Mapped[str | None] = mapped_column(
        String(50), ForeignKey("departments.code", ondelete="SET NULL"), nullable=True
    )
    default_template_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
