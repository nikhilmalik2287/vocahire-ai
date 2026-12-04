"""LangGraph interview workflow.

Graph (one invocation per conversational event):

  start  -> plan_opening -> generate_question -> END
  answer -> evaluate -> decide --(conclude)--> conclude -> END
                              \\-(continue)--> generate_question -> END

Each node has one job. `evaluate` calls the evaluation engine, `decide` is the
deterministic difficulty controller (no LLM), `generate_question` calls the
question generator. Application state (database rows, voice state) is owned by
InterviewEngine, which persists the graph's outputs; the LLM never writes state.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Literal, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from app.services.evaluation.evaluator import evaluate_answer
from app.services.interview import difficulty as dc
from app.services.interview.question_generator import generate_question

CATEGORY_LABELS = {"technical": "technical", "hr": "HR", "behavioral": "behavioral",
                   "ai_ml": "AI and machine learning", "software_engineering": "software engineering",
                   "dsa": "data structures and algorithms", "custom": "custom"}


class GraphState(TypedDict, total=False):
    event: Literal["start", "answer"]
    # context
    candidate_name: str
    config: dict[str, Any]
    resume_context: str
    previous_questions: list[str]
    remaining_seconds: float
    max_questions: int
    max_probes: int
    seed: int
    controller: dict[str, Any]
    # current turn
    last_question: dict[str, Any] | None
    answer_text: str
    # outputs
    evaluation: dict[str, Any] | None
    decision: dict[str, Any] | None
    question: dict[str, Any] | None
    utterance: str
    done: bool


def _llm(config: RunnableConfig):
    return config["configurable"]["llm"]


def route_event(state: GraphState) -> str:
    return "plan_opening" if state["event"] == "start" else "evaluate"


def plan_opening(state: GraphState) -> GraphState:
    d = dc.Decision("new_topic", state["controller"]["difficulty"], None, "opening",
                    "Interview opening: warm-up introduction question.")
    return {"decision": asdict(d), "evaluation": None}


async def evaluate(state: GraphState, config: RunnableConfig) -> GraphState:
    q = state["last_question"] or {}
    cfg = state["config"]
    res = await evaluate_answer(
        _llm(config), question=q.get("text", ""), answer=state.get("answer_text", ""),
        reference_concepts=q.get("reference_concepts", []), category=cfg["category"],
        difficulty=q.get("difficulty", 2), job_role=cfg["job_role"],
    )
    return {"evaluation": asdict(res)}


def decide(state: GraphState) -> GraphState:
    ctrl = dc.ControllerState.from_dict(state["controller"])
    ev = state["evaluation"] or {}
    q = state["last_question"] or {}
    d = dc.decide(ctrl, float(ev.get("score", 0.0)), ev.get("verdict", "no_answer"),
                  remaining_seconds=state["remaining_seconds"], max_questions=state["max_questions"],
                  max_probes=state["max_probes"], was_opening=q.get("question_type") == "opening")
    return {"decision": asdict(d), "controller": ctrl.to_dict()}


def after_decide(state: GraphState) -> str:
    return "conclude" if (state["decision"] or {}).get("action") == "conclude" else "generate_question"


async def generate(state: GraphState, config: RunnableConfig) -> GraphState:
    cfg = state["config"]
    d = state["decision"] or {}
    ev = state.get("evaluation") or {}
    lq = state.get("last_question")
    draft = await generate_question(
        _llm(config),
        topic_key=d.get("topic"), question_type=d.get("question_type", "core"), difficulty=d.get("difficulty", 2),
        category=cfg["category"], job_role=cfg["job_role"], level=cfg["experience_level"],
        language=cfg.get("programming_language"), custom_focus=cfg.get("custom_focus"),
        resume_context=state.get("resume_context", ""), previous_questions=state.get("previous_questions", []),
        last_exchange=(lq["text"], state.get("answer_text", "")) if lq else None,
        missing_concepts=ev.get("missing_concepts", []) if d.get("question_type") == "follow_up" else [],
        seed=state.get("seed", 0),
    )
    ctrl = dc.ControllerState.from_dict(state["controller"])
    dc.register_question(ctrl, d.get("topic"))
    if state["event"] == "start":
        c = state["config"]
        welcome = (f"Hi {state.get('candidate_name') or 'there'}, I'm Ava, your interviewer today. This is a "
                   f"{c['duration_minutes']}-minute {CATEGORY_LABELS.get(c['category'], c['category'])} interview for a "
                   f"{c['job_role']} role. I'll ask one question at a time and adjust as we go. Take your time, "
                   f"think out loud, and say when you're done. Let's begin.")
        preamble = welcome
    else:
        preamble = draft.preamble
    utterance = f"{preamble} {draft.text}".strip()
    return {
        "question": {"text": draft.text, "preamble": preamble,
                     "topic_key": d.get("topic"), "topic": draft.topic_name,
                     "reference_concepts": draft.reference_concepts, "difficulty": d.get("difficulty", 2),
                     "question_type": d.get("question_type", "core"), "selection_reason": d.get("reason", ""),
                     "generated_by": draft.generated_by, "notes": draft.notes},
        "controller": ctrl.to_dict(),
        "utterance": utterance,
        "done": False,
    }


def conclude(state: GraphState) -> GraphState:
    name = state.get("candidate_name") or ""
    text = (f"That brings us to the end of the interview. Thank you{', ' + name if name else ''}, for your time. "
            "I'm preparing your feedback report now; it will be ready in a moment.")
    return {"utterance": text, "question": None, "done": True}


def build_graph():
    g = StateGraph(GraphState)
    g.add_node("plan_opening", plan_opening)
    g.add_node("evaluate", evaluate)
    g.add_node("decide", decide)
    g.add_node("generate_question", generate)
    g.add_node("conclude", conclude)
    g.add_conditional_edges(START, route_event, {"plan_opening": "plan_opening", "evaluate": "evaluate"})
    g.add_edge("plan_opening", "generate_question")
    g.add_edge("evaluate", "decide")
    g.add_conditional_edges("decide", after_decide, {"conclude": "conclude", "generate_question": "generate_question"})
    g.add_edge("generate_question", END)
    g.add_edge("conclude", END)
    return g.compile()


interview_graph = build_graph()
