"""
Smoke test: CC2D with the Rapier worker, served locally (module Worker needs http, not file://).
Usage: python tools/check_rapier_worker.py   (starts its own http.server on :8765)
"""
import subprocess, sys, time, pathlib
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
PORT = 8765

srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", str(ROOT)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://localhost:{PORT}/index.html", wait_until="load")
        page.wait_for_timeout(2000)

        def snap():
            return page.evaluate("({spd:craft.spd, fac:craft.fac, w:craft.rotaVelo, x:craft.x, y:craft.y})")

        s0 = snap()
        page.keyboard.down("w"); page.wait_for_timeout(1500); page.keyboard.up("w")
        s1 = snap()
        page.keyboard.down("a"); page.wait_for_timeout(1000); page.keyboard.up("a")
        s2 = snap()
        page.screenshot(path="2026-11-27_rapier_worker_smoke.png")
        print("start   ", s0)
        print("after W ", s1)
        print("after A ", s2)
        print("errors  ", errors if errors else "none")
        b.close()
finally:
    srv.terminate()
