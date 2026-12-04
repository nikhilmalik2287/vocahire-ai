import asyncio, os, uuid, sys
from playwright.async_api import async_playwright
BASE=os.environ.get("E2E_BASE", "http://localhost:5173"); import os; OUT=os.path.join(os.path.dirname(__file__), "screenshots"); os.makedirs(OUT, exist_ok=True)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream"])
        ctx = await b.new_context(viewport={"width":1440,"height":900}, permissions=["microphone"])
        page = await ctx.new_page()
        errs=[]; page.on("pageerror", lambda e: errs.append(str(e))); page.on("console", lambda m: m.type=="error" and errs.append(m.text))
        await page.goto(BASE); await page.screenshot(path=f"{OUT}/01-landing.png")
        await page.goto(BASE+"/register")
        await page.fill("#name","Harshita Dalal"); await page.fill("#email",f"h{uuid.uuid4().hex[:6]}@example.com"); await page.fill("#pw","secret123")
        await page.click("button[type=submit]"); await page.wait_for_url("**/dashboard"); await page.wait_for_timeout(800)
        await page.screenshot(path=f"{OUT}/02-dashboard-empty.png")
        await page.goto(BASE+"/interviews/new"); await page.fill("#role","Machine Learning Engineer")
        await page.get_by_role("radio", name="AI / ML").click()
        await page.click("text=Continue to interview"); await page.wait_for_url("**/live")
        await page.wait_for_timeout(1200); await page.screenshot(path=f"{OUT}/03-prestart.png")
        await page.get_by_role("button", name="Type answers").click()
        await page.check("input[type=checkbox]"); await page.click("text=Start interview")
        await page.wait_for_selector("text=Question 1", timeout=15000)
        answers=["I am a PhD researcher building graph neural networks in PyTorch for fraud detection.",
                 "Overfitting is when training error is low but validation error is high because the model memorises noise. I use regularization, cross-validation and early stopping.",
                 "I would check the gap, then add regularization, more data and early stopping, for example with dropout in my GNN."]
        for i,a in enumerate(answers):
            await page.click("text=Skip", timeout=5000) if await page.locator("text=Skip").count() else None
            await page.wait_for_function("document.querySelector('textarea') && !document.querySelector('textarea').disabled", timeout=15000)
            await page.fill("textarea", a); await page.click("text=Send answer")
            await page.wait_for_selector(f"text=Question {i+2}", timeout=20000)
            if i==1: await page.screenshot(path=f"{OUT}/04-live.png")
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await page.get_by_role("button", name="End interview").click()
        await page.wait_for_url("**/report", timeout=20000); await page.wait_for_selector("text=Summary", timeout=15000)
        await page.wait_for_timeout(1200); await page.screenshot(path=f"{OUT}/05-report.png", full_page=True)
        await page.click("text=Transcript & feedback"); await page.wait_for_timeout(800); await page.screenshot(path=f"{OUT}/06-transcript.png")
        await page.goto(BASE+"/dashboard"); await page.wait_for_timeout(1500); await page.screenshot(path=f"{OUT}/07-dashboard.png", full_page=True)
        for path,name in [("/resumes","08-resumes"),("/analytics","09-analytics"),("/learning","10-learning"),("/settings","11-settings")]:
            await page.goto(BASE+path); await page.wait_for_timeout(1000); await page.screenshot(path=f"{OUT}/{name}.png")
        await page.evaluate("document.documentElement.classList.remove('dark')"); await page.goto(BASE+"/dashboard"); await page.evaluate("localStorage.setItem('theme','light')")
        await page.reload(); await page.wait_for_timeout(1200); await page.screenshot(path=f"{OUT}/12-dashboard-light.png")
        bad = [e for e in errs if "favicon" not in e]
        assert not bad, f"page/console errors: {bad[:8]}"
        print("PASS: text interview flow")
        await b.close()
asyncio.run(main())
