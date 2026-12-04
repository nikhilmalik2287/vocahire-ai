from __future__ import annotations

import uuid
from collections import defaultdict
from statistics import mean

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.core.database import get_db
from app.models import (
    AnswerEvaluation,
    InterviewAnswer,
    InterviewConfig,
    InterviewQuestion,
    InterviewReport,
    InterviewSession,
    LearningRecommendation,
    SpeechAnalytics,
    User,
)

router = APIRouter(prefix="/api", tags=["analytics"])


def _r(x: float | None) -> float | None:
    return round(x, 2) if x is not None else None


@router.get("/analytics/dashboard")
async def dashboard(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)) -> dict:
    completed = await db.scalar(select(func.count(InterviewSession.id)).where(
        InterviewSession.user_id == user.id, InterviewSession.status == "completed")) or 0
    avg_score = await db.scalar(select(func.avg(InterviewReport.overall_score)).where(InterviewReport.user_id == user.id))

    topic_rows = (await db.execute(
        select(InterviewQuestion.topic, func.avg(AnswerEvaluation.score), func.count(AnswerEvaluation.id))
        .join(InterviewAnswer, InterviewAnswer.question_id == InterviewQuestion.id)
        .join(AnswerEvaluation, AnswerEvaluation.answer_id == InterviewAnswer.id)
        .join(InterviewSession, InterviewSession.id == InterviewQuestion.session_id)
        .where(InterviewSession.user_id == user.id, InterviewQuestion.question_type != "opening")
        .group_by(InterviewQuestion.topic).order_by(func.avg(AnswerEvaluation.score).desc()).limit(12))).all()

    dims = (await db.execute(
        select(func.avg(AnswerEvaluation.correctness), func.avg(AnswerEvaluation.relevance),
               func.avg(AnswerEvaluation.depth), func.avg(AnswerEvaluation.reasoning),
               func.avg(AnswerEvaluation.clarity), func.avg(AnswerEvaluation.practical),
               func.avg(AnswerEvaluation.completeness))
        .join(InterviewAnswer, InterviewAnswer.id == AnswerEvaluation.answer_id)
        .join(InterviewSession, InterviewSession.id == InterviewAnswer.session_id)
        .where(InterviewSession.user_id == user.id))).one()

    comm = (await db.execute(
        select(func.avg(SpeechAnalytics.words_per_minute), func.avg(SpeechAnalytics.filler_per_100_words),
               func.avg(SpeechAnalytics.answer_duration_seconds), func.avg(SpeechAnalytics.longest_pause_seconds),
               func.count(SpeechAnalytics.id))
        .join(InterviewAnswer, InterviewAnswer.id == SpeechAnalytics.answer_id)
        .join(InterviewSession, InterviewSession.id == InterviewAnswer.session_id)
        .where(InterviewSession.user_id == user.id, InterviewAnswer.input_mode == "voice"))).one()

    recent = (await db.execute(
        select(InterviewSession, InterviewConfig, InterviewReport.overall_score)
        .join(InterviewConfig, InterviewConfig.id == InterviewSession.config_id)
        .outerjoin(InterviewReport, InterviewReport.session_id == InterviewSession.id)
        .where(InterviewSession.user_id == user.id).order_by(InterviewSession.created_at.desc()).limit(6))).all()

    recs = (await db.execute(select(LearningRecommendation).where(
        LearningRecommendation.user_id == user.id, LearningRecommendation.status != "done")
        .order_by(LearningRecommendation.created_at.desc(), LearningRecommendation.priority).limit(20))).scalars().all()
    seen, rec_out = set(), []
    for r in recs:
        if r.topic.lower() not in seen:
            seen.add(r.topic.lower())
            rec_out.append({"id": str(r.id), "topic": r.topic, "priority": r.priority, "reason": r.reason,
                            "status": r.status})

    return {
        "user_name": user.full_name,
        "total_interviews": completed,
        "average_score": _r(avg_score),
        "topic_performance": [{"topic": t, "score": _r(s), "answers": n} for t, s, n in topic_rows],
        "dimension_averages": dict(zip(["correctness", "relevance", "depth", "reasoning", "clarity", "practical",
                                        "completeness"], [_r(d) for d in dims], strict=True)),
        "communication": {"words_per_minute": _r(comm[0]), "filler_per_100_words": _r(comm[1]),
                          "avg_answer_seconds": _r(comm[2]), "avg_longest_pause_seconds": _r(comm[3]),
                          "voice_answers": comm[4]},
        "recent_interviews": [{"id": str(s.id), "job_role": c.job_role, "category": c.category, "status": s.status,
                               "created_at": s.created_at.isoformat(), "overall_score": _r(score),
                               "demo": s.provider_mode == "demo"} for s, c, score in recent],
        "recommended_topics": rec_out[:5],
        "scores_are_estimates": True,
    }


@router.get("/analytics/progress")
async def progress(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.execute(
        select(InterviewReport, InterviewConfig.category, InterviewConfig.job_role)
        .join(InterviewSession, InterviewSession.id == InterviewReport.session_id)
        .join(InterviewConfig, InterviewConfig.id == InterviewSession.config_id)
        .where(InterviewReport.user_id == user.id).order_by(InterviewReport.created_at))).all()
    series = [{"session_id": str(r.session_id), "date": r.created_at.isoformat(), "category": cat, "job_role": role,
               "overall": r.overall_score, "technical": r.technical_score, "relevance": r.relevance_score,
               "conceptual": r.conceptual_score, "problem_solving": r.problem_solving_score,
               "wpm": (r.communication or {}).get("words_per_minute"),
               "fillers_per_100": (r.communication or {}).get("filler_per_100_words")} for r, cat, role in rows]
    topic_hist: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for r, _, _ in rows:
        for t in r.topic_scores or []:
            topic_hist[t["topic"]].append((r.created_at.isoformat(), t["score"]))
    improvements = []
    for t, pts in topic_hist.items():
        if len(pts) >= 2:
            first, last = pts[0][1], pts[-1][1]
            improvements.append({"topic": t, "first": first, "latest": last, "change": round(last - first, 2),
                                 "attempts": len(pts)})
    overall = [p["overall"] for p in series if p["overall"] is not None]
    return {"series": series, "topic_improvement": sorted(improvements, key=lambda x: -x["change"]),
            "trend": round(mean(overall[-3:]) - mean(overall[:3]), 2) if len(overall) >= 4 else None}


class RecStatusIn(BaseModel):
    status: str = Field(pattern="^(pending|in_progress|done)$")


@router.get("/learning")
async def learning_plan(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    recs = (await db.execute(select(LearningRecommendation).where(LearningRecommendation.user_id == user.id)
                             .order_by(LearningRecommendation.status, LearningRecommendation.priority,
                                       LearningRecommendation.created_at.desc()).limit(100))).scalars().all()
    return [{"id": str(r.id), "session_id": str(r.session_id), "topic": r.topic, "priority": r.priority,
             "reason": r.reason, "explanation": r.explanation, "practice_questions": r.practice_questions,
             "revision_tips": r.revision_tips, "status": r.status, "created_at": r.created_at.isoformat()}
            for r in recs]


@router.patch("/learning/{rec_id}")
async def update_rec(rec_id: uuid.UUID, body: RecStatusIn, user: User = Depends(current_user),
                     db: AsyncSession = Depends(get_db)) -> dict:
    r = (await db.execute(select(LearningRecommendation).where(
        LearningRecommendation.id == rec_id, LearningRecommendation.user_id == user.id))).scalar_one_or_none()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recommendation not found")
    r.status = body.status
    await db.commit()
    return {"id": str(r.id), "status": r.status}
