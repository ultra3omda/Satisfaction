"""Contacts — one per unique e-mail."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import Language


class Contact(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "contacts"

    client_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    email_normalized: Mapped[str] = mapped_column(
        String(320), unique=True, nullable=False, index=True
    )
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    language: Mapped[Language] = mapped_column(
        SAEnum(Language, name="language", values_callable=lambda x: [e.value for e in x]),
        default=Language.FR,
        nullable=False,
    )
    language_source: Mapped[str] = mapped_column(String(20), default="auto", nullable=False)
    unsubscribed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bounce_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hard_bounced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    client: Mapped["Client"] = relationship("Client", back_populates="contacts")  # noqa: F821

    def __repr__(self) -> str:
        return f"<Contact {self.email_normalized}>"
