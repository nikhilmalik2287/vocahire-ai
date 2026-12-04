"""Explicit, deterministic difficulty management.

The LLM never decides what happens next. It scores an answer; this module turns the
score into the next action using the documented rules below, and records why.

Rules (score is the 0-10 rubric estimate):
  strong   (>= 7.5)  -> raise difficulty by 1; go deeper on the topic once, then move to a new topic
  partial  (4.5-7.5) -> same difficulty, conceptual follow-up on the missing concepts
  weak     (< 4.5)   -> lower difficulty by 1, ask a simpler diagnostic question
  repeated weakness  -> after 2 weak answers in a row on a topic, or MAX_PROBES questions
                        on it, move on to a new topic
  time / count limit -> conclude
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

STRONG = 7.5
WEAK = 4.5
WRAP_UP_SECONDS = 45

Action = Literal["advance", "follow_up", "diagnostic", "new_topic", "conclude"]


def verdict_for(score: float, answered: bool = True) -> str:
    if not answered:
        return "no_answer"
    return "strong" if score >= STRONG else "weak" if score < WEAK else "partial"


@dataclass
class TopicStats:
    key: str
    probes: int = 0
    weak_streak: int = 0
    scores: list[float] = field(default_factory=list)


@dataclass
class ControllerState:
    difficulty: int
    adaptive: bool
    topic_order: list[str]
    current_topic: str | None = None
    topics: dict[str, TopicStats] = field(default_factory=dict)
    question_count: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> ControllerState:
        topics = {k: TopicStats(**v) for k, v in (d.get("topics") or {}).items()}
        return cls(difficulty=d["difficulty"], adaptive=d["adaptive"], topic_order=list(d["topic_order"]),
                   current_topic=d.get("current_topic"), topics=topics, question_count=d.get("question_count", 0))


@dataclass
class Decision:
    action: Action
    difficulty: int
    topic: str | None
    question_type: str
    reason: str


def _next_topic(state: ControllerState) -> str | None:
    for key in state.topic_order:
        if key not in state.topics:
            return key
    # every topic visited: revisit the one with the lowest average score
    visited = [t for t in state.topics.values() if t.key != state.current_topic]
    if not visited:
        return None
    return min(visited, key=lambda t: (sum(t.scores) / len(t.scores)) if t.scores else 10).key


def _clamp(d: int) -> int:
    return max(1, min(5, d))


def first_question(state: ControllerState) -> Decision:
    topic = _next_topic(state)
    return Decision("new_topic", state.difficulty, topic, "core",
                    f"First topic chosen from the interview plan (resume-relevant topics first); "
                    f"starting difficulty {state.difficulty}.")


def decide(state: ControllerState, score: float, verdict: str, *, remaining_seconds: float,
           max_questions: int, max_probes: int, was_opening: bool = False) -> Decision:
    """Update `state` in place with the scored answer and return the next action."""
    if remaining_seconds <= WRAP_UP_SECONDS or state.question_count >= max_questions:
        why = "time limit reached" if remaining_seconds <= WRAP_UP_SECONDS else "question limit reached"
        return Decision("conclude", state.difficulty, state.current_topic, "closing", f"Concluding: {why}.")

    if was_opening or state.current_topic is None:
        d = first_question(state)
        return Decision(d.action, d.difficulty, d.topic, d.question_type,
                        "Opening answered; " + d.reason[0].lower() + d.reason[1:])

    stats = state.topics.setdefault(state.current_topic, TopicStats(state.current_topic))
    stats.scores.append(score)
    old = state.difficulty

    if verdict == "strong":
        stats.weak_streak = 0
        if state.adaptive:
            state.difficulty = _clamp(old + 1)
        if stats.probes < 2 and state.difficulty > old:
            return Decision("advance", state.difficulty, state.current_topic, "advanced",
                            f"Strong answer ({score:.1f}/10): difficulty {old}->{state.difficulty}, "
                            f"a more advanced question on the same topic.")
        topic = _next_topic(state)
        return Decision("new_topic", state.difficulty, topic, "core",
                        f"Strong answer ({score:.1f}/10): topic sufficiently covered, moving to a new topic "
                        f"at difficulty {state.difficulty}.")

    if verdict == "partial":
        stats.weak_streak = 0
        if stats.probes >= max_probes:
            topic = _next_topic(state)
            return Decision("new_topic", state.difficulty, topic, "core",
                            f"Partially correct ({score:.1f}/10) but {stats.probes} questions already asked on "
                            f"this topic; moving on.")
        return Decision("follow_up", state.difficulty, state.current_topic, "follow_up",
                        f"Partially correct ({score:.1f}/10): conceptual follow-up on the missing concepts at the "
                        f"same difficulty ({state.difficulty}).")

    # weak or no answer
    stats.weak_streak += 1
    if state.adaptive:
        state.difficulty = _clamp(old - 1)
    if stats.weak_streak >= 2 or stats.probes >= max_probes:
        topic = _next_topic(state)
        return Decision("new_topic", state.difficulty, topic, "core",
                        f"Weak answer ({score:.1f}/10) after {stats.weak_streak} weak answer(s) on this topic: "
                        f"moving to a new topic at difficulty {state.difficulty} after reasonable probing.")
    return Decision("diagnostic", state.difficulty, state.current_topic, "diagnostic",
                    f"Weak answer ({score:.1f}/10): difficulty {old}->{state.difficulty}, a simpler diagnostic "
                    f"question to find what is understood.")


def register_question(state: ControllerState, topic: str | None) -> None:
    """Call after a question is asked so probe counts stay accurate."""
    state.question_count += 1
    if topic is None:
        return
    if topic != state.current_topic:
        state.current_topic = topic
    state.topics.setdefault(topic, TopicStats(topic)).probes += 1
