import asyncio, os, uuid
from playwright.async_api import async_playwright
BASE=os.environ.get("E2E_BASE", "http://localhost:5173")
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream","--autoplay-policy=no-user-gesture-required"])
        ctx = await b.new_context(viewport={"width":1440,"height":900}, permissions=["microphone"])
        page = await ctx.new_page(); errs=[]; page.on("pageerror", lambda e: errs.append(str(e)))
        ws_frames=[]; page.on("websocket", lambda ws: ws.on("framesent", lambda f: ws_frames.append(type(f).__name__ if not isinstance(f,str) else f[:60])))
        await page.goto(BASE+"/register"); await page.fill("#name","Voice Tester"); await page.fill("#email",f"v{uuid.uuid4().hex[:6]}@example.com"); await page.fill("#pw","secret123")
        await page.click("button[type=submit]"); await page.wait_for_url("**/dashboard")
        await page.goto(BASE+"/interviews/new"); await page.fill("#role","Backend Developer"); await page.click("text=Continue to interview"); await page.wait_for_url("**/live")
        await page.click("text=Test mic"); await page.wait_for_timeout(1500)
        await page.check("input[type=checkbox]"); await page.click("text=Start interview")
        await page.wait_for_selector("text=Question 1", timeout=15000)
        if await page.locator("text=Skip").count(): await page.click("text=Skip")
        await page.wait_for_selector("text=Recording", timeout=10000); await page.wait_for_timeout(2500)
        await page.screenshot(path="voice-listening.png")
        await page.click("button:has-text('Done')")
        await page.wait_for_timeout(4000)
        body = await page.inner_text("body")
        assert "couldn't hear" in body or "didn't catch" in body, "expected the no-speech recovery message"
        assert any(not str(f).startswith("{") for f in ws_frames), "no binary WAV frame was sent"
        assert not errs, errs
        print("PASS: voice capture path"); await b.close()
asyncio.run(main())
