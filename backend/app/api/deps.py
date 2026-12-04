from __future__ import annotations

import uuid

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import decode_token
from app.models import InterviewSession, User

bearer = HTTPBearer(auto_error=False)


async def user_from_token(db: AsyncSession, token: str) -> User:
    try:
        payload = decode_token(token, "access")
        uid = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from None
    user = (await db.execute(select(User).where(User.id == uid).options(selectinload(User.profile)))).scalar_one_or_none()
    if not user or not user.is_active or user.token_version != payload.get("ver"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    return user


async def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: AsyncSession = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return await user_from_token(db, creds.credentials)


async def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    return user


async def owned_session(session_id: uuid.UUID, user: User, db: AsyncSession) -> InterviewSession:
    """Fetches a session owned by the user. Returns 404 (not 403) to avoid leaking existence."""
    s = (await db.execute(select(InterviewSession).where(
        InterviewSession.id == session_id, InterviewSession.user_id == user.id))).scalar_one_or_none()
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Interview not found")
    return s
