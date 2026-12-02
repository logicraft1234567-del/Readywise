import json, time, urllib.request
from playwright.sync_api import sync_playwright
BASE = "http://127.0.0.1:8765"; urllib.request.urlopen(BASE + "/__std")
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--use-file-for-fake-audio-capture=" + __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "fakemic.wav") + "", "--autoplay-policy=no-user-gesture-required"])
    ctx = b.new_context(permissions=["camera", "microphone"]); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto(BASE + "/room/1/"); pg.wait_for_timeout(1000); pg.click("text=Check camera and microphone"); pg.wait_for_timeout(1800); pg.click("#go")
    pg.wait_for_function("document.getElementById('state').textContent.includes('is speaking')", timeout=20000)
    pg.wait_for_timeout(300)
    before = pg.evaluate("({phase, playing: !!(speechAudio && !speechAudio.paused && !speechAudio.ended), token, interrupted})")
    pg.click("#stopbtn"); pg.wait_for_timeout(250)
    after = pg.evaluate("({phase, playing: !!(speechAudio && !speechAudio.paused && !speechAudio.ended), token, interrupted})")
    pg.wait_for_timeout(1800)
    later = pg.evaluate("({phase, playing: !!(speechAudio && !speechAudio.paused && !speechAudio.ended), state: document.getElementById('state').textContent})")
    print("before Interrupt:", before); print("right after Interrupt:", after); print("1.8 s later:", later); print("errors:", errs); b.close()
