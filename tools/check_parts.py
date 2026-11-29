"""
Check the part art (2D): 3x3 rounded core with logo, parametric vector thrusters, unchanged white bricks. HEADED.
Everything is verified against the craft DATA (independently recomputed here), not just against the drawing code.
Usage: python tools/check_parts.py   -> screenshots in tools/
"""
import pathlib, threading, functools, http.server, struct, zlib, base64
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
OUT = pathlib.Path(__file__).resolve().parent
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8774), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()

def png(w, h, rows):
    raw = b"".join(b"\x00" + b"".join(bytes(px) for px in row) for row in rows)
    def chunk(t, d): c = struct.pack(">I", len(d)) + t + d; return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
RED, BLUE = (255, 0, 0, 255), (0, 0, 255, 255)
TEST_PNG = png(32, 32, [[RED] * 32 for _ in range(16)] + [[BLUE] * 32 for _ in range(16)])  # 上紅下藍

bad = 0
def check(label, cond):
    global bad
    print(("OK   " if cond else "FAIL ") + label); bad += (not cond)

PARTS_JS = """(name) => {
  const m = {kernal, double, fighter}[name];
  const has = new Set(m.unite.map(c => c.x + ',' + c.y));
  const core = []; for (let x=-1;x<=1;x++) for (let y=-1;y<=1;y++) core.push(x+','+y);
  const out = {coreInData: core.every(k => has.has(k)), thr: [], cells: m.unite.length, thrCells: 0};
  for (const e of m.engines) {
    const a = 0.5*Math.PI*e.dir, ux = -Math.round(Math.cos(a)) || 0, uy = -Math.round(Math.sin(a)) || 0;
    const cells = []; for (let k=1;k<=e.len;k++) cells.push((e.x+k*ux)+','+(e.y+k*uy));
    const g = craft.findOne('.thr-' + e.name);
    const tail = g ? g.getTransform().point({x: e.len + 0.5, y: 0}) : null;
    const face = g ? g.getTransform().point({x: 0.5, y: 0}) : null;
    const fire = craft.findOne('.' + e.name);
    out.thrCells += e.len;
    out.thr.push({name: e.name, len: e.len, ux, uy, cellsInData: cells.every(k => has.has(k)),
      hasArt: !!g, tail: tail && [tail.x, tail.y], face: face && [face.x, face.y],
      expectTail: [e.x + (e.len+0.5)*ux, e.y + (e.len+0.5)*uy], expectFace: [e.x + 0.5*ux, e.y + 0.5*uy],
      fire: fire ? [fire.x(), fire.y()] : null});
  }
  out.bricks = craft.getChildren(n => n.className === 'Rect').length;
  out.mass = craft.mass;
  const coreN = craft.findOne('.core'), r = coreN && coreN.getChildren()[0];
  out.core = r ? {w: r.width(), h: r.height(), x: r.x(), y: r.y(), cr: r.cornerRadius()} : null;
  return out;
}"""
close = lambda a, b: all(abs(p - q) < 1e-6 for p, q in zip(a, b))

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False)
    p = b.new_page(viewport={"width": 1280, "height": 800})
    errs = []
    p.on("pageerror", lambda e: (errs.append(str(e)), print("PAGEERROR", e)))
    p.goto("http://localhost:8774/index.html", wait_until="load")
    for _ in range(5):   # 本機 http.server 偶爾 reset konva.js，沒載入就重新整理
        if p.evaluate("typeof Konva") == "object": break
        print("Konva not loaded, reloading..."); p.reload(wait_until="load")
    p.wait_for_timeout(800)
    p.evaluate("localStorage.removeItem('cc.logo')"); p.reload(wait_until="load"); p.wait_for_timeout(800)

    for name in ["kernal", "double", "fighter"]:
        if p.evaluate("document.getElementById('menu-panel').hidden"): p.click("#menu-toggle")
        p.click(f"#menu-crafts button:text-is('{name}')"); p.wait_for_timeout(400)
        r = p.evaluate(PARTS_JS, name)
        check(f"[{name}] core 3x3 exists, rounded 0.5, centred: {r['core']}",
              r["coreInData"] and r["core"] and r["core"]["w"] == 3 and r["core"]["h"] == 3 and r["core"]["cr"] == 0.5
              and r["core"]["x"] == -1.5 and r["core"]["y"] == -1.5)
        check(f"[{name}] every engine has thruster art, and its cells exist in the data",
              all(t["hasArt"] and t["cellsInData"] for t in r["thr"]))
        check(f"[{name}] thruster footprint = len cells (tail & nozzle face land where the data says)",
              all(close(t["tail"], t["expectTail"]) and close(t["face"], t["expectFace"]) for t in r["thr"]))
        check(f"[{name}] flames start at the nozzle face",
              all(t["fire"] and close(t["fire"], t["expectFace"]) for t in r["thr"]))
        check(f"[{name}] white bricks unchanged: {r['bricks']} drawn = {r['cells']} - 9 core - {r['thrCells']} thruster",
              r["bricks"] == r["cells"] - 9 - r["thrCells"])
        check(f"[{name}] physics mass unchanged ({r['mass']} = {r['cells']} cells)", r["mass"] == r["cells"])
        strokes = p.evaluate("[...new Set(craft.find(n => n.className === 'Line' || n.className === 'Rect').filter(n => n.strokeWidth() > 0 && n.stroke()).map(n => n.stroke()))]")
        check(f"[{name}] every outline/line on the craft is black (found: {strokes})", len(strokes) > 0 and set(strokes) <= {'#000000', 'black'})
        p.keyboard.press("Escape"); p.wait_for_timeout(200)
        p.screenshot(path=str(OUT / f"2026-11-29_parts_{name}.png"))

    # thruster glow follows the engine
    if p.evaluate("document.getElementById('menu-panel').hidden"): p.click("#menu-toggle")
    p.click("#menu-crafts button:text-is('kernal')"); p.wait_for_timeout(300)
    # 同一次呼叫內同步檢查：遊戲每一幀的 flash() 會把噴火狀態依按鍵重設，分兩次呼叫會有時序問題
    glow = p.evaluate("""() => {
      craft.jet('up', true);  const on = craft._thr.up.rim.fill();
      craft.jet('up', false); const off = craft._thr.up.rim.fill();
      return [on, off];
    }""")
    check("rim turns white when the engine fires", glow[0] == "#ffffff")
    check("rim returns to yellow when it stops", glow[1] == "#ffee00")

    # 填色要高彩度：背景是深色、邊線是黑色，機體內部的填色靠彩度才看得清楚
    import colorsys
    fills = p.evaluate("""() => {
      const out = [];
      for (const n of craft.find(n => n.className === 'Line' || n.className === 'Rect')) {
        const inLogo = n.findAncestor('.logo'), inFlame = n.id() === 'fire';
        if (n.fill() && !inLogo && !inFlame) out.push(n.fill());
      }
      return [...new Set(out)];
    }""")
    def sat(c):
        c = c.lstrip('#'); c = ''.join(ch * 2 for ch in c) if len(c) == 3 else c
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
        return colorsys.rgb_to_hsv(r, g, b)
    low = [c for c in fills if sat(c)[1] < 0.8]
    check(f"craft fills are high-saturation (S>=0.8): {fills}; low: {low}", len(fills) > 0 and not low)

    # length is parametric: build a longer thruster directly
    longer = p.evaluate("""() => {
      const m = JSON.parse(JSON.stringify(kernal));
      m.unite.push({x:0,y:-4,color:'#f0f'}, {x:0,y:-5,color:'#f0f'});
      m.engines[0] = {name:'up', len:4, dir:3, x:0, y:-6};
      const c = buildCraft(m), g = c.findOne('.thr-up');
      const tail = g.getTransform().point({x: 4.5, y: 0});
      return {has: !!g, tail: [tail.x, tail.y], dividers: g.getChildren(n => n.className === 'Line' && n.points().length === 4 && n.points()[0] === n.points()[2] && n.points()[0] > 1).length,
              bricks: c.getChildren(n => n.className === 'Rect').length, cells: m.unite.length};
    }""")
    # engine (0,-6) pushing +y, 4 cells at y=-5..-2; tail face is the core-side edge of the last cell: y=-1.5
    check(f"len 4 thruster builds: tail at {longer['tail']} (expect [0,-1.5]), {longer['dividers']} segment dividers (expect 3)",
          longer["has"] and close(longer["tail"], [0, -1.5]) and longer["dividers"] == 3)
    check(f"len 4 thruster: bricks drawn {longer['bricks']} (expect {longer['cells']} - 9 - 4 - 6 others' thruster cells)", longer["bricks"] == longer["cells"] - 9 - 4 - 6)

    # logo: default emblem, upload, upright, persistence, clear
    p.keyboard.press("Escape") if not p.evaluate("document.getElementById('menu-panel').hidden") else None
    p.click("#menu-toggle")
    check("default emblem drawn on the core", p.evaluate("craft.findOne('.logo').getChildren().length") > 0)
    p.set_input_files("#menu-logo-file", {"name": "t.png", "mimeType": "image/png", "buffer": TEST_PNG})
    p.wait_for_timeout(800)
    check("uploaded logo becomes an Image node on the core", p.evaluate("craft.findOne('.logo').getChildren().some(n => n.className === 'Image')"))
    check("logo saved to localStorage (png data URL)", (p.evaluate("localStorage.getItem('cc.logo')") or "").startswith("data:image/png"))
    # 上下方向：圖的上半（紅）要在畫面上方
    p.click("#menu-restart"); p.keyboard.press("Escape"); p.wait_for_timeout(300)
    px = p.evaluate("""() => {
      const g = craft.findOne('.logo'), t = g.getAbsoluteTransform();
      const top = t.point({x:0, y:-.5}), bot = t.point({x:0, y:.5}), ratio = field.getCanvas().getPixelRatio();
      const ctx = field.getCanvas()._canvas.getContext('2d');
      const at = p => Array.from(ctx.getImageData(Math.round(p.x*ratio), Math.round(p.y*ratio), 1, 1).data);
      return {topY: top.y, botY: bot.y, topPx: at(top), botPx: at(bot)};
    }""")
    check(f"logo upright on screen: image-top is above image-bottom (y {px['topY']:.0f} < {px['botY']:.0f}), top pixel {px['topPx'][:3]} red, bottom {px['botPx'][:3]} blue",
          px["topY"] < px["botY"] and px["topPx"][0] > 200 and px["topPx"][2] < 60 and px["botPx"][2] > 200 and px["botPx"][0] < 60)
    p.screenshot(path=str(OUT / "2026-11-29_parts_logo.png"))
    p.reload(wait_until="load"); p.wait_for_timeout(800)
    p.wait_for_timeout(500)
    check("logo survives reload (Image node present)", p.evaluate("craft.findOne('.logo').getChildren().some(n => n.className === 'Image')"))
    p.click("#menu-toggle"); p.click("#menu-logo-clear"); p.wait_for_timeout(300)
    check("clear → back to default emblem, localStorage emptied",
          p.evaluate("craft.findOne('.logo').getChildren().every(n => n.className !== 'Image')") and p.evaluate("localStorage.getItem('cc.logo')") is None)

    print(f"\n{'ALL OK' if not bad else str(bad) + ' FAILED'}   errors: {errs if errs else 'none'}")
    b.close()
srv.shutdown()
