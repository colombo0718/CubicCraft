"""
RR + local CC2D (Rapier worker), HEADED. Local server sends Origin-Agent-Cluster like _headers does.
RR (https) iframes http://localhost — allowed by Chrome (localhost is a trustworthy origin).
Records worker states + rAF inside the CC2D iframe, reports stutter / continuity / RR activity.
Usage: python tools/check_rapier_rr.py [minutes=3]
"""
import sys, time, math, threading, pathlib, functools, http.server
from playwright.sync_api import sync_playwright

MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 3
ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
PORT = 8767
DT = 1 / 60
RR_URL = f"https://reinroom.leaflune.org/?game=http://localhost:{PORT}/index.html"

class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Origin-Agent-Cluster", "?1")
        super().end_headers()
    def log_message(self, *a): pass

srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()

INIT = """
window.__states = []; window.__raf = [];
const W = window.Worker;
window.Worker = function(url, opts) {
  const w = new W(url, opts);
  w.addEventListener('message', e => {
    const m = e.data;
    if (m && m.type === 'state')
      window.__states.push([performance.now(), m.x, m.y, m.vx, m.vy, m.rotation, m.rotaVelo, m.time]);
  });
  return w;
};
const _raf = window.requestAnimationFrame.bind(window);
window.requestAnimationFrame = function(cb) {
  return _raf(function(ts) {
    cb(ts);
    let ox = null, oy = null;
    try { ox = craft.x() - field.offsetX(); oy = craft.y() - field.offsetY(); } catch (e) {}
    window.__raf.push([ts, ox, oy]);
  });
};
"""

def pct(a, p): s = sorted(a); return s[min(len(s) - 1, int(len(s) * p))]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False, args=["--start-maximized"])
    ctx = b.new_context(no_viewport=True)
    ctx.add_init_script(INIT)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(RR_URL, wait_until="load", timeout=90000)  # networkidle 在 RR 上 30s 內等不到

    cc = None
    for _ in range(40):
        cc = next((f for f in page.frames if f.url.startswith(f"http://localhost:{PORT}")), None)
        if cc: break
        page.wait_for_timeout(500)
    if not cc:
        print("ERROR: CC2D iframe not found. frames:", [f.url for f in page.frames]); b.close(); srv.shutdown(); sys.exit(1)
    print("CC2D frame:", cc.url)
    page.wait_for_timeout(3000)
    print("originAgentCluster:", cc.evaluate("window.originAgentCluster ?? 'unsupported'"))

    t_end = time.time() + MIN * 60; nxt = time.time() + 30
    while time.time() < t_end:
        page.wait_for_timeout(1000)
        if time.time() > nxt:
            print("  ... steps:", cc.evaluate("window.__states.length"), " rr.active:",
                  cc.evaluate("(function(){try{return game.rr.active}catch(e){return 'n/a'}})()"), flush=True)
            nxt += 30
    rr_active = cc.evaluate("(function(){try{return game.rr.active}catch(e){return 'n/a'}})()")
    states = cc.evaluate("window.__states"); raf = cc.evaluate("window.__raf")
    b.close()
srv.shutdown()

print(f"\n===== RR + local CC2D, {MIN} min headed =====")
print(f"states={len(states)}  rAF={len(raf)}  rr.active={rr_active}  errors={len(errors)}")
for e in errors[:5]: print("  ERR:", e)
if len(states) < 10 or len(raf) < 10:
    print("資料太少，無法判斷"); sys.exit(0)

gaps = [raf[i + 1][0] - raf[i][0] for i in range(len(raf) - 1)]
print(f"[rAF gaps] median {pct(gaps,.5):.1f}ms p95 {pct(gaps,.95):.1f}ms max {max(gaps):.1f}ms  >50ms: {sum(g>50 for g in gaps)}")
print(f"[steps/frame] {len(states)/len(raf):.3f}")
nan = sum(1 for s in states if any(not math.isfinite(v) for v in s[1:]))
jumps, resid = [], 0
resets = 0
for i in range(1, len(states)):
    a, c = states[i - 1], states[i]
    if c[7] < a[7]: resets += 1; continue        # sim time went back = episode reset
    dx, dy = c[1] - a[1], c[2] - a[2]
    resid = max(resid, abs(dx - c[3] * DT), abs(dy - c[4] * DT))
    if math.hypot(dx, dy) > 3 * (math.hypot(c[3], c[4]) * DT + 1): jumps.append(i)
print(f"[NaN/Inf] {nan}   [episode resets seen] {resets}")
print(f"[residual |dx - v*dt|] max {resid:.2e}")
print(f"[position jumps] {len(jumps)}" + (f"  first at {jumps[:5]}" if jumps else ""))
offs = [max(abs(r[1]), abs(r[2])) for r in raf if r[1] is not None]
if offs: print(f"[craft-camera offset] max {max(offs):.2f}px  frames >1px: {sum(o>1 for o in offs)}/{len(offs)}")
moved = max(math.hypot(s[1], s[2]) for s in states)
print(f"[max |pos|] {moved:.0f}  (0 means RR never moved the craft)")
