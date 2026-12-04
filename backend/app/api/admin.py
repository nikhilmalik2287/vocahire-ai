from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import admin_user
from app.core.database import get_db
from app.models import CandidateProfile, InterviewConfig, InterviewReport, InterviewSession, Resume, User

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/stats")
async def stats(_: User = Depends(admin_user), db: AsyncSession = Depends(get_db)) -> dict:
    week = datetime.now(UTC) - timedelta(days=7)
    by_status = dict((await db.execute(select(InterviewSession.status, func.count())
                                       .group_by(InterviewSession.status))).all())
    by_cat = dict((await db.execute(select(InterviewConfig.category, func.count())
                                    .group_by(InterviewConfig.category))).all())
    return {
        "users": await db.scalar(select(func.count(User.id))),
        "new_users_7d": await db.scalar(select(func.count(User.id)).where(User.created_at >= week)),
        "resumes": await db.scalar(select(func.count(Resume.id))),
        "interviews_by_status": by_status,
        "interviews_by_category": by_cat,
        "interviews_7d": await db.scalar(select(func.count(InterviewSession.id))
                                         .where(InterviewSession.created_at >= week)),
        "average_score": await db.scalar(select(func.avg(InterviewReport.overall_score))),
    }


@router.get("/users")
async def users(_: User = Depends(admin_user), db: AsyncSession = Depends(get_db), limit: int = 50,
                offset: int = 0) -> list[dict]:
    """Account-level info only; admins cannot read candidates' transcripts or resumes here."""
    counts = (select(InterviewSession.user_id, func.count().label("n")).group_by(InterviewSession.user_id).subquery())
    rows = (await db.execute(select(User, counts.c.n).outerjoin(counts, counts.c.user_id == User.id)
                             .order_by(User.created_at.desc()).limit(min(limit, 200)).offset(offset))).all()
    return [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": u.role, "is_active": u.is_active,
             "created_at": u.created_at.isoformat(), "interviews": n or 0} for u, n in rows]


class UserPatch(BaseModel):
    is_active: bool | None = None
    role: str | None = None


@router.patch("/users/{user_id}")
async def patch_user(user_id: uuid.UUID, body: UserPatch, admin: User = Depends(admin_user),
                     db: AsyncSession = Depends(get_db)) -> dict:
    u = await db.get(User, user_id)
    if not u:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if u.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own account here")
    if body.role is not None:
        if body.role not in ("candidate", "admin"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid role")
        u.role = body.role
    if body.is_active is not None:
        u.is_active = body.is_active
        u.token_version += 1  # sign the user out everywhere
    await db.commit()
    return {"id": str(u.id), "role": u.role, "is_active": u.is_active}


@router.post("/retention/run")
async def run_retention(_: User = Depends(admin_user), db: AsyncSession = Depends(get_db)) -> dict:
    """Deletes interviews and resumes older than each user's retention period (also runs daily)."""
    return await apply_retention(db)


async def apply_retention(db: AsyncSession) -> dict:
    now = datetime.now(UTC)
    deleted_i = deleted_r = 0
    rows = (await db.execute(select(User.id, func.coalesce(CandidateProfile.retention_days, 365))
                             .outerjoin(CandidateProfile, CandidateProfile.user_id == User.id))).all()
    for uid, days in rows:
        cutoff = now - timedelta(days=int(days))
        r1 = await db.execute(delete(InterviewConfig).where(InterviewConfig.user_id == uid,
                                                            InterviewConfig.created_at < cutoff))
        r2 = await db.execute(delete(Resume).where(Resume.user_id == uid, Resume.created_at < cutoff))
        deleted_i += r1.rowcount or 0
        deleted_r += r2.rowcount or 0
    await db.commit()
    return {"interviews_deleted": deleted_i, "resumes_deleted": deleted_r}
