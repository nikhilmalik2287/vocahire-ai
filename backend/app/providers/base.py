"""Provider interfaces. Application code depends on these, never on a vendor SDK."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class ProviderError(RuntimeError):
    """A provider call failed after retries; callers degrade gracefully."""


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str
    confidence: float | None = None


@dataclass
class Transcription:
    text: str
    confidence: float | None
    duration: float | None
    segments: list[TranscriptSegment] = field(default_factory=list)
    source: str = "unknown"


@dataclass
class SpeechAudio:
    audio: bytes
    mime: str = "audio/wav"


class LLMProvider(Protocol):
    name: str
    is_mock: bool

    async def complete_json(self, system: str, user: str, schema: type[T], *, fast: bool = False,
                            temperature: float = 0.3) -> T: ...


class STTProvider(Protocol):
    name: str
    is_mock: bool

    async def transcribe(self, wav: bytes, *, prompt: str | None = None) -> Transcription: ...


class TTSProvider(Protocol):
    name: str
    #  "server" = audio bytes come from this provider; "browser" = client speaks the text itself.
    mode: str

    async def synthesize(self, text: str) -> SpeechAudio | None: ...
