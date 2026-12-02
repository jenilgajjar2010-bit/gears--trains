"""Three.js 3D viewer for gear trains (no gear-count limit).

Draws every gear kind produced by gear_layout.layout_items():
spur, helical, bevel, worm, worm wheel, internal (ring) gear, rack  + planetary stages.
Includes orbit / pan / zoom, view presets, go-to-gear navigation, labels and a PNG snapshot button.
"""
import json
from fractions import Fraction

import streamlit.components.v1 as components

import gear_engine as ge
from gear_layout import DEPTH

_HTML = r"""
<style>
  html,body{margin:0;padding:0;background:#0e1117;overflow:hidden;font-family:sans-serif;}
  #c{position:absolute;inset:0;}
  #bar{position:absolute;left:8px;top:8px;right:8px;display:flex;flex-wrap:wrap;gap:5px;align-items:center;z-index:5;}
  #bar button,#bar input{background:#1c2430;color:#dfe6ee;border:1px solid #3a4656;border-radius:6px;
        font:12px sans-serif;padding:4px 9px;cursor:pointer;}
  #bar button:hover{background:#2a3748;}
  #bar button.on{background:#2f6fb5;border-color:#5aa0e6;}
  #bar input{width:62px;cursor:text;}
  #hud{position:absolute;left:10px;bottom:8px;color:#9aa4ad;font:12px sans-serif;z-index:4;max-width:80%;
       pointer-events:none;line-height:1.35;}
  #ov{display:none;position:absolute;inset:0;background:rgba(0,0,0,.82);z-index:20;align-items:center;
      justify-content:center;flex-direction:column;gap:10px;}
  #ov img{max-width:92%;max-height:78%;border:1px solid #444;background:#0e1117;}
  #ov a,#ov button{background:#2f6fb5;color:#fff;border:0;border-radius:6px;padding:7px 14px;font:13px sans-serif;
        text-decoration:none;cursor:pointer;}
  #ov small{color:#9aa4ad;font:12px sans-serif;}
</style>
<div id="c"></div>
<div id="bar">
  <button id="bFit">Fit</button><button id="bIso">Iso</button><button id="bTop">Face</button>
  <button id="bSide">Side</button><button id="bPlay" class="on">Pause</button>
  <button id="bLab" class="on">Labels</button><button id="bPan">Pan</button>
  <span id="gwrap" style="color:#9aa4ad;font-size:12px;">Gear&nbsp;#
    <input id="gi" type="number" min="1" value="1"><button id="bGo">Go</button>
    <button id="bPrev">&lt;</button><button id="bNext">&gt;</button></span>
  <button id="bSnap">Save PNG image</button>
</div>
<div id="hud"></div>
<div id="ov"><img id="ovimg"><a id="ovdl" download="gear_train_3d.png">Download PNG</a>
  <small>If the download is blocked, right-click the image and choose "Save image as".</small>
  <button id="ovx">Close</button></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
(function () {
const CFG = __CFG__;
const DEPTH = __DEPTH__;
let SPEED = __SPEED__;
const PI = Math.PI, TAU = 2 * PI;
const el = document.getElementById('c');
const W = () => el.clientWidth || 800, H = () => el.clientHeight || 500;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0e1117);
const camera = new THREE.PerspectiveCamera(40, W() / H(), 0.1, 1e6);
camera.up.set(0, 0, 1);
scene.add(camera);
const renderer = new THREE.WebGLRenderer({antialias: true, preserveDrawingBuffer: true});
renderer.setPixelRatio(window.devicePixelRatio || 1);
renderer.setSize(W(), H());
el.appendChild(renderer.domElement);
scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const hl = new THREE.DirectionalLight(0xffffff, 0.85); hl.position.set(0.4, 0.6, 1); camera.add(hl);
const l2 = new THREE.DirectionalLight(0x88aaff, 0.35); l2.position.set(-60, 40, 20); scene.add(l2);
const l3 = new THREE.DirectionalLight(0xffeedd, 0.3); l3.position.set(0, -50, -60); scene.add(l3);

// ---------------------------------------------------------------- helpers
const mats = {};
function M(color, o) {
  const k = color + JSON.stringify(o || {});
  return mats[k] || (mats[k] = new THREE.MeshPhongMaterial(Object.assign(
    {color: color, shininess: 70, specular: 0x333333, flatShading: true, side: THREE.DoubleSide}, o || {})));
}
const gcache = new Map();
function cached(k, f) { if (!gcache.has(k)) gcache.set(k, f()); return gcache.get(k); }

const NGEARS = CFG.type === 'train' ? CFG.items.length : CFG.stages.length * 3;
const SIMPLE = NGEARS > 250;                 // fewer extras for very large trains
const CAP = NGEARS > 150 ? 120 : 240;        // max teeth actually modelled per gear (huge gears look the same)
const drawTeeth = N => Math.min(N, CAP);

const palette = [0xc0792b, 0x5b8db8, 0x6aa84f, 0xb5495b, 0x8e7cc3, 0xd6a23a, 0x3fa7a3, 0x999999];
const HUB = 0x9aa4ad, SHAFT = 0x555b62;

function toothBase(nd, ro, rr) {              // ro at tooth centre, rr in the gap
  const p = TAU / nd, b = [];
  for (let i = 0; i < nd; i++) {
    const a = i * p;
    [[rr, -0.30], [ro, -0.15], [ro, 0.15], [rr, 0.30], [rr, 0.5]].forEach(q => b.push([q[0], a + q[1] * p]));
  }
  return b;
}
function sampledBase(nd, ro, rr, pts) {        // smooth version for worm threads
  const p = TAU / nd, b = [];
  for (let i = 0; i < nd; i++) for (let k = 0; k < pts; k++) {
    const u = k / pts - 0.5, d = Math.abs(u);
    const r = d <= 0.15 ? ro : (d < 0.30 ? ro + (rr - ro) * (d - 0.15) / 0.15 : rr);
    b.push([r, (i + u) * p]);
  }
  return b;
}
// loft a (possibly twisted / tapered) toothed profile along z
function loft(base, slices, cap, Ro) {
  const Mn = base.length, S = slices.length, pos = [], idx = [];
  for (const sl of slices) for (const b of base)
    pos.push(sl.s * b[0] * Math.cos(b[1] + sl.psi), sl.s * b[0] * Math.sin(b[1] + sl.psi), sl.z);
  const quads = (o) => {
    for (let j = 0; j < S - 1; j++) for (let k = 0; k < Mn; k++) {
      const k1 = (k + 1) % Mn;
      const a = o + j * Mn + k, b = o + j * Mn + k1, c = o + (j + 1) * Mn + k1, d = o + (j + 1) * Mn + k;
      idx.push(a, b, c, a, c, d);
    }
  };
  quads(0);
  if (cap === 'fan') {
    for (const e of [0, S - 1]) {
      const ci = pos.length / 3; pos.push(0, 0, slices[e].z);
      for (let k = 0; k < Mn; k++) idx.push(ci, e * Mn + k, e * Mn + (k + 1) % Mn);
    }
  } else {                                     // annulus (ring gear): outer circle at the same angles
    const O = pos.length / 3;
    for (const sl of slices) for (const b of base) pos.push(Ro * Math.cos(b[1]), Ro * Math.sin(b[1]), sl.z);
    quads(O);
    for (const e of [0, S - 1]) for (let k = 0; k < Mn; k++) {
      const k1 = (k + 1) % Mn;
      const a = e * Mn + k, b = e * Mn + k1, c = O + e * Mn + k1, d = O + e * Mn + k;
      idx.push(a, b, c, a, c, d);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  const ng = g.toNonIndexed(); g.dispose();
  ng.computeVertexNormals();
  return ng;
}
function cyl(rad, len, seg) {
  return cached('cyl' + rad.toFixed(2) + '_' + len.toFixed(2) + '_' + seg, () => {
    const g = new THREE.CylinderGeometry(rad, rad, len, seg); g.rotateX(PI / 2); return g; });
}
function addCyl(grp, rad, z0, z1, color, seg) {
  const m = new THREE.Mesh(cyl(rad, z1 - z0, seg || 24), M(color));
  m.position.z = (z0 + z1) / 2; grp.add(m); return m;
}
function addMarker(grp, r, z) {                // white spoke so rotation is easy to follow
  if (SIMPLE || r < 3) return;
  const g = cached('mk' + r.toFixed(1), () => new THREE.BoxGeometry(r * 0.7, Math.min(0.6, r * 0.08), 0.12));
  const m = new THREE.Mesh(g, M(0xf2f2f2)); m.position.set(r * 0.45, 0, z); grp.add(m);
}

// ---------------------------------------------------------------- gear geometries
function gearGeo(N, tw) {
  return cached('g' + N + '_' + tw.toFixed(4), () => {
    const r = N / 2, base = toothBase(drawTeeth(N), r + 1, Math.max(r - 1.25, 0.3));
    const ns = Math.abs(tw) > 1e-6 ? 8 : 2, sl = [];
    for (let j = 0; j < ns; j++) { const f = j / (ns - 1) - 0.5; sl.push({z: f * DEPTH, s: 1, psi: tw * f}); }
    return loft(base, sl, 'fan');
  });
}
function bevelGeo(N, deltaDeg) {
  return cached('b' + N + '_' + deltaDeg.toFixed(3), () => {
    const r = N / 2, d = Math.max(0.05, Math.min(deltaDeg, 175)) * PI / 180;
    const dd = Math.min(d, 1.45);
    const A0 = r / Math.sin(d), fw = Math.min(DEPTH, A0 / 3);
    let zf = fw * Math.cos(dd);
    zf = Math.min(zf, 0.6 * r / Math.tan(dd));       // keep the small end positive
    zf = Math.max(zf, 0.3);
    const sIn = Math.max(0.15, (r - zf * Math.tan(dd)) / r);
    const base = toothBase(drawTeeth(N), r + 1, Math.max(r - 1.25, 0.3));
    return {geo: loft(base, [{z: -zf, s: sIn, psi: 0}, {z: 0, s: 1, psi: 0}], 'fan'), zf: zf};
  });
}
function ringGeo(N) {
  return cached('r' + N, () => {
    const r = N / 2, base = toothBase(drawTeeth(N), r - 1, r + 1.25);
    return loft(base, [{z: -DEPTH / 2, s: 1, psi: 0}, {z: DEPTH / 2, s: 1, psi: 0}], 'annulus', r + 1.25 + 3);
  });
}
const WORM_LEN = 16;
function wormGeo(s) {
  return cached('w' + s, () => {
    const q = CFG.q, L = PI * s, turns = WORM_LEN / L, ns = Math.max(3, Math.ceil(turns * 24) + 1);
    const pts = Math.max(20, Math.ceil(72 / s));
    const base = sampledBase(s, q / 2 + 1, q / 2 - 1.25, pts), sl = [];
    for (let j = 0; j < ns; j++) { const z = (j / (ns - 1) - 0.5) * WORM_LEN; sl.push({z: z, s: 1, psi: TAU * z / L}); }
    return loft(base, sl, 'fan');
  });
}
function rackGeo(Hh) {
  return cached('rk' + Hh.toFixed(1), () => {
    const K = Math.ceil(Hh / PI), yb = -1.25 - 3.5, s = new THREE.Shape();
    s.moveTo(-K * PI - PI / 2, yb); s.lineTo(K * PI + PI / 2, yb); s.lineTo(K * PI + PI / 2, -1.25);
    for (let j = K; j >= -K; j--) {
      const x = j * PI;
      s.lineTo(x + 0.30 * PI, -1.25); s.lineTo(x + 0.15 * PI, 1);
      s.lineTo(x - 0.15 * PI, 1); s.lineTo(x - 0.30 * PI, -1.25);
    }
    s.lineTo(-K * PI - PI / 2, -1.25); s.closePath();
    const g = new THREE.ExtrudeGeometry(s, {depth: DEPTH, bevelEnabled: false});
    g.translate(0, 0, -DEPTH / 2); return g;
  });
}

// complete toothed gear (used for trains and planetary)
function spurBody(N, color, tw) {
  const g = new THREE.Group(), r = N / 2;
  g.add(new THREE.Mesh(gearGeo(N, tw || 0), M(color)));
  if (!SIMPLE) {
    addCyl(g, Math.max(r * 0.22, 1.3), -DEPTH / 2 - 0.6, DEPTH / 2 + 0.6, HUB, 32);
    addCyl(g, 0.8, -DEPTH / 2 - 2.5, DEPTH / 2 + 2.5, SHAFT, 16);
    addMarker(g, r, DEPTH / 2 + 0.07);
  }
  return g;
}
function ringBody(N, color) {
  const g = new THREE.Group();
  g.add(new THREE.Mesh(ringGeo(N), M(color)));
  return g;
}

// ---------------------------------------------------------------- scene content
const world = new THREE.Group(); scene.add(world);
const labelGroup = new THREE.Group(); world.add(labelGroup);
const bounds = new THREE.Box3();
const focusList = [];
let update = () => {};
let showLabels = !!CFG.labels && NGEARS <= 400;

function label(text, pos, size) {
  const cv = document.createElement('canvas'); cv.width = 128; cv.height = 64;
  const c = cv.getContext('2d');
  c.fillStyle = 'rgba(14,17,23,0.78)'; c.fillRect(0, 8, 128, 48);
  c.strokeStyle = '#5aa0e6'; c.strokeRect(1, 9, 126, 46);
  c.fillStyle = '#ffffff'; c.font = 'bold 30px sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
  c.fillText(text, 64, 33);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({map: new THREE.CanvasTexture(cv), depthTest: false, transparent: true}));
  sp.scale.set(size * 2, size, 1); sp.position.copy(pos); sp.renderOrder = 10;
  labelGroup.add(sp);
}
function grow(p, rad) {
  bounds.expandByPoint(new THREE.Vector3(p.x - rad, p.y - rad, p.z - rad));
  bounds.expandByPoint(new THREE.Vector3(p.x + rad, p.y + rad, p.z + rad));
}

if (CFG.type === 'train') {
  const items = CFG.items, n = items.length, spins = [];
  const colorFor = (it, i) => it.kind === 'rack' ? 0x9aa4ad : it.kind === 'worm' ? 0xe0b030 :
        it.kind === 'wheel' ? 0xb87333 : it.kind === 'ring' ? 0x5b8db8 : palette[i % palette.length];
  items.forEach((it, i) => {
    const base = new THREE.Group(), spin = new THREE.Group(); base.add(spin);
    const ex = new THREE.Vector3(...it.ex), ez = new THREE.Vector3(...it.ez);
    const ey = new THREE.Vector3().crossVectors(ez, ex);
    base.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(ex, ey, ez));
    const P = new THREE.Vector3(...it.p); base.position.copy(P);
    const col = colorFor(it, i), r = it.N / 2;
    let rad = r + 4;
    switch (it.kind) {
      case 'helical': spin.add(spurBody(it.N, col, it.tw || 0)); break;
      case 'bevel': {
        const b = bevelGeo(it.N, it.delta || 45);
        spin.add(new THREE.Mesh(b.geo, M(col)));
        if (!SIMPLE) {
          addCyl(spin, Math.max(r * 0.2, 1.3), -0.3, 2.2, HUB, 32);
          addCyl(spin, 0.8, -b.zf - 0.5, DEPTH + 3, SHAFT, 16);
          addMarker(spin, r, 0.07);
        }
        break; }
      case 'worm': {
        const s = Math.max(1, it.N);
        spin.add(new THREE.Mesh(wormGeo(s), M(col)));
        addCyl(spin, 1.2, -WORM_LEN / 2 - 3, WORM_LEN / 2 + 3, SHAFT, 16);
        rad = Math.max(CFG.q / 2 + 3, WORM_LEN / 2 + 3); break; }
      case 'wheel': {
        const s = Math.max(1, items[it.parent].N), tw = DEPTH * (s / CFG.q) / r;
        spin.add(spurBody(it.N, col, tw)); break; }
      case 'ring':
        spin.add(ringBody(it.N, col)); rad = r + 7; break;
      case 'rack': {
        const Hh = Math.max(1.6 * r + 12, 30);
        spin.add(new THREE.Mesh(rackGeo(Hh), M(col)));
        rad = Hh; break; }
      default: spin.add(spurBody(it.N, col, 0));
    }
    world.add(base); spins.push(spin);
    grow(P, rad); focusList.push({c: P.clone(), rad: rad});
    if (it.mate) {                                    // shaft joining two gears of a compound train
      const pp = new THREE.Vector3(...items[it.parent].p), len = pp.distanceTo(P);
      const m = new THREE.Mesh(cached('unitcyl', () => new THREE.CylinderGeometry(0.9, 0.9, 1, 20)), M(0x6b727a));
      m.scale.y = len; m.position.copy(pp).add(P).multiplyScalar(0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), ez.clone()); world.add(m);
    }
    label('G' + (i + 1), P.clone().addScaledVector(ez, DEPTH / 2 + 3), Math.max(3, Math.min(r * 0.45, 14)));
  });
  const ang = new Float64Array(n);
  update = function (t) {
    for (let i = 0; i < n; i++) {
      const it = items[i];
      if (i === 0) ang[0] = t;
      else if (it.kind === 'rack') {
        ang[i] = 0;
        const d = it.s0 + it.rp * ang[it.parent];
        spins[i].position.x = ((d % PI) + PI) % PI;      // endless rack: teeth repeat every pi
        continue;
      } else ang[i] = it.c + it.k * it.ratio * ang[it.parent];
      spins[i].rotation.z = ang[i];
    }
  };
} else {                                                 // ---- planetary stages stacked on one axis
  const stages = CFG.stages, DZ = DEPTH + 9, anim = [];
  stages.forEach((S, k) => {
    const grp = new THREE.Group(); grp.position.z = k * DZ; world.add(grp);
    const Zs = S.Zs, Zr = S.Zr, Zp = (Zr - Zs) / 2, np = S.n, R = (Zs + Zp) / 2, w = S.w;
    const sun = spurBody(Zs, 0xc0792b); grp.add(sun);
    const ring = ringBody(Zr, 0x5b8db8); grp.add(ring);
    const thr0 = PI * (Zp - 2) / Zr;
    const carrier = new THREE.Group(); grp.add(carrier);
    const plate = new THREE.Mesh(cyl(R + 3, 0.6, 48),
      M(0x888888, {transparent: true, opacity: 0.35})); plate.position.z = -DEPTH / 2 - 1.5; carrier.add(plate);
    const planets = [], thp0 = [], phi0 = [];
    for (let j = 0; j < np; j++) {
      const ph = TAU * j / np; phi0.push(ph);
      thp0.push(((Zs + Zp) * ph + PI * (Zp - 1)) / Zp);
      const p = spurBody(Zp, palette[(j + 2) % palette.length]); grp.add(p); planets.push(p);
      const pin = new THREE.Mesh(cyl(0.8, 1.8, 16), M(0x4a5056));
      pin.position.set(R * Math.cos(ph), R * Math.sin(ph), -DEPTH / 2 - 0.8); carrier.add(pin);
    }
    const Ro = Zr / 2 + 4.25, c = new THREE.Vector3(0, 0, k * DZ);
    grow(c, Ro + 2); focusList.push({c: c, rad: Ro + 2});
    label('Stage ' + (k + 1), new THREE.Vector3(0, -Ro, k * DZ + DEPTH / 2 + 2), Math.max(4, Ro * 0.18));
    anim.push(t => {
      const ths = t * w.sun, thr = t * w.ring, thc = t * w.carrier;
      sun.rotation.z = ths; ring.rotation.z = thr + thr0; carrier.rotation.z = thc;
      planets.forEach((p, j) => {
        const phi = thc + phi0[j];
        p.position.set(R * Math.cos(phi), R * Math.sin(phi), 0);
        p.rotation.z = thc - (ths - thc) * Zs / Zp + thp0[j];
      });
    });
  });
  update = t => anim.forEach(f => f(t));
}
labelGroup.visible = showLabels;
document.getElementById('bLab').className = showLabels ? 'on' : '';
const nFocus = focusList.length;
const gi = document.getElementById('gi'); gi.max = nFocus;
if (nFocus <= 1) document.getElementById('gwrap').style.display = 'none';
document.getElementById('hud').innerHTML = (CFG.title || '') + (CFG.note ? '<br>' + CFG.note : '') +
  '<br>Left-drag: rotate &bull; Right-drag / Pan button: move &bull; Wheel / pinch: zoom';

// ---------------------------------------------------------------- camera
const target = new THREE.Vector3(); let az = -0.9, el_ = 0.6, rad_ = 100;
const center = new THREE.Vector3(); bounds.getCenter(center);
const bR = Math.max(bounds.getSize(new THREE.Vector3()).length() / 2, 5);
function cam() {
  const ce = Math.cos(el_);
  camera.position.set(target.x + rad_ * ce * Math.cos(az), target.y + rad_ * ce * Math.sin(az), target.z + rad_ * Math.sin(el_));
  camera.lookAt(target);
  camera.near = Math.max(rad_ * 0.01, 0.05); camera.far = (rad_ + bR) * 4;
  camera.updateProjectionMatrix();
}
function distFor(radius) {
  const aspect = W() / H(), vf = 20 * PI / 180, hf = Math.atan(Math.tan(vf) * aspect);
  return radius * 1.15 / Math.sin(Math.min(vf, hf));
}
function fit(a, e) {
  if (a !== undefined) { az = a; el_ = e; }
  target.copy(center); rad_ = distFor(bR); cam();
}
function focus(i) {
  i = ((i % nFocus) + nFocus) % nFocus; gi.value = i + 1;
  const f = focusList[i]; target.copy(f.c); rad_ = distFor(f.rad * 1.3); cam();
}
let curGear = 0;
document.getElementById('bFit').onclick = () => fit();
document.getElementById('bIso').onclick = () => fit(-0.9, 0.6);
document.getElementById('bTop').onclick = () => fit(-PI / 2, 1.5);
document.getElementById('bSide').onclick = () => fit(-PI / 2, 0.0);
const bPlay = document.getElementById('bPlay'); let playing = true;
bPlay.onclick = () => { playing = !playing; bPlay.textContent = playing ? 'Pause' : 'Play'; bPlay.className = playing ? 'on' : ''; };
document.getElementById('bLab').onclick = function () {
  labelGroup.visible = !labelGroup.visible; this.className = labelGroup.visible ? 'on' : ''; };
let panMode = false;
document.getElementById('bPan').onclick = function () { panMode = !panMode; this.className = panMode ? 'on' : ''; };
document.getElementById('bGo').onclick = () => { curGear = (parseInt(gi.value) || 1) - 1; focus(curGear); };
gi.addEventListener('keydown', e => { if (e.key === 'Enter') document.getElementById('bGo').onclick(); });
document.getElementById('bPrev').onclick = () => { curGear = (parseInt(gi.value) || 1) - 2; focus(curGear); };
document.getElementById('bNext').onclick = () => { curGear = (parseInt(gi.value) || 1); focus(curGear); };

const cv = renderer.domElement; cv.style.touchAction = 'none';
const ptrs = new Map(); let lastD = 0;
function pan(dx, dy) {
  const k = 2 * rad_ * Math.tan(20 * PI / 180) / H();
  const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0);
  const up = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
  target.addScaledVector(right, -dx * k).addScaledVector(up, dy * k); cam();
}
function zoom(f) { rad_ = Math.min(Math.max(rad_ * f, 1.5), bR * 12); cam(); }
cv.addEventListener('pointerdown', e => {
  cv.setPointerCapture(e.pointerId);
  ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY, b: e.button, sh: e.shiftKey}); });
cv.addEventListener('pointermove', e => {
  const p = ptrs.get(e.pointerId); if (!p) return;
  const dx = e.clientX - p.x, dy = e.clientY - p.y; p.x = e.clientX; p.y = e.clientY;
  if (ptrs.size === 1) {
    if (p.b === 2 || p.b === 1 || p.sh || panMode) pan(dx, dy);
    else { az -= dx * 0.008; el_ = Math.max(-1.5, Math.min(1.5, el_ + dy * 0.008)); cam(); }
  } else if (ptrs.size === 2) {
    const a = [...ptrs.values()], d = Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y);
    if (lastD > 0 && d > 0) zoom(lastD / d); lastD = d;
  } });
const endp = e => { ptrs.delete(e.pointerId); lastD = 0; };
cv.addEventListener('pointerup', endp); cv.addEventListener('pointercancel', endp);
cv.addEventListener('contextmenu', e => e.preventDefault());
cv.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(e.deltaY * 0.0015)); }, {passive: false});
window.addEventListener('resize', () => { renderer.setSize(W(), H()); camera.aspect = W() / H(); cam(); });

// ---------------------------------------------------------------- PNG snapshot
document.getElementById('bSnap').onclick = () => {
  const w = W(), h = H();
  renderer.setPixelRatio(2); renderer.setSize(w, h);
  renderer.render(scene, camera);
  const url = renderer.domElement.toDataURL('image/png');
  renderer.setPixelRatio(window.devicePixelRatio || 1); renderer.setSize(w, h);
  document.getElementById('ovimg').src = url;
  document.getElementById('ovdl').href = url;
  document.getElementById('ov').style.display = 'flex';
};
document.getElementById('ovx').onclick = () => { document.getElementById('ov').style.display = 'none'; };

fit();
let t = 0;
(function loop() {
  requestAnimationFrame(loop);
  if (playing) t += 0.01 * SPEED;
  update(t);
  renderer.render(scene, camera);
})();
})();
</script>
"""


