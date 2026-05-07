"""Contracts (Odoo) and contract↔contact join."""
from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Column, Date, Enum as SAEnum, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import ContractStatus, SourceSystem

contract_contacts = Table(
    "contract_contacts",
    Base.metadata,
    Column(
        "contract_id",
        String(36),
        ForeignKey("contracts.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "contact_id",
        String(36),
        ForeignKey("contacts.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Contract(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "contracts"

    client_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_ref: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    contract_type: Mapped[str] = mapped_column(String(150), nullable=False)
    contract_type_norm: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    department_code: Mapped[str | None] = mapped_column(
        String(50), ForeignKey("departments.code", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[ContractStatus] = mapped_column(
        SAEnum(ContractStatus, name="contract_status", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiration_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_system: Mapped[SourceSystem] = mapped_column(
        SAEnum(SourceSystem, name="source_system", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    raw_label: Mapped[str | None] = mapped_column(String(500), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    client: Mapped["Client"] = relationship("Client", back_populates="contracts")  # noqa: F821
    contacts: Mapped[list["Contact"]] = relationship(  # noqa: F821
        "Contact",
        secondary=contract_contacts,
        backref="contracts",
    )

    def __repr__(self) -> str:
        return f"<Contract {self.external_ref} {self.contract_type_norm}>"
