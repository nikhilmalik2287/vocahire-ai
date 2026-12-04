from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk

CATEGORIES = ("technical", "hr", "behavioral", "ai_ml", "software_engineering", "dsa", "custom")
LEVELS = ("intern", "junior", "mid", "senior", "lead")
SESSION_STATUSES = ("created", "in_progress", "paused", "completed", "abandoned")
VOICE_STATES = ("IDLE", "LISTENING", "TRANSCRIBING", "THINKING", "SPEAKING", "PAUSED", "ENDED")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class InterviewConfig(UUIDPk, Base):
    __tablename__ = "interview_configs"
    __table_args__ = (
        CheckConstraint(_in("category", CATEGORIES), name="category_valid"),
        CheckConstraint(_in("experience_level", LEVELS), name="level_valid"),
        CheckConstraint("difficulty_mode IN ('adaptive','fixed')", name="mode_valid"),
        CheckConstraint("start_difficulty BETWEEN 1 AND 5", name="difficulty_range"),
        CheckConstraint("duration_minutes BETWEEN 5 AND 60", name="duration_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    resume_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resumes.id", ondelete="SET NULL"), index=True
    )
    job_role: Mapped[str] = mapped_column(String(120), nullable=False)
    experience_level: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    difficulty_mode: Mapped[str] = mapped_column(String(10), nullable=False, default="adaptive")
    start_difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    programming_language: Mapped[str | None] = mapped_column(String(40))
    custom_focus: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InterviewSession(UUIDPk, Timestamps, Base):
    __tablename__ = "interview_sessions"
    __table_args__ = (
        CheckConstraint(_in("status", SESSION_STATUSES), name="status_valid"),
        CheckConstraint(_in("voice_state", VOICE_STATES), name="voice_state_valid"),
        CheckConstraint("current_difficulty BETWEEN 1 AND 5", name="difficulty_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    config_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_configs.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created", index=True)
    voice_state: Mapped[str] = mapped_column(String(20), nullable=False, default="IDLE")
    current_difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    current_topic: Mapped[str | None] = mapped_column(String(120))
    consent_recording_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    provider_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="groq")
    # Orchestrator memory (topics covered, probe counters, running summary). Flexible by nature.
    graph_state: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    config: Mapped[InterviewConfig] = relationship(lazy="joined")
    questions: Mapped[list[InterviewQuestion]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True,
        order_by="InterviewQuestion.sequence",
    )


class InterviewQuestion(UUIDPk, Base):
    __tablename__ = "interview_questions"
    __table_args__ = (
        UniqueConstraint("session_id", "sequence", name="uq_question_sequence"),
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="difficulty_range"),
        CheckConstraint(
            "question_type IN ('opening','core','advanced','follow_up','diagnostic','behavioral','closing')",
            name="type_valid",
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    spoken_preamble: Mapped[str | None] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False)
    question_type: Mapped[str] = mapped_column(String(20), nullable=False)
    reference_concepts: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    selection_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    parent_question_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_questions.id", ondelete="SET NULL")
    )
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    session: Mapped[InterviewSession] = relationship(back_populates="questions")
    answer: Mapped[InterviewAnswer | None] = relationship(
        back_populates="question", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )


class InterviewAnswer(UUIDPk, Base):
    __tablename__ = "interview_answers"
    __table_args__ = (
        UniqueConstraint("session_id", "client_turn_id", name="uq_answer_turn"),
        CheckConstraint("input_mode IN ('voice','text')", name="mode_valid"),
    )

    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_questions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    client_turn_id: Mapped[str] = mapped_column(String(64), nullable=False)  # idempotency key
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    transcript_confidence: Mapped[float | None] = mapped_column(Float)
    input_mode: Mapped[str] = mapped_column(String(10), nullable=False, default="voice")
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    question: Mapped[InterviewQuestion] = relationship(back_populates="answer")
    evaluation: Mapped[AnswerEvaluation | None] = relationship(
        back_populates="answer", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )
    speech: Mapped[SpeechAnalytics | None] = relationship(
        back_populates="answer", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )


class AnswerEvaluation(UUIDPk, Base):
    __tablename__ = "answer_evaluations"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 10", name="score_range"),
        CheckConstraint("verdict IN ('strong','partial','weak','no_answer')", name="verdict_valid"),
    )

    answer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_answers.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    score: Mapped[float] = mapped_column(Float, nullable=False)
    correctness: Mapped[float] = mapped_column(Float, nullable=False)
    relevance: Mapped[float] = mapped_column(Float, nullable=False)
    depth: Mapped[float] = mapped_column(Float, nullable=False)
    reasoning: Mapped[float] = mapped_column(Float, nullable=False)
    clarity: Mapped[float] = mapped_column(Float, nullable=False)
    practical: Mapped[float] = mapped_column(Float, nullable=False)
    completeness: Mapped[float] = mapped_column(Float, nullable=False)
    verdict: Mapped[str] = mapped_column(String(12), nullable=False)
    strengths: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    weaknesses: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    missing_concepts: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    covered_concepts: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    feedback: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evaluator: Mapped[str] = mapped_column(String(80), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    answer: Mapped[InterviewAnswer] = relationship(back_populates="evaluation")


class SpeechAnalytics(UUIDPk, Base):
    __tablename__ = "speech_analytics"

    answer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interview_answers.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    words_per_minute: Mapped[float | None] = mapped_column(Float)
    filler_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    filler_per_100_words: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    filler_breakdown: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False, default=dict)
    repeated_words: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    answer_duration_seconds: Mapped[float | None] = mapped_column(Float)
    speech_duration_seconds: Mapped[float | None] = mapped_column(Float)
    pause_count: Mapped[int | None] = mapped_column(Integer)
    total_pause_seconds: Mapped[float | None] = mapped_column(Float)
    longest_pause_seconds: Mapped[float | None] = mapped_column(Float)
    segment_count: Mapped[int | None] = mapped_column(Integer)
    avg_segment_seconds: Mapped[float | None] = mapped_column(Float)
    transcription_confidence: Mapped[float | None] = mapped_column(Float)
    rms_dbfs: Mapped[float | None] = mapped_column(Float)
    clipping_ratio: Mapped[float | None] = mapped_column(Float)
    snr_db: Mapped[float | None] = mapped_column(Float)
    quality_flags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    answer: Mapped[InterviewAnswer] = relationship(back_populates="speech")
