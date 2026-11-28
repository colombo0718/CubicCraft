"""
Check the bottom-left keypad (2D): one button per used key, keyboard-like relative layout,
colour feedback on key press, mouse press drives the craft, hidden once RR connects. HEADED.
Usage: python tools/check_keypad.py     -> screenshots in tools/
"""
import sys, time, pathlib, threading, functools, http.server
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
OUT = pathlib.Path(__file__).resolve().parent
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8773), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()

ROWS = ['1234567890', 'qwertyuiop', 'asdfghjkl;', 'zxcvbnm,./']
OFFS = [0, 0, 0, 0]   # 各列不錯位，同一欄上下對齊（W 在 S 正上方）
def pos(k):
    for r, row in enumerate(ROWS):
        if k in row: return OFFS[r] + row.index(k), r
    return None

bad = 0
def check(label, cond):
    global bad
    print(("OK   " if cond else "FAIL ") + label); bad += (not cond)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False)
    p = b.new_page(viewport={"width": 1280, "height": 800})
    errs = []
    p.on("pageerror", lambda e: (errs.append(str(e)), print("PAGEERROR", e)))
    p.on("console", lambda m: print("console", m.type, m.text) if m.type == "error" else None)
    p.goto("http://localhost:8773/index.html", wait_until="load")
    for _ in range(5):   # 本機 http.server 偶爾 reset konva.js 的連線，沒載入就重新整理
        if p.evaluate("typeof Konva") == "object": break
        print("Konva not loaded, reloading...")
        p.reload(wait_until="load")
    p.wait_for_timeout(1200)
    print("ready:", p.evaluate("typeof Konva + ' / ' + (typeof game !== 'undefined' && typeof game.menuRefresh)"))
    keys = p.evaluate("DEFAULT_KEYS")

    for name in ["kernal", "double", "fighter"]:
        p.click("#menu-toggle") if p.evaluate("document.getElementById('menu-panel').hidden") else None
        p.click(f"#menu-crafts button:text-is('{name}')"); p.wait_for_timeout(300)
        rects = p.evaluate("""() => Object.fromEntries([...document.querySelectorAll('.kkey')].map(e => {
            const r = e.getBoundingClientRect(); return [e.firstChild.textContent.toLowerCase(), [r.left, r.top, e.lastChild.textContent]] }))""")
        check(f"[{name}] buttons == used keys {sorted(keys[name])}", sorted(rects) == sorted(keys[name]))
        check(f"[{name}] labels show engine names", all(rects[k][2] == keys[name][k] for k in keys[name]))
        # 相對位置：任兩鍵的 dx/dy（以 50px 為一鍵距）要等於鍵盤排列的差
        ks = list(keys[name]); ok = True
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                (x1, y1), (x2, y2) = pos(ks[i]), pos(ks[j])
                dx = (rects[ks[j]][0] - rects[ks[i]][0]) / 50; dy = (rects[ks[j]][1] - rects[ks[i]][1]) / 50
                if abs(dx - (x2 - x1)) > 0.02 or abs(dy - (y2 - y1)) > 0.02: ok = False
        check(f"[{name}] relative positions follow keyboard layout", ok)
        box = p.evaluate("(() => { const r = document.getElementById('keypad').getBoundingClientRect(); return [r.left, innerHeight - r.bottom] })()")
        check(f"[{name}] frame at bottom-left (left~12, bottom~12): {[round(v) for v in box]}", abs(box[0] - 12) < 2 and abs(box[1] - 12) < 2)
        p.screenshot(path=str(OUT / f"2026-11-28_keypad_{name}.png"))

    # 顏色反應：實體鍵盤
    p.click("#menu-crafts button:text-is('kernal')"); p.wait_for_timeout(300)
    p.keyboard.down("w"); p.wait_for_timeout(150)
    check("physical W down → button gets .down", p.evaluate("[...document.querySelectorAll('.kkey')].find(e=>e.firstChild.textContent==='W').classList.contains('down')"))
    check("other keys not highlighted", p.evaluate("[...document.querySelectorAll('.kkey.down')].length") == 1)
    p.keyboard.up("w"); p.wait_for_timeout(150)
    check("W up → highlight removed", p.evaluate("document.querySelectorAll('.kkey.down').length") == 0)

    # 滑鼠按按鈕：機體要動、放開要停
    p.click("#menu-restart"); p.wait_for_timeout(300)
    p.keyboard.press("Escape"); p.wait_for_timeout(200)   # 選單開著 = 暫停，要先關掉
    btn = p.locator(".kkey", has_text="D").first
    bb = btn.bounding_box()
    p.mouse.move(bb["x"] + 20, bb["y"] + 20); p.mouse.down(); p.wait_for_timeout(500)
    spd = p.evaluate("craft.spd"); hl = p.evaluate("document.querySelectorAll('.kkey.down').length")
    p.mouse.up(); p.wait_for_timeout(150)
    check(f"mouse press on D drives the craft (spd={spd:.1f}) and highlights", spd > 0.5 and hl == 1)
    check("mouse release clears highlight", p.evaluate("document.querySelectorAll('.kkey.down').length") == 0)

    # RR 連線後面板隱藏
    p.evaluate("window.postMessage({type:'questInfo', sessionId:1}, '*')"); p.wait_for_timeout(500)
    check("keypad hidden after RR connects", p.evaluate("getComputedStyle(document.getElementById('keypad')).display") == "none")

    print(f"\n{'ALL OK' if not bad else str(bad) + ' FAILED'}   errors: {errs if errs else 'none'}")
    b.close()
srv.shutdown()
