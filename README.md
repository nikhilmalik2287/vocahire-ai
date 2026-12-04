# VocaHire AI

An adaptive, voice-based AI interview platform. Candidates upload a resume, configure an interview, talk to an AI
interviewer ("Ava"), get questions that adapt to their answers, and receive an evidence-based report with
delivery analytics and a personalised learning plan.

**Stack:** React + TypeScript + Vite + Tailwind (shadcn-style components) · FastAPI · PostgreSQL · SQLAlchemy 2 (async) ·
Alembic · LangGraph · Groq (LLM, Whisper speech-to-text, Orpheus text-to-speech) · WebSockets · JWT.

> All scores are AI-generated **estimates** to guide practice. They are labelled as such everywhere in the UI, API and PDF.

---

## Quick start (local, without Docker)

Prerequisites: Python 3.11+, Node 20+, PostgreSQL 14+.

```bash
# 1. Database
createuser -P vocahire            # password: vocahire
createdb -O vocahire vocahire
createdb -O vocahire vocahire_test   # only needed for the test suite

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env              # then edit: SECRET_KEY, GROQ_API_KEY
alembic upgrade head
uvicorn app.main:app --reload     # http://localhost:8000/docs  (Swagger)

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                       # http://localhost:5173  (proxies /api and /ws to :8000)
```

Create an administrator (optional):

```bash
cd backend && python -m app.cli create-admin --email you@example.com --name "Your Name"
```

### With Docker

```bash
cp backend/.env.example backend/.env   # set SECRET_KEY and GROQ_API_KEY
docker compose up --build              # http://localhost:8080
```

> The Dockerfiles and `docker-compose.yml` were written alongside the app but could not be build-tested in the
> environment this project was developed in (no Docker daemon). The commands they run — `alembic upgrade head`,
> `uvicorn`, `npm ci && npm run build` — are the same ones verified locally.

---

## Groq setup

1. Create a free key at <https://console.groq.com/keys> and put it in `backend/.env` as `GROQ_API_KEY`.
2. Defaults (all configurable in `.env`):

| Purpose | Setting | Default |
|---|---|---|
| Question generation, evaluation, reports | `GROQ_LLM_MODEL` | `openai/gpt-oss-120b` |
| Fast model (reserved for light tasks) | `GROQ_LLM_FAST_MODEL` | `openai/gpt-oss-20b` |
| Speech-to-text | `GROQ_STT_MODEL` | `whisper-large-v3-turbo` |
| Interviewer voice | `TTS_PROVIDER` / `GROQ_TTS_MODEL` / `GROQ_TTS_VOICE` | `groq` / `canopylabs/orpheus-v1-english` / `troy` |

3. **Orpheus TTS** may require accepting the model's terms once in the Groq console. If TTS calls fail, the app
   automatically falls back to the browser's built-in voice for that utterance. Set `TTS_PROVIDER=browser` to always
   use the free browser voice.
4. If a model name is retired, change it in `.env` — no code changes needed (`app/providers/groq.py` is the only
   vendor-specific file).

### Demo mode (no key)

With `GROQ_API_KEY` empty (or `AI_PROVIDER=mock`) the whole app still works, clearly labelled as **demo**:
questions come from a curated bank (`app/services/interview/topic_bank.py`), scores are a transparent keyword
heuristic, transcription uses the browser's Web Speech API (Chrome/Edge), and the interviewer speaks with the
browser voice. A banner on every page says so.

---

## How it works

```
Browser (React)                                  FastAPI (one app)                        External
─────────────────                                ─────────────────────────                ─────────
Mic → AudioWorklet → VAD → 16 kHz WAV ──WS──▶  InterviewEngine (state machine) ──▶  Groq Whisper (STT)
Playback ◀── WAV chunks / browser TTS ◀──WS──  LangGraph: evaluate → decide → ask ──▶  Groq LLM (JSON)
REST (TanStack Query) ──────────────────────▶  Routers: auth, resumes, interviews,   ──▶  Groq Orpheus (TTS)
                                                analytics, reports, admin
                                                PostgreSQL (14 tables, Alembic)
```

* **Turn-based voice, not continuous streaming.** The browser detects the end of an answer (≈2.6 s of silence after
  speech, or the Done button / Space key) and sends the whole answer as one WAV over the WebSocket. Interviewer
  speech is synthesised sentence by sentence so playback starts early.
* **State machine** (server-authoritative): `IDLE → SPEAKING → LISTENING → TRANSCRIBING → THINKING → SPEAKING …`,
  plus `PAUSED` and `ENDED`. A turn is claimed with an atomic `UPDATE … WHERE voice_state IN (…)`, so overlapping or
  duplicate submissions (double clicks, two tabs, reconnects, multiple servers) are never processed twice. Every
  answer carries a client `turn_id`; re-sending it replays the stored result.
* **The LLM never controls state.** LangGraph nodes: `evaluate` (LLM, rubric + evidence) → `decide` (pure Python
  difficulty controller) → `generate_question` (LLM, grounded in topic reference concepts and resume facts).
* **Difficulty rules** (`app/services/interview/difficulty.py`): strong (≥ 7.5) → harder, deeper once then new topic;
  partial (4.5–7.5) → conceptual follow-up on missing concepts; weak (< 4.5) → easier diagnostic question; 2 weak in a
  row or 3 questions on a topic → move on; time/question limit → conclude. Each question stores its selection reason.
