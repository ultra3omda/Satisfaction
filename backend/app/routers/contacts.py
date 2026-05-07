"""Contact updates — language override, unsubscribe, name correction."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.contact import Contact
from app.models.user import User
from app.schemas import ContactPublic, ContactUpdateBody

router = APIRouter(prefix="/api/contacts", tags=["contacts"])


@router.patch("/{contact_id}", response_model=ContactPublic)
async def patch_contact(
    contact_id: str,
    body: ContactUpdateBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    res = await db.execute(select(Contact).where(Contact.id == contact_id))
    contact = res.scalar_one_or_none()
    if not contact:
        raise HTTPException(404, "contact not found")
    if body.full_name is not None:
        contact.full_name = body.full_name
    if body.language is not None:
        contact.language = body.language
        contact.language_source = "manual_override"
    if body.unsubscribed is not None:
        contact.unsubscribed = body.unsubscribed
        contact.unsubscribed_at = datetime.now(timezone.utc) if body.unsubscribed else None
    return ContactPublic.model_validate(contact, from_attributes=True)
