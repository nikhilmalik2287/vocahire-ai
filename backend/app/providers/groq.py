"""Groq adapters (OpenAI-compatible REST API) for LLM, speech-to-text and text-to-speech."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.providers.base import (
    ProviderError,
    SpeechAudio,
    T,
    Transcription,
    TranscriptSegment,
)

log = logging.getLogger(__name__)
_RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


class _GroqHTTP:
    def __init__(self, settings: Settings) -> None:
        self._s = settings
        self._client = httpx.AsyncClient(
            base_url=settings.groq_base_url,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            timeout=settings.llm_timeout_seconds,
        )

    async def post(self, path: str, *, attempts: int = 3, **kwargs) -> httpx.Response:
        delay = 1.0
        last: Exception | None = None
        for i in range(attempts):
            try:
                r = await self._client.post(path, **kwargs)
                if r.status_code in _RETRY_STATUS and i < attempts - 1:
                    retry_after = float(r.headers.get("retry-after", delay))
                    await asyncio.sleep(min(retry_after, 8.0))
                    delay *= 2
                    continue
                if r.status_code >= 400:
                    raise ProviderError(f"Groq {path} returned {r.status_code}: {r.text[:300]}")
                return r
            except httpx.HTTPError as e:  # network errors
                last = e
                await asyncio.sleep(delay)
                delay *= 2
        raise ProviderError(f"Groq {path} failed: {last}")


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise
        return json.loads(m.group(0))


class GroqLLM:
    is_mock = False

    def __init__(self, settings: Settings, http: _GroqHTTP) -> None:
        self._s = settings
        self._http = http
        self.name = f"groq:{settings.groq_llm_model}"

    async def complete_json(self, system: str, user: str, schema: type[T], *, fast: bool = False,
                            temperature: float = 0.3) -> T:
        model = self._s.groq_llm_fast_model if fast else self._s.groq_llm_model
        schema_json = json.dumps(schema.model_json_schema())
        messages = [
            {"role": "system", "content": f"{system}\n\nRespond with ONE JSON object that validates against this "
                                          f"JSON Schema. No prose, no markdown.\nSchema: {schema_json}"},
            {"role": "user", "content": user},
        ]
        for attempt in range(2):
            body: dict = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "response_format": {"type": "json_object"},
                "max_completion_tokens": 2048,
            }
            if model.startswith("openai/gpt-oss"):
                body["reasoning_effort"] = "low"
            r = await self._http.post("/chat/completions", json=body)
            content = r.json()["choices"][0]["message"].get("content") or ""
            try:
                return schema.model_validate(_extract_json(content))
            except (json.JSONDecodeError, ValidationError) as e:
                log.warning("LLM output failed validation (attempt %s): %s", attempt + 1, str(e)[:200])
                messages += [
                    {"role": "assistant", "content": content[:4000]},
                    {"role": "user", "content": f"That JSON was invalid: {str(e)[:500]}. Return corrected JSON only."},
                ]
        raise ProviderError("LLM returned invalid structured output twice")


class GroqSTT:
    is_mock = False

    def __init__(self, settings: Settings, http: _GroqHTTP) -> None:
        self._s = settings
        self._http = http
        self.name = f"groq:{settings.groq_stt_model}"

    async def transcribe(self, wav: bytes, *, prompt: str | None = None) -> Transcription:
        data = {"model": self._s.groq_stt_model, "response_format": "verbose_json", "temperature": "0",
                "language": "en"}
        if prompt:
            data["prompt"] = prompt[:800]  # vocabulary hint (technical terms), improves accuracy
        r = await self._http.post("/audio/transcriptions", data=data,
                                  files={"file": ("answer.wav", wav, "audio/wav")})
        j = r.json()
        segments: list[TranscriptSegment] = []
        confs: list[tuple[float, float]] = []
        for s in j.get("segments") or []:
            conf = None
            if s.get("avg_logprob") is not None:
                conf = max(0.0, min(1.0, math.exp(float(s["avg_logprob"]))))
                if s.get("no_speech_prob") is not None:
                    conf *= 1.0 - float(s["no_speech_prob"]) * 0.5
                confs.append((conf, max(0.01, float(s["end"]) - float(s["start"]))))
            segments.append(TranscriptSegment(float(s["start"]), float(s["end"]), s.get("text", "").strip(), conf))
        confidence = (sum(c * w for c, w in confs) / sum(w for _, w in confs)) if confs else None
        return Transcription(text=(j.get("text") or "").strip(), confidence=confidence,
                             duration=j.get("duration"), segments=segments, source=self.name)


class GroqTTS:
    mode = "server"

    def __init__(self, settings: Settings, http: _GroqHTTP) -> None:
        self._s = settings
        self._http = http
        self.name = f"groq:{settings.groq_tts_model}"

    async def synthesize(self, text: str) -> SpeechAudio | None:
        r = await self._http.post(
            "/audio/speech",
            attempts=2,
            json={"model": self._s.groq_tts_model, "voice": self._s.groq_tts_voice, "input": text,
                  "response_format": "wav"},
        )
        return SpeechAudio(audio=r.content, mime="audio/wav")


def split_for_tts(text: str, limit: int = 180) -> list[str]:
    """Sentence chunks so playback can start early and each request stays small."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[str] = []
    cur = ""
    for s in sentences:
        while len(s) > limit:
            cut = s.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(s[:cut].strip())
            s = s[cut:].strip()
        if len(cur) + len(s) + 1 <= limit:
            cur = f"{cur} {s}".strip()
        else:
            if cur:
                chunks.append(cur)
            cur = s
    if cur:
        chunks.append(cur)
    return [c for c in chunks if c]
