"""The panel must be ready BEFORE Enter: with a slow live connection, Enter stays disabled until every interviewer is connected,
no new connection is opened after Enter, and the first interviewer speaks right after the countdown. Run the mock first: python mock_server.py"""
import sys, json, time, base64, math, struct, re, os, threading, urllib.request
from playwright.sync_api import sync_playwright
BASE = "http://127.0.0.1:8765"; DELAY = 2.5
def tone(sec=1.0, sr=24000): return base64.b64encode(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 200 * i / sr))) for i in range(int(sr * sec)))).decode()
def main():
    urllib.request.urlopen(BASE + "/__live"); ev = {"setup": [], "text": [], "click": None}; errs = []; pend = []   # delayed replies are sent from the test thread (the sync Playwright API is not thread-safe)
    def handler(ws):
        def send(o): ws.send(json.dumps(o))
        def on_msg(m):
            try: d = json.loads(m)
            except Exception: return
            if "setup" in d:
                ev["setup"].append(time.time()); pend.append((time.time() + DELAY, send)); return
            ri = d.get("realtimeInput") or {}
            if "text" in ri:
                ev["text"].append(time.time())
                send({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": tone()}}]}, "outputTranscription": {"text": "Hello, I am Tom."}}}); send({"serverContent": {"turnComplete": True}})
        ws.on_message(on_msg)
    def wt(ms):
        end = time.time() + ms / 1000
        while time.time() < end:
            for d in [x for x in pend if x[0] <= time.time()]: pend.remove(d); d[1]({"setupComplete": {}})
            pg.wait_for_timeout(50)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--use-file-for-fake-audio-capture=" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakemic.wav")])
        ctx = b.new_context(permissions=["camera", "microphone"], viewport={"width": 1280, "height": 800}); pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        pg.route_web_socket(re.compile(r"wss://generativelanguage\.googleapis\.com/.*"), handler)
        pg.goto(BASE + "/room/1/"); pg.wait_for_selector("#rw-start", timeout=8000); pg.click("#rw-start")
        for _ in range(60):   # step 1 -> 2 -> 3 -> 4 whatever the face scan does
            wt(300)
            if pg.is_visible("#rw-skip") and pg.is_enabled("#rw-skip"): pg.click("#rw-skip")
            elif pg.is_visible("#rw-next2") and pg.is_enabled("#rw-next2"): pg.click("#rw-next2")
            elif pg.is_visible("#rw-next3"):
                pg.evaluate("(()=>{const c=document.getElementById('liveconsent'); if(!c.checked){c.checked=true; c.dispatchEvent(new Event('change',{bubbles:true}))}})()")
                pg.click("#rw-next3")
            elif pg.is_visible("#rw-enter"): break
        t_step4 = time.time(); wt(500)
        dis_early = pg.is_disabled("#rw-enter"); waiting = pg.locator("#rw-av .rw-av.wait").count()
        for _ in range(300):
            if not pg.is_disabled("#rw-enter"): break
            wt(100)
        t_ready = time.time()
        present = pg.locator("#rw-av .rw-av.present").count(); setups_before = len(ev["setup"])
        print(f"step4 reached; Enter disabled early={dis_early}, avatars waiting={waiting}; became ready after {t_ready - t_step4:.1f}s with {present} present, setups={setups_before}")
        ev["click"] = time.time(); pg.click("#rw-enter"); wt(400)
        tiles = pg.evaluate("document.querySelectorAll('#stage .tile, #stage [data-iv], .stage-tile, .rm-tile').length")
        for _ in range(100):
            if ev["text"]: break
            wt(100)
        lat = (ev["text"][0] - ev["click"]) if ev["text"] else None
        print("setups after Enter:", len(ev["setup"]) - setups_before, "| first opening message after click:", None if lat is None else round(lat, 1), "s | stage tiles at +0.4s:", tiles)
        wt(2500); print("Live.active:", pg.evaluate("typeof Live!=='undefined' && Live.active"), "| errors:", errs)
        ok = dis_early and waiting >= 1 and present >= 2 and len(ev["setup"]) - setups_before == 0 and lat is not None and lat < 6
        print("PASS" if ok else "FAIL"); b.close(); sys.exit(0 if ok else 1)
if __name__ == "__main__": main()
