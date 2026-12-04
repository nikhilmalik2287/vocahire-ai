"""Final report aggregation and the personalised learning plan."""

from __future__ import annotations

import logging
import uuid
from collections import Counter, defaultdict
from statistics import mean

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    InterviewAnswer,
    InterviewQuestion,
    InterviewReport,
    InterviewSession,
    LearningRecommendation,
)
from app.providers.base import LLMProvider, ProviderError
from app.services.interview.topic_bank import find_topic
from app.services.speech.text_metrics import communication_feedback

log = logging.getLogger(__name__)


class LLMRecommendation(BaseModel):
    topic: str = Field(max_length=120)
    priority: int = Field(ge=1, le=5, description="1 = study first")
    reason: str = Field(max_length=300, description="Grounded in the candidate's answers")
    explanation: str = Field(max_length=700, description="Short teaching explanation of the topic")
    practice_questions: list[str] = Field(min_length=2, max_length=4)
    revision_tips: list[str] = Field(min_length=1, max_length=3)


class LLMReport(BaseModel):
    summary: str = Field(max_length=1200)
    recommendations: list[LLMRecommendation] = Field(default_factory=list, max_length=6)


def _avg(xs: list[float]) -> float | None:
    return round(mean(xs), 2) if xs else None


async def load_session_tree(db: AsyncSession, session_id: uuid.UUID) -> list[InterviewQuestion]:
    rows = await db.execute(
        select(InterviewQuestion)
        .where(InterviewQuestion.session_id == session_id)
        .options(selectinload(InterviewQuestion.answer).selectinload(InterviewAnswer.evaluation),
                 selectinload(InterviewQuestion.answer).selectinload(InterviewAnswer.speech))
        .order_by(InterviewQuestion.sequence)
    )
    return list(rows.scalars().all())


async def build_report(db: AsyncSession, session: InterviewSession, llm: LLMProvider) -> InterviewReport:
    questions = await load_session_tree(db, session.id)
    answered = [q for q in questions if q.answer and q.answer.evaluation]
    scored = [q for q in answered if q.question_type != "opening"] or answered
    evs = [q.answer.evaluation for q in scored]
    # delivery metrics only make sense for spoken answers
    speech = [q.answer.speech for q in answered if q.answer.speech and q.answer.input_mode == "voice"]

    by_topic: dict[str, list[float]] = defaultdict(list)
    for q in scored:
        by_topic[q.topic].append(q.answer.evaluation.score)
    topic_scores = sorted(({"topic": t, "score": round(mean(s), 2), "questions": len(s)} for t, s in by_topic.items()),
                          key=lambda x: x["score"])

    def brief(q: InterviewQuestion) -> dict:
        e = q.answer.evaluation
        return {"question_id": str(q.id), "question": q.text, "topic": q.topic, "score": e.score,
                "feedback": e.feedback}

    strong = [brief(q) for q in scored if q.answer.evaluation.score >= 7.5]
    weak = [brief(q) for q in scored if q.answer.evaluation.score < 4.5]
    missing = [c for c, _ in Counter(c for e in evs for c in e.missing_concepts).most_common(12)]

    comm = {
        "words_per_minute": _avg([s.words_per_minute for s in speech if s.words_per_minute]),
        "filler_per_100_words": _avg([s.filler_per_100_words for s in speech]),
        "total_fillers": sum(s.filler_count for s in speech),
        "avg_answer_seconds": _avg([s.answer_duration_seconds for s in speech if s.answer_duration_seconds]),
        "longest_pause_seconds": max((s.longest_pause_seconds or 0 for s in speech), default=None),
        "avg_pause_count": _avg([float(s.pause_count) for s in speech if s.pause_count is not None]),
        "transcription_confidence": _avg([s.transcription_confidence for s in speech if s.transcription_confidence]),
        "quality_flags": sorted({f for s in speech for f in s.quality_flags}),
        "answers_measured": len(speech),
    }
    comm["tips"] = communication_feedback(comm)

    prev = (await db.execute(
        select(InterviewReport.overall_score, InterviewReport.created_at)
        .where(InterviewReport.user_id == session.user_id, InterviewReport.session_id != session.id,
               InterviewReport.overall_score.is_not(None))
        .order_by(InterviewReport.created_at.desc()).limit(5)
    )).all()
    overall = _avg([e.score for e in evs])
    comparison = {
        "previous_score": prev[0][0] if prev else None,
        "recent_average": _avg([p[0] for p in prev]),
        "delta_vs_previous": round(overall - prev[0][0], 2) if (prev and overall is not None) else None,
        "sessions_compared": len(prev),
    }

    summary, recs, generated_by = await _narrative(llm, session, topic_scores, weak, missing, overall)

    report = (await db.execute(select(InterviewReport).where(InterviewReport.session_id == session.id))).scalar_one_or_none()
    if report is None:
        report = InterviewReport(session_id=session.id, user_id=session.user_id, generated_by=generated_by)
        db.add(report)
    report.overall_score = overall
    report.technical_score = _avg([e.correctness for e in evs])
    report.relevance_score = _avg([e.relevance for e in evs])
    report.conceptual_score = _avg([e.depth for e in evs])
    report.problem_solving_score = _avg([e.reasoning for e in evs])
    report.questions_answered = len(answered)
    report.summary = summary
    report.communication = comm
    report.topic_scores = topic_scores
    report.strong_answers = strong
    report.weak_answers = weak
    report.missing_concepts = missing
    report.comparison = comparison
    report.generated_by = generated_by

    await db.execute(delete(LearningRecommendation).where(LearningRecommendation.session_id == session.id))
    seen: set[str] = set()
    for r in recs:
        key = r["topic"].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        db.add(LearningRecommendation(user_id=session.user_id, session_id=session.id, **r))
    await db.flush()
    return report


