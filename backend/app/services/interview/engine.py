"""InterviewEngine: owns interview state, persistence and the voice state machine.

Both the WebSocket voice channel and the REST text fallback go through this class,
so turn handling (idempotency, ordering, state transitions) lives in one place.

Voice state machine (server-authoritative, stored on interview_sessions.voice_state):

    IDLE -> SPEAKING (welcome + first question)
    SPEAKING -> LISTENING          (client finished playback, or candidate barged in)
    LISTENING -> TRANSCRIBING      (audio answer received)      | LISTENING -> THINKING (text answer)
    TRANSCRIBING -> THINKING       (transcript ready)
    TRANSCRIBING -> LISTENING      (no speech / bad audio: ask to repeat)
    THINKING -> SPEAKING           (next question ready)        | THINKING -> ENDED (interview concluded)
    any active -> PAUSED -> LISTENING ;  any -> ENDED

A turn is claimed with an atomic compare-and-set UPDATE, so two overlapping submissions
(double click, reconnect, second tab, second server) can never both be processed.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models import (
    AnswerEvaluation,
    InterviewAnswer,
    InterviewQuestion,
    InterviewSession,
    Resume,
    SpeechAnalytics,
    User,
)
from app.providers.base import ProviderError
from app.providers.factory import Providers
from app.services.interview import difficulty as dc
from app.services.interview.orchestrator import interview_graph
from app.services.interview.topic_bank import topics_for
from app.services.reports.report_builder import build_report
from app.services.speech.audio import AudioError, analyze, decode_wav
from app.services.speech.text_metrics import analyze_text, words_per_minute

log = logging.getLogger(__name__)
StateCallback = Callable[[str, dict[str, Any]], Awaitable[None]]

ALLOWED = {
    "IDLE": {"SPEAKING", "ENDED"},
    "SPEAKING": {"LISTENING", "PAUSED", "ENDED", "TRANSCRIBING", "THINKING"},
    "LISTENING": {"TRANSCRIBING", "THINKING", "PAUSED", "ENDED", "SPEAKING"},
    "TRANSCRIBING": {"THINKING", "LISTENING", "ENDED"},
    "THINKING": {"SPEAKING", "ENDED", "LISTENING"},
    "PAUSED": {"LISTENING", "ENDED"},
    "ENDED": set(),
}


class EngineError(Exception):
    def __init__(self, code: str, message: str, status: int = 409, recoverable: bool = True) -> None:
        super().__init__(message)
        self.code, self.message, self.status, self.recoverable = code, message, status, recoverable


@dataclass
class TurnOutput:
    utterance: str
    question: InterviewQuestion | None
    done: bool
    answer_id: uuid.UUID | None = None
    transcript: str | None = None
    transcript_source: str | None = None
    replay: bool = False
    notes: list[str] = field(default_factory=list)


def _now() -> datetime:
    return datetime.now(UTC)


def active_elapsed(s: InterviewSession) -> float:
    mark = (s.graph_state or {}).get("clock_mark")
    extra = 0.0
    if s.status == "in_progress" and mark:
        extra = (_now() - datetime.fromisoformat(mark)).total_seconds()
    return s.active_seconds + max(0.0, extra)


def remaining_seconds(s: InterviewSession) -> float:
    return s.config.duration_minutes * 60 - active_elapsed(s)


class InterviewEngine:
    def __init__(self, db: AsyncSession, providers: Providers) -> None:
        self.db = db
        self.p = providers
        self.s = get_settings()

    # ---------------- helpers ----------------
    async def _fresh(self, session: InterviewSession, user: User | None = None) -> None:
        """Reload rows that a rollback in an earlier turn may have expired (async sessions cannot lazy-load)."""
        await self.db.refresh(session)
        await self.db.refresh(session, ["config"])
        if user is not None:
            await self.db.refresh(user)

    async def _cas_voice(self, session: InterviewSession, from_states: set[str], to: str) -> bool:
        res = await self.db.execute(
            update(InterviewSession)
            .where(InterviewSession.id == session.id, InterviewSession.voice_state.in_(from_states))
            .values(voice_state=to)
            .returning(InterviewSession.id)
        )
        ok = res.scalar_one_or_none() is not None
        await self.db.commit()
        if ok:
            session.voice_state = to
        return ok

    async def set_voice(self, session: InterviewSession, to: str) -> None:
        if to not in ALLOWED.get(session.voice_state, set()) and to != session.voice_state:
            raise EngineError("invalid_transition", f"Cannot go from {session.voice_state} to {to}")
        await self._cas_voice(session, {session.voice_state}, to)

    async def _resume_context(self, resume_id: uuid.UUID | None) -> tuple[str, list[str]]:
        if not resume_id:
            return "", []
        r = (await self.db.execute(
            select(Resume).where(Resume.id == resume_id).options(selectinload(Resume.skills), selectinload(Resume.entries))
        )).scalar_one_or_none()
        if not r:
            return "", []
        skills = [s.name for s in r.skills]
        lines = [f"Summary: {r.summary}" if r.summary else "", f"Skills: {', '.join(skills[:40])}" if skills else ""]
        for e in r.entries[:12]:
            lines.append(f"{e.kind.title()}: {e.title}" + (f" at {e.organization}" if e.organization else "")
                         + (f" — {e.description[:200]}" if e.description else ""))
        return "\n".join(x for x in lines if x)[:3000], [s.lower() for s in skills]

    async def _questions(self, session_id: uuid.UUID) -> list[InterviewQuestion]:
        rows = await self.db.execute(
            select(InterviewQuestion).where(InterviewQuestion.session_id == session_id)
            .options(selectinload(InterviewQuestion.answer)).order_by(InterviewQuestion.sequence))
        return list(rows.scalars().all())

    def _graph_input(self, session: InterviewSession, user: User, resume_ctx: str, prev: list[str]) -> dict:
        c = session.config
        return {
            "candidate_name": user.full_name.split()[0] if user.full_name else "",
            "config": {"job_role": c.job_role, "experience_level": c.experience_level, "category": c.category,
                       "duration_minutes": c.duration_minutes, "programming_language": c.programming_language,
                       "custom_focus": c.custom_focus},
            "resume_context": resume_ctx,
            "previous_questions": prev,
            "remaining_seconds": remaining_seconds(session),
            "max_questions": self.s.max_questions_per_interview,
            "max_probes": self.s.max_probes_per_topic,
            "seed": len(prev),
            "controller": session.graph_state["controller"],
        }

    def _add_question(self, session: InterviewSession, seq: int, q: dict, parent: uuid.UUID | None) -> InterviewQuestion:
        row = InterviewQuestion(
            session_id=session.id, sequence=seq, text=q["text"], spoken_preamble=q.get("preamble") or None,
            topic=q["topic"][:120], difficulty=int(q["difficulty"]), question_type=q["question_type"],
            reference_concepts=q["reference_concepts"],
            selection_reason=q["selection_reason"] + (f" (generated by {q['generated_by']})" if q.get("generated_by") else ""),
            parent_question_id=parent if q["question_type"] in ("follow_up", "diagnostic", "advanced") else None,
        )
        self.db.add(row)
        return row

    # ---------------- lifecycle ----------------
    async def start(self, session: InterviewSession, user: User, consent: bool) -> TurnOutput:
        await self._fresh(session, user)
        if not consent:
            raise EngineError("consent_required", "Please agree to microphone recording to start.", 400)
        if session.status == "in_progress" or session.status == "paused":
            return await self.current_turn(session)
        if session.status != "created":
            raise EngineError("not_startable", f"Interview is {session.status}.", 409, False)

        resume_ctx, skills = await self._resume_context(session.config.resume_id)
        topics = topics_for(session.config.category, skills)
        ctrl = dc.ControllerState(difficulty=session.config.start_difficulty,
                                  adaptive=session.config.difficulty_mode == "adaptive",
                                  topic_order=[t.key for t in topics])
        now = _now()
        session.graph_state = {"controller": ctrl.to_dict(), "clock_mark": now.isoformat()}
        session.status, session.started_at, session.consent_recording_at = "in_progress", now, now
        session.current_difficulty = ctrl.difficulty
        session.provider_mode = "demo" if self.p.demo else "groq"

        out = await interview_graph.ainvoke({**self._graph_input(session, user, resume_ctx, []), "event": "start"},
                                            config={"configurable": {"llm": self.p.llm}})
        q = self._add_question(session, 1, out["question"], None)
        session.graph_state = {**session.graph_state, "controller": out["controller"]}
        session.voice_state = "SPEAKING"
        await self.db.commit()
        await self._refresh_q(q)
        return TurnOutput(out["utterance"], q, False)

    async def current_turn(self, session: InterviewSession) -> TurnOutput:
        await self._fresh(session)
        qs = await self._questions(session.id)
        last = qs[-1] if qs else None
        if session.status == "completed" or last is None:
            return TurnOutput("", None, True)
        text = f"{last.spoken_preamble or ''} {last.text}".strip() if last.sequence == 1 else last.text
        return TurnOutput(text, last, False)

    async def pause(self, session: InterviewSession) -> None:
        await self._fresh(session)
        if session.status != "in_progress":
            raise EngineError("not_active", "Interview is not in progress.")
        if session.voice_state in ("TRANSCRIBING", "THINKING"):
            raise EngineError("busy", "Please wait until the interviewer has responded.")
        session.active_seconds = active_elapsed(session)
        session.graph_state = {**session.graph_state, "clock_mark": None}
        session.status, session.paused_at, session.voice_state = "paused", _now(), "PAUSED"
        await self.db.commit()

    async def resume(self, session: InterviewSession) -> None:
        await self._fresh(session)
        if session.status != "paused":
            raise EngineError("not_paused", "Interview is not paused.")
        session.graph_state = {**session.graph_state, "clock_mark": _now().isoformat()}
        session.status, session.paused_at, session.voice_state = "in_progress", None, "LISTENING"
        await self.db.commit()

    async def end(self, session: InterviewSession) -> bool:
        """Ends early or after conclusion. Returns True if a report was (re)built."""
        await self._fresh(session)
        if session.status in ("completed", "abandoned"):
            return False
        session.active_seconds = active_elapsed(session)
        session.graph_state = {**session.graph_state, "clock_mark": None}
        answered = await self.db.scalar(select(func.count(InterviewAnswer.id))
                                        .where(InterviewAnswer.session_id == session.id))
        session.status = "completed" if answered else "abandoned"
        session.ended_at, session.voice_state = _now(), "ENDED"
        await self.db.commit()
        if answered:
            await self.finalize(session)
            return True
        return False

    async def finalize(self, session: InterviewSession) -> None:
        try:
            await build_report(self.db, session, self.p.llm)
            await self.db.commit()
        except Exception:  # report generation must never break the interview flow
            log.exception("report generation failed for session %s", session.id)
            await self.db.rollback()

    # ---------------- turns ----------------
    async def submit_answer(
        self,
        session: InterviewSession,
        user: User,
        *,
        question_id: uuid.UUID,
        client_turn_id: str,
        wav: bytes | None = None,
        text: str | None = None,
        client_transcript: str | None = None,
        on_state: StateCallback | None = None,
    ) -> TurnOutput:
        async def emit(event: str, data: dict[str, Any]) -> None:
            if on_state:
                await on_state(event, data)

        await self._fresh(session, user)
        # 1. idempotent replay of an already-processed turn
        prior = (await self.db.execute(select(InterviewAnswer).where(
            InterviewAnswer.session_id == session.id, InterviewAnswer.client_turn_id == client_turn_id))).scalar_one_or_none()
        if prior:
            return await self._replay(session, prior)

        if session.status == "paused":
            raise EngineError("paused", "The interview is paused. Resume to continue.")
        if session.status != "in_progress":
            raise EngineError("not_active", f"Interview is {session.status}.", 409, False)

        qs = await self._questions(session.id)
        current = qs[-1] if qs else None
        if current is None or current.id != question_id or current.answer is not None:
            raise EngineError("stale_question", "That question has already been answered or is not current.")

        # 2. claim the turn atomically
        target = "TRANSCRIBING" if wav is not None else "THINKING"
        if not await self._cas_voice(session, {"LISTENING", "SPEAKING"}, target):
            raise EngineError("busy", "Still processing your previous answer.")
        await emit("state", {"state": target})

        try:
            transcript, confidence, source, duration, feats = await self._transcribe(
                current, wav, text, client_transcript)
            if not transcript.strip():
                await self._cas_voice(session, {target}, "LISTENING")
                raise EngineError("no_speech", "I couldn't hear an answer. Please try again, or type your answer.")
            if target == "TRANSCRIBING":
                await self._cas_voice(session, {"TRANSCRIBING"}, "THINKING")
                await emit("state", {"state": "THINKING"})
            await emit("transcript", {"text": transcript, "confidence": confidence, "source": source,
                                      "question_id": str(current.id)})

            answer = InterviewAnswer(question_id=current.id, session_id=session.id, client_turn_id=client_turn_id,
                                     transcript=transcript, transcript_confidence=confidence,
                                     input_mode="voice" if wav is not None else "text", duration_seconds=duration)
            self.db.add(answer)
            await self.db.flush()
            self.db.add(self._speech_row(answer, transcript, confidence, duration, feats))

            resume_ctx, _ = await self._resume_context(session.config.resume_id)
            gi = self._graph_input(session, user, resume_ctx, [q.text for q in qs])
            out = await interview_graph.ainvoke(
                {**gi, "event": "answer", "answer_text": transcript,
                 "last_question": {"text": current.text, "reference_concepts": current.reference_concepts,
                                   "difficulty": current.difficulty, "question_type": current.question_type,
                                   "topic": current.topic}},
                config={"configurable": {"llm": self.p.llm}})

            ev = out["evaluation"]
            self.db.add(AnswerEvaluation(
                answer_id=answer.id, score=ev["score"], verdict=ev["verdict"], **ev["scores"],
                strengths=ev["strengths"], weaknesses=ev["weaknesses"], missing_concepts=ev["missing_concepts"],
                covered_concepts=ev["covered_concepts"], evidence=ev["evidence"],
                feedback=ev["feedback"] + (" " + " ".join(ev["notes"]) if ev.get("notes") else ""),
                evaluator=ev["evaluator"], rubric_version=ev["rubric_version"]))

            session.graph_state = {**session.graph_state, "controller": out["controller"]}
            session.current_difficulty = out["controller"]["difficulty"]
            new_q = None
            if out.get("done"):
                session.active_seconds = active_elapsed(session)
                session.graph_state = {**session.graph_state, "clock_mark": None}
                session.status, session.ended_at, session.voice_state = "completed", _now(), "ENDED"
            else:
                new_q = self._add_question(session, current.sequence + 1, out["question"], current.id)
                session.current_topic = out["question"]["topic"]
                session.voice_state = "SPEAKING"
            await self.db.commit()
        except EngineError:
            await self.db.rollback()
            await self._reset_listening(session)
            raise
        except IntegrityError:
            await self.db.rollback()
            prior = (await self.db.execute(select(InterviewAnswer).where(
                InterviewAnswer.session_id == session.id,
                InterviewAnswer.client_turn_id == client_turn_id))).scalar_one_or_none()
            if prior:
                return await self._replay(session, prior)
            await self._reset_listening(session)
            raise EngineError("conflict", "This answer was already submitted.") from None
        except ProviderError as e:
            await self.db.rollback()
            await self._reset_listening(session)
            raise EngineError("provider_unavailable",
                              "The speech or AI service is temporarily unavailable. Please answer again.") from e
        except Exception as e:
            log.exception("turn processing failed")
            await self.db.rollback()
            await self._reset_listening(session)
            raise EngineError("internal", "Something went wrong processing your answer. Please try again.", 500) from e

        if out.get("done"):
            return TurnOutput(out["utterance"], None, True, answer.id, transcript, source)
        await self._refresh_q(new_q)
        return TurnOutput(out["utterance"], new_q, False, answer.id, transcript, source)

    async def _refresh_q(self, q: InterviewQuestion) -> None:
        await self.db.refresh(q)
        await self.db.refresh(q, ["answer"])  # load relationship eagerly; async sessions cannot lazy-load

    async def _reset_listening(self, session: InterviewSession) -> None:
        await self.db.refresh(session)
        if session.voice_state in ("TRANSCRIBING", "THINKING"):
            await self._cas_voice(session, {"TRANSCRIBING", "THINKING"}, "LISTENING")

    async def _replay(self, session: InterviewSession, prior: InterviewAnswer) -> TurnOutput:
        q = await self.db.get(InterviewQuestion, prior.question_id)
        nxt = (await self.db.execute(select(InterviewQuestion).where(
            InterviewQuestion.session_id == session.id, InterviewQuestion.sequence == q.sequence + 1)
            .options(selectinload(InterviewQuestion.answer)))).scalar_one_or_none()
        if nxt is None:
            return TurnOutput("", None, True, prior.id, prior.transcript, None, replay=True)
        return TurnOutput(f"{nxt.spoken_preamble or ''} {nxt.text}".strip(), nxt, False, prior.id, prior.transcript,
                          None, replay=True)

    async def _transcribe(self, q: InterviewQuestion, wav: bytes | None, text: str | None,
                          client_transcript: str | None):
        if wav is None:
            return (text or "").strip(), None, "typed", None, None
        try:
            x, sr = decode_wav(wav, self.s.max_audio_seconds)
        except AudioError as e:
            raise EngineError("bad_audio", str(e), 400) from e
        feats = analyze(x, sr)
        if self.p.stt.is_mock:
            # Demo mode: transcript comes from the browser's speech recognition (or typing).
            return (client_transcript or "").strip(), None, "browser-speech-recognition (demo)", feats.duration, feats
        prompt = f"Interview answer about {q.topic}. Terms: {', '.join(q.reference_concepts)}."
        tr = await self.p.stt.transcribe(wav, prompt=prompt)
        return tr.text, tr.confidence, tr.source, tr.duration or feats.duration, feats

    def _speech_row(self, answer: InterviewAnswer, transcript: str, conf: float | None, duration: float | None,
                    feats) -> SpeechAnalytics:
        tm = analyze_text(transcript)
        speech_s = feats.speech_duration if feats else None
        return SpeechAnalytics(
            answer_id=answer.id, word_count=tm.word_count,
            words_per_minute=words_per_minute(tm.word_count, speech_s, duration) if feats else None,
            filler_count=tm.filler_count, filler_per_100_words=tm.filler_per_100_words,
            filler_breakdown=tm.filler_breakdown, repeated_words=tm.repeated_words,
            answer_duration_seconds=duration, speech_duration_seconds=speech_s,
            pause_count=feats.pause_count if feats else None, total_pause_seconds=feats.total_pause if feats else None,
            longest_pause_seconds=feats.longest_pause if feats else None,
            segment_count=len(feats.segments) if feats else None,
            avg_segment_seconds=round(speech_s / len(feats.segments), 2) if feats and feats.segments else None,
            transcription_confidence=conf, rms_dbfs=feats.rms_dbfs if feats else None,
            clipping_ratio=feats.clipping_ratio if feats else None, snr_db=feats.snr_db if feats else None,
            quality_flags=feats.flags if feats else [],
        )
