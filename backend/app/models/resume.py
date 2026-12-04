from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk


class Resume(UUIDPk, Timestamps, Base):
    """Extracted resume data. The uploaded PDF itself is never kept on disk."""

    __tablename__ = "resumes"
    __table_args__ = (
        CheckConstraint("parse_status IN ('processing','parsed','failed')", name="status_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    summary: Mapped[str | None] = mapped_column(Text)
    # Flexible, model-produced profile (headline, seniority guess, highlights) — not relational facts.
    structured_profile: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    parse_status: Mapped[str] = mapped_column(String(20), nullable=False, default="processing")
    parse_error: Mapped[str | None] = mapped_column(Text)
    extraction_method: Mapped[str] = mapped_column(String(40), nullable=False, default="heuristic")

    skills: Mapped[list[ResumeSkill]] = relationship(
        back_populates="resume", cascade="all, delete-orphan", passive_deletes=True, order_by="ResumeSkill.name"
    )
    entries: Mapped[list[ResumeEntry]] = relationship(
        back_populates="resume", cascade="all, delete-orphan", passive_deletes=True, order_by="ResumeEntry.position"
    )


class ResumeSkill(UUIDPk, Base):
    __tablename__ = "resume_skills"
    __table_args__ = (UniqueConstraint("resume_id", "normalized_name", name="uq_resume_skill"),)

    resume_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resumes.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="other")
    evidence: Mapped[str | None] = mapped_column(Text)

    resume: Mapped[Resume] = relationship(back_populates="skills")


class ResumeEntry(UUIDPk, Base):
    """One education, experience or project item."""

    __tablename__ = "resume_entries"
    __table_args__ = (CheckConstraint("kind IN ('education','experience','project')", name="kind_valid"),)

    resume_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resumes.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(200))
    period: Mapped[str | None] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    resume: Mapped[Resume] = relationship(back_populates="entries")
