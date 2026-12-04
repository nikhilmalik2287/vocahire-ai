"""Transcript-based delivery metrics and plain-language communication feedback."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

# Multi-word fillers first so they are not double-counted.
FILLERS = [
    "you know",
    "i mean",
    "sort of",
    "kind of",
    "um",
    "umm",
    "uh",
    "uhh",
    "erm",
    "er",
    "hmm",
    "basically",
    "actually",
    "literally",
]
_STOP = set(
    [
        "a",
        "an",
        "the",
        "of",
        "to",
        "and",
        "or",
        "in",
        "on",
        "for",
        "with",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "it",
        "this",
        "that",
        "i",
        "we",
        "you",
        "they",
        "he",
        "she",
        "my",
        "our",
        "your",
        "their",
        "as",
        "at",
        "by",
        "from",
        "so",
        "but",
        "if",
        "then",
        "than",
        "not",
        "no",
        "do",
        "does",
        "did",
        "have",
        "has",
        "had",
        "can",
        "will",
        "would",
        "could",
        "should",
        "there",
        "here",
        "what",
        "which",
        "who",
        "how",
        "why",
        "when",
        "where",
        "also",
        "just",
        "very",
        "really",
        "more",
        "most",
        "like",
    ]
)
_WORD = re.compile(r"[a-zA-Z']+")


@dataclass
class TextMetrics:
    word_count: int
    filler_count: int
    filler_per_100_words: float
    filler_breakdown: dict[str, int]
    repeated_words: list[dict] = field(default_factory=list)


def analyze_text(transcript: str) -> TextMetrics:
    lower = " " + transcript.lower() + " "
    words = _WORD.findall(transcript.lower())
    breakdown: dict[str, int] = {}
    scrub = lower
    for f in FILLERS:
        pattern = re.compile(rf"(?<![a-z']){re.escape(f)}(?![a-z'])")
        hits = len(pattern.findall(scrub))
        if hits:
            breakdown[f] = hits
            scrub = pattern.sub(" ", scrub)
    filler_total = sum(breakdown.values())

    repeats: list[dict] = []
    stutters = Counter(a for a, b in zip(words, words[1:], strict=False) if a == b and a not in ("that", "had"))
    for w, c in stutters.most_common(5):
        repeats.append({"word": w, "count": c, "kind": "immediate_repeat"})
    content = Counter(w for w in words if w not in _STOP and len(w) > 3)
    if words:
        for w, c in content.most_common(5):
            if c >= 4 and c / len(words) > 0.04:
                repeats.append({"word": w, "count": c, "kind": "overused"})

    wc = len(words)
    return TextMetrics(wc, filler_total, round(100 * filler_total / wc, 1) if wc else 0.0, breakdown, repeats)


def words_per_minute(word_count: int, speech_seconds: float | None, answer_seconds: float | None) -> float | None:
    seconds = speech_seconds if speech_seconds and speech_seconds > 3 else answer_seconds
    if not seconds or seconds < 3 or word_count == 0:
        return None
    return round(word_count / (seconds / 60), 1)


def communication_feedback(m: dict) -> list[str]:
    """Plain, behaviour-focused tips. No judgement of accent, personality or confidence."""
    tips: list[str] = []
    wpm = m.get("words_per_minute")
    if wpm:
        if wpm > 175:
            tips.append(
                f"Your pace averaged {wpm:.0f} words per minute, which is fast for technical explanations. "
                "Pausing briefly between ideas can help listeners follow."
            )
        elif wpm < 100:
            tips.append(
                f"Your pace averaged {wpm:.0f} words per minute. Organising your answer into 2-3 points "
                "before you start can make delivery smoother."
            )
        else:
            tips.append(f"Your pace of about {wpm:.0f} words per minute is comfortable for listeners.")
    fr = m.get("filler_per_100_words")
    if fr is not None and fr >= 4:
        tips.append(
            f"About {fr:.0f} filler words per 100 words were transcribed. A short silent pause works better "
            "than a filler while you think. (Speech recognition can drop fillers, so this is a lower bound.)"
        )
    lp = m.get("longest_pause_seconds")
    if lp and lp >= 4:
        tips.append(
            f"Your longest pause was {lp:.0f} seconds. It's fine to say 'let me think for a moment' so the "
            "interviewer knows you're working on it."
        )
    flags = set(m.get("quality_flags") or [])
    if "low_volume" in flags:
        tips.append("Recording volume was low; move closer to the microphone or raise its input level.")
    if "background_noise" in flags:
        tips.append("Background noise was noticeable; a quieter room or headset will improve transcription.")
    if "clipping" in flags:
        tips.append("The audio was clipping (too loud); lower the microphone gain slightly.")
    return tips
