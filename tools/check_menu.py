"""
Functional check of the 2D menu (craft / route switching), HEADED, served locally.
For each craft: switch via the menu, hold each default key, record response of the physics.
Usage: python tools/check_menu.py
"""
import sys, time, pathlib, threading, functools, http.server
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
OUT = pathlib.Path(__file__).resolve().parent
PORT = 8768

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

# 單執行緒 http.server 會讓 Chrome 的並行請求被 reset（konva.js 載入失敗），要用 threading 版
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
errors = []
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=False)
        page = b.new_page(viewport={"width": 1280, "height": 800})
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://localhost:{PORT}/index.html", wait_until="load")
        for _ in range(5):   # 本機 http.server 偶爾 reset konva.js，沒載入就重新整理
            if page.evaluate("typeof Konva") == "object": break
            print("Konva not loaded, reloading...")
            page.reload(wait_until="load")
        page.wait_for_timeout(1500)

        panel_hidden = lambda: page.evaluate("document.getElementById('menu-panel').hidden")
        print("panel hidden at start      :", panel_hidden())
        page.keyboard.press("Escape"); print("after Esc                  :", panel_hidden())
        page.keyboard.press("Escape"); print("after Esc again            :", panel_hidden())
        page.click("#menu-toggle");    print("after clicking toggle      :", panel_hidden())

        keys = page.evaluate("DEFAULT_KEYS")
        for name in ["kernal", "double", "fighter"]:
            page.click(f"#menu-crafts button:text-is('{name}')")
            page.wait_for_timeout(500)
            info = page.evaluate("({name:game.craftName, n:craft.engineNames.length, mass:craft.mass, await:game.awaitInit})")
            print(f"\n[{name}] {info}")
            for k, eng in keys[name].items():
                page.click("#menu-restart"); page.keyboard.press("Escape"); page.wait_for_timeout(300)  # 選單開著 = 暫停，要先關
                page.keyboard.down(k); page.wait_for_timeout(500)
                r = page.evaluate(f"({{spd:craft.spd, w:craft.rotaVelo, fire:craft.find('.{eng}')[0].visible()}})")
                page.keyboard.up(k)
                page.keyboard.press("Escape")  # 重新打開選單，給下一輪操作
                moved = r["spd"] > 0.5 or abs(r["w"]) > 0.5
                print(f"  key {k}→{eng:7s} spd={r['spd']:7.2f} ω={r['w']:8.2f} fire={r['fire']}  {'OK' if moved and r['fire'] else 'NO RESPONSE'}")

        print()
        for rn in ["route 1", "route 2", "sample"]:
            page.click(f"#menu-routes button:text-is('{rn}')"); page.wait_for_timeout(400)
            r = page.evaluate("({route:game.routeName, cps:runway.checkpoint.length, progress:game.progress, z:runway.zIndex(), cz:craft.zIndex()})")
            print("[route]", r)

        # uppercase key should still work (Shift / CapsLock)
        page.click("#menu-crafts button:text-is('kernal')"); page.click("#menu-restart"); page.keyboard.press("Escape"); page.wait_for_timeout(300)
        page.keyboard.down("Shift"); page.keyboard.down("W"); page.wait_for_timeout(400)
        spd = page.evaluate("craft.spd"); page.keyboard.up("W"); page.keyboard.up("Shift")
        print("\nShift+W speed:", round(spd, 2), "OK" if spd > 0.5 else "NO RESPONSE")

        page.screenshot(path=str(OUT / "2026-11-28_menu_open.png"))
        print("errors:", errors if errors else "none")
        b.close()
finally:
    srv.shutdown()
