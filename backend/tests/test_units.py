"""Unit tests: difficulty transitions, evaluation, question generation, orchestration, speech, resume parsing."""

from __future__ import annotations

import pytest

from app.services.evaluation.evaluator import evaluate_answer, quote_in_answer
from app.services.interview import difficulty as dc
from app.services.interview.orchestrator import interview_graph
from app.services.interview.question_generator import generate_question, is_repeat
from app.services.resume_parser import ResumeError, extract_pdf_text, heuristic_profile
from app.services.speech.audio import AudioError, analyze, decode_wav
from app.services.speech.text_metrics import analyze_text, communication_feedback, words_per_minute
from tests.conftest import SAMPLE_RESUME, make_pdf, make_wav
from tests.fakes import FakeLLM

pytestmark = pytest.mark.asyncio


def _state(d: int = 3, adaptive: bool = True) -> dc.ControllerState:
    s = dc.ControllerState(difficulty=d, adaptive=adaptive, topic_order=["a", "b", "c"])
    dc.register_question(s, "a")
    return s


# ---------------- difficulty ----------------
class TestDifficulty:
    kw = dict(remaining_seconds=600, max_questions=20, max_probes=3)

    async def test_strong_raises_difficulty_and_goes_deeper(self):
        s = _state(3)
        d = dc.decide(s, 8.5, "strong", **self.kw)
        assert (d.action, d.difficulty, d.topic, d.question_type) == ("advance", 4, "a", "advanced")
        assert "Strong" in d.reason

    async def test_strong_after_depth_moves_topic(self):
        s = _state(3)
        dc.register_question(s, "a")  # second probe on "a"
        d = dc.decide(s, 9, "strong", **self.kw)
        assert d.action == "new_topic" and d.topic == "b" and d.difficulty == 4

    async def test_partial_follow_up_same_level(self):
        s = _state(3)
        d = dc.decide(s, 6, "partial", **self.kw)
        assert (d.action, d.difficulty, d.question_type) == ("follow_up", 3, "follow_up")

    async def test_weak_lowers_and_diagnoses(self):
        s = _state(3)
        d = dc.decide(s, 2, "weak", **self.kw)
        assert (d.action, d.difficulty, d.question_type) == ("diagnostic", 2, "diagnostic")

    async def test_repeated_weakness_moves_on(self):
        s = _state(3)
        dc.decide(s, 2, "weak", **self.kw)
        dc.register_question(s, "a")
        d = dc.decide(s, 1, "weak", **self.kw)
        assert d.action == "new_topic" and d.topic == "b" and d.difficulty == 1

    async def test_probe_limit_moves_on(self):
        s = _state(3)
        dc.register_question(s, "a")
        dc.register_question(s, "a")
        d = dc.decide(s, 6, "partial", **self.kw)
        assert d.action == "new_topic"

    async def test_difficulty_clamped(self):
        s = _state(5)
        assert dc.decide(s, 10, "strong", **self.kw).difficulty == 5
        s = _state(1)
        assert dc.decide(s, 0, "weak", **self.kw).difficulty == 1

    async def test_fixed_mode_keeps_difficulty(self):
        s = _state(3, adaptive=False)
        assert dc.decide(s, 10, "strong", **self.kw).difficulty == 3

    async def test_time_limit_concludes(self):
        s = _state(3)
        d = dc.decide(s, 5, "partial", remaining_seconds=20, max_questions=20, max_probes=3)
        assert d.action == "conclude"

    async def test_state_roundtrip(self):
        s = _state(3)
        dc.decide(s, 4, "weak", **self.kw)
        assert dc.ControllerState.from_dict(s.to_dict()).to_dict() == s.to_dict()


# ---------------- evaluation ----------------
EVAL = {"correctness": 8, "relevance": 9, "depth": 7, "reasoning": 7, "clarity": 8, "practical": 6, "completeness": 7,
        "covered_concepts": ["regularization"], "missing_concepts": ["early stopping"],
        "strengths": ["Explains regularization"], "weaknesses": ["No mention of early stopping"],
        "evidence": [{"claim": "regularization", "quote": "I would add L2 regularization"},
                     {"claim": "invented", "quote": "I have ten years at Google"}],
        "feedback": "Good start."}


