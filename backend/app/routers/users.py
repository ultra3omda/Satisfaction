"""Users CRUD — admin only."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_admin, require_super_admin
from app.core.security import hash_password
from app.models.user import User
from app.schemas import UserCreateBody, UserPublic, UserUpdateBody

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserPublic], dependencies=[Depends(require_admin)])
async def list_users(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(User).order_by(User.email))
    return [UserPublic.model_validate(u, from_attributes=True) for u in res.scalars()]


@router.post("", response_model=UserPublic, dependencies=[Depends(require_super_admin)])
async def create_user(body: UserCreateBody, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(409, "Email already used")
    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
        role=body.role,
        department_code=body.department_code,
    )
    db.add(user)
    await db.flush()
    return UserPublic.model_validate(user, from_attributes=True)


@router.patch("/{user_id}", response_model=UserPublic, dependencies=[Depends(require_super_admin)])
async def update_user(user_id: str, body: UserUpdateBody, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(user, k, v)
    return UserPublic.model_validate(user, from_attributes=True)