def build_html(cfg, speed=1.0, labels=True, standalone=False):
    cfg = dict(cfg)
    cfg["labels"] = bool(labels)
    html = (_HTML.replace("__CFG__", json.dumps(cfg)).replace("__DEPTH__", str(DEPTH))
            .replace("__SPEED__", str(float(speed))))
    if standalone:
        html = "<!doctype html><html><head><meta charset='utf-8'><title>Gear train 3D</title></head><body>" + html + "</body></html>"
    return html


def show(cfg, speed=1.0, height=640, labels=True):
    components.html(build_html(cfg, speed, labels), height=height)


def train_cfg(items, q, title="", note=""):
    return {"type": "train", "items": items, "q": float(q), "title": title, "note": note}


def planetary_cfg(stage_rows, rpm, n_draw, title=""):
    """stage_rows: list of dicts Zs, Zr, Planets, Mode.  Returns (cfg, notes).
    Speeds cascade through all stages; only the first n_draw valid stages are drawn."""
    cur, stages, notes = Fraction(str(rpm)), [], []
    for k, s in enumerate(stage_rows, 1):
        Zs, Zr, npl = int(s["Zs"]), int(s["Zr"]), int(s["Planets"])
        if Zr <= Zs or (Zr - Zs) % 2:
            notes.append(f"Stage {k} not drawn (needs Zr > Zs and Zr − Zs even).")
            continue
        sp, _, outm = ge.planetary_stage(Zs, Zr, s["Mode"], cur)
        if len(stages) < n_draw:
            mx = max(abs(sp[m]) for m in ("sun", "ring", "carrier")) or Fraction(1)
            stages.append({"Zs": Zs, "Zr": Zr, "n": npl,
                           "w": {m: float(sp[m] / mx) for m in ("sun", "ring", "carrier")}})
        cur = sp[outm]
    return {"type": "planetary", "stages": stages, "title": title,
            "note": "Each stage is animated in true proportion between its own sun / ring / carrier."}, notes