class TestEvaluation:
    async def test_quote_matching(self):
        a = "Well, I would add L2 regularization, and, um, collect more data."
        assert quote_in_answer("I would add L2 regularization", a)
        assert quote_in_answer("i would add l2 regularisation", a)  # near-exact
        assert not quote_in_answer("I have ten years at Google", a)

    async def test_llm_evaluation_drops_unfounded_evidence(self):
        llm = FakeLLM({"LLMEvaluation": EVAL})
        r = await evaluate_answer(llm, question="How to fix overfitting?",
                                  answer="I would add L2 regularization and collect more data to generalize.",
                                  reference_concepts=["regularization", "early stopping"], category="ai_ml",
                                  difficulty=3, job_role="ML Engineer")
        assert len(r.evidence) == 1 and r.evidence[0]["quote"].startswith("I would add")
        assert r.notes and "discarded" in r.notes[0]
        assert 0 <= r.score <= 10 and r.verdict in ("strong", "partial")
        assert r.evaluator == "fake:llm"

    async def test_short_answer_not_sent_to_llm(self):
        llm = FakeLLM()
        r = await evaluate_answer(llm, question="q", answer="no idea", reference_concepts=[], category="technical",
                                  difficulty=2, job_role="x")
        assert r.verdict == "no_answer" and r.score == 0 and llm.calls == []

    async def test_provider_failure_falls_back_and_labels(self):
        r = await evaluate_answer(FakeLLM(fail=True), question="What is overfitting?",
                                  answer="Overfitting means training error is low but validation error is high.",
                                  reference_concepts=["training vs validation error gap"], category="ai_ml",
                                  difficulty=2, job_role="x")
        assert r.evaluator == "fallback:heuristic" and r.notes

    async def test_behavioral_weights_differ(self):
        from app.services.evaluation.rubric import overall
        scores = {"correctness": 0, "relevance": 10, "depth": 5, "reasoning": 5, "clarity": 10, "practical": 5,
                  "completeness": 5}
        assert overall(scores, "behavioral") > overall(scores, "technical")


# ---------------- question generation & orchestration ----------------
class TestQuestions:
    async def test_repeat_detection(self):
        assert is_repeat("What is overfitting?", ["what is overfitting ?"])
        assert not is_repeat("Explain gradient descent.", ["What is overfitting?"])

    async def test_llm_repeat_is_regenerated(self):
        answers = iter([{"question": "What is overfitting and how do you detect it?", "reference_concepts": ["a", "b"]},
                        {"question": "How does early stopping prevent overfitting?", "reference_concepts": ["a", "b"]}])
        llm = FakeLLM({"LLMQuestion": lambda s, u: next(answers)})
        d = await generate_question(llm, topic_key="overfitting", question_type="core", difficulty=3,
                                    category="ai_ml", job_role="ML", level="junior", language=None, custom_focus=None,
                                    resume_context="", previous_questions=["What is overfitting and how do you detect it?"],
                                    last_exchange=None, missing_concepts=[])
        assert d.text.startswith("How does early stopping") and len(llm.calls) == 2

    async def test_llm_failure_uses_bank(self):
        d = await generate_question(FakeLLM(fail=True), topic_key="sql_joins", question_type="core", difficulty=2,
                                    category="technical", job_role="Dev", level="junior", language=None,
                                    custom_focus=None, resume_context="", previous_questions=[], last_exchange=None,
                                    missing_concepts=[])
        assert d.generated_by == "fallback:question-bank" and "JOIN" in d.text

    async def test_graph_answer_path_with_fake_llm(self):
        llm = FakeLLM({"LLMEvaluation": EVAL,
                       "LLMQuestion": {"question": "When would you prefer early stopping over L2?",
                                       "reference_concepts": ["validation monitoring", "patience"],
                                       "spoken_preamble": "Thanks."}})
        ctrl = dc.ControllerState(difficulty=3, adaptive=True, topic_order=["overfitting", "gradient_descent"])
        dc.register_question(ctrl, "overfitting")
        out = await interview_graph.ainvoke({
            "event": "answer", "candidate_name": "A",
            "config": {"job_role": "ML", "experience_level": "junior", "category": "ai_ml", "duration_minutes": 15},
            "resume_context": "", "previous_questions": ["How do you fix overfitting?"], "remaining_seconds": 500,
            "max_questions": 20, "max_probes": 3, "seed": 1, "controller": ctrl.to_dict(),
            "last_question": {"text": "How do you fix overfitting?", "reference_concepts": ["regularization"],
                              "difficulty": 3, "question_type": "core", "topic": "Overfitting"},
            "answer_text": "I would add L2 regularization and collect more data to generalize better.",
        }, config={"configurable": {"llm": llm}})
        assert out["evaluation"]["evaluator"] == "fake:llm"
        assert out["decision"]["action"] in ("advance", "follow_up")
        assert out["question"]["text"].startswith("When would you prefer")
        assert out["controller"]["question_count"] == 2

    async def test_graph_concludes_when_time_is_up(self):
        ctrl = dc.ControllerState(difficulty=2, adaptive=True, topic_order=["overfitting"])
        dc.register_question(ctrl, "overfitting")
        out = await interview_graph.ainvoke({
            "event": "answer", "config": {"job_role": "ML", "experience_level": "junior", "category": "ai_ml",
                                          "duration_minutes": 5},
            "previous_questions": [], "remaining_seconds": 10, "max_questions": 20, "max_probes": 3,
            "controller": ctrl.to_dict(), "answer_text": "Overfitting is memorising noise in the training data.",
            "last_question": {"text": "What is overfitting?", "reference_concepts": [], "difficulty": 2,
                              "question_type": "core", "topic": "Overfitting"},
        }, config={"configurable": {"llm": FakeLLM({"LLMEvaluation": EVAL})}})
        assert out["done"] is True and out["question"] is None


