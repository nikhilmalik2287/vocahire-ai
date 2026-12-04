"""Question generation (LLM with grounding, or the curated bank in demo mode)."""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from pydantic import BaseModel, Field

from app.providers.base import LLMProvider, ProviderError
from app.services.interview.topic_bank import Topic, find_topic, tier

log = logging.getLogger(__name__)

DIFFICULTY_LABELS = {1: "foundational definitions", 2: "basic understanding with simple examples",
                     3: "applied, scenario-based", 4: "advanced trade-offs and edge cases",
                     5: "expert-level design and deep reasoning"}

INTENT = {
    "core": "Ask a fresh question that opens this topic.",
    "advanced": "The last answer was strong. Ask a harder question on the same topic that probes trade-offs, edge "
                "cases or deeper mechanisms.",
    "follow_up": "The last answer was partially correct. Ask a conceptual follow-up that targets the missing "
                 "concepts listed below, without giving the answer away.",
    "diagnostic": "The last answer was weak. Ask a simpler diagnostic question to find out what the candidate does "
                  "understand. Be encouraging and plain.",
    "opening": "Ask the candidate to briefly introduce themselves and their relevant experience.",
}


class LLMQuestion(BaseModel):
    spoken_preamble: str = Field(
        default="", max_length=200,
        description="Optional brief neutral transition (e.g. 'Thanks. Let's look at caching.'). Must not judge or "
                    "summarise the previous answer's correctness and must not praise.")
    question: str = Field(min_length=8, max_length=450, description="One clear spoken question, at most two parts")
    reference_concepts: list[str] = Field(min_length=2, max_length=7,
                                          description="Key concepts a good answer would cover")


@dataclass
class QuestionDraft:
    text: str
    preamble: str
    topic_name: str
    reference_concepts: list[str]
    generated_by: str
    notes: list[str] = field(default_factory=list)


def is_repeat(text: str, previous: list[str], threshold: float = 0.8) -> bool:
    t = text.lower().strip()
    return any(SequenceMatcher(None, t, p.lower().strip()).ratio() >= threshold for p in previous)


SYSTEM = """You are Ava, a professional, warm and concise interviewer conducting a spoken interview.
Write exactly one question to be read aloud (no code blocks, no lists, no markdown).
Never assume qualifications, projects or experience the candidate has not stated in their resume or answers.
Never repeat or closely paraphrase a previously asked question.
Keep questions answerable verbally in 1-3 minutes."""


async def generate_question(
    llm: LLMProvider,
    *,
    topic_key: str | None,
    question_type: str,
    difficulty: int,
    category: str,
    job_role: str,
    level: str,
    language: str | None,
    custom_focus: str | None,
    resume_context: str,
    previous_questions: list[str],
    last_exchange: tuple[str, str] | None,
    missing_concepts: list[str],
    seed: int = 0,
) -> QuestionDraft:
    topic = find_topic(topic_key) if topic_key else None
    if llm.is_mock or question_type == "opening":
        return _bank_question(topic, question_type, difficulty, previous_questions, missing_concepts, seed, llm.name)

    topic_line = (f"Topic: {topic.name}. Reference concepts: {', '.join(topic.concepts)}." if topic
                  else f"Topic: {topic_key or 'general'}.")
    parts = [
        f"Role: {job_role} ({level}). Interview category: {category}.",
        f"Programming language: {language}." if language else "",
        f"Candidate's custom focus: {custom_focus}." if custom_focus else "",
        topic_line,
        f"Target difficulty: {difficulty}/5 ({DIFFICULTY_LABELS[difficulty]}).",
        f"Intent: {INTENT.get(question_type, INTENT['core'])}",
        f"Missing concepts from the last answer: {', '.join(missing_concepts)}." if missing_concepts else "",
        f"Resume context (only facts stated by the candidate):\n{resume_context}" if resume_context else
        "No resume provided.",
        "Previously asked questions (do not repeat):\n- " + "\n- ".join(previous_questions[-12:])
        if previous_questions else "",
        f"Last question: {last_exchange[0]}\nCandidate's last answer: {last_exchange[1][:1500]}" if last_exchange else "",
        "When the resume lists a relevant project or skill, you may anchor the question in it.",
    ]
    user = "\n".join(p for p in parts if p)
    for _attempt in range(2):
        try:
            out = await llm.complete_json(SYSTEM, user, LLMQuestion, temperature=0.7)
        except ProviderError as e:
            log.warning("question generation failed: %s", e)
            break
        if not is_repeat(out.question, previous_questions):
            return QuestionDraft(out.question.strip(), out.spoken_preamble.strip(),
                                 topic.name if topic else (topic_key or "General"),
                                 out.reference_concepts, llm.name)
        user += f"\nYour previous draft repeated an earlier question: '{out.question}'. Ask something different."
    draft = _bank_question(topic, question_type, difficulty, previous_questions, missing_concepts, seed,
                           "fallback:question-bank")
    draft.notes.append("AI question generation unavailable; used the curated question bank.")
    return draft


_PREAMBLES = ["Thanks.", "Okay.", "Got it, thank you.", "Alright.", "Thank you."]


def _bank_question(topic: Topic | None, qtype: str, difficulty: int, previous: list[str],
                   missing: list[str], seed: int, source: str) -> QuestionDraft:
    rnd = random.Random(seed)
    pre = rnd.choice(_PREAMBLES)
    if qtype == "opening" or topic is None:
        text = ("To start, could you briefly introduce yourself and tell me about the experience most relevant "
                "to this role?")
        return QuestionDraft(text, "", "Introduction",
                             ["relevant background", "key achievements", "link to the role"], source)

    if qtype == "diagnostic" and topic.diagnostic and not is_repeat(topic.diagnostic, previous):
        return QuestionDraft(topic.diagnostic, "Let's step back a little.", topic.name, list(topic.concepts[:3]),
                             source)
    if qtype == "follow_up" and missing:
        concept = missing[0]
        text = f"Let's go one step deeper. Could you explain how {concept} fits into your answer about {topic.name.lower()}?"
        if not is_repeat(text, previous):
            return QuestionDraft(text, pre, topic.name, [concept, *topic.concepts[:2]], source)

    t = tier(difficulty)
    order = [t, *[x for x in (2, 3, 1) if x != t]]
    for tt in order:
        for q in topic.questions.get(tt, ()):
            if not is_repeat(q, previous):
                p = pre if qtype != "core" else f"{pre} Now let's talk about {topic.name.lower()}."
                return QuestionDraft(q, p, topic.name, list(topic.concepts), source)
    text = f"What is one thing about {topic.name.lower()} you find most challenging, and why?"
    return QuestionDraft(text, pre, topic.name, list(topic.concepts), source)
