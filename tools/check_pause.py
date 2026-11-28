"""
Pause check (2D): opening the menu pauses the game and shows a centred PAUSED box; closing resumes. HEADED.
Also checks column alignment of the keypad (W directly above S).
Usage: python tools/check_pause.py   -> screenshot in tools/
"""
import pathlib, threading, functools, http.server
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
OUT = pathlib.Path(__file__).resolve().parent
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8772), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()

bad = 0
def check(label, cond):
    global bad
    print(("OK   " if cond else "FAIL ") + label); bad += (not cond)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False)
    p = b.new_page(viewport={"width": 1280, "height": 800})
    errs = []
    p.on("pageerror", lambda e: (errs.append(str(e)), print("PAGEERROR", e)))
    p.goto("http://localhost:8772/index.html", wait_until="load")
    p.wait_for_timeout(1200)

    # keypad column alignment
    xs = p.evaluate("Object.fromEntries([...document.querySelectorAll('.kkey')].map(e => [e.firstChild.textContent, e.getBoundingClientRect().left]))")
    check(f"W is directly above S (left {xs['W']} vs {xs['S']})", abs(xs['W'] - xs['S']) < 0.5)

    check("PAUSED box hidden while menu closed", p.evaluate("document.getElementById('pause').hidden"))

    # 開著遊戲時按住 W：會動
    p.keyboard.down("w"); p.wait_for_timeout(500)
    spd0 = p.evaluate("craft.spd"); t0 = p.evaluate("game.time")
    check(f"running: craft moves while menu closed (spd={spd0:.1f})", spd0 > 0.5)

    # 開選單（仍按住 W）：應暫停
    p.keyboard.press("Escape"); p.wait_for_timeout(300)
    check("PAUSED box visible after opening menu", not p.evaluate("document.getElementById('pause').hidden"))
    r = p.evaluate("(() => { const e = document.getElementById('pause').getBoundingClientRect(); return [e.left + e.width/2, e.top + e.height/2, innerWidth/2, innerHeight/2] })()")
    check(f"PAUSED box centred ({r[0]:.0f},{r[1]:.0f}) vs window centre ({r[2]:.0f},{r[3]:.0f})", abs(r[0]-r[2]) < 2 and abs(r[1]-r[3]) < 2)
    t1 = p.evaluate("game.time"); p.wait_for_timeout(800); t2 = p.evaluate("game.time")
    check(f"sim time frozen while paused ({t1:.3f} -> {t2:.3f})", abs(t2 - t1) < 1e-9)
    check("flames off while paused", p.evaluate("craft.engineNames.every(n => !craft.find('.'+n)[0].visible())"))
    p.screenshot(path=str(OUT / "2026-11-28_paused.png"))

    # 暫停時切換機體：保持暫停、不亂動
    p.click("#menu-crafts button:text-is('double')"); p.wait_for_timeout(500)
    check("still paused after switching craft", not p.evaluate("document.getElementById('pause').hidden") and p.evaluate("game.paused"))
    check("sim time stays 0 after switch while paused", p.evaluate("game.time") == 0)

    # 關選單：恢復
    p.keyboard.up("w")
    p.keyboard.press("Escape"); p.wait_for_timeout(200)
    check("PAUSED box hidden after closing menu", p.evaluate("document.getElementById('pause').hidden"))
    p.keyboard.down("q"); p.wait_for_timeout(600)
    spd = p.evaluate("craft.spd"); t3 = p.evaluate("game.time")
    p.keyboard.up("q")
    check(f"resumed: craft moves again (spd={spd:.1f}, t={t3:.2f})", spd > 0.5 and t3 > 0.3)

    print(f"\n{'ALL OK' if not bad else str(bad) + ' FAILED'}   errors: {errs if errs else 'none'}")
    b.close()
srv.shutdown()
