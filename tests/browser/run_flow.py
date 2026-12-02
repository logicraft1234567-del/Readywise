import sys, json, time, urllib.request
from playwright.sync_api import sync_playwright
BASE = "http://127.0.0.1:8765"
def log(): return json.load(urllib.request.urlopen(BASE + "/__log"))
def main(label="flow", allow_int=False, secs=60):
    errs = []; fails = []; con = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--use-file-for-fake-audio-capture=" + __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "fakemic.wav") + "", "--autoplay-policy=no-user-gesture-required"])
        ctx = b.new_context(permissions=["camera", "microphone"], viewport={"width": 1280, "height": 800}); pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)[:300])); pg.on("console", lambda m: con.append(m.type + ": " + m.text[:200]) if m.type in ("error", "warning") else None)
        pg.on("requestfailed", lambda r: fails.append(r.url[:120]))
        pg.goto(BASE + "/room/1/"); pg.wait_for_timeout(1500)
        print("page loaded; title:", pg.title(), "| setup visible:", pg.is_visible("#setup"))
        pg.click("text=Check camera and microphone"); pg.wait_for_timeout(2500)
        print("cam row:", pg.inner_text("#chk-cam").strip(), "| mic row:", pg.inner_text("#chk-mic").strip())
        if allow_int: pg.check("#allowint")
        pg.click("#go"); t0 = time.time(); seen = []
        while time.time() - t0 < secs:
            pg.wait_for_timeout(1000)
            st = pg.inner_text("#state").strip() if pg.is_visible("#state") else ""
            if not seen or seen[-1] != st: seen.append(st); print(f"{time.time()-t0:5.1f}s state: {st}")
            if "landed" in (pg.content() or "")[:400] or pg.url.endswith("/report/1/"): print("navigated to report"); break
        L = log(); paths = [x["path"] for x in L]
        print("requests:", {k: paths.count(k) for k in sorted(set(paths))})
        print("stt audio sizes:", [x["bytes"] for x in L if x["path"].endswith("/stt/")])
        print("answers sent to /turn/:", [x["json"].get("answer") for x in L if x["path"].endswith("/turn/") and "json" in x])
        print("page errors:", errs); print("console:", [c for c in con if "Failed to load resource" not in c][:8]); print("failed requests:", fails[:6])
        print("final url:", pg.url); b.close()
if __name__ == "__main__": main(secs=int(sys.argv[1]) if len(sys.argv) > 1 else 60)
