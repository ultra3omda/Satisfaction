"""FastAPI dependencies — current user, role-based guards."""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.jwt_utils import ACCESS_COOKIE_NAME, decode_token
from app.models.enums import UserRole
from app.models.user import User


def _extract_token(authorization: str | None, cookie_token: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip() or None
    return cookie_token


async def get_current_user(
    authorization: str | None = Header(None),
    cookie_token: str | None = Cookie(None, alias=ACCESS_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Decode JWT (cookie or Authorization Bearer), return the active user.
    Raises 401 if missing/invalid; 403 if user is inactive.
    """
    token = _extract_token(authorization, cookie_token)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User account is disabled")
    return user


def require_roles(*allowed: UserRole) -> Callable[[User], Awaitable[User]]:
    """Returns a dependency that allows only the listed roles. super_admin always passes."""
    allowed_set = {r.value for r in allowed}

    async def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role == UserRole.SUPER_ADMIN:
            return user
        if user.role.value not in allowed_set:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user

    return _dep


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in {UserRole.SUPER_ADMIN, UserRole.ADMIN}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return user


async def require_super_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Super admin access required")
    return user
