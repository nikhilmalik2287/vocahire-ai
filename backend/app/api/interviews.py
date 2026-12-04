from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user, owned_session
from app.core.database import get_db
from app.core.rate_limit import default_limit
from app.models import (
    InterviewConfig,
    InterviewQuestion,
    InterviewReport,
    InterviewSession,
    LearningRecommendation,
    Resume,
    User,
)
from app.providers.factory import get_providers
from app.schemas.interview import (
    EvaluationOut,
    InterviewCreateIn,
    QuestionOut,
    SessionOut,
    StartIn,
    TextAnswerIn,
    TurnResultOut,
)
from app.services.evaluation.rubric import DIMENSIONS, RUBRIC_VERSION, weights_for
from app.services.interview.engine import EngineError, InterviewEngine
from app.services.reports.pdf_export import render_pdf
from app.services.reports.report_builder import load_session_tree

router = APIRouter(prefix="/api/interviews", tags=["interviews"])


def _engine_http(e: EngineError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


async def _session_out(db: AsyncSession, s: InterviewSession) -> SessionOut:
    o = SessionOut.model_validate(s)
    o.question_count = await db.scalar(select(func.count(InterviewQuestion.id))
                                       .where(InterviewQuestion.session_id == s.id)) or 0
    o.overall_score = await db.scalar(select(InterviewReport.overall_score)
                                      .where(InterviewReport.session_id == s.id))
    return o


@router.post("", response_model=SessionOut, status_code=201)
async def create_interview(body: InterviewCreateIn, user: User = Depends(current_user),
                           db: AsyncSession = Depends(get_db)):
    if body.resume_id:
        owns = await db.scalar(select(Resume.id).where(Resume.id == body.resume_id, Resume.user_id == user.id))
        if not owns:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume not found")
    cfg = InterviewConfig(user_id=user.id, **body.model_dump())
    db.add(cfg)
    await db.flush()
    s = InterviewSession(user_id=user.id, config_id=cfg.id, current_difficulty=body.start_difficulty,
                         provider_mode="demo" if get_providers().demo else "groq", graph_state={})
    db.add(s)
    await db.commit()
    s = await owned_session(s.id, user, db)
    return await _session_out(db, s)


@router.get("", response_model=list[SessionOut])
async def list_interviews(user: User = Depends(current_user), db: AsyncSession = Depends(get_db),
                          limit: int = 50, offset: int = 0):
    rows = await db.execute(select(InterviewSession).where(InterviewSession.user_id == user.id)
                            .order_by(InterviewSession.created_at.desc()).limit(min(limit, 100)).offset(offset))
    return [await _session_out(db, s) for s in rows.scalars().all()]


@router.get("/rubric")
async def rubric(category: str = "technical") -> dict[str, Any]:
    """The documented scoring rubric, so candidates can see how answers are estimated."""
    return {"version": RUBRIC_VERSION, "dimensions": DIMENSIONS, "weights": weights_for(category),
            "bands": {"strong": ">= 7.5", "partial": "4.5 - 7.5", "weak": "< 4.5"},
            "disclaimer": "Scores are AI-generated estimates to guide practice, not objective measurements."}


@router.get("/{interview_id}", response_model=SessionOut)
async def get_interview(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await _session_out(db, await owned_session(interview_id, user, db))


class StartOut(BaseModel):
    utterance: str
    question: QuestionOut | None
    session: SessionOut


@router.post("/{interview_id}/start", response_model=StartOut)
async def start_interview(interview_id: uuid.UUID, body: StartIn, user: User = Depends(current_user),
                          db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    try:
        out = await InterviewEngine(db, get_providers()).start(s, user, body.consent_recording)
    except EngineError as e:
        raise _engine_http(e) from None
    return StartOut(utterance=out.utterance, question=QuestionOut.model_validate(out.question) if out.question else None,
                    session=await _session_out(db, s))


@router.post("/{interview_id}/pause", response_model=SessionOut)
async def pause(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    try:
        await InterviewEngine(db, get_providers()).pause(s)
    except EngineError as e:
        raise _engine_http(e) from None
    return await _session_out(db, s)


@router.post("/{interview_id}/resume", response_model=SessionOut)
async def resume(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    try:
        await InterviewEngine(db, get_providers()).resume(s)
    except EngineError as e:
        raise _engine_http(e) from None
    return await _session_out(db, s)


@router.post("/{interview_id}/end", response_model=SessionOut)
async def end_interview(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    await InterviewEngine(db, get_providers()).end(s)
    return await _session_out(db, s)


@router.delete("/{interview_id}", status_code=204)
async def delete_interview(interview_id: uuid.UUID, user: User = Depends(current_user),
                           db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    await db.execute(delete(InterviewConfig).where(InterviewConfig.id == s.config_id))  # cascades to session
    await db.commit()


@router.get("/{interview_id}/questions", response_model=list[QuestionOut])
async def questions(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    return await load_session_tree(db, s.id)


@router.post("/{interview_id}/answers", response_model=TurnResultOut, dependencies=[Depends(default_limit)])
async def answer_text(interview_id: uuid.UUID, body: TextAnswerIn, user: User = Depends(current_user),
                      db: AsyncSession = Depends(get_db)):
    """Typed-answer fallback. Voice answers go over the WebSocket."""
    s = await owned_session(interview_id, user, db)
    engine = InterviewEngine(db, get_providers())
    if s.voice_state == "SPEAKING":
        await engine.set_voice(s, "LISTENING")
    try:
        out = await engine.submit_answer(s, user, question_id=body.question_id, client_turn_id=body.client_turn_id,
                                         text=body.transcript)
    except EngineError as e:
        raise _engine_http(e) from None
    if out.done and not out.replay:
        await engine.finalize(s)
    return TurnResultOut(answer_id=out.answer_id, interview_complete=out.done, message=out.utterance,
                         next_question=QuestionOut.model_validate(out.question) if out.question else None)


@router.get("/{interview_id}/evaluations", response_model=list[EvaluationOut])
async def evaluations(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    out = []
    for q in await load_session_tree(db, s.id):
        if q.answer and q.answer.evaluation:
            e = EvaluationOut.model_validate(q.answer.evaluation)
            e.question_id = q.id
            out.append(e)
    return out


async def _report(db: AsyncSession, s: InterviewSession) -> InterviewReport:
    r = (await db.execute(select(InterviewReport).where(InterviewReport.session_id == s.id))).scalar_one_or_none()
    if r is None and s.status == "completed":
        await InterviewEngine(db, get_providers()).finalize(s)
        r = (await db.execute(select(InterviewReport).where(InterviewReport.session_id == s.id))).scalar_one_or_none()
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report is not available until the interview is completed")
    return r


@router.get("/{interview_id}/report")
async def report(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    r = await _report(db, s)
    recs = (await db.execute(select(LearningRecommendation).where(LearningRecommendation.session_id == s.id)
                             .order_by(LearningRecommendation.priority))).scalars().all()
    return {
        "session": (await _session_out(db, s)).model_dump(mode="json"),
        "overall_score": r.overall_score, "technical_score": r.technical_score, "relevance_score": r.relevance_score,
        "conceptual_score": r.conceptual_score, "problem_solving_score": r.problem_solving_score,
        "questions_answered": r.questions_answered, "summary": r.summary, "communication": r.communication,
        "topic_scores": r.topic_scores, "strong_answers": r.strong_answers, "weak_answers": r.weak_answers,
        "missing_concepts": r.missing_concepts, "comparison": r.comparison, "generated_by": r.generated_by,
        "is_estimate": True, "demo": s.provider_mode == "demo",
        "recommendations": [{"id": str(x.id), "topic": x.topic, "priority": x.priority, "reason": x.reason,
                             "explanation": x.explanation, "practice_questions": x.practice_questions,
                             "revision_tips": x.revision_tips, "status": x.status} for x in recs],
    }


@router.get("/{interview_id}/report.pdf")
async def report_pdf(interview_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await owned_session(interview_id, user, db)
    r = await _report(db, s)
    recs = (await db.execute(select(LearningRecommendation).where(LearningRecommendation.session_id == s.id))).scalars().all()
    pdf = render_pdf(s, r, await load_session_tree(db, s.id), list(recs), user.full_name)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="vocahire-report-{str(s.id)[:8]}.pdf"'})
