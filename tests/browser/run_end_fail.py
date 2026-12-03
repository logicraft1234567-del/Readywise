"""When the evaluation/finish keeps failing, ending the interview must never put the candidate back in the finished room or loop:
the ending screen explains, offers Try again / Open my report / Back, and Try again completes once the server recovers. Run with mock_server.py."""
import sys, os, time, urllib.request
from playwright.sync_api import sync_playwright
BASE = "http://127.0.0.1:8765"
def main():
    urllib.request.urlopen(BASE + "/__std"); urllib.request.urlopen(BASE + "/__finish_fail?n=99"); errs = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--use-file-for-fake-audio-capture=" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakemic.wav")])
        ctx = b.new_context(permissions=["camera", "microphone"], viewport={"width": 1280, "height": 800}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        pg.goto(BASE + "/room/1/"); pg.wait_for_selector("#rw-start", timeout=8000); pg.click("#rw-start")
        for _ in range(60):
            pg.wait_for_timeout(300)
            if pg.is_visible("#rw-skip") and pg.is_enabled("#rw-skip"): pg.click("#rw-skip")
            elif pg.is_visible("#rw-next2") and pg.is_enabled("#rw-next2"): pg.click("#rw-next2")
            elif pg.is_visible("#rw-next3"): pg.click("#rw-next3")
            elif pg.is_visible("#rw-enter") and pg.is_enabled("#rw-enter"): pg.click("#rw-enter"); break
        pg.wait_for_selector("#state", timeout=15000); pg.wait_for_timeout(7000)
        pg.evaluate("endByUser()"); t0 = time.time()
        pg.wait_for_selector("#rm-end.err", timeout=40000); took = time.time() - t0
        txt = pg.inner_text("#rm-end-tx"); btns = pg.locator("#rm-end .rm-end-act .btn").count(); rep = pg.get_attribute("#rm-end-rep", "href")
        ctl_disabled = pg.evaluate("[...document.querySelectorAll('.rm-ctl .rm-btn')].every(b=>b.disabled)")
        fin_posts = len([1 for x in __import__('json').load(urllib.request.urlopen(BASE + '/__log')) if x['path'].endswith('/finish/')])
        print(f"error screen after {took:.1f}s | text: {txt[:90]!r} | buttons={btns} | report link={rep} | room controls still locked={ctl_disabled} | finish attempts={fin_posts}")
        urllib.request.urlopen(BASE + "/__finish_fail?n=0"); pg.click("#rm-end-retry")
        try: pg.wait_for_url("**/report/1/", timeout=20000); landed = True
        except Exception: landed = False
        print("Try again reached the report:", landed, "| errors:", errs)
        ok = btns == 3 and rep == "/report/1/" and ctl_disabled and fin_posts == 3 and landed
        print("PASS" if ok else "FAIL"); b.close(); sys.exit(0 if ok else 1)
if __name__ == "__main__": main()
