"""The scoring rubric. Shown to the LLM, used for weighting, and returned by the API."""

from __future__ import annotations

RUBRIC_VERSION = "2026.1"

DIMENSIONS: dict[str, str] = {
    "correctness": "Are the technical/factual statements accurate? 0 = wrong or no claims, 5 = mixed, "
                   "10 = fully accurate. For HR/behavioral answers: internally consistent and plausible.",
    "relevance": "Does the answer address the question that was asked? 0 = off-topic, 10 = directly on point.",
    "depth": "Conceptual understanding beyond definitions: mechanisms, trade-offs, why. 0 = none, 10 = expert.",
    "reasoning": "Logical structure and problem-solving steps; justified conclusions. 0 = none, 10 = rigorous.",
    "clarity": "How clearly the ideas are explained (organisation, not accent or fluency). 0 = unclear, 10 = clear.",
    "practical": "Use of concrete examples, real experience or applications. 0 = none, 10 = rich and specific.",
    "completeness": "Coverage of the key reference concepts (or STAR parts for behavioral). 0 = none, 10 = all.",
}

BANDS = """Score bands for every dimension:
0-2 absent or wrong | 3-4 major gaps | 5-6 partly correct, notable gaps | 7-8 solid with minor gaps |
9-10 excellent, nothing important missing."""

WEIGHTS: dict[str, dict[str, float]] = {
    "technical": {"correctness": 0.30, "relevance": 0.15, "depth": 0.15, "reasoning": 0.15, "clarity": 0.10,
                  "practical": 0.075, "completeness": 0.075},
    "behavioral": {"correctness": 0.05, "relevance": 0.25, "depth": 0.10, "reasoning": 0.15, "clarity": 0.20,
                   "practical": 0.10, "completeness": 0.15},
}


def weights_for(category: str) -> dict[str, float]:
    return WEIGHTS["behavioral" if category in ("hr", "behavioral") else "technical"]


def overall(scores: dict[str, float], category: str) -> float:
    w = weights_for(category)
    return round(sum(scores[k] * w[k] for k in w), 2)


def rubric_text(category: str) -> str:
    lines = [f"- {k}: {v}" for k, v in DIMENSIONS.items()]
    w = weights_for(category)
    weights = ", ".join(f"{k} {int(v * 100)}%" for k, v in w.items())
    return "\n".join(lines) + "\n" + BANDS + f"\nWeights used for the overall score: {weights}."
