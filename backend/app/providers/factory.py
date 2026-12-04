"""Chooses provider implementations from settings. Swap vendors here, nowhere else."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from app.core.config import get_settings
from app.providers.base import LLMProvider, STTProvider, TTSProvider
from app.providers.mock import BrowserTTS, MockLLM, MockSTT


@dataclass
class Providers:
    llm: LLMProvider
    stt: STTProvider
    tts: TTSProvider
    demo: bool


@lru_cache
def get_providers() -> Providers:
    s = get_settings()
    if s.demo_mode:
        return Providers(llm=MockLLM(), stt=MockSTT(), tts=BrowserTTS(), demo=True)

    from app.providers.groq import GroqLLM, GroqSTT, GroqTTS, _GroqHTTP

    http = _GroqHTTP(s)
    tts: TTSProvider = GroqTTS(s, http) if s.tts_provider == "groq" else BrowserTTS()
    return Providers(llm=GroqLLM(s, http), stt=GroqSTT(s, http), tts=tts, demo=False)
