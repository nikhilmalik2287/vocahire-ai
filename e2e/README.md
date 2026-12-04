# Browser end-to-end tests (Playwright)

Run with the backend in demo mode and the Vite dev server up:

```bash
pip install playwright && python -m playwright install chromium
python e2e/test_e2e_text_flow.py      # register → configure → typed interview → report → all pages (screenshots in e2e/screenshots)
python e2e/test_e2e_voice_capture.py  # fake microphone → WAV capture → WebSocket → server decode → "no speech" recovery
```

`E2E_BASE` overrides the URL (default `http://localhost:5173`). Both scripts fail on any page or console error.
