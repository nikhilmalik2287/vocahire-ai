from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import auth_limit
from app.core.security import (
    create_token,
    decode_token,
    hash_password,
    hash_reset_token,
    new_reset_token,
    verify_password,
)
from app.models import CandidateProfile, PasswordResetToken, User
from app.schemas.auth import (
    ChangePasswordIn,
    LoginIn,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    RefreshIn,
    RegisterIn,
    TokenOut,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger(__name__)


def _tokens(user: User) -> TokenOut:
    s = get_settings()
    return TokenOut(access_token=create_token(user.id, user.role, user.token_version, "access"),
                    refresh_token=create_token(user.id, user.role, user.token_version, "refresh"),
                    expires_in=s.access_token_minutes * 60)


async def _load(db: AsyncSession, user_id: uuid.UUID) -> User:
    return (await db.execute(select(User).where(User.id == user_id).options(selectinload(User.profile)))).scalar_one()


@router.post("/register", response_model=TokenOut, status_code=201, dependencies=[Depends(auth_limit)])
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)) -> TokenOut:
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), full_name=body.full_name,
                role="candidate")
    user.profile = CandidateProfile(retention_days=get_settings().default_retention_days)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists") from None
    return _tokens(user)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(auth_limit)])
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)) -> TokenOut:
    user = (await db.execute(select(User).where(User.email == body.email.lower()))).scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled")
    return _tokens(user)


@router.post("/refresh", response_model=TokenOut, dependencies=[Depends(auth_limit)])
async def refresh(body: RefreshIn, db: AsyncSession = Depends(get_db)) -> TokenOut:
    try:
        p = decode_token(body.refresh_token, "refresh")
        user = await db.get(User, uuid.UUID(p["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token") from None
    if not user or not user.is_active or user.token_version != p.get("ver"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    return _tokens(user)


@router.post("/logout-all", status_code=204)
async def logout_all(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)) -> None:
    """Invalidates every token issued to this user (all devices)."""
    user.token_version += 1
    await db.commit()


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(current_user)) -> User:
    return user


@router.post("/password-reset/request", status_code=202, dependencies=[Depends(auth_limit)])
async def password_reset_request(body: PasswordResetRequestIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Always returns 202 so the endpoint cannot be used to discover registered emails.

    No email service is wired in yet: in development the reset link is written to the
    server log. Plug an EmailSender into this function for production.
    """
    user = (await db.execute(select(User).where(User.email == body.email.lower()))).scalar_one_or_none()
    resp: dict = {"detail": "If that email is registered, a reset link has been sent."}
    if user:
        raw, hashed = new_reset_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=hashed, expires_at=datetime.now(UTC)
                                  + timedelta(minutes=get_settings().password_reset_minutes)))
        await db.commit()
        if get_settings().app_env != "production":
            log.info("DEV password reset link: /reset-password?token=%s", raw)
            resp["dev_token"] = raw
    return resp


@router.post("/password-reset/confirm", status_code=204, dependencies=[Depends(auth_limit)])
async def password_reset_confirm(body: PasswordResetConfirmIn, db: AsyncSession = Depends(get_db)) -> None:
    t = (await db.execute(select(PasswordResetToken).where(
        PasswordResetToken.token_hash == hash_reset_token(body.token)))).scalar_one_or_none()
    if not t or t.used_at or t.expires_at < datetime.now(UTC):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired")
    user = await db.get(User, t.user_id)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    t.used_at = datetime.now(UTC)
    await db.commit()


@router.post("/change-password", status_code=204)
async def change_password(body: ChangePasswordIn, user: User = Depends(current_user),
                          db: AsyncSession = Depends(get_db)) -> None:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    await db.commit()
