from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    category: str
    evidence: str | None = None


class EntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    kind: str
    title: str
    organization: str | None = None
    period: str | None = None
    description: str | None = None


class ResumeSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    filename: str
    file_size: int
    page_count: int
    parse_status: str
    extraction_method: str
    created_at: datetime
    skill_count: int = 0


class ResumeOut(ResumeSummaryOut):
    summary: str | None = None
    parse_error: str | None = None
    structured_profile: dict[str, Any] = Field(default_factory=dict)
    skills: list[SkillOut] = Field(default_factory=list)
    entries: list[EntryOut] = Field(default_factory=list)


class PersonalizedQuestionOut(BaseModel):
    question: str
    topic: str
    based_on: str


# --- LLM structured output for resume extraction ---
class LLMSkill(BaseModel):
    name: str = Field(max_length=80)
    category: Literal["language", "framework", "ml", "data", "cloud", "tool", "soft", "other"] = "other"
    evidence: str = Field(default="", max_length=300, description="Exact phrase from the resume")


class LLMEntry(BaseModel):
    kind: Literal["education", "experience", "project"]
    title: str = Field(max_length=300)
    organization: str | None = Field(default=None, max_length=200)
    period: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=1500)


class LLMResumeProfile(BaseModel):
    summary: str = Field(max_length=1200)
    headline: str | None = Field(default=None, max_length=200)
    seniority_hint: Literal["intern", "junior", "mid", "senior", "lead", "unknown"] = "unknown"
    skills: list[LLMSkill] = Field(default_factory=list, max_length=60)
    entries: list[LLMEntry] = Field(default_factory=list, max_length=40)
