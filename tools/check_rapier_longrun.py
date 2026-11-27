"""
Long-run test for CC2D (Rapier worker), HEADED. Random WASD input for N minutes.
Records every worker 'state' message + every rAF, then checks:
  - frame gaps (rAF)             - worker steps per frame (should be ~1)
  - trajectory continuity        - |dx - vx*dt| residual (semi-implicit Euler: x += v_new*dt)
  - NaN / jumps                  - rendered craft offset from camera centre (flicker symptom)
  - |position| growth            (f32 precision loss shows up as residual growth with distance)
Usage: python tools/check_rapier_longrun.py [minutes=5]
Outputs: tools/traj_<date>.csv  (per-step trajectory)
"""
import subprocess, sys, time, pathlib, random, math, csv
from playwright.sync_api import sync_playwright

MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 5
ROOT = pathlib.Path(__file__).resolve().parent.parent / "2D"
OUT = pathlib.Path(__file__).resolve().parent
PORT = 8766
DT = 1 / 60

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

srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", str(ROOT)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
errors = []
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=False, args=["--start-maximized"])
        ctx = b.new_context(no_viewport=True)
        ctx.add_init_script(INIT)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://localhost:{PORT}/index.html", wait_until="load")
        page.wait_for_timeout(2000)

        rnd = random.Random(2026)
        keys = ["w", "a", "s", "d"]
        held = set()
        t_end = time.time() + MIN * 60
        next_report = time.time() + 60
        while time.time() < t_end:
            want = {k for k in keys if rnd.random() < 0.4}
            for k in held - want: page.keyboard.up(k)
            for k in want - held: page.keyboard.down(k)
            held = want
            page.wait_for_timeout(int(rnd.uniform(300, 1500)))
            if time.time() > next_report:
                n = page.evaluate("window.__states.length")
                print(f"  ... {n} steps recorded", flush=True)
                next_report += 60
        for k in held: page.keyboard.up(k)
        page.wait_for_timeout(500)
        states = page.evaluate("window.__states")
        raf = page.evaluate("window.__raf")
        b.close()
finally:
    srv.terminate()

def pct(a, p): s = sorted(a); return s[min(len(s) - 1, int(len(s) * p))]

print(f"\n===== {MIN} min headed run =====")
print(f"states={len(states)}  rAF={len(raf)}  console errors={len(errors)}")
for e in errors[:5]: print("  ERR:", e)

# 1) frame gaps
gaps = [raf[i + 1][0] - raf[i][0] for i in range(len(raf) - 1)]
if gaps:
    long_ = [g for g in gaps if g > 50]
    print(f"[rAF gaps] median {pct(gaps,.5):.1f}ms p95 {pct(gaps,.95):.1f}ms max {max(gaps):.1f}ms  >50ms: {len(long_)}")

# 2) steps per frame
if len(states) > 1 and len(raf) > 1:
    ratio = len(states) / len(raf)
    print(f"[steps/frame] {ratio:.3f} (expect ~1.0)")

# 3) trajectory continuity + NaN
bad_nan = sum(1 for s in states if any(not math.isfinite(v) for v in s[1:]))
res, jumps, tdiff = [], [], []
for i in range(1, len(states)):
    a, c = states[i - 1], states[i]
    dx, dy = c[1] - a[1], c[2] - a[2]
    rx, ry = abs(dx - c[3] * DT), abs(dy - c[4] * DT)   # residual vs integrated velocity
    res.append((max(rx, ry), math.hypot(c[1], c[2]), i))
    tdiff.append(c[7] - a[7])
    if math.hypot(dx, dy) > 3 * (math.hypot(c[3], c[4]) * DT + 1):
        jumps.append(i)
print(f"[NaN/Inf] {bad_nan}")
if res:
    rmax = max(res)
    print(f"[residual |dx - v*dt|] max {rmax[0]:.2e} at step {rmax[2]} (|pos|={rmax[1]:.0f})")
    # residual vs distance buckets -> f32 precision loss shows up as growth
    for lo, hi in [(0, 1e3), (1e3, 1e4), (1e4, 1e5), (1e5, 1e9)]:
        b_ = [r[0] for r in res if lo <= r[1] < hi]
        if b_: print(f"   |pos| in [{lo:.0e},{hi:.0e}) n={len(b_)} max residual {max(b_):.2e}")
    print(f"[max |pos|] {max(r[1] for r in res):.0f}")
print(f"[position jumps >3x expected] {len(jumps)}" + (f"  first at steps {jumps[:5]}" if jumps else ""))
bad_t = [d for d in tdiff if abs(d - DT) > 1e-6]
print(f"[worker time increments != 1/60] {len(bad_t)}")

# 4) rendered offset from camera centre (flicker symptom)
offs = [(abs(r[1]), abs(r[2])) for r in raf if r[1] is not None]
if offs:
    mo = max(max(o) for o in offs)
    n1 = sum(1 for o in offs if max(o) > 1)
    print(f"[craft-camera offset] max {mo:.2f}px  frames >1px: {n1}/{len(offs)}")
else:
    print("[craft-camera offset] craft/field not reachable from page, skipped")

# trajectory file
fn = OUT / f"traj_{time.strftime('%Y-%m-%d')}.csv"
with open(fn, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["t_ms", "x", "y", "vx", "vy", "rot_deg", "w_deg", "sim_time"])
    w.writerows(states)
print("trajectory ->", fn)
