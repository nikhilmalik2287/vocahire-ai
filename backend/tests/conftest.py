"""Test fixtures.

Unit tests run in-process with fake AI providers. API, WebSocket and database tests run
against a real uvicorn server and a real PostgreSQL database (TEST_DATABASE_URL), in demo
mode, so no AI keys are needed and nothing calls the network.
"""

from __future__ import annotations

import io
import math
import os
import socket
import struct
import subprocess
import sys
import time
import uuid
import wave
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
TEST_DB = os.environ.get("TEST_DATABASE_URL",
                         "postgresql+asyncpg://vocahire:vocahire@localhost:5432/vocahire_test")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def server() -> str:
    env = {**os.environ, "DATABASE_URL": TEST_DB, "APP_ENV": "test", "AI_PROVIDER": "mock", "GROQ_API_KEY": "",
           "SECRET_KEY": "test-secret", "LOG_LEVEL": "WARNING", "CORS_ORIGINS": "http://localhost:5173"}
    # fresh schema via the real migrations
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], check=True, cwd=ROOT, env=env,
                   capture_output=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, cwd=ROOT, env=env,
                   capture_output=True)
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if httpx.get(f"{base}/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.25)
    else:
        proc.kill()
        raise RuntimeError("API server did not start: " + proc.stdout.read().decode()[-2000:])
    yield base
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture
def client(server: str) -> httpx.Client:
    with httpx.Client(base_url=server, timeout=30) as c:
        yield c


def register(client: httpx.Client, name: str = "Test User") -> dict[str, str]:
    email = f"u{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "secret123", "full_name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}", "email": email}


@pytest.fixture
def auth(client: httpx.Client) -> dict[str, str]:
    h = register(client)
    return {"Authorization": h["Authorization"]}


def make_pdf(text_lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text_lines:
        c.drawString(50, y, line)
        y -= 16
    c.save()
    return buf.getvalue()


SAMPLE_RESUME = [
    "Asha Verma", "Machine Learning Engineer", "",
    "Skills", "Python, PyTorch, scikit-learn, SQL, Docker, Git, FastAPI, Machine Learning",
    "", "Experience", "ML Intern at DataWorks 2023 - 2024",
    "Built a fraud detection model with XGBoost and deployed it with FastAPI.",
    "", "Projects", "Graph Neural Network for Crypto Fraud 2024 - present",
    "Trained GNN models in PyTorch on transaction graphs.",
    "", "Education", "M.Sc. Computer Science, Example University 2021 - 2023",
]


def make_wav(segments: list[tuple[float, bool]], sr: int = 16000, amp: float = 0.3) -> bytes:
    """segments: (seconds, is_tone). Tone = speech-like 220 Hz signal, else near-silence."""
    samples: list[int] = []
    rng = 12345
    for secs, tone in segments:
        for i in range(int(secs * sr)):
            rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
            noise = ((rng / 0x7FFFFFFF) - 0.5) * 0.002
            v = amp * math.sin(2 * math.pi * 220 * i / sr) * (0.6 + 0.4 * math.sin(2 * math.pi * 3 * i / sr)) if tone else 0.0
            samples.append(int(max(-1, min(1, v + noise)) * 32767))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()
