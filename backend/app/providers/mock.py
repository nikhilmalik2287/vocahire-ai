"""Demo-mode providers. They never call the network; services use rule-based logic instead.

Every output produced through these is labelled as simulated in the API and UI.
"""

from __future__ import annotations

from app.providers.base import ProviderError, SpeechAudio, T, Transcription


class MockLLM:
    name = "demo:rule-based"
    is_mock = True

    async def complete_json(self, system: str, user: str, schema: type[T], *, fast: bool = False,
                            temperature: float = 0.3) -> T:
        # Services check `is_mock` and use deterministic logic; reaching here is a programming error.
        raise ProviderError("MockLLM has no generative ability; use the service's demo path")


class MockSTT:
    """Server-side STT is unavailable in demo mode; the browser's speech recognition
    (or typed input) supplies the transcript instead."""

    name = "demo:browser-transcript"
    is_mock = True

    async def transcribe(self, wav: bytes, *, prompt: str | None = None) -> Transcription:
        return Transcription(text="", confidence=None, duration=None, source=self.name)


class BrowserTTS:
    """Tells the client to speak the text with the browser's speech synthesis (free)."""

    name = "browser:speechSynthesis"
    mode = "browser"

    async def synthesize(self, text: str) -> SpeechAudio | None:
        return None
