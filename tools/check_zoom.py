"""
Zoom check (2D): wheel zoom reaches the new close-up limit, stays clamped, and is not stuck at the start. HEADED.
Usage: python tools/check_zoom.py   -> screenshot in tools/
"""
import pathlib, threading, functools, http.server
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
OUT = pathlib.Path(__file__).resolve().parent
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8775), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()

bad = 0
def check(label, cond):
    global bad
    print(("OK   " if cond else "FAIL ") + label); bad += (not cond)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False)
    p = b.new_page(viewport={"width": 1280, "height": 800})
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto("http://localhost:8775/index.html", wait_until="load")
    for _ in range(5):   # 本機 http.server 偶爾 reset konva.js，沒載入就重新整理
        if p.evaluate("typeof Konva") == "object": break
        print("Konva not loaded, reloading..."); p.reload(wait_until="load")
    p.wait_for_timeout(800)
    p.mouse.move(640, 400)
    sc = lambda: p.evaluate("[space.scale().x, space.scale().y]")

    s0 = sc()
    check(f"start scale {s0} (y negative = stage y flip)", s0[0] == 6 and s0[1] == -6)
    p.mouse.wheel(0, -100); p.wait_for_timeout(100)
    s1 = sc(); check(f"first wheel-in zooms in (not stuck): {s0[0]} -> {s1[0]:.2f}", s1[0] > s0[0] and s1[1] == -s1[0])
    for _ in range(40): p.mouse.wheel(0, -100); p.wait_for_timeout(15)
    p.wait_for_timeout(200)
    s2 = sc(); check(f"zoom-in clamps at 40: {s2[0]}", s2[0] == 40 and s2[1] == -40)
    p.screenshot(path=str(OUT / "2026-11-29_zoom_in.png"))
    for _ in range(80): p.mouse.wheel(0, 100); p.wait_for_timeout(15)
    p.wait_for_timeout(200)
    s3 = sc(); check(f"zoom-out clamps at 1.5: {s3[0]}", abs(s3[0] - 1.5) < 1e-9 and abs(s3[1] + 1.5) < 1e-9)
    p.mouse.wheel(0, -100); p.wait_for_timeout(100)
    check("zoom works again after hitting the minimum", sc()[0] > 1.5)
    # the craft follows the camera at any zoom (centred)
    off = p.evaluate("[craft.x() - field.offsetX(), craft.y() - field.offsetY()]")
    check(f"craft still centred on the camera {off}", off == [0, 0] or all(abs(v) < 1e-6 for v in off))

    print(f"\n{'ALL OK' if not bad else str(bad) + ' FAILED'}   errors: {errs if errs else 'none'}")
    b.close()
srv.shutdown()
