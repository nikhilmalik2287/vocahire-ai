from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.core.database import get_db
from app.models import CandidateProfile, User
from app.schemas.auth import ProfileUpdateIn, UserOut

router = APIRouter(prefix="/api/users", tags=["users"])


@router.patch("/me", response_model=UserOut)
async def update_me(body: ProfileUpdateIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"]:
        user.full_name = data.pop("full_name").strip()
    else:
        data.pop("full_name", None)
    if user.profile is None:
        user.profile = CandidateProfile()
    for k, v in data.items():
        setattr(user.profile, k, v)
    await db.commit()
    await db.refresh(user, ["profile"])
    return user


@router.delete("/me", status_code=204)
async def delete_me(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)) -> None:
    """Permanently deletes the account and all its data (resumes, interviews, reports) via cascades."""
    await db.execute(delete(User).where(User.id == user.id))
    await db.commit()
