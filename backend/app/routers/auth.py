"""Authentication routes — login / refresh / logout / me."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.jwt_utils import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    create_access_token,
    create_refresh_token,
    decode_token,
    set_auth_cookies,
)
from app.core.security import verify_password
from app.models.user import User
from app.schemas import AuthResponse, LoginBody, UserPublic

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginBody, response: Response, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(User).where(User.email == body.email))
    user = res.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User disabled")
    access = create_access_token(
        user.id, extra={"role": user.role.value, "dept": user.department_code}
    )
    refresh = create_refresh_token(user.id)
    set_auth_cookies(response, access, refresh)
    user.last_login = datetime.now(timezone.utc)
    return AuthResponse(
        user=UserPublic.model_validate(user, from_attributes=True),
        access_token=access,
        refresh_token=refresh,
    )


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    response: Response,
    refresh_cookie: str | None = Cookie(None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
):
    if not refresh_cookie:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing refresh token")
    payload = decode_token(refresh_cookie)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    user_id = payload.get("sub")
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    access = create_access_token(
        user.id, extra={"role": user.role.value, "dept": user.department_code}
    )
    new_refresh = create_refresh_token(user.id)
    set_auth_cookies(response, access, new_refresh)
    return AuthResponse(
        user=UserPublic.model_validate(user, from_attributes=True),
        access_token=access,
        refresh_token=new_refresh,
    )


@router.post("/logout", status_code=204)
async def logout(response: Response):
    clear_auth_cookies(response)
    return Response(status_code=204)


@router.get("/me", response_model=UserPublic)
async def me(user: User = Depends(get_current_user)):
    return UserPublic.model_validate(user, from_attributes=True)
