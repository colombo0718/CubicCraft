// check_rapier_far.mjs — Rapier 在遠離原點時的精度（f32），含 physics.worker.js 的 rebase 做法。
// 每個起點跑 10 秒、持續推力。對照 f64 的半隱式積分。
//   直接 : 剛體直接放在遠處（f32 精度流失）
//   rebase: 剛體留在原點附近，4096 的整數倍記在 f64 offset（worker 現行做法）
// 用法: node tools/check_rapier_far.mjs [rapier.mjs 的絕對路徑] [steps=600]
import { pathToFileURL } from 'node:url'
const rapierPath = process.argv[2] || 'D:/tmp-rapier-pack/package/dist/rapier.mjs'
const STEPS = Number(process.argv[3] || 600)
const mod = await import(pathToFileURL(rapierPath).href)
const RAPIER = mod.default ?? mod
await RAPIER.init()

const DT = 1 / 60, MASS = 17, FX = 400, FY = 200, REBASE = 4096

function mk(x0, y0) {
  const world = new RAPIER.World({ x: 0, y: 0 }); world.timestep = DT
  const body = world.createRigidBody(
    RAPIER.RigidBodyDesc.dynamic().setTranslation(x0, y0).setAdditionalMassProperties(MASS, { x: 0, y: 0 }, 100).setCanSleep(false))
  return { world, body }
}

console.log('起點          模式     最大量化誤差/步  停滯步數  對f64累積差(終點)')
for (const x0 of [0, 1e5, 1e6, 1e7, 1e8]) {
  const direct = mk(x0, x0)
  const reb = mk(0, 0); let offX = x0, offY = x0   // rebase 版：起點全放進 offset
  let px = x0, py = x0, vx = 0, vy = 0             // f64 參考
  const st = { d: { prev: direct.body.translation(), maxQ: 0, stuck: 0 }, r: { prev: { x: x0, y: x0 }, maxQ: 0, stuck: 0 } }

  for (let i = 0; i < STEPS; i++) {
    vx += FX / MASS * DT; vy += FY / MASS * DT; px += vx * DT; py += vy * DT
    for (const [k, o] of [['d', direct], ['r', reb]]) {
      o.body.resetForces(true); o.body.addForce({ x: FX, y: FY }, true); o.world.step()
      let t = o.body.translation()
      if (k === 'r' && (Math.abs(t.x) > REBASE || Math.abs(t.y) > REBASE)) {
        const sx = Math.round(t.x / REBASE) * REBASE, sy = Math.round(t.y / REBASE) * REBASE
        o.body.setTranslation({ x: t.x - sx, y: t.y - sy }, true); offX += sx; offY += sy; t = o.body.translation()
      }
      const v = o.body.linvel()
      const X = k === 'r' ? offX + t.x : t.x, Y = k === 'r' ? offY + t.y : t.y
      const s = st[k], ddx = X - s.prev.x, ddy = Y - s.prev.y
      s.maxQ = Math.max(s.maxQ, Math.abs(ddx - v.x * DT), Math.abs(ddy - v.y * DT))
      if (i > 60 && ddx === 0 && ddy === 0 && (v.x !== 0 || v.y !== 0)) s.stuck++
      s.prev = { x: X, y: Y }
      s.X = X; s.Y = Y
    }
  }
  for (const [k, name] of [['d', '直接  '], ['r', 'rebase']]) {
    const s = st[k]
    console.log(`${String(x0).padEnd(13)} ${name} ${s.maxQ.toExponential(2).padStart(15)} ${String(s.stuck).padStart(9)}  ${Math.hypot(s.X - px, s.Y - py).toExponential(2)}`)
  }
}
