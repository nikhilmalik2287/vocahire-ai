from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["technical", "hr", "behavioral", "ai_ml", "software_engineering", "dsa", "custom"]
Level = Literal["intern", "junior", "mid", "senior", "lead"]


class InterviewCreateIn(BaseModel):
    job_role: str = Field(min_length=2, max_length=120)
    experience_level: Level = "junior"
    category: Category = "technical"
    difficulty_mode: Literal["adaptive", "fixed"] = "adaptive"
    start_difficulty: int = Field(default=2, ge=1, le=5)
    duration_minutes: int = Field(default=15, ge=5, le=60)
    resume_id: uuid.UUID | None = None
    programming_language: str | None = Field(default=None, max_length=40)
    custom_focus: str | None = Field(default=None, max_length=1000)


class ConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    job_role: str
    experience_level: str
    category: str
    difficulty_mode: str
    start_difficulty: int
    duration_minutes: int
    resume_id: uuid.UUID | None
    programming_language: str | None
    custom_focus: str | None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    voice_state: str
    current_difficulty: int
    current_topic: str | None
    provider_mode: str
    started_at: datetime | None
    ended_at: datetime | None
    active_seconds: float
    created_at: datetime
    config: ConfigOut
    overall_score: float | None = None
    question_count: int = 0


class StartIn(BaseModel):
    consent_recording: bool = Field(description="Candidate agrees to microphone capture for this session")


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    question_id: uuid.UUID | None = None
    score: float
    correctness: float
    relevance: float
    depth: float
    reasoning: float
    clarity: float
    practical: float
    completeness: float
    verdict: str
    strengths: list[str]
    weaknesses: list[str]
    missing_concepts: list[str]
    covered_concepts: list[str]
    evidence: list[dict[str, Any]]
    feedback: str
    evaluator: str
    rubric_version: str
    is_estimate: bool = True


class SpeechOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    word_count: int
    words_per_minute: float | None
    filler_count: int
    filler_per_100_words: float
    filler_breakdown: dict[str, int]
    repeated_words: list[dict[str, Any]]
    answer_duration_seconds: float | None
    speech_duration_seconds: float | None
    pause_count: int | None
    total_pause_seconds: float | None
    longest_pause_seconds: float | None
    segment_count: int | None
    avg_segment_seconds: float | None
    transcription_confidence: float | None
    rms_dbfs: float | None
    clipping_ratio: float | None
    snr_db: float | None
    quality_flags: list[str]


class AnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    transcript: str
    transcript_confidence: float | None
    input_mode: str
    duration_seconds: float | None
    created_at: datetime
    evaluation: EvaluationOut | None = None
    speech: SpeechOut | None = None


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    sequence: int
    text: str
    topic: str
    difficulty: int
    question_type: str
    reference_concepts: list[str]
    selection_reason: str
    asked_at: datetime
    answer: AnswerOut | None = None


class TextAnswerIn(BaseModel):
    """REST fallback for answering without voice (accessibility, unreliable mic)."""

    question_id: uuid.UUID
    client_turn_id: str = Field(min_length=6, max_length=64)
    transcript: str = Field(min_length=1, max_length=8000)


class TurnResultOut(BaseModel):
    answer_id: uuid.UUID
    next_question: QuestionOut | None
    interview_complete: bool
    message: str | None = None
