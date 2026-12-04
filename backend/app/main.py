"""FastAPI application entry point."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import admin, analytics, auth, interviews, resumes, users, ws
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging, request_id_var
from app.providers.factory import get_providers

settings = get_settings()
configure_logging(settings.log_level)
log = logging.getLogger("vocahire")


async def _retention_loop() -> None:
    from app.api.admin import apply_retention

    while True:
        await asyncio.sleep(24 * 3600)
        try:
            async with SessionLocal() as db:
                log.info("retention run: %s", await apply_retention(db))
        except Exception:
            log.exception("retention run failed")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    p = get_providers()
    log.info("starting %s (env=%s, ai=%s, tts=%s)", settings.app_name, settings.app_env,
             "DEMO (mock)" if p.demo else p.llm.name, p.tts.mode)
    task = asyncio.create_task(_retention_loop()) if settings.app_env != "test" else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="VocaHire AI API",
    version="1.0.0",
    description="Adaptive voice interview platform. All AI scores are estimates. "
                "WebSocket protocol: see /ws/interviews/{id} in README.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    request_id_var.set(rid)
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "Invalid input", "errors": errors})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


for r in (auth.router, users.router, resumes.router, interviews.router, analytics.router, admin.router, ws.router):
    app.include_router(r)


@app.get("/api/health", tags=["system"])
async def health() -> dict:
    db_ok = True
    try:
        async with SessionLocal() as db:
            await db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok}


@app.get("/api/config", tags=["system"])
async def public_config() -> dict:
    """What the frontend needs to know about the running configuration (no secrets)."""
    p = get_providers()
    return {
        "demo_mode": p.demo,
        "llm": p.llm.name,
        "stt": p.stt.name,
        "tts_mode": p.tts.mode,
        "max_resume_mb": settings.max_resume_mb,
        "max_audio_seconds": settings.max_audio_seconds,
        "privacy": {
            "raw_audio_stored": False,
            "resume_pdf_stored": False,
            "default_retention_days": settings.default_retention_days,
            "note": "Answer audio is processed in memory and discarded; transcripts, scores and extracted "
                    "resume text are kept until you delete them or your retention period ends.",
        },
    }
