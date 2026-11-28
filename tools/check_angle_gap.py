"""
Unit check for runway.check angle handling (abs + wrap) on the 'sample' route. HEADED, local server.
Calls runway.check with a fake craft placed exactly on the checkpoint, varying fac / vag / spd.
Usage: python tools/check_angle_gap.py
"""
import sys, time, pathlib, threading, functools, http.server
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8770), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()

# (checkpoint index, craft fac, craft vag, craft spd, expected)  — sample route, err=1
# cp1: ord1 fac 90 | cp2: ord2 vag 60 | cp3: ord2 stl1 (stop) | cp4: ord3 fac 90 vag 30 | cp5: ord3 fac -90 stop
CASES = [
    (1,  90, 0, 0, True), (1,  100, 0, 0, True), (1, 80, 0, 0, True),
    (1, 105, 0, 0, False), (1,  79, 0, 0, False),
    (1, 180, 0, 0, False),   # 舊版會誤判通過（差值為負）
    (1, 450, 0, 0, True),    # 90 + 360
    (1, -270, 0, 0, True),   # 90 - 360
    (1, 800, 0, 0, True),    # 800 - 720 = 80 → 差 10°，剛好通過
    (2, 0,  60, 5, True), (2, 0, 70, 5, True), (2, 0, 71, 5, False),
    (2, 0, 420, 5, True), (2, 0, -300, 5, True), (2, 0, 0, 5, False),
    (3, 0, 0, 0.5, True), (3, 0, 0, 1.5, False),
    (4, 90, 30, 5, True), (4, 90, 45, 5, False), (4, 180, 30, 5, False),
    (5, -90, 0, 0, True), (5, 270, 0, 0, True), (5, 90, 0, 0, False), (5, -90, 0, 2, False),
]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False)
    p = b.new_page()
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto("http://localhost:8770/index.html", wait_until="load")
    p.wait_for_timeout(1000)
    p.click("#menu-toggle"); p.click("#menu-routes button:text-is('sample')")
    p.wait_for_timeout(300)
    bad = 0
    for (i, fac, vag, spd, exp) in CASES:
        got = p.evaluate("""([i,fac,vag,spd]) => {
            const c = runway.checkpoint[i];
            const fake = {x:()=>c.x(), y:()=>c.y(), fac, vag, spd};
            return runway.check(i, fake, 1);
        }""", [i, fac, vag, spd])
        ok = (got == exp); bad += (not ok)
        print(f"cp{i} fac={fac:5} vag={vag:5} spd={spd:4} → {str(got):5} (expect {str(exp):5}) {'OK' if ok else 'MISMATCH'}")
    print(f"\n{len(CASES)-bad}/{len(CASES)} OK   errors: {errs if errs else 'none'}")
    b.close()
srv.shutdown()