# ---------------- speech ----------------
class TestSpeech:
    async def test_pauses_and_segments(self):
        wav = make_wav([(0.3, False), (2.0, True), (1.5, False), (2.0, True), (0.3, False)])
        x, sr = decode_wav(wav)
        f = analyze(x, sr)
        assert f.pause_count == 1 and 1.2 <= f.longest_pause <= 1.8
        assert 3.5 <= f.speech_duration <= 4.5 and len(f.segments) == 2

    async def test_low_volume_flag(self):
        f = analyze(*decode_wav(make_wav([(2.5, True)], amp=0.005)))
        assert "low_volume" in f.flags

    async def test_rejects_non_wav(self):
        with pytest.raises(AudioError):
            decode_wav(b"not audio at all, definitely not a wav file............")

    async def test_text_metrics(self):
        m = analyze_text("Um, so basically I think, uh, the the model overfits. You know, it memorises.")
        assert m.filler_breakdown.get("um") == 1 and m.filler_breakdown.get("uh") == 1
        assert m.filler_breakdown.get("you know") == 1 and m.filler_breakdown.get("basically") == 1
        assert any(r["word"] == "the" and r["kind"] == "immediate_repeat" for r in m.repeated_words)

    async def test_wpm_and_feedback(self):
        assert words_per_minute(150, 60, 70) == 150.0
        assert words_per_minute(5, None, 1) is None
        tips = communication_feedback({"words_per_minute": 200, "filler_per_100_words": 6,
                                       "quality_flags": ["low_volume"]})
        assert len(tips) == 3 and not any("accent" in t.lower() for t in tips)


# ---------------- resume ----------------
class TestResume:
    async def test_extract_and_heuristic(self):
        text, pages = extract_pdf_text(make_pdf(SAMPLE_RESUME), 5 * 1024 * 1024)
        assert pages == 1 and "PyTorch" in text
        prof = heuristic_profile(text)
        names = {s.name.lower() for s in prof.skills}
        assert {"python", "pytorch", "docker", "fastapi"} <= names
        kinds = {e.kind for e in prof.entries}
        assert {"experience", "project", "education"} <= kinds

    async def test_rejects_non_pdf_and_oversize(self):
        with pytest.raises(ResumeError):
            extract_pdf_text(b"MZ\x90\x00 fake exe", 1000)
        with pytest.raises(ResumeError):
            extract_pdf_text(b"%PDF-" + b"0" * 2000, 1000)

    async def test_rejects_image_only_pdf(self):
        with pytest.raises(ResumeError, match="No readable text"):
            extract_pdf_text(make_pdf([]), 5 * 1024 * 1024)

    async def test_llm_extraction_drops_invented_skills(self):
        from app.services.resume_parser import build_profile
        text, _ = extract_pdf_text(make_pdf(SAMPLE_RESUME), 5 * 1024 * 1024)
        llm = FakeLLM({"LLMResumeProfile": {
            "summary": "ML engineer.", "skills": [{"name": "PyTorch", "category": "ml", "evidence": "PyTorch"},
                                                  {"name": "Kubernetes", "category": "cloud", "evidence": "k8s"}],
            "entries": []}})
        parsed = await build_profile(llm, text)
        assert [s.name for s in parsed.profile.skills] == ["PyTorch"] and parsed.notes
