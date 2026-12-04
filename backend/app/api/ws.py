"""WebSocket voice channel: /ws/interviews/{interview_id}

Transport is turn-based, not continuous streaming: the browser detects the end of an
answer (voice activity detection or the Done button) and sends the whole answer as one
WAV message. Interviewer speech is synthesised sentence by sentence and sent as chunks
so playback starts before the whole reply is ready.

Client -> server (JSON text frames unless noted)
  {"type":"auth","token":"<access token>"}                       must be first, within 10 s
  {"type":"start","consent":true}
  {"type":"answer_audio","turn_id","question_id","client_transcript"?}  then ONE binary frame (WAV)
  {"type":"answer_text","turn_id","question_id","text"}
  {"type":"playback_done"} | {"type":"barge_in"} | {"type":"repeat"}
  {"type":"cancel_turn"} | {"type":"pause"} | {"type":"resume"} | {"type":"end"} | {"type":"ping"}

Server -> client
  ready, state, transcript, interviewer, audio, tts_fallback, error, completed, pong
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.api.deps import user_from_token
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import InterviewSession, User
from app.providers.base import ProviderError
from app.providers.factory import get_providers
from app.providers.groq import split_for_tts
from app.schemas.interview import QuestionOut
from app.services.interview.engine import EngineError, InterviewEngine, TurnOutput, active_elapsed

router = APIRouter()
log = logging.getLogger(__name__)
AUTH_TIMEOUT = 10


class Connection:
    def __init__(self, ws: WebSocket, db, session: InterviewSession, user: User) -> None:
        self.ws, self.db, self.session, self.user = ws, db, session, user
        self.providers = get_providers()
        self.engine = InterviewEngine(db, self.providers)
        self.turn_task: asyncio.Task | None = None
        self.speak_task: asyncio.Task | None = None
        self.pending_audio: dict[str, Any] | None = None
        self.send_lock = asyncio.Lock()

    async def send(self, msg: dict[str, Any]) -> None:
        async with self.send_lock:
            await self.ws.send_text(json.dumps(msg, default=str))

    async def error(self, code: str, message: str, recoverable: bool = True) -> None:
        await self.send({"type": "error", "code": code, "message": message, "recoverable": recoverable})

    def busy(self) -> bool:
        return self.turn_task is not None and not self.turn_task.done()

    def session_info(self) -> dict[str, Any]:
        s = self.session
        return {"id": str(s.id), "status": s.status, "voice_state": s.voice_state,
                "current_difficulty": s.current_difficulty, "current_topic": s.current_topic,
                "duration_minutes": s.config.duration_minutes, "elapsed_seconds": round(active_elapsed(s), 1),
                "provider_mode": s.provider_mode}

    # ---------------- speaking ----------------
    async def speak(self, out: TurnOutput, kind: str) -> None:
        q = QuestionOut.model_validate(out.question).model_dump(mode="json") if out.question else None
        utt_id = uuid.uuid4().hex[:12]
        tts = self.providers.tts
        await self.send({"type": "interviewer", "kind": kind, "text": out.utterance, "question": q,
                         "utterance_id": utt_id, "tts": tts.mode, "session": self.session_info()})
        if tts.mode != "server" or not out.utterance:
            return
        chunks = split_for_tts(out.utterance)
        for i, chunk in enumerate(chunks):
            try:
                audio = await tts.synthesize(chunk)
            except ProviderError as e:
                log.warning("TTS failed, switching client to browser speech: %s", e)
                await self.send({"type": "tts_fallback", "utterance_id": utt_id, "from_chunk": i,
                                 "text": " ".join(chunks[i:])})
                return
            if audio:
                await self.send({"type": "audio", "utterance_id": utt_id, "seq": i, "last": i == len(chunks) - 1,
                                 "mime": audio.mime, "data": base64.b64encode(audio.audio).decode()})

    def start_speaking(self, out: TurnOutput, kind: str) -> None:
        self.speak_task = asyncio.create_task(self.speak(out, kind))

    def stop_speaking(self) -> None:
        if self.speak_task and not self.speak_task.done():
            self.speak_task.cancel()

    # ---------------- turns ----------------
    async def run_turn(self, **kw: Any) -> None:
        async def on_state(event: str, data: dict[str, Any]) -> None:
            await self.send({"type": event, **data})

        try:
            out = await self.engine.submit_answer(self.session, self.user, on_state=on_state, **kw)
        except EngineError as e:
            await self.error(e.code, e.message, e.recoverable)
            await self.send({"type": "state", "state": self.session.voice_state})
            return
        if out.done:
            await self.speak(out, "closing")
            await self.send({"type": "state", "state": "ENDED"})
            if not out.replay:
                await self.engine.finalize(self.session)
            await self.send({"type": "completed", "report_ready": True, "session": self.session_info()})
            return
        await self.send({"type": "state", "state": "SPEAKING"})
        self.start_speaking(out, "question")

    async def cancel_turn(self) -> None:
        if not self.busy():
            return
        self.turn_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.turn_task
        await self.db.rollback()
        await self.db.refresh(self.session)
        if self.session.voice_state in ("TRANSCRIBING", "THINKING"):
            await self.engine._cas_voice(self.session, {"TRANSCRIBING", "THINKING"}, "LISTENING")
        await self.send({"type": "state", "state": self.session.voice_state, "cancelled": True})

    # ---------------- dispatch ----------------
    async def handle_text(self, msg: dict[str, Any]) -> None:
        t = msg.get("type")
        if t == "ping":
            await self.send({"type": "pong"})
            return
        if t == "cancel_turn":
            await self.cancel_turn()
            return
        if self.busy():
            await self.error("busy", "Still processing your previous answer.")
            return
        s = self.session
        try:
            if t == "start":
                out = await self.engine.start(s, self.user, bool(msg.get("consent")))
                await self.send({"type": "state", "state": "SPEAKING"})
                self.start_speaking(out, "welcome" if out.question and out.question.sequence == 1 else "question")
            elif t in ("playback_done", "barge_in"):
                if t == "barge_in":
                    self.stop_speaking()
                if s.voice_state == "SPEAKING":
                    await self.engine.set_voice(s, "LISTENING")
                await self.send({"type": "state", "state": s.voice_state})
            elif t == "repeat":
                out = await self.engine.current_turn(s)
                if out.question:
                    if s.voice_state == "LISTENING":
                        await self.engine.set_voice(s, "SPEAKING")
                    await self.send({"type": "state", "state": s.voice_state})
                    self.start_speaking(TurnOutput(out.question.text, out.question, False), "repeat")
            elif t == "answer_audio":
                self.pending_audio = {"turn_id": str(msg["turn_id"])[:64], "question_id": uuid.UUID(msg["question_id"]),
                                      "client_transcript": (msg.get("client_transcript") or "")[:8000] or None}
            elif t == "answer_text":
                self.stop_speaking()
                text = str(msg.get("text") or "")[:8000]
                self.turn_task = asyncio.create_task(self.run_turn(
                    question_id=uuid.UUID(msg["question_id"]), client_turn_id=str(msg["turn_id"])[:64], text=text))
            elif t == "pause":
                self.stop_speaking()
                await self.engine.pause(s)
                await self.send({"type": "state", "state": "PAUSED", "session": self.session_info()})
            elif t == "resume":
                await self.engine.resume(s)
                await self.send({"type": "state", "state": "LISTENING", "session": self.session_info()})
            elif t == "end":
                self.stop_speaking()
                built = await self.engine.end(s)
                await self.send({"type": "state", "state": "ENDED"})
                await self.send({"type": "completed", "report_ready": built, "session": self.session_info()})
            else:
                await self.error("unknown_message", f"Unknown message type: {t}")
        except EngineError as e:
            await self.error(e.code, e.message, e.recoverable)
        except (KeyError, ValueError):
            await self.error("bad_message", "Malformed message.")

    async def handle_bytes(self, data: bytes) -> None:
        if self.pending_audio is None:
            await self.error("unexpected_audio", "Send answer_audio metadata before the audio.")
            return
        if self.busy():
            await self.error("busy", "Still processing your previous answer.")
            return
        meta, self.pending_audio = self.pending_audio, None
        self.stop_speaking()
        self.turn_task = asyncio.create_task(self.run_turn(
            question_id=meta["question_id"], client_turn_id=meta["turn_id"], wav=data,
            client_transcript=meta["client_transcript"]))


def _origin_allowed(ws: WebSocket) -> bool:
    origin = ws.headers.get("origin")
    if origin is None:  # non-browser clients (tests, CLI)
        return True
    s = get_settings()
    return origin in s.cors_origins or "*" in s.cors_origins


@router.websocket("/ws/interviews/{interview_id}")
async def interview_socket(ws: WebSocket, interview_id: uuid.UUID) -> None:
    if not _origin_allowed(ws):
        await ws.close(code=4403)
        return
    await ws.accept()
    try:
        first = json.loads(await asyncio.wait_for(ws.receive_text(), AUTH_TIMEOUT))
    except WebSocketDisconnect:
        return  # client went away before authenticating (e.g. a page reload)
    except (TimeoutError, json.JSONDecodeError, KeyError, RuntimeError):
        with contextlib.suppress(RuntimeError):
            await ws.close(code=4401)
        return
    async with SessionLocal() as db:
        try:
            if first.get("type") != "auth":
                raise HTTPException(401)
            user = await user_from_token(db, str(first.get("token", "")))
        except HTTPException:
            await ws.close(code=4401)
            return
        session = (await db.execute(select(InterviewSession).where(
            InterviewSession.id == interview_id, InterviewSession.user_id == user.id))).scalar_one_or_none()
        if not session:
            await ws.close(code=4404)
            return
        conn = Connection(ws, db, session, user)

        # Reconnection: a turn interrupted by a dropped connection is reopened for answering.
        if session.status == "in_progress" and session.voice_state in ("TRANSCRIBING", "THINKING", "SPEAKING"):
            await conn.engine._cas_voice(session, {"TRANSCRIBING", "THINKING", "SPEAKING"}, "LISTENING")
        current = await conn.engine.current_turn(session) if session.status in ("in_progress", "paused") else None
        await conn.send({
            "type": "ready", "session": conn.session_info(), "demo": conn.providers.demo,
            "tts": conn.providers.tts.mode,
            "current_question": QuestionOut.model_validate(current.question).model_dump(mode="json")
            if current and current.question else None,
        })
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("text") is not None:
                    try:
                        payload = json.loads(msg["text"])
                    except json.JSONDecodeError:
                        await conn.error("bad_message", "Invalid JSON.")
                        continue
                    await conn.handle_text(payload)
                elif msg.get("bytes") is not None:
                    await conn.handle_bytes(msg["bytes"])
        except WebSocketDisconnect:
            pass
        finally:
            conn.stop_speaking()
            if conn.busy():
                # let an in-flight turn finish so the answer is not lost; its result is replayed on reconnect
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(asyncio.shield(conn.turn_task), timeout=60)
