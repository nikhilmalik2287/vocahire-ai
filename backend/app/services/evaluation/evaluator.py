"""Answer evaluation: rubric scores with evidence quoted from the candidate's own words.

Separated from question generation and difficulty management. Scores are estimates.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from pydantic import BaseModel, Field

from app.providers.base import LLMProvider, ProviderError
from app.services.evaluation.rubric import DIMENSIONS, RUBRIC_VERSION, overall, rubric_text
from app.services.interview.difficulty import verdict_for

log = logging.getLogger(__name__)
MIN_WORDS = 3


class LLMEvidence(BaseModel):
    claim: str = Field(max_length=300, description="What this quote shows (strength or weakness)")
    quote: str = Field(max_length=400, description="Exact words copied from the candidate's answer")


class LLMEvaluation(BaseModel):
    correctness: float = Field(ge=0, le=10)
    relevance: float = Field(ge=0, le=10)
    depth: float = Field(ge=0, le=10)
    reasoning: float = Field(ge=0, le=10)
    clarity: float = Field(ge=0, le=10)
    practical: float = Field(ge=0, le=10)
    completeness: float = Field(ge=0, le=10)
    covered_concepts: list[str] = Field(default_factory=list, max_length=12)
    missing_concepts: list[str] = Field(default_factory=list, max_length=12)
    strengths: list[str] = Field(default_factory=list, max_length=6)
    weaknesses: list[str] = Field(default_factory=list, max_length=6)
    evidence: list[LLMEvidence] = Field(default_factory=list, max_length=8)
    feedback: str = Field(max_length=1200)


@dataclass
class EvaluationResult:
    scores: dict[str, float]
    score: float
    verdict: str
    strengths: list[str]
    weaknesses: list[str]
    missing_concepts: list[str]
    covered_concepts: list[str]
    evidence: list[dict]
    feedback: str
    evaluator: str
    rubric_version: str = RUBRIC_VERSION
    notes: list[str] = field(default_factory=list)


_norm_re = re.compile(r"[^a-z0-9 ]+")


def _norm(s: str) -> str:
    return " ".join(_norm_re.sub(" ", s.lower()).split())


def quote_in_answer(quote: str, answer: str, threshold: float = 0.85) -> bool:
    """True if `quote` appears in `answer` (exactly after normalisation, or near-exactly)."""
    q, a = _norm(quote), _norm(answer)
    if not q:
        return False
    if q in a:
        return True
    qw, aw = q.split(), a.split()
    n = len(qw)
    if n == 0 or n > len(aw) + 2:
        return False
    best = 0.0
    for i in range(0, max(1, len(aw) - n + 1)):
        window = " ".join(aw[i:i + n])
        best = max(best, SequenceMatcher(None, q, window).ratio())
        if best >= threshold:
            return True
    return False


def _empty(evaluator: str, reason: str) -> EvaluationResult:
    zeros = dict.fromkeys(DIMENSIONS, 0.0)
    return EvaluationResult(zeros, 0.0, "no_answer", [], ["No substantive answer was given."], [], [], [],
                            reason, evaluator)


SYSTEM = """You are a rigorous, fair interview assessor. Score ONE answer using the rubric.
Rules:
- Judge only what the candidate actually said. Never credit knowledge they did not express.
- Every strength and weakness must be backed by an evidence item whose "quote" is copied verbatim
  from the candidate's answer (a short phrase is fine). If a concept is missing, list it in
  missing_concepts instead of quoting.
- Separate factual correctness from communication. Ignore accent, grammar slips and filler words;
  the transcript is automatic speech recognition and may contain recognition errors.