* **Evaluation** (`app/services/evaluation/`): 7 dimensions (correctness, relevance, depth, reasoning, clarity,
  practical, completeness) with a documented rubric and category-specific weights (`GET /api/interviews/rubric`).
  Evidence quotes are verified against the transcript; unfounded quotes are discarded and the candidate is told.
* **Speech analytics** (`app/services/speech/`): words per minute, fillers, repeated words, pauses, segments, answer
  length, loudness, clipping and SNR quality flags, transcription confidence. No personality, confidence, honesty or
  accent judgements, and delivery never affects technical scores.

### WebSocket protocol — `/ws/interviews/{id}`

First message must be `{"type":"auth","token":"<access token>"}` (tokens are never put in URLs).

| Client → server | Server → client |
|---|---|
| `start {consent:true}` | `ready {session, current_question, demo, tts}` |
| `answer_audio {turn_id, question_id, client_transcript?}` + one binary WAV frame | `state {state}` |
| `answer_text {turn_id, question_id, text}` | `transcript {text, confidence, source}` |
| `playback_done`, `barge_in`, `repeat` | `interviewer {kind, text, question, tts, utterance_id}` |
| `cancel_turn`, `pause`, `resume`, `end`, `ping` | `audio {utterance_id, seq, last, data(base64 wav)}`, `tts_fallback`, `error {code, message, recoverable}`, `completed {report_ready}` |

Close codes: `4401` bad/expired token, `4403` origin not allowed, `4404` interview not found or not yours.

### REST API

Interactive docs at `/docs`. Main endpoints:

```
POST /api/auth/register | /login | /refresh | /logout-all | /change-password
POST /api/auth/password-reset/request | /password-reset/confirm        GET /api/auth/me
PATCH|DELETE /api/users/me
POST /api/resumes/upload   GET /api/resumes   GET|DELETE /api/resumes/{id}   GET /api/resumes/{id}/questions
POST /api/interviews   GET /api/interviews   GET|DELETE /api/interviews/{id}   GET /api/interviews/rubric
POST /api/interviews/{id}/start | /pause | /resume | /end
GET  /api/interviews/{id}/questions | /evaluations | /report | /report.pdf
POST /api/interviews/{id}/answers          (typed-answer fallback)
GET  /api/analytics/dashboard | /analytics/progress    GET /api/learning   PATCH /api/learning/{id}
GET  /api/admin/stats | /admin/users   PATCH /api/admin/users/{id}   POST /api/admin/retention/run
GET  /api/health   GET /api/config
```

---

## Security and privacy

* bcrypt (cost 12) password hashing; JWT access (60 min) + refresh (7 days) tokens; `token_version` revokes all
  sessions on logout-everywhere, password change or account disable.
* Every query is scoped to the owner; another user's resources return 404. Admins see account data only.
* Rate limits on auth (10/min), uploads (5/min) and answers; in-memory by default, Redis via `REDIS_URL`.
* Uploads: PDF magic-byte check, size and page limits, encrypted/scanned PDFs rejected, parsed in memory, never
  executed, **PDF discarded after extraction**.
* **Raw audio is never stored**: answers are analysed in memory and dropped. Consent is required before recording.
* Retention: each user picks 7–3650 days (default 365); a daily job and `python -m app.cli retention` delete older
  data. Account deletion cascades through all data.
* Logs are JSON with request IDs and redact emails, bearer tokens and API keys. CORS and WebSocket origins are
  restricted to `CORS_ORIGINS`. `SECRET_KEY` must be set in production or the app refuses to start.

---

## Tests

```bash
cd backend && pytest -q            # 49 tests: unit, API, WebSocket, DB constraints, concurrency, reconnect
cd frontend && npm test            # 13 tests: WAV encoder, API client (token refresh, errors), components
npm run typecheck && npm run build
python e2e/test_e2e_text_flow.py   # Playwright, see e2e/README.md
```

Backend integration tests start a real uvicorn server against `TEST_DATABASE_URL`
(default `postgresql+asyncpg://vocahire:vocahire@localhost:5432/vocahire_test`) in demo mode; AI providers are faked,
so no network or key is needed. See `docs/CHECKLIST.md` for what is verified and what is not.

## Project layout

```
backend/
  app/core        config, database, security (bcrypt/JWT), logging, rate limiting
  app/models      SQLAlchemy models (14 tables)
  app/schemas     Pydantic request/response and LLM structured-output schemas
  app/providers   provider interfaces + Groq and demo implementations
  app/services    interview (engine, LangGraph orchestrator, difficulty, question generator, topic bank),
                  evaluation (rubric, evaluator), speech (audio + text metrics), reports (builder, PDF), resume parser
  app/api         REST routers + WebSocket
  alembic         migrations          tests   pytest suite
frontend/src
  audio           mic recorder (AudioWorklet + VAD), WAV encoder, player, browser recognition (demo)
  hooks           useInterviewSocket (WS client, reconnect, re-send in-flight answers)
  pages           landing, auth, dashboard, resumes, setup, live interview, history, report, analytics, learning,
                  settings, admin
docs/             architecture and checklist        e2e/   Playwright browser tests
```