async def _narrative(llm: LLMProvider, session: InterviewSession, topic_scores: list[dict], weak: list[dict],
                     missing: list[str], overall: float | None) -> tuple[str, list[dict], str]:
    cfg = session.config
    if not topic_scores:
        return ("No scored answers were recorded, so there is not enough information for feedback yet.", [],
                "rule-based")
    if not llm.is_mock:
        user = (f"Role: {cfg.job_role} ({cfg.experience_level}), category {cfg.category}.\n"
                f"Overall estimated score: {overall}/10.\nTopic scores (lowest first): {topic_scores}\n"
                f"Weak answers: {[{'q': w['question'], 'score': w['score'], 'feedback': w['feedback']} for w in weak][:6]}\n"
                f"Most frequently missing concepts: {missing}\n"
                "Write a short, encouraging, honest summary (3-5 sentences, second person) and a learning plan "
                "for the weakest topics/concepts (max 5 items). Base every recommendation on the data above.")
        try:
            out = await llm.complete_json(
                "You are an interview coach. Never invent performance data; use only what is given. Remind the "
                "candidate that scores are AI estimates.", user, LLMReport, temperature=0.3)
            return out.summary, [r.model_dump() for r in out.recommendations], llm.name
        except ProviderError as e:
            log.warning("report narrative fell back to rules: %s", e)

    # rule-based plan (demo mode or AI unavailable)
    recs: list[dict] = []
    for i, ts in enumerate([t for t in topic_scores if t["score"] < 7.5][:5]):
        topic = find_topic(ts["topic"])
        qs = [q for tier in (1, 2, 3) for q in (topic.questions.get(tier, ()) if topic else ())][:3]
        recs.append({
            "topic": ts["topic"], "priority": min(5, i + 1),
            "reason": f"Average estimated score {ts['score']}/10 across {ts['questions']} question(s).",
            "explanation": topic.explanation if topic else f"Review the fundamentals of {ts['topic']}.",
            "practice_questions": qs or [f"Explain {ts['topic']} with an example."],
            "revision_tips": [f"Revisit: {c}" for c in (missing[:2] or ["core definitions"])],
        })
    label = "[Demo] " if llm.is_mock else ""
    strongest = topic_scores[-1]["topic"]
    weakest = topic_scores[0]["topic"]
    summary = (f"{label}Your overall estimated score was {overall}/10. Your strongest area was {strongest}"
               + (f", and {weakest} needs the most work." if weakest != strongest else ".")
               + " Scores are estimates meant to guide practice, not a hiring decision.")
    return summary, recs, "rule-based" if not llm.is_mock else "demo:rule-based"
