// compare_rapier.mjs — 手搓物理（physics.worker.js 的 doStep）vs Rapier2D 軌跡對照
// 用法: node tools/compare_rapier.mjs [rapier.mjs 的絕對路徑]
import fs from 'node:fs'
import vm from 'node:vm'
import path from 'node:path'
import { pathToFileURL, fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const rapierPath = process.argv[2] || 'D:/tmp-rapier-pack/package/dist/rapier.mjs'
const mod = await import(pathToFileURL(rapierPath).href)
const RAPIER = mod.default ?? mod
await RAPIER.init()

// CraftData.js 是 var 宣告的腳本，用 vm 執行後從 sandbox 取出
const sandbox = {}
vm.createContext(sandbox)
vm.runInContext(fs.readFileSync(path.join(here, '../2D/CraftData.js'), 'utf8'), sandbox)

const DT = 1 / 60

// ---- 機體共用參數（與 physics.worker.js initBody 相同） ----
function build(craft) {
  const n = craft.unite.length
  let comX = 0, comY = 0
  for (const u of craft.unite) { comX += u.x; comY += u.y }
  comX /= n; comY /= n
  let inertia = 0
  for (const u of craft.unite) inertia += (u.x - comX) ** 2 + (u.y - comY) ** 2
  const engines = craft.engines.map(e => {
    const a = 0.5 * Math.PI * e.dir
    const fx = -200 * e.len * Math.cos(a), fy = -200 * e.len * Math.sin(a)
    return { name: e.name, fx, fy, torque: (e.x - comX) * fy - (e.y - comY) * fx }
  })
  return { mass: n, inertia, engines }
}

// ---- 參考實作：physics.worker.js doStep 原樣（rotation/angVel 單位為度） ----
function makeRef(p) {
  const b = { px: 0, py: 0, vx: 0, vy: 0, rot: 0, w: 0 }
  return {
    step(active) {
      let fx = 0, fy = 0, tq = 0
      for (const e of p.engines) if (active[e.name]) { fx += e.fx; fy += e.fy; tq += e.torque }
      const r = b.rot * Math.PI / 180, c = Math.cos(r), s = Math.sin(r)
      b.vx += (fx * c - fy * s) / p.mass * DT
      b.vy += (fx * s + fy * c) / p.mass * DT
      b.w += tq / p.inertia * DT
      b.px += b.vx * DT; b.py += b.vy * DT; b.rot += b.w * DT
    },
    get: () => ({ x: b.px, y: b.py, vx: b.vx, vy: b.vy, rotDeg: b.rot, wDeg: b.w })
  }
}

// ---- Rapier 實作：質量與慣量直接指定，與手搓版同一套幾何定義 ----
function makeRapier(p) {
  const world = new RAPIER.World({ x: 0, y: 0 })
  world.timestep = DT
  const body = world.createRigidBody(
    RAPIER.RigidBodyDesc.dynamic()
      .setAdditionalMassProperties(p.mass, { x: 0, y: 0 }, p.inertia)
      .setCanSleep(false)
  )
  return {
    step(active) {
      let fx = 0, fy = 0, tq = 0
      for (const e of p.engines) if (active[e.name]) { fx += e.fx; fy += e.fy; tq += e.torque }
      const r = body.rotation(), c = Math.cos(r), s = Math.sin(r)
      body.resetForces(true); body.resetTorques(true)
      body.addForce({ x: fx * c - fy * s, y: fx * s + fy * c }, true)
      body.addTorque(tq * Math.PI / 180, true) // 手搓版角量單位是度，換成 rad
      world.step()
    },
    get() {
      const t = body.translation(), v = body.linvel()
      return { x: t.x, y: t.y, vx: v.x, vy: v.y,
        rotDeg: body.rotation() * 180 / Math.PI, wDeg: body.angvel() * 180 / Math.PI }
    }
  }
}

// ---- 固定種子的動作序列 ----
function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32) }
function wrapDeg(d) { return ((d + 180) % 360 + 360) % 360 - 180 }

function run(name, craft, steps, seed) {
  const p = build(craft)
  const ref = makeRef(p), rap = makeRapier(p), rand = rng(seed)
  let active = {}
  const maxd = { x: 0, y: 0, vx: 0, vy: 0, rot: 0, w: 0 }
  for (let i = 0; i < steps; i++) {
    if (i % 20 === 0) { active = {}; for (const e of craft.engines) active[e.name] = rand() < .4 } // 各機體引擎名不同
    ref.step(active); rap.step(active)
    const a = ref.get(), b = rap.get()
    maxd.x = Math.max(maxd.x, Math.abs(a.x - b.x)); maxd.y = Math.max(maxd.y, Math.abs(a.y - b.y))
    maxd.vx = Math.max(maxd.vx, Math.abs(a.vx - b.vx)); maxd.vy = Math.max(maxd.vy, Math.abs(a.vy - b.vy))
    maxd.rot = Math.max(maxd.rot, Math.abs(wrapDeg(a.rotDeg - b.rotDeg)))
    maxd.w = Math.max(maxd.w, Math.abs(a.wDeg - b.wDeg))
  }
  const f = ref.get()
  console.log(`${name.padEnd(8)} steps=${steps} 終點 x=${f.x.toFixed(1)} y=${f.y.toFixed(1)} rot=${f.rotDeg.toFixed(1)}°`)
  console.log('         最大誤差', Object.entries(maxd).map(([k, v]) => `${k}=${v.toExponential(2)}`).join('  '))
}

for (const nm of ['kernal', 'double', 'fighter']) {
  const craft = sandbox[nm]
  if (!craft) { console.log(nm, '不存在，略過'); continue }
  run(nm, craft, 5000, 12345)
}

// 單純計時：Rapier 一步的成本（RR accel 模式會狂跑）
{
  const p = build(sandbox.kernal), rap = makeRapier(p), ref = makeRef(p)
  const act = { up: true, down: false, left: false, right: true }
  const N = 200000
  let t0 = performance.now(); for (let i = 0; i < N; i++) ref.step(act)
  const tRef = performance.now() - t0
  t0 = performance.now(); for (let i = 0; i < N; i++) rap.step(act)
  const tRap = performance.now() - t0
  console.log(`速度 ${N} 步: 手搓 ${tRef.toFixed(0)} ms / Rapier ${tRap.toFixed(0)} ms`)
}
