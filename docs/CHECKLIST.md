# Implementation checklist

Legend: ✅ built and covered by automated tests · 🟢 built and verified manually in a browser · 🟡 built, not verifiable
in the development environment · ⬜ not built (pending)

## Verified

| Area | Status | Evidence |
|---|---|---|
| Registration, login, JWT access/refresh, logout-everywhere | ✅ | `test_register_login_me`, `test_refresh_and_logout_all` |
| Password reset (dev link; single-use, expiring, no email enumeration) | ✅ | `test_password_reset_flow` |
| Rate limiting | ✅ | `test_rate_limit_on_login` |
| Profile update, retention setting, account deletion (cascade) | ✅ | `test_profile_update_and_account_deletion` |
| Data isolation between users (REST + WebSocket) | ✅ | `test_resume_upload_and_isolation`, `test_pause_resume_and_authorization`, `test_websocket_rejects_bad_auth_and_foreign_session` |
| Resume upload validation (type, magic bytes, size, scanned PDFs) | ✅ | `test_resume_upload_validation`, `TestResume` |
| Resume extraction (skills, experience, projects, education); LLM hallucinated skills dropped | ✅ | `TestResume` |
| Personalised resume questions | ✅ | `test_resume_upload_and_isolation` |
| Interview configuration (7 categories, levels, adaptive/fixed, duration, resume, language) | ✅ | `test_interview_full_flow_and_report` |
| Difficulty controller (strong / partial / weak / repeated weakness / limits / fixed mode) | ✅ | `TestDifficulty` (10 tests) |
| LangGraph workflow (answer → evaluate → decide → generate; conclude on time) | ✅ | `test_graph_answer_path_with_fake_llm`, `test_graph_concludes_when_time_is_up` |
| Question repetition guard and bank fallback on AI failure | ✅ | `TestQuestions` |
| Evaluation with evidence verification; fallback when the AI is down | ✅ | `TestEvaluation` |
| Duplicate, stale and concurrent submissions | ✅ | `test_duplicate_and_stale_submissions`, `test_concurrent_submissions_only_one_processed` |
| Pause / resume / end / abandoned | ✅ | `test_pause_resume_and_authorization`, `test_end_without_answers_is_abandoned` |
| WebSocket voice turns, state transitions, bad audio, no speech, replay | ✅ | `test_websocket_voice_turns` |
| Reconnect mid-turn resumes the current question | ✅ | `test_websocket_reconnect_resumes_turn` |
| Speech analytics (pauses, segments, fillers, repeats, WPM, quality flags) | ✅ | `TestSpeech`, WebSocket test |
| Report, PDF export, dashboard, progress, learning plan | ✅ | `test_interview_full_flow_and_report` |
| Database constraints and cascades | ✅ | `test_database_constraints` |
| Frontend: WAV encoding, token refresh, error handling, components | ✅ | `frontend/src/test` (13 tests) |
| Full browser flow (register → interview → report → all pages), no console errors | ✅ | `e2e/test_e2e_text_flow.py` |
| Browser mic capture → WAV → WebSocket → server decode → recovery | ✅ | `e2e/test_e2e_voice_capture.py` (fake mic) |
| Dark and light themes, responsive layout | 🟢 | screenshots |

## Not verifiable here (needs your environment)

| Area | Status | How to check |
|---|---|---|
| Real Groq calls (LLM JSON output, Whisper, Orpheus TTS) | 🟡 | Add `GROQ_API_KEY`, run one interview. Adapters follow Groq's OpenAI-compatible API; model names are configurable. |
| Real-voice transcription quality and VAD tuning on your microphone | 🟡 | Try an interview; tweak `silenceMs` in `frontend/src/audio/recorder.ts` if it cuts you off. |
| Docker images and compose | 🟡 | `docker compose up --build` |
| Safari / Firefox mic behaviour | 🟡 | Tested only in headless Chrome. |

## Pending / possible next steps

| Item | Notes |
|---|---|
| ⬜ Email delivery for password reset | `password_reset_request` logs a dev link; plug in an email provider. |
| ⬜ True streaming STT (partial transcripts while speaking) | Current design is turn-based, honestly labelled. |
| ⬜ Other provider adapters (OpenAI, Gemini, local faster-whisper / Ollama / Piper) | One file each implementing `app/providers/base.py`. |
| ⬜ pgvector semantic retrieval | Docker image includes pgvector; not needed yet (topic bank + resume facts are small). |
| ⬜ OCR for scanned resumes | Currently rejected with a clear message. |
| ⬜ Background job queue for report generation | Reports build inline (2–5 s); move to a worker if load grows. |
