"""Integration tests against a live server + PostgreSQL (demo mode)."""

from __future__ import annotations

import asyncio
import json
import uuid

import asyncpg
import httpx
import pytest
import websockets

from tests.conftest import SAMPLE_RESUME, TEST_DB, make_pdf, make_wav, register


# ---------------- auth ----------------
def test_register_login_me(client: httpx.Client):
    h = register(client, "Asha")
    me = client.get("/api/auth/me", headers={"Authorization": h["Authorization"]})
    assert me.status_code == 200 and me.json()["full_name"] == "Asha" and me.json()["role"] == "candidate"
    r = client.post("/api/auth/login", json={"email": h["email"], "password": "secret123"})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"
    assert client.post("/api/auth/login", json={"email": h["email"], "password": "wrong999"}).status_code == 401
    assert client.post("/api/auth/register", json={"email": h["email"], "password": "secret123",
                                                   "full_name": "x"}).status_code == 409


def test_weak_password_and_bad_email(client: httpx.Client):
    r = client.post("/api/auth/register", json={"email": "bad", "password": "short", "full_name": "x"})
    assert r.status_code == 422 and {e["field"] for e in r.json()["errors"]} >= {"email", "password"}


def test_protected_routes_need_token(client: httpx.Client):
    for path in ("/api/auth/me", "/api/resumes", "/api/interviews", "/api/analytics/dashboard"):
        assert client.get(path).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_refresh_and_logout_all(client: httpx.Client):
    email = f"r{uuid.uuid4().hex[:8]}@example.com"
    t = client.post("/api/auth/register", json={"email": email, "password": "secret123", "full_name": "R"}).json()
    new = client.post("/api/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert new.status_code == 200
    # an access token is not a refresh token
    assert client.post("/api/auth/refresh", json={"refresh_token": t["access_token"]}).status_code == 401
    h = {"Authorization": f"Bearer {t['access_token']}"}
    assert client.post("/api/auth/logout-all", headers=h).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_password_reset_flow(client: httpx.Client):
    h = register(client)
    r = client.post("/api/auth/password-reset/request", json={"email": h["email"]})
    assert r.status_code == 202 and "dev_token" in r.json()
    tok = r.json()["dev_token"]
    assert client.post("/api/auth/password-reset/confirm",
                       json={"token": tok, "new_password": "newpass123"}).status_code == 204
    assert client.post("/api/auth/password-reset/confirm",
                       json={"token": tok, "new_password": "newpass456"}).status_code == 400  # single use
    assert client.post("/api/auth/login", json={"email": h["email"], "password": "newpass123"}).status_code == 200
    # unknown email gives the same response
    r2 = client.post("/api/auth/password-reset/request", json={"email": "nobody@example.com"})
    assert r2.status_code == 202 and "dev_token" not in r2.json()


def test_rate_limit_on_login(client: httpx.Client):
    codes = [client.post("/api/auth/login", json={"email": "x@example.com", "password": "secret123"},
                         headers={"x-test-rate-limit": "1", "x-forwarded-for": "10.9.9.9"}).status_code
             for _ in range(12)]
    assert 429 in codes


def test_profile_update_and_account_deletion(client: httpx.Client):
    h = {"Authorization": register(client)["Authorization"]}
    r = client.patch("/api/users/me", headers=h, json={"target_role": "Data Scientist", "retention_days": 30})
    assert r.status_code == 200 and r.json()["profile"]["target_role"] == "Data Scientist"
    assert client.patch("/api/users/me", headers=h, json={"retention_days": 1}).status_code == 422
    assert client.delete("/api/users/me", headers=h).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401


# ---------------- resumes ----------------
def test_resume_upload_and_isolation(client: httpx.Client, auth):
    pdf = make_pdf(SAMPLE_RESUME)
    r = client.post("/api/resumes/upload", headers=auth, files={"file": ("cv.pdf", pdf, "application/pdf")})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["parse_status"] == "parsed" and body["extraction_method"] == "demo:heuristic"
    assert {"python", "pytorch"} <= {s["name"].lower() for s in body["skills"]}
    assert client.get("/api/resumes", headers=auth).json()[0]["skill_count"] >= 5
    qs = client.get(f"/api/resumes/{body['id']}/questions", headers=auth)
    assert qs.status_code == 200 and len(qs.json()) >= 3
    other = {"Authorization": register(client)["Authorization"]}
    assert client.get(f"/api/resumes/{body['id']}", headers=other).status_code == 404
    assert client.delete(f"/api/resumes/{body['id']}", headers=other).status_code == 404
    assert client.delete(f"/api/resumes/{body['id']}", headers=auth).status_code == 204


def test_resume_upload_validation(client: httpx.Client, auth):
    r = client.post("/api/resumes/upload", headers=auth, files={"file": ("cv.exe", b"MZ...", "application/x-msdownload")})
    assert r.status_code == 415
    r = client.post("/api/resumes/upload", headers=auth, files={"file": ("cv.pdf", b"not a pdf" * 20, "application/pdf")})
    assert r.status_code == 422
    big = b"%PDF-1.4\n" + b"0" * (6 * 1024 * 1024)
    r = client.post("/api/resumes/upload", headers=auth, files={"file": ("cv.pdf", big, "application/pdf")})
    assert r.status_code == 422 and "larger" in r.json()["detail"]


# ---------------- interviews (REST) ----------------
def _create(client, h, **kw):
    body = {"job_role": "ML Engineer", "category": "ai_ml", "duration_minutes": 15, **kw}
    r = client.post("/api/interviews", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_interview_full_flow_and_report(client: httpx.Client, auth):
    s = _create(client, auth)
    assert client.post(f"/api/interviews/{s['id']}/start", headers=auth,
                       json={"consent_recording": False}).status_code == 400
    st = client.post(f"/api/interviews/{s['id']}/start", headers=auth, json={"consent_recording": True}).json()
    assert st["question"]["question_type"] == "opening" and "Ava" in st["utterance"]
    q = st["question"]
    answers = ["I am an ML engineer who builds fraud detection models with PyTorch and graph neural networks.",
               "Overfitting is when training error is low but validation error is high because the model memorizes "
               "noise; I use regularization, cross-validation, early stopping and more data.",
               "I am not sure about that one."]
    for i, a in enumerate(answers):
        r = client.post(f"/api/interviews/{s['id']}/answers", headers=auth,
                        json={"question_id": q["id"], "client_turn_id": f"t{i}-xyz", "transcript": a})
        assert r.status_code == 200, r.text
        q = r.json()["next_question"]
    qs = client.get(f"/api/interviews/{s['id']}/questions", headers=auth).json()
    assert [x["sequence"] for x in qs] == [1, 2, 3, 4]
    assert qs[2]["question_type"] == "advanced" and qs[2]["difficulty"] == qs[1]["difficulty"] + 1
    assert qs[3]["question_type"] == "diagnostic" and qs[3]["difficulty"] == qs[2]["difficulty"] - 1
    assert all(x["selection_reason"] for x in qs)
    assert client.get(f"/api/interviews/{s['id']}/report", headers=auth).status_code == 404  # not finished

    assert client.post(f"/api/interviews/{s['id']}/end", headers=auth).json()["status"] == "completed"
    rep = client.get(f"/api/interviews/{s['id']}/report", headers=auth).json()
    assert rep["is_estimate"] and rep["demo"] and rep["questions_answered"] == 3
    assert rep["overall_score"] is not None and rep["recommendations"]
    evs = client.get(f"/api/interviews/{s['id']}/evaluations", headers=auth).json()
    assert len(evs) == 3 and all(e["is_estimate"] for e in evs)
    pdf = client.get(f"/api/interviews/{s['id']}/report.pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    dash = client.get("/api/analytics/dashboard", headers=auth).json()
    assert dash["total_interviews"] == 1 and dash["topic_performance"]
    prog = client.get("/api/analytics/progress", headers=auth).json()
    assert len(prog["series"]) == 1
    plan = client.get("/api/learning", headers=auth).json()
    assert plan and client.patch(f"/api/learning/{plan[0]['id']}", headers=auth,
                                 json={"status": "done"}).json()["status"] == "done"


def test_duplicate_and_stale_submissions(client: httpx.Client, auth):
    s = _create(client, auth, category="technical", job_role="Backend Dev")
    q = client.post(f"/api/interviews/{s['id']}/start", headers=auth, json={"consent_recording": True}).json()["question"]
    body = {"question_id": q["id"], "client_turn_id": "dup-turn-1", "transcript": "I build APIs with FastAPI and SQL."}
    a = client.post(f"/api/interviews/{s['id']}/answers", headers=auth, json=body).json()
    b = client.post(f"/api/interviews/{s['id']}/answers", headers=auth, json=body).json()
    assert a["answer_id"] == b["answer_id"] and a["next_question"]["id"] == b["next_question"]["id"]
    stale = client.post(f"/api/interviews/{s['id']}/answers", headers=auth,
                        json={**body, "client_turn_id": "another-turn"})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale_question"
    assert len(client.get(f"/api/interviews/{s['id']}/questions", headers=auth).json()) == 2


def test_concurrent_submissions_only_one_processed(server: str, auth):
    async def go():
        async with httpx.AsyncClient(base_url=server, timeout=30) as c:
            s = (await c.post("/api/interviews", headers=auth, json={"job_role": "Dev", "category": "dsa"})).json()
            q = (await c.post(f"/api/interviews/{s['id']}/start", headers=auth,
                              json={"consent_recording": True})).json()["question"]
            reqs = [c.post(f"/api/interviews/{s['id']}/answers", headers=auth,
                           json={"question_id": q["id"], "client_turn_id": f"race-{i}",
                                 "transcript": "I enjoy algorithms and data structures a lot."}) for i in range(5)]
            res = await asyncio.gather(*reqs)
            qs = (await c.get(f"/api/interviews/{s['id']}/questions", headers=auth)).json()
            return [r.status_code for r in res], qs
    codes, qs = asyncio.run(go())
    assert codes.count(200) == 1 and all(c == 409 for c in codes if c != 200)
    assert len(qs) == 2 and sum(1 for x in qs if x["answer"]) == 1


def test_pause_resume_and_authorization(client: httpx.Client, auth):
    s = _create(client, auth, category="behavioral", job_role="PM")
    q = client.post(f"/api/interviews/{s['id']}/start", headers=auth, json={"consent_recording": True}).json()["question"]
    assert client.post(f"/api/interviews/{s['id']}/pause", headers=auth).json()["status"] == "paused"
    r = client.post(f"/api/interviews/{s['id']}/answers", headers=auth,
                    json={"question_id": q["id"], "client_turn_id": "p-turn-1", "transcript": "hello there friend"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "paused"
    assert client.post(f"/api/interviews/{s['id']}/resume", headers=auth).json()["status"] == "in_progress"
    other = {"Authorization": register(client)["Authorization"]}
    for method, path in (("get", ""), ("get", "/questions"), ("post", "/end"), ("get", "/report"), ("delete", "")):
        assert getattr(client, method)(f"/api/interviews/{s['id']}{path}", headers=other).status_code == 404
    # someone else's resume cannot be attached
    r = client.post("/api/interviews", headers=other, json={"job_role": "x y", "resume_id": str(uuid.uuid4())})
    assert r.status_code == 404


def test_end_without_answers_is_abandoned(client: httpx.Client, auth):
    s = _create(client, auth)
    client.post(f"/api/interviews/{s['id']}/start", headers=auth, json={"consent_recording": True})
    assert client.post(f"/api/interviews/{s['id']}/end", headers=auth).json()["status"] == "abandoned"


def test_admin_requires_role(client: httpx.Client, auth):
    assert client.get("/api/admin/stats", headers=auth).status_code == 403


def test_rubric_and_config_public(client: httpx.Client):
    r = client.get("/api/interviews/rubric").json()
    assert set(r["dimensions"]) == {"correctness", "relevance", "depth", "reasoning", "clarity", "practical",
                                    "completeness"} and "estimates" in r["disclaimer"]
    c = client.get("/api/config").json()
    assert c["demo_mode"] is True and c["privacy"]["raw_audio_stored"] is False


# ---------------- database constraints ----------------
def test_database_constraints():
    async def go():
        conn = await asyncpg.connect(TEST_DB.replace("+asyncpg", ""))
        try:
            uid = uuid.uuid4()
            await conn.execute("INSERT INTO users (id,email,password_hash,full_name,role,is_active,token_version) "
                               "VALUES ($1,$2,'x','n','candidate',true,0)", uid, f"{uid}@x.com")
            with pytest.raises(asyncpg.UniqueViolationError):
                await conn.execute("INSERT INTO users (id,email,password_hash,full_name,role,is_active,token_version) "
                                   "VALUES ($1,$2,'x','n','candidate',true,0)", uuid.uuid4(), f"{uid}@x.com")
            with pytest.raises(asyncpg.CheckViolationError):
                await conn.execute("INSERT INTO users (id,email,password_hash,full_name,role,is_active,token_version) "
                                   "VALUES ($1,$2,'x','n','superuser',true,0)", uuid.uuid4(), "z@x.com")
            with pytest.raises(asyncpg.CheckViolationError):
                await conn.execute("INSERT INTO interview_configs (id,user_id,job_role,experience_level,category,"
                                   "difficulty_mode,start_difficulty,duration_minutes) VALUES ($1,$2,'r','junior',"
                                   "'technical','adaptive',9,15)", uuid.uuid4(), uid)
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await conn.execute("INSERT INTO resumes (id,user_id,filename,file_size,page_count,raw_text,"
                                   "structured_profile,parse_status,extraction_method) VALUES ($1,$2,'a.pdf',1,1,'',"
                                   "'{}','parsed','x')", uuid.uuid4(), uuid.uuid4())
            # cascade: deleting the user removes their rows
            cid = uuid.uuid4()
            await conn.execute("INSERT INTO interview_configs (id,user_id,job_role,experience_level,category,"
                               "difficulty_mode,start_difficulty,duration_minutes) VALUES ($1,$2,'r','junior',"
                               "'technical','adaptive',2,15)", cid, uid)
            await conn.execute("DELETE FROM users WHERE id=$1", uid)
            assert await conn.fetchval("SELECT count(*) FROM interview_configs WHERE id=$1", cid) == 0
        finally:
            await conn.close()
    asyncio.run(go())


# ---------------- WebSocket voice channel ----------------
def _ws_url(server: str, sid: str) -> str:
    return server.replace("http", "ws") + f"/ws/interviews/{sid}"


async def _recv_until(ws, types: set[str], limit: int = 30) -> list[dict]:
    got = []
    for _ in range(limit):
        m = json.loads(await asyncio.wait_for(ws.recv(), 15))
        got.append(m)
        if m["type"] in types:
            return got
    raise AssertionError(f"never received {types}: {[g['type'] for g in got]}")


def test_websocket_voice_turns(server: str, client: httpx.Client, auth):
    s = _create(client, auth, duration_minutes=10)
    token = auth["Authorization"].split()[1]

    async def go():
        async with websockets.connect(_ws_url(server, s["id"])) as ws:
            await ws.send(json.dumps({"type": "auth", "token": token}))
            ready = json.loads(await ws.recv())
            assert ready["type"] == "ready" and ready["demo"] is True and ready["tts"] == "browser"
            await ws.send(json.dumps({"type": "start", "consent": True}))
            msgs = await _recv_until(ws, {"interviewer"})
            q = msgs[-1]["question"]
            assert msgs[-1]["kind"] == "welcome" and msgs[-1]["tts"] == "browser"
            await ws.send(json.dumps({"type": "playback_done"}))
            assert (await _recv_until(ws, {"state"}))[-1]["state"] == "LISTENING"

            # voice answer: metadata + one binary WAV frame; demo mode uses the browser transcript
            wav = make_wav([(0.3, False), (2.0, True), (0.8, False), (1.5, True), (0.3, False)])
            await ws.send(json.dumps({"type": "answer_audio", "turn_id": "ws-turn-1", "question_id": q["id"],
                                      "client_transcript": "I am a backend developer, um, working with Python and SQL."}))
            await ws.send(wav)
            msgs = await _recv_until(ws, {"interviewer"})
            states = [m["state"] for m in msgs if m["type"] == "state"]
            assert states[:2] == ["TRANSCRIBING", "THINKING"] and "SPEAKING" in states
            tr = next(m for m in msgs if m["type"] == "transcript")
            assert "backend developer" in tr["text"] and "demo" in tr["source"]
            q2 = msgs[-1]["question"]

            # a second audio while busy / duplicate turn id is replayed, not re-processed
            await ws.send(json.dumps({"type": "answer_audio", "turn_id": "ws-turn-1", "question_id": q["id"]}))
            await ws.send(wav)
            m = await _recv_until(ws, {"interviewer", "error"})
            assert m[-1]["type"] == "interviewer" and m[-1]["question"]["id"] == q2["id"]

            # empty transcript -> recoverable no_speech error, back to LISTENING
            await ws.send(json.dumps({"type": "answer_audio", "turn_id": "ws-turn-2", "question_id": q2["id"],
                                      "client_transcript": ""}))
            await ws.send(wav)
            m = await _recv_until(ws, {"error"})
            assert m[-1]["code"] == "no_speech" and m[-1]["recoverable"]
            assert (await _recv_until(ws, {"state"}))[-1]["state"] == "LISTENING"

            # invalid audio
            await ws.send(json.dumps({"type": "answer_audio", "turn_id": "ws-turn-3", "question_id": q2["id"],
                                      "client_transcript": "x"}))
            await ws.send(b"garbage-not-wav" * 10)
            assert (await _recv_until(ws, {"error"}))[-1]["code"] == "bad_audio"
            assert (await _recv_until(ws, {"state"}))[-1]["state"] == "LISTENING"  # turn reopened

            await ws.send(json.dumps({"type": "pause"}))
            assert (await _recv_until(ws, {"state"}))[-1]["state"] == "PAUSED"
            await ws.send(json.dumps({"type": "resume"}))
            assert (await _recv_until(ws, {"state"}))[-1]["state"] == "LISTENING"
            await ws.send(json.dumps({"type": "answer_text", "turn_id": "ws-turn-4", "question_id": q2["id"],
                                      "text": "Overfitting means the model memorises noise and fails on validation data."}))
            await _recv_until(ws, {"interviewer"})
            await ws.send(json.dumps({"type": "end"}))
            done = await _recv_until(ws, {"completed"})
            assert done[-1]["report_ready"] is True

        # speech analytics were stored for the voice answer
        qs = client.get(f"/api/interviews/{s['id']}/questions", headers=auth).json()
        sp = qs[0]["answer"]["speech"]
        assert sp["pause_count"] == 1 and sp["filler_count"] == 1 and sp["words_per_minute"]

    asyncio.run(go())


def test_websocket_rejects_bad_auth_and_foreign_session(server: str, client: httpx.Client, auth):
    s = _create(client, auth)
    other = register(client)["Authorization"].split()[1]

    async def go():
        async with websockets.connect(_ws_url(server, s["id"])) as ws:
            await ws.send(json.dumps({"type": "auth", "token": "bad"}))
            with pytest.raises(websockets.ConnectionClosed) as e:
                await ws.recv()
            assert e.value.rcvd.code == 4401
        async with websockets.connect(_ws_url(server, s["id"])) as ws:
            await ws.send(json.dumps({"type": "auth", "token": other}))
            with pytest.raises(websockets.ConnectionClosed) as e:
                await ws.recv()
            assert e.value.rcvd.code == 4404
        with pytest.raises(websockets.InvalidStatus):
            async with websockets.connect(_ws_url(server, s["id"]), origin="http://evil.example"):
                pass

    asyncio.run(go())


def test_websocket_reconnect_resumes_turn(server: str, client: httpx.Client, auth):
    s = _create(client, auth)
    token = auth["Authorization"].split()[1]

    async def go():
        async with websockets.connect(_ws_url(server, s["id"])) as ws:
            await ws.send(json.dumps({"type": "auth", "token": token}))
            await ws.recv()
            await ws.send(json.dumps({"type": "start", "consent": True}))
            q = (await _recv_until(ws, {"interviewer"}))[-1]["question"]
        # connection dropped while the interviewer was speaking; reconnect
        async with websockets.connect(_ws_url(server, s["id"])) as ws:
            await ws.send(json.dumps({"type": "auth", "token": token}))
            ready = json.loads(await ws.recv())
            assert ready["current_question"]["id"] == q["id"] and ready["session"]["voice_state"] == "LISTENING"

    asyncio.run(go())
