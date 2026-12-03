"""Mock ReadyWise backend for front-end testing: serves the real static files and the rendered room page, and answers the room's endpoints with scripted data.
It records every request so a test can assert what the browser actually sent (audio size, answer text, etc.)."""
import http.server, socketserver, json, io, wave, math, struct, os, sys, threading, mimetypes, re, time
sys.path.insert(0, os.path.dirname(__file__))
import render_room
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "core", "static")
LOG = []; LOCK = threading.Lock()
PANEL = [{"id": 1, "name": "Tom", "position": "CEO", "image": "/static/img/i01.png", "gender": "m", "pitch": 1, "rate": 1},
         {"id": 2, "name": "Sarah", "position": "HR Manager", "image": "/static/img/i02.png", "gender": "f", "pitch": 1, "rate": 1}]
Q = ["Welcome. Tell me about the project you are proudest of.", "What was the hardest trade-off you made there?", "Thank you. That is all the time we have. Goodbye."]
STATE = {"turn": 0, "tts_fail": False, "stt_text": "I built a payments service and the hardest trade off was latency against consistency.", "turn_fail_once": False}

def wav_bytes(sec=1.0, sr=24000):
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 220 * i / sr) * (0.5 + 0.5 * math.sin(2 * math.pi * 3 * i / sr)))) for i in range(int(sr * sec)))); w.close(); return b.getvalue()

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/room/1/": return self._send(200, render_room.build(PANEL, 0).encode(), "text/html; charset=utf-8")
        if p == "/__log": return self._send(200, LOG)
        if p == "/__live": STATE["live"] = True; return self._send(200, {"ok": 1})
        if p.startswith("/__finish_fail"): STATE["finish_fail"] = int(self.path.split("n=")[1]) if "n=" in self.path else 9; return self._send(200, {"ok": 1})
        if p == "/__std": STATE["live"] = False; STATE["turn"] = 0; del LOG[:]; return self._send(200, {"ok": 1})
        if p.startswith("/static/"):
            f = os.path.join(STATIC, p[len("/static/"):])
            if os.path.isfile(f):
                ct = mimetypes.guess_type(f)[0] or "application/octet-stream"
                if f.endswith(".js"): ct = "text/javascript"
                return self._send(200, open(f, "rb").read(), ct)
        if p == "/room/1/job/": return self._send(200, {"state": "done", "url": "/report/1/"})
        if p in ("/report/1/", "/w/1/"): return self._send(200, b"<html><body id='landed'>REPORT</body></html>", "text/html")
        self._send(404, b"nf", "text/plain")
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n); p = self.path.split("?")[0]
        rec = {"path": p, "bytes": len(body), "t": time.time()}
        try:
            if "json" in (self.headers.get("Content-Type") or ""): rec["json"] = json.loads(body or b"{}")
        except Exception: pass
        with LOCK: LOG.append(rec)
        if p == "/room/1/stt/":
            if len(body) < 1500: return self._send(200, {"text": "", "heard": False, "reason": "empty"})
            return self._send(200, {"text": STATE["stt_text"], "heard": True, "reliable": True, "confidence": .9})
        if p == "/room/1/turn/":
            with LOCK: i = STATE["turn"]; STATE["turn"] += 1
            end = i >= len(Q) - 1; i = min(i, len(Q) - 1)
            return self._send(200, {"speaker": PANEL[i % 2], "text": Q[i], "end": end, "reason": "finished" if end else "", "intro": False, "limit": 0, "stage": None, "turn_id": 100 + i, "n": i + 1, "challenge": None})
        if p == "/room/1/tts/":
            if STATE["tts_fail"]: return self._send(500, {"error": "tts down"})
            return self._send(200, wav_bytes(1.2), "audio/wav", {"X-Parts": "1", "Access-Control-Expose-Headers": "X-Parts"})
        if p == "/room/1/finish/":
            with LOCK:
                if STATE.get("finish_fail", 0) > 0: STATE["finish_fail"] -= 1; return self._send(500, {"error": "The server could not finish the interview."})
            return self._send(200, {"url": "/report/1/", "job": None})
        if p in ("/room/1/env/",): return self._send(200, {"ok": True})
        if p == "/room/1/recording/": return self._send(200, {"ok": True})
        if p == "/room/1/live/token/":
            if not STATE.get("live"): return self._send(400, {"error": "Live voice is not set up on this server."})
            vs = [dict(PANEL[0], voice="Puck", token="tok1"), dict(PANEL[1], voice="Kore", token="tok2")]
            return self._send(200, {"voices": vs, "token": "tok1", "model": "gemini-live-test", "lead": vs[0], "voice": "Puck", "limit_s": 900, "opening": "Begin the interview now."})
        if p == "/room/1/live/facts/": return self._send(200, {"text": ""})
        if p == "/room/1/live/stage/": return self._send(200, {"staged": False})
        if p == "/room/1/live/challenge/": return self._send(200, {"challenge": None, "final": True})
        if p == "/room/1/live/turns/": return self._send(200, {"ok": True, "saved": len((rec.get("json") or {}).get("turns", []))})
        self._send(404, {"error": "nf"})
class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True; allow_reuse_address = True
if __name__ == "__main__":
    S(("127.0.0.1", 8765), H).serve_forever()
