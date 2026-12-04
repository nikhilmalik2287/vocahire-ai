from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import upload_limit
from app.models import Resume, ResumeEntry, ResumeSkill, User
from app.providers.base import ProviderError
from app.providers.factory import get_providers
from app.schemas.resume import PersonalizedQuestionOut, ResumeOut, ResumeSummaryOut
from app.services.resume_parser import ResumeError, build_profile, extract_pdf_text, personalized_questions

router = APIRouter(prefix="/api/resumes", tags=["resumes"])


def _norm(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())[:80]


async def _owned(db: AsyncSession, rid: uuid.UUID, user: User) -> Resume:
    r = (await db.execute(select(Resume).where(Resume.id == rid, Resume.user_id == user.id)
                          .options(selectinload(Resume.skills), selectinload(Resume.entries)))).scalar_one_or_none()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume not found")
    return r


def _out(r: Resume) -> ResumeOut:
    o = ResumeOut.model_validate(r)
    o.skill_count = len(r.skills)
    return o


@router.post("/upload", response_model=ResumeOut, status_code=201, dependencies=[Depends(upload_limit)])
async def upload(file: UploadFile = File(...), user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = get_settings()
    max_bytes = s.max_resume_mb * 1024 * 1024
    name = (file.filename or "resume.pdf").replace("\\", "/").split("/")[-1][:200]
    if not name.lower().endswith(".pdf") or (file.content_type not in ("application/pdf", "application/x-pdf",
                                                                        "application/octet-stream")):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF resumes are accepted")
    data = await file.read(max_bytes + 1)
    try:
        text, pages = extract_pdf_text(data, max_bytes)
    except ResumeError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None

    parsed = await build_profile(get_providers().llm, text)
    p = parsed.profile
    r = Resume(user_id=user.id, filename=name, file_size=len(data), page_count=pages, raw_text=text,
               summary=p.summary, extraction_method=parsed.method, parse_status="parsed",
               structured_profile={"headline": p.headline, "seniority_hint": p.seniority_hint, "notes": parsed.notes})
    seen: set[str] = set()
    for sk in p.skills:
        n = _norm(sk.name)
        if n and n not in seen:
            seen.add(n)
            r.skills.append(ResumeSkill(name=sk.name.strip()[:80], normalized_name=n, category=sk.category,
                                        evidence=sk.evidence or None))
    for i, e in enumerate(p.entries):
        r.entries.append(ResumeEntry(kind=e.kind, title=e.title, organization=e.organization, period=e.period,
                                     description=e.description, position=i))
    db.add(r)
    await db.commit()
    return _out(await _owned(db, r.id, user))


@router.get("", response_model=list[ResumeSummaryOut])
async def list_resumes(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.execute(
        select(Resume, func.count(ResumeSkill.id)).outerjoin(ResumeSkill)
        .where(Resume.user_id == user.id).group_by(Resume.id).order_by(Resume.created_at.desc()))
    out = []
    for r, n in rows.all():
        o = ResumeSummaryOut.model_validate(r)
        o.skill_count = n
        out.append(o)
    return out


@router.get("/{resume_id}", response_model=ResumeOut)
async def get_resume(resume_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return _out(await _owned(db, resume_id, user))


@router.get("/{resume_id}/questions", response_model=list[PersonalizedQuestionOut])
async def resume_questions(resume_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    r = await _owned(db, resume_id, user)
    try:
        qs = await personalized_questions(get_providers().llm, [s.name for s in r.skills],
                                          [(e.kind, e.title) for e in r.entries],
                                          user.profile.target_role if user.profile else None)
    except ProviderError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "AI service unavailable, try again shortly") from None
    return qs


@router.delete("/{resume_id}", status_code=204)
async def delete_resume(resume_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await _owned(db, resume_id, user)
    await db.execute(delete(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))
    await db.commit()
