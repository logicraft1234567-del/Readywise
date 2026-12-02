import sys, json, time, base64, math, struct, re, urllib.request
from playwright.sync_api import sync_playwright
BASE = "http://127.0.0.1:8765"
def log(): return json.load(urllib.request.urlopen(BASE + "/__log"))
def tone(sec=1.6, sr=24000):
    return base64.b64encode(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 200 * i / sr))) for i in range(int(sr * sec)))).decode()
def main(secs=45):
    urllib.request.urlopen(BASE + "/__live"); frames = {"audio": 0, "audio_bytes": 0, "text": [], "video": 0, "setups": 0}; errs = []; con = []; sent = {"n": 0}
    def handler(ws):
        def send(o): ws.send(json.dumps(o))
        def on_msg(m):
            try: d = json.loads(m)
            except Exception: return
            if "setup" in d: frames["setups"] += 1; send({"setupComplete": {}}); return
            ri = d.get("realtimeInput") or {}
            if "audio" in ri: frames["audio"] += 1; frames["audio_bytes"] += len(base64.b64decode(ri["audio"]["data"])); return
            if "video" in ri: frames["video"] += 1; return
            if "text" in ri:
                frames["text"].append(ri["text"][:60])
                if sent["n"] < 3:
                    sent["n"] += 1
                    send({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": tone()}}]}, "outputTranscription": {"text": "Hello, I am Tom. Tell me about your project."}}})
                    send({"serverContent": {"turnComplete": True}})
        ws.on_message(on_msg)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--use-file-for-fake-audio-capture=" + __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "fakemic.wav") + "", "--autoplay-policy=no-user-gesture-required"])
        ctx = b.new_context(permissions=["camera", "microphone"], viewport={"width": 1280, "height": 800}); pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)[:300])); pg.on("console", lambda m: con.append(m.type + ": " + m.text[:200]) if m.type in ("error", "warning") else None)
        pg.route_web_socket(re.compile(r"wss://generativelanguage\.googleapis\.com/.*"), handler)
        pg.goto(BASE + "/room/1/"); pg.wait_for_timeout(1200)
        pg.click("text=Check camera and microphone"); pg.wait_for_timeout(2000); pg.check("#liveconsent"); pg.click("#go"); t0 = time.time(); seen = []
        while time.time() - t0 < secs:
            pg.wait_for_timeout(1000); st = pg.inner_text("#state").strip() if pg.is_visible("#state") else ""
            if not seen or seen[-1] != st: seen.append(st); print(f"{time.time()-t0:5.1f}s state: {st}")
        print("live active:", pg.evaluate("typeof Live!=='undefined' && Live.active"), "| body.live-on:", pg.evaluate("document.body.classList.contains('live-on')"))
        print("ws frames:", frames); L = log(); paths = [x["path"] for x in L]; print("http:", {k: paths.count(k) for k in sorted(set(paths))})
        print("saved turns:", [t for x in L if x["path"].endswith("/live/turns/") for t in x.get("json", {}).get("turns", [])][:4])
        print("page errors:", errs); print("console:", [c for c in con if "Failed to load resource" not in c][:6]); b.close()
if __name__ == "__main__": main(int(sys.argv[1]) if len(sys.argv) > 1 else 45)