- Use the question's reference concepts as the expected content, but accept correct alternatives.
- Feedback: 2-4 sentences, second person, specific and constructive."""


async def evaluate_answer(
    llm: LLMProvider,
    *,
    question: str,
    answer: str,
    reference_concepts: list[str],
    category: str,
    difficulty: int,
    job_role: str,
) -> EvaluationResult:
    words = answer.split()
    if len(words) < MIN_WORDS:
        return _empty(llm.name, "The answer was too short to evaluate. Try explaining your thinking out loud.")

    if llm.is_mock:
        return _demo_evaluate(question, answer, reference_concepts, category)

    user = (f"Role: {job_role}. Interview category: {category}. Question difficulty: {difficulty}/5.\n"
            f"Question: {question}\nReference concepts: {', '.join(reference_concepts) or 'none given'}\n"
            f"Rubric:\n{rubric_text(category)}\n\nCandidate answer (transcript):\n\"\"\"{answer}\"\"\"")
    try:
        out = await llm.complete_json(SYSTEM, user, LLMEvaluation, temperature=0.1)
    except ProviderError as e:
        log.warning("evaluation failed, using fallback: %s", e)
        res = _demo_evaluate(question, answer, reference_concepts, category)
        res.evaluator = "fallback:heuristic"
        res.notes.append("AI evaluation was unavailable; a simple heuristic estimate was used.")
        return res

    scores = {k: round(float(getattr(out, k)), 1) for k in DIMENSIONS}
    valid_evidence, dropped = [], 0
    for ev in out.evidence:
        if quote_in_answer(ev.quote, answer):
            valid_evidence.append({"claim": ev.claim, "quote": ev.quote})
        else:
            dropped += 1
    notes = [f"{dropped} evidence quote(s) were not found in your answer and were discarded."] if dropped else []
    score = overall(scores, category)
    return EvaluationResult(
        scores=scores, score=score, verdict=verdict_for(score),
        strengths=out.strengths if valid_evidence else out.strengths[:1],
        weaknesses=out.weaknesses, missing_concepts=out.missing_concepts, covered_concepts=out.covered_concepts,
        evidence=valid_evidence, feedback=out.feedback, evaluator=llm.name, notes=notes,
    )


# ---------------- demo / fallback heuristic (clearly labelled) ----------------
_STOP = set(
    "a an the of to and or in on for with is are was were be by as at it this that from how what why when "
    "your you i we they he she its their our".split()
)


def _stems(text: str) -> set[str]:
    return {w[:6] for w in _norm(text).split() if w not in _STOP and len(w) > 2}


def _demo_evaluate(question: str, answer: str, concepts: list[str], category: str) -> EvaluationResult:
    """Transparent heuristic used ONLY in demo mode or when the AI is unavailable.
    It is keyword-based and therefore much weaker than the AI evaluation."""
    ans = _stems(answer)
    covered, missing = [], []
    for c in concepts:
        cs = _stems(c)
        (covered if cs and len(cs & ans) / len(cs) >= 0.5 else missing).append(c)
    coverage = len(covered) / len(concepts) if concepts else 0.5
    relevance = min(1.0, len(_stems(question) & ans) / max(1, min(4, len(_stems(question)))))
    n = len(answer.split())
    length = min(1.0, n / 80)
    has_example = bool(re.search(r"\b(for example|for instance|e\.g\.|in my project|i built|we used|i used)\b",
                                 answer.lower()))
    because = bool(re.search(r"\b(because|so that|therefore|which means|since)\b", answer.lower()))
    scores = {
        "correctness": round(2 + 7 * coverage, 1),
        "relevance": round(3 + 7 * max(relevance, coverage), 1),
        "depth": round(1 + 5 * coverage + 3 * length, 1),
        "reasoning": round(3 + (3 if because else 0) + 3 * length, 1),
        "clarity": round(4 + 4 * length, 1),
        "practical": round(2 + (6 if has_example else 0) + 2 * length, 1),
        "completeness": round(10 * coverage, 1),
    }
    scores = {k: min(10.0, v) for k, v in scores.items()}
    score = overall(scores, category)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer) if s.strip()]
    evidence = []
    for c in covered[:3]:
        cs = _stems(c)
        for s in sentences:
            if cs & _stems(s):
                evidence.append({"claim": f"Mentions {c}", "quote": s[:200]})
                break
    strengths = [f"Covered: {c}" for c in covered[:3]] or (["Gave a concrete example"] if has_example else [])
    weaknesses = [f"Did not cover: {c}" for c in missing[:3]]
    feedback = ("[Demo estimate] " + (f"You touched on {', '.join(covered[:3])}. " if covered else "")
                + (f"Strengthen the answer by explaining {', '.join(missing[:2])}." if missing
                   else "Good coverage of the key ideas; add a concrete example to go deeper."))
    return EvaluationResult(scores, score, verdict_for(score), strengths, weaknesses, missing, covered, evidence,
                            feedback, "demo:heuristic",
                            notes=["Demo mode: keyword-based estimate, not an AI evaluation."])
