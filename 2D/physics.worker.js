// physics.worker.js — Rapier2D (rapier2d-compat 0.21.0, vendored locally). module worker.
// 質量 = block 數、質心與慣量由方塊幾何算出，直接指定給剛體（無 collider，目前無碰撞）。
// 角量單位沿用舊協定：rotation / rotaVelo 為度，rotation 連續累加（不繞回）。
import RAPIER from './vendor/rapier2d-compat.mjs'

var FIXED_DT = 1/60;
var world = null, body = null, engineDefs = [], active = {};
var stepTime = 0, generation = 0;
var lastAngle = 0, contRotation = 0; // Rapier 角度在 ±π 繞回，這裡展開成連續角
// Rapier 是 f32，離原點愈遠精度愈差（1e6 約 0.06、1e7 約 1）。剛體留在原點附近，
// 位置的整數倍 REBASE 部分記在 f64 的 offset，對外回報 offset + 剛體位置。
// REBASE 取 2 的次方，位移在 f32 內是精確的。目前無碰撞所以平移整個世界等於平移剛體。
var REBASE = 4096, offX = 0, offY = 0;

var ready = RAPIER.init();

function initBody(craftData) {
  if (world) world.free();
  var n = craftData.unite.length, comX = 0, comY = 0;
  for (var i = 0; i < n; i++) { comX += craftData.unite[i].x; comY += craftData.unite[i].y; }
  comX /= n; comY /= n;
  var inertia = 0;
  for (var i = 0; i < n; i++) {
    var dx = craftData.unite[i].x - comX, dy = craftData.unite[i].y - comY;
    inertia += dx*dx + dy*dy;
  }
  world = new RAPIER.World({ x:0, y:0 });
  world.timestep = FIXED_DT;
  body = world.createRigidBody(
    RAPIER.RigidBodyDesc.dynamic()
      .setAdditionalMassProperties(n, { x:0, y:0 }, inertia)
      .setCanSleep(false)
  );
  engineDefs = craftData.engines.map(function(e) {
    var angle = 0.5 * Math.PI * e.dir;
    var fx = -200*e.len*Math.cos(angle), fy = -200*e.len*Math.sin(angle);
    var epx = e.x-comX, epy = e.y-comY;
    return { name:e.name, fx:fx, fy:fy, torque:epx*fy - epy*fx };
  });
  stepTime = 0; active = {}; lastAngle = 0; contRotation = 0; offX = 0; offY = 0;
}

function doStep() {
  if (!body) return;
  var fxSum=0, fySum=0, tqSum=0;
  for (var i=0; i<engineDefs.length; i++) {
    var e=engineDefs[i]; if (!active[e.name]) continue;
    fxSum+=e.fx; fySum+=e.fy; tqSum+=e.torque;
  }
  var r = body.rotation(), cos=Math.cos(r), sin=Math.sin(r);
  body.resetForces(true); body.resetTorques(true);
  body.addForce({ x:fxSum*cos - fySum*sin, y:fxSum*sin + fySum*cos }, true);
  body.addTorque(tqSum * Math.PI/180, true); // 引擎扭矩沿用舊的「度」單位
  world.step();
  stepTime += FIXED_DT;

  var a = body.rotation(), d = a - lastAngle;
  if (d > Math.PI) d -= 2*Math.PI; else if (d < -Math.PI) d += 2*Math.PI;
  contRotation += d; lastAngle = a;

  var t = body.translation(), v = body.linvel();
  if (Math.abs(t.x) > REBASE || Math.abs(t.y) > REBASE) {
    var sx = Math.round(t.x / REBASE) * REBASE, sy = Math.round(t.y / REBASE) * REBASE;
    body.setTranslation({ x:t.x - sx, y:t.y - sy }, true);
    offX += sx; offY += sy;
    t = body.translation();
  }
  var rotDeg = contRotation * 180/Math.PI;
  postMessage({ type:'state', x:offX + t.x, y:offY + t.y, vx:v.x, vy:v.y,
    rotation:rotDeg, fac:rotDeg+90, spd:Math.sqrt(v.x*v.x + v.y*v.y),
    vag:Math.atan2(v.y,v.x)*180/Math.PI, rotaVelo:body.angvel()*180/Math.PI,
    time:stepTime, gen:generation });
}

self.onmessage = async function(event) {
  var msg = event.data;
  await ready; // init 前到達的訊息依序等候（await 同一個 promise，順序不變）
  if (msg.type==='init') {
    initBody(msg.craftData);
    postMessage({type:'initAck'});
  }
  else if (msg.type==='step') { doStep(); }
  else if (msg.type==='setEngines') { active = msg.engines; }
  else if (msg.type==='reset') {
    generation++;
    if (body) {
      body.setTranslation({ x:0, y:0 }, true); body.setRotation(0, true);
      body.setLinvel({ x:0, y:0 }, true); body.setAngvel(0, true);
      body.resetForces(true); body.resetTorques(true);
    }
    active = {}; stepTime = 0; lastAngle = 0; contRotation = 0; offX = 0; offY = 0;
    postMessage({type:'resetAck', gen:generation});
  }
};
