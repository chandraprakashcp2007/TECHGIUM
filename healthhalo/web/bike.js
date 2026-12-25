// Procedural electric motorcycle: drawn from code, not a model of any real product.
import * as THREE from "./vendor/three.module.js";
import { OrbitControls } from "./vendor/OrbitControls.js";
import { RoundedBoxGeometry } from "./vendor/RoundedBoxGeometry.js";

const V = (x, y, z = 0) => new THREE.Vector3(x, y, z);
const ACCENT = 0x1fe0c8;
const clamp = (x) => Math.min(1, Math.max(0, x));
const ramp = (t, a, b) => { const k = clamp((t - a) / (b - a)); return k * k * (3 - 2 * k); };
const mix = (a, b, k) => a + (b - a) * k;

function glowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d"), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.18, "rgba(255,255,255,.55)");
  r.addColorStop(0.5, "rgba(255,255,255,.12)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}
function roadTexture() {
  const c = document.createElement("canvas");
  c.width = 512; c.height = 512;
  const g = c.getContext("2d");
  g.fillStyle = "#14181b"; g.fillRect(0, 0, 512, 512);
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let k = 0; k < 9000; k++) {
    const v = 14 + random() * 26;
    g.fillStyle = `rgba(${v + 6},${v + 10},${v + 12},.55)`;
    g.fillRect(random() * 512, random() * 512, 1.6, 1.6);
  }
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}
function studio(renderer) {
  // Light strips in a dark room, used only for reflections.
  const room = new THREE.Scene();
  const strip = (w, h, d, x, y, z, level, tint = 0xffffff) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshBasicMaterial({ color: new THREE.Color(tint).multiplyScalar(level) }));
    m.position.set(x, y, z); room.add(m);
  };
  room.background = new THREE.Color(0x030405);
  strip(9, 0.12, 0.9, 0, 4.4, 0, 14); strip(7, 0.5, 0.1, 0, 2.6, -5, 5, 0xbfe9ff); strip(5, 0.25, 0.1, 1, 1.6, 5, 4);
  strip(0.1, 2.4, 0.5, 6, 1.8, 1.5, 7); strip(0.1, 2, 1.2, -6, 1.6, -1, 4, 0x7ff0e0);
  const pm = new THREE.PMREMGenerator(renderer);
  const map = pm.fromScene(room, 0.03).texture;
  pm.dispose();
  return map;
}

function buildBike() {
  const bike = new THREE.Group(), parts = [], wheels = [], tint = {};
  const std = (color, metalness, roughness, extra = {}) => new THREE.MeshPhysicalMaterial({ color, metalness, roughness, ...extra });
  const shell = std(0x1a242a, 0.6, 0.24, { clearcoat: 1, clearcoatRoughness: 0.08, transparent: true });
  const trim = std(0x0d9384, 0.6, 0.25, { clearcoat: 1, clearcoatRoughness: 0.08, transparent: true });
  const dark = std(0x15191c, 0.4, 0.5), rubber = std(0x101214, 0, 0.8), alloy = std(0x9aa5ab, 1, 0.28);
  const graphite = std(0x5b666c, 0.9, 0.36), leather = std(0x101214, 0, 0.72, { transparent: true });
  const caseMat = std(0x36424a, 0.85, 0.36, { transparent: true });
  const glow = (color) => new THREE.MeshBasicMaterial({ color, toneMapped: false });

  const add = (geometry, material, x = 0, y = 0, z = 0, parent = bike) => {
    const m = new THREE.Mesh(geometry, material);
    m.position.set(x, y, z); m.castShadow = true; parent.add(m);
    return m;
  };
  const rod = (a, b, r, material, parent = bike, r2 = r) => {
    const m = add(new THREE.CylinderGeometry(r2, r, a.distanceTo(b), 20), material, 0, 0, 0, parent);
    m.position.copy(a).lerp(b, 0.5);
    m.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
    return m;
  };
  const tube = (points, r, material, parent = bike) =>
    add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), 40, r, 12), material, 0, 0, 0, parent);
  const slab = (draw, width, material, bevel = 0.03, parent = bike) => {
    const shape = new THREE.Shape(); draw(shape);
    const g = new THREE.ExtrudeGeometry(shape, { depth: width - bevel * 2, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 6, curveSegments: 90 });
    g.translate(0, 0, -(width - bevel * 2) / 2);
    return add(g, material, 0, 0, 0, parent);
  };
  const part = (object, dx, dy, dz) => { parts.push({ object, home: object.position.clone(), out: V(dx, dy, dz) }); return object; };

  // wheels
  for (const [x, wide] of [[0.72, 0.062], [-0.72, 0.082]]) {
    const w = new THREE.Group();
    w.position.set(x, 0.315, 0); bike.add(w); wheels.push(w);
    const profile = [];
    for (let k = 0; k <= 16; k++) { const a = Math.PI * (k / 16); profile.push(new THREE.Vector2(0.247 + Math.sin(a) * 0.068, -Math.cos(a) * wide)); }
    add(new THREE.LatheGeometry(profile, 72), rubber, 0, 0, 0, w).rotation.x = Math.PI / 2;
    const rim = [[0.222, -wide * 0.86], [0.252, -wide * 0.92], [0.246, -wide * 0.5], [0.226, 0], [0.246, wide * 0.5], [0.252, wide * 0.92], [0.222, wide * 0.86]];
    add(new THREE.LatheGeometry(rim.map(([a, b]) => new THREE.Vector2(a, b)), 72), graphite, 0, 0, 0, w).rotation.x = Math.PI / 2;
    for (const side of [-1, 1]) add(new THREE.TorusGeometry(0.249, 0.0028, 8, 96), trim, 0, 0, side * wide * 0.94, w);
    add(new THREE.CylinderGeometry(0.04, 0.04, 0.13, 32), alloy, 0, 0, 0, w).rotation.x = Math.PI / 2;
    for (let k = 0; k < 5; k++) for (const lean of [-0.17, 0.17]) {
      const a = (k / 5) * Math.PI * 2, e = a + lean;
      rod(V(Math.cos(a) * 0.036, Math.sin(a) * 0.036), V(Math.cos(e) * 0.232, Math.sin(e) * 0.232), 0.0125, graphite, w, 0.009);
    }
    for (const side of x > 0 ? [-1, 1] : [1]) {
      add(new THREE.RingGeometry(0.098, 0.152, 64, 1), std(0x8d979c, 1, 0.32, { side: THREE.DoubleSide }), 0, 0, side * 0.076, w);
      for (let k = 0; k < 6; k++) rod(V(Math.cos(k * 1.047) * 0.03, Math.sin(k * 1.047) * 0.03, side * 0.07), V(Math.cos(k * 1.047 + 0.3) * 0.104, Math.sin(k * 1.047 + 0.3) * 0.104, side * 0.076), 0.005, dark, w);
    }
  }
  // fork, bars, headlight
  for (const z of [-0.105, 0.105]) {
    rod(V(0.72, 0.315, z), V(0.625, 0.62, z), 0.019, alloy);
    rod(V(0.655, 0.525, z), V(0.49, 1.045, z), 0.027, graphite);
    add(new RoundedBoxGeometry(0.075, 0.1, 0.03, 4, 0.012), dark, 0.655, 0.36, z * 0.93);
  }
  add(new RoundedBoxGeometry(0.09, 0.028, 0.27, 4, 0.012), dark, 0.505, 1.0, 0).rotation.z = 0.3;
  add(new RoundedBoxGeometry(0.09, 0.028, 0.27, 4, 0.012), dark, 0.56, 0.83, 0).rotation.z = 0.3;
  tube([V(0.36, 1.085, -0.39), V(0.45, 1.1, -0.2), V(0.475, 1.075, 0), V(0.45, 1.1, 0.2), V(0.36, 1.085, 0.39)], 0.012, dark);
  for (const z of [-1, 1]) {
    rod(V(0.385, 1.091, z * 0.27), V(0.355, 1.084, z * 0.4), 0.018, rubber);
    tube([V(0.44, 1.085, z * 0.24), V(0.47, 1.075, z * 0.31), V(0.44, 1.07, z * 0.39)], 0.005, alloy);
  }
  const dash = add(new RoundedBoxGeometry(0.015, 0.075, 0.13, 4, 0.006), dark, 0.47, 1.13, 0); dash.rotation.z = 0.75;
  tint.dash = glow(ACCENT);
  add(new THREE.PlaneGeometry(0.105, 0.05), tint.dash, 0.461, 1.139, 0).rotation.set(-Math.PI / 2 - 0.1, -0.82, -Math.PI / 2);
  add(new THREE.SphereGeometry(0.096, 40, 24, 0, Math.PI * 2, 0, Math.PI / 2), shell, 0.615, 0.93, 0).rotation.z = Math.PI / 2;
  add(new THREE.CylinderGeometry(0.096, 0.096, 0.035, 48), shell, 0.63, 0.93, 0).rotation.z = Math.PI / 2;
  tint.head = glow(0xffffff); tint.core = glow(0xffffff);
  add(new THREE.TorusGeometry(0.074, 0.0085, 14, 80, 5.5), tint.head, 0.655, 0.93, 0).rotation.set(0, Math.PI / 2, 2.0, "YXZ");
  add(new THREE.CircleGeometry(0.03, 32), tint.core, 0.652, 0.93, 0).rotation.y = Math.PI / 2;
  // front and rear guards
  for (const [x, r, from, len, w] of [[0.72, 0.335, Math.PI - 0.3, 1.35, 0.11], [-0.72, 0.345, Math.PI - 1.35, 0.95, 0.14]]) {
    const points = [];
    for (let k = 0; k <= 8; k++) points.push(new THREE.Vector2(r + 0.012 * (1 - ((k - 4) / 4) ** 2), ((k - 4) / 4) * (w / 2)));
    const g = add(new THREE.LatheGeometry(points, 40, from, len), std(0x1a242a, 0.5, 0.3, { side: THREE.DoubleSide, clearcoat: 1 }), x, 0.315, 0);
    g.rotation.x = Math.PI / 2;
  }
  // frame, swingarm, pegs
  for (const z of [-1, 1]) {
    tube([V(0.5, 0.93, z * 0.05), V(0.36, 0.8, z * 0.145), V(0.0, 0.77, z * 0.16), V(-0.24, 0.62, z * 0.15), V(-0.27, 0.4, z * 0.13)], 0.018, graphite);
    tube([V(0.53, 0.84, z * 0.04), V(0.42, 0.6, z * 0.13), V(0.36, 0.38, z * 0.14), V(0.2, 0.3, z * 0.13), V(-0.2, 0.3, z * 0.13)], 0.015, graphite);
    tube([V(-0.22, 0.72, z * 0.12), V(-0.45, 0.8, z * 0.1), V(-0.68, 0.9, z * 0.05)], 0.013, graphite);
    const arm = add(new RoundedBoxGeometry(0.52, 0.062, 0.03, 4, 0.012), graphite, -0.48, 0.345, z * 0.125); arm.rotation.z = 0.09;
    rod(V(-0.24, 0.33, z * 0.13), V(-0.24, 0.33, z * 0.25), 0.011, alloy);
  }
  rod(V(-0.42, 0.42, 0), V(-0.3, 0.7, 0), 0.026, dark); 
  const coil = [];
  for (let k = 0; k <= 160; k++) { const u = k / 160, a = u * Math.PI * 14; coil.push(V(-0.42 + 0.12 * u + Math.cos(a) * 0.04, 0.43 + 0.25 * u, Math.sin(a) * 0.04)); }
  add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(coil), 320, 0.0055, 8), trim);
  // bodywork
  const cover = part(new THREE.Group(), 0, 0.42, 0); bike.add(cover);
  slab((p) => { p.moveTo(0.44, 0.93); p.bezierCurveTo(0.36, 1.03, 0.14, 1.03, 0.0, 0.93); p.bezierCurveTo(-0.08, 0.875, -0.12, 0.86, -0.16, 0.85); p.lineTo(-0.1, 0.79); p.bezierCurveTo(0.05, 0.77, 0.2, 0.77, 0.33, 0.79); p.bezierCurveTo(0.4, 0.82, 0.45, 0.88, 0.44, 0.93); }, 0.25, shell, 0.055, cover);
  for (const z of [-1, 1]) {
    const f = slab((p) => { p.moveTo(0.44, 0.9); p.lineTo(0.18, 0.93); p.lineTo(0.02, 0.86); p.lineTo(0.2, 0.845); p.lineTo(0.38, 0.72); p.lineTo(0.47, 0.8); }, 0.022, trim, 0.008, cover);
    f.position.z = z * 0.137;
  }
  const seat = part(new THREE.Group(), -0.16, 0.36, 0); bike.add(seat);
  slab((p) => { p.moveTo(0.0, 0.9); p.bezierCurveTo(-0.12, 0.84, -0.26, 0.84, -0.36, 0.89); p.bezierCurveTo(-0.46, 0.94, -0.58, 0.97, -0.68, 0.985); p.lineTo(-0.6, 0.93); p.bezierCurveTo(-0.45, 0.86, -0.3, 0.8, -0.1, 0.81); }, 0.2, leather, 0.028, seat);
  slab((p) => { p.moveTo(-0.3, 0.83); p.lineTo(-0.7, 0.985); p.lineTo(-0.75, 0.975); p.lineTo(-0.6, 0.88); p.lineTo(-0.32, 0.78); }, 0.15, shell, 0.02, seat);
  tint.tail = glow(0xff2b2b);
  add(new RoundedBoxGeometry(0.01, 0.014, 0.12, 3, 0.004), tint.tail, -0.772, 0.966, 0, seat);
  // battery pack
  const pack = new THREE.Group(); bike.add(pack); pack.position.set(0.09, 0.55, 0);
  const side = [];
  for (const z of [-1, 1]) {
    const p = part(new THREE.Group(), 0, 0, z * 0.52); pack.add(p); side.push(p);
    add(new RoundedBoxGeometry(0.5, 0.4, 0.016, 5, 0.007), caseMat, 0, 0, z * 0.128, p);
    for (let k = 0; k < 7; k++) add(new RoundedBoxGeometry(0.44, 0.012, 0.012, 3, 0.004), caseMat, 0, -0.15 + k * 0.05, z * 0.138, p);
  }
  tint.pack = glow(ACCENT);
  for (const p of side) { const z = p === side[0] ? -1 : 1; add(new RoundedBoxGeometry(0.44, 0.007, 0.006, 2, 0.002), tint.pack, 0, 0.175, z * 0.139, p); add(new RoundedBoxGeometry(0.007, 0.32, 0.006, 2, 0.002), tint.pack, 0.235, 0, z * 0.137, p); }
  part(add(new RoundedBoxGeometry(0.02, 0.4, 0.25, 4, 0.008), caseMat, 0.242, 0, 0, pack), 0.35, 0, 0);
  const lid = part(new THREE.Group(), 0, 0.5, 0); pack.add(lid);
  add(new RoundedBoxGeometry(0.5, 0.018, 0.26, 4, 0.008), caseMat, 0, 0.2, 0, lid);
  const board = part(new THREE.Group(), 0, 0.33, 0); pack.add(board);
  add(new RoundedBoxGeometry(0.36, 0.006, 0.17, 2, 0.002), std(0x0b4a3e, 0.2, 0.5), 0, 0.182, 0, board);
  for (let k = 0; k < 7; k++) add(new RoundedBoxGeometry(0.028, 0.01, 0.028, 2, 0.002), dark, -0.14 + k * 0.046, 0.19, k % 2 ? 0.035 : -0.03, board);
  const plate = part(new THREE.Group(), 0, -0.3, 0); pack.add(plate);
  add(new RoundedBoxGeometry(0.48, 0.014, 0.25, 4, 0.006), alloy, 0, -0.193, 0, plate);
  const N = [10, 4, 5], cells = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.0205, 0.0205, 0.078, 20), std(0xffffff, 0.35, 0.38, { emissive: 0xffffff, emissiveIntensity: 0 }), 200);
  const place = new THREE.Object3D();
  const layCells = (k) => {
    let n = 0;
    for (let y = 0; y < N[1]; y++) for (let x = 0; x < N[0]; x++) for (let z = 0; z < N[2]; z++) {
      place.position.set((x - 4.5) * 0.0455, (y - 1.5) * mix(0.086, 0.108, k), (z - 2) * mix(0.0455, 0.056, k));
      place.updateMatrix(); cells.setMatrixAt(n++, place.matrix);
    }
    cells.instanceMatrix.needsUpdate = true;
  };
  layCells(0); pack.add(cells);
  // controller, motor, belt
  const controller = part(new THREE.Group(), -0.42, 0.24, 0); bike.add(controller);
  add(new RoundedBoxGeometry(0.17, 0.1, 0.19, 5, 0.014), graphite, -0.3, 0.7, 0, controller);
  for (let k = 0; k < 6; k++) add(new RoundedBoxGeometry(0.01, 0.024, 0.18, 2, 0.003), alloy, -0.365 + k * 0.026, 0.757, 0, controller);
  const motor = part(new THREE.Group(), -0.12, -0.02, 0.62); bike.add(motor);
  const spin = (m) => { m.rotation.x = Math.PI / 2; return m; };
  spin(add(new THREE.CylinderGeometry(0.122, 0.122, 0.21, 56), graphite, -0.17, 0.395, 0, motor));
  for (let k = 0; k < 6; k++) spin(add(new THREE.CylinderGeometry(0.129, 0.129, 0.009, 56), alloy, -0.17, 0.395, -0.08 + k * 0.032, motor));
  tint.motor = glow(ACCENT);
  for (const z of [-1, 1]) add(new THREE.TorusGeometry(0.078, 0.0042, 10, 72), tint.motor, -0.17, 0.395, z * 0.108, motor);
  spin(add(new THREE.CylinderGeometry(0.045, 0.045, 0.24, 32), alloy, -0.17, 0.395, 0, motor));
  const belt = [];
  for (let k = 0; k < 40; k++) { const u = k / 40; const top = u < 0.5; const f = top ? u * 2 : (1 - u) * 2; const r = mix(0.045, 0.085, f); belt.push(V(mix(-0.17, -0.72, f), mix(0.395, 0.315, f) + (top ? r : -r), -0.112)); }
  add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(belt, true), 120, 0.007, 8, true), rubber);
  spin(add(new THREE.CylinderGeometry(0.085, 0.085, 0.014, 48), dark, 0, 0, -0.112, wheels[1]));
  const stand = rod(V(-0.3, 0.3, 0.12), V(-0.36, 0.02, 0.26), 0.008, dark);

  bike.traverse((o) => { if (o.isMesh) o.receiveShadow = true; });
  return { bike, stand, parts, wheels, tint, cells, layCells, pack, faded: [shell, trim, leather, caseMat], anchors: {
    "Cells": [cells, V(0.02, 0.02, 0.13)], "BMS board": [board, V(0.12, 0.19, 0.08)], "Cooling plate": [plate, V(0.18, -0.19, 0.12)],
    "Motor": [motor, V(-0.17, 0.395, 0.12)], "Motor controller": [controller, V(-0.3, 0.75, 0.09)],
    "Voltage tap": [cells, V(-0.2, -0.16, 0.13)], "Current sensor": [cells, V(0.23, -0.1, 0.13)], "Temperature sensor": [cells, V(-0.2, 0.2, 0.12)] } };
}

const DRIVE = new THREE.CatmullRomCurve3([V(0.24, 0.6, 0.16), V(0.02, 0.66, 0.17), V(-0.2, 0.7, 0.15), V(-0.3, 0.62, 0.15), V(-0.2, 0.44, 0.15), V(-0.36, 0.36, 0.15), V(-0.72, 0.315, 0.14)]);
const CHARGE = new THREE.CatmullRomCurve3([V(1.9, 0.03, 0.9), V(1.2, 0.05, 0.7), V(0.62, 0.35, 0.4), V(0.4, 0.72, 0.2), V(0.24, 0.62, 0.16), V(0.0, 0.52, 0.15)]);

// Each scene: how the machine is, and where the camera stands.
export const SCENES = {
  still: { state: { rim: 1, head: 0.8, power: 0.5 }, eye: V(1.9, 0.95, 2.35), look: V(0, 0.55, 0) },
  arrival: { state: { rim: 1, head: 1, power: 0.6, speed: 0.25 }, eye: V(2.5, 0.6, 1.9), look: V(0.1, 0.55, 0) },
  riding: { state: { rim: 1, head: 1, power: 1, speed: 1, flow: 1 }, eye: V(-0.2, 0.75, 3.0), look: V(0.05, 0.58, 0) },
  charging: { state: { rim: 0.8, head: 0.15, power: 0.8, charge: 1 }, eye: V(1.7, 0.95, 2.3), look: V(0.25, 0.5, 0.1) },
  ageing: { state: { rim: 0.9, power: 0.3, explode: 0.55, age: 1 }, eye: V(1.0, 1.05, 2.0), look: V(0.08, 0.68, 0) },
  analysis: { state: { rim: 0.6, power: 1, explode: 0.4, scan: 1 }, eye: V(1.15, 0.95, 1.85), look: V(0.05, 0.66, 0) },
  exploded: { state: { rim: 1, power: 0.7, explode: 1 }, eye: V(1.75, 1.35, 2.35), look: V(0.0, 0.68, 0.05) },
  interface: { state: { rim: 0.4, power: 1, explode: 0.25, scan: 1 }, eye: V(0.32, 0.62, 0.75), look: V(0.08, 0.58, 0) },
};
const REST = { rim: 0, head: 0, power: 0, speed: 0, flow: 0, charge: 0, explode: 0, age: 0, scan: 0, spark: 0 };

export const INTRO_SECONDS = 13;
function introState(t) {
  const flicker = t < 4.6 ? (Math.sin(t * 47) > -0.2 ? 1 : 0.15) : 1;
  return { ...REST, spark: ramp(t, 0.2, 0.5) * (1 - ramp(t, 1.7, 2.6)), rim: ramp(t, 1.4, 3.4) * 1.0,
    head: ramp(t, 3.6, 4.1) * flicker, power: ramp(t, 4.7, 6.2), flow: ramp(t, 5.4, 6.4), speed: ramp(t, 6.8, 9.6) };
}
const PATH = [ // time, eye, look
  [0, V(0.4, 0.5, 2.6), V(0.1, 0.55, 0)], [2.2, V(0.9, 0.42, 2.5), V(0.1, 0.55, 0)], [4.2, V(2.35, 0.75, 1.15), V(0.3, 0.7, 0)],
  [6.0, V(0.75, 0.75, 1.45), V(0.05, 0.55, 0)], [7.4, V(-0.75, 0.55, 1.65), V(-0.3, 0.45, 0)], [9.6, V(-0.9, 0.8, 3.1), V(0.1, 0.6, 0)],
  [11.6, V(2.2, 0.62, 2.35), V(0.05, 0.6, 0)], [13, V(1.9, 0.95, 2.35), V(0, 0.55, 0)]];

export function createStage(host, { still = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio, innerWidth < 700 ? 1.5 : 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.domElement.setAttribute("aria-hidden", "true");
  host.append(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x040608); scene.fog = new THREE.Fog(0x040608, 4.5, 15);
  scene.environment = studio(renderer); scene.environmentIntensity = 0;
  const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 60);
  const m = buildBike(), glowMap = glowTexture();
  scene.add(m.bike);
  // A mirrored copy under a slightly transparent road reads as a wet surface.
  const mirror = m.bike.clone(); mirror.scale.y = -1; scene.add(mirror);
  const mirrorWheels = m.wheels.map((w) => mirror.children[m.bike.children.indexOf(w)]);
  const road = new THREE.Mesh(new THREE.PlaneGeometry(60, 30), new THREE.MeshLambertMaterial({ map: roadTexture(), color: 0x8a9498, transparent: true, opacity: 0.9 }));
  road.material.map.repeat.set(26, 13); road.rotation.x = -Math.PI / 2; road.receiveShadow = true; scene.add(road);
  const dashes = new THREE.InstancedMesh(new THREE.PlaneGeometry(1.6, 0.07), new THREE.MeshStandardMaterial({ color: 0xb9c4c8, roughness: 0.6 }), 14);
  const streaks = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 0.012, 0.012), new THREE.MeshBasicMaterial({ color: 0x9fdcff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, fog: false }), 44);
  scene.add(dashes, streaks);
  const key = new THREE.DirectionalLight(0xd8efff, 0); key.position.set(1.5, 4, 2.6); key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024); Object.assign(key.shadow.camera, { left: -1.6, right: 1.6, top: 1.6, bottom: -1.2, near: 1, far: 9 }); key.shadow.bias = -0.0006; key.shadow.normalBias = 0.02;
  const rim = new THREE.DirectionalLight(0x67f3e0, 0); rim.position.set(-3, 2.2, -3);
  const beam = new THREE.SpotLight(0xf3fbff, 0, 14, 0.42, 0.7, 1.4); beam.position.set(0.68, 0.93, 0); beam.target.position.set(5, 0.0, 0);
  const packLight = new THREE.PointLight(ACCENT, 0, 1.8, 1.8); packLight.position.set(0.1, 0.55, 0.42);
  const sparkLight = new THREE.PointLight(0x9fe8ff, 0, 5, 1.5); sparkLight.position.set(0, 1, 0.9);
  scene.add(key, rim, beam, beam.target, packLight, sparkLight);
  const sprite = (color, x, y, z) => { const p = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowMap, color, blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0, fog: false })); p.position.set(x, y, z); scene.add(p); return p; };
  const headGlow = sprite(0xe9f7ff, 0.69, 0.93, 0), tailGlow = sprite(0xff2b2b, -0.79, 0.966, 0), packGlow = sprite(ACCENT, 0.05, 0.5, -0.35);
  const cone = new THREE.Mesh(new THREE.ConeGeometry(0.95, 4.2, 48, 1, true), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { level: { value: 0 } },
    vertexShader: "varying float k; varying float f; void main(){ k = uv.y; vec3 n = normalize(normalMatrix*normal); f = abs(dot(n, normalize(-(modelViewMatrix*vec4(position,1.)).xyz))); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
    fragmentShader: "uniform float level; varying float k; varying float f; void main(){ gl_FragColor = vec4(vec3(.85,.96,1.)*pow(k,3.)*pow(f,2.)*.22*level,1.); }" }));
  cone.geometry.translate(0, -2.1, 0); cone.position.set(0.66, 0.93, 0); cone.rotation.z = Math.PI / 2 - 0.12; scene.add(cone);
  const FLOW = 46, flowGeo = new THREE.BufferGeometry(); flowGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(FLOW * 3), 3));
  const flow = new THREE.Points(flowGeo, new THREE.PointsMaterial({ map: glowMap, color: ACCENT, size: 0.15, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, opacity: 0, fog: false }));
  flow.frustumCulled = false; scene.add(flow);
  const cable = new THREE.Mesh(new THREE.TubeGeometry(CHARGE, 60, 0.012, 10), new THREE.MeshStandardMaterial({ color: 0x15191c, roughness: 0.6, transparent: true })); scene.add(cable);
  const arcs = [0, 1, 2].map(() => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(28 * 3), 3)); const l = new THREE.Line(g, new THREE.LineBasicMaterial({ color: 0xbdf6ff, transparent: true, blending: THREE.AdditiveBlending, fog: false })); l.frustumCulled = false; scene.add(l); return l; });
  const scan = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.5), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { level: { value: 0 } },
    vertexShader: "varying vec2 p; void main(){ p = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
    fragmentShader: "uniform float level; varying vec2 p; void main(){ vec2 e=min(p,1.-p); float b=smoothstep(.02,.0,min(e.x,e.y)); gl_FragColor=vec4(vec3(.12,.88,.78)*(b*.9+.10)*level,1.); }" }));
  scan.rotation.x = Math.PI / 2; scene.add(scan);

  const orbit = new OrbitControls(camera, renderer.domElement);
  Object.assign(orbit, { enableDamping: true, enablePan: false, minDistance: 0.7, maxDistance: 5, maxPolarAngle: 1.53, enabled: false });
  const now = { ...REST }, eye = V(0, 0, 0), look = V(0, 0, 0), dummy = new THREE.Object3D(), colour = new THREE.Color();
  const teal = new THREE.Color(0x128573), amber = new THREE.Color(0xb8590f), white = new THREE.Color(0xffffff);
  let mode = "scene", target = { ...REST }, goal = SCENES.still, clock = 0, roll = 0, last = 0, frame = 0, alive = true, moving = false, onTime = null, onEnd = null;
  const wear = Array.from({ length: 200 }, (_, k) => 0.35 + 0.65 * Math.abs(Math.sin(k * 12.9898) * 43758.5453 % 1));

  function apply(t, dt) {
    const p = now;
    scene.environmentIntensity = p.rim * 1.9; key.intensity = p.rim * 2.1; rim.intensity = p.rim * 1.5; m.stand.visible = p.speed < 0.1;
    m.tint.head.color.setRGB(1, 1, 1).multiplyScalar(0.05 + p.head * 1.6); m.tint.core.color.copy(m.tint.head.color).multiplyScalar(0.8);
    beam.intensity = p.head * 26; headGlow.material.opacity = p.head * 0.85; headGlow.scale.setScalar(0.62); cone.material.uniforms.level.value = p.head * (1 - p.explode);
    m.tint.tail.color.setRGB(0.12 + p.head, 0.01, 0.01); tailGlow.material.opacity = p.head * 0.5; tailGlow.scale.set(0.3, 0.18, 1);
    const beat = 0.86 + 0.14 * Math.sin(t * 5);
    for (const k of ["pack", "motor", "dash"]) m.tint[k].color.setHex(ACCENT).multiplyScalar(0.04 + p.power * (k === "motor" ? 0.35 + p.speed : beat));
    packLight.intensity = p.power * 0.9 * beat; packGlow.material.opacity = p.power * 0.1 * (1 - p.explode); packGlow.scale.set(2.2, 1.9, 1);
    roll += p.speed * dt;
    for (const w of [...m.wheels, ...mirrorWheels]) w.rotation.z = -roll * 26;
    m.bike.position.y = p.speed * Math.sin(t * 23) * 0.0012;
    road.material.map.offset.x = (roll * 8.2 * 26 / 60) % 1;
    for (let k = 0; k < 14; k++) { dummy.position.set(((k * 4.2 - roll * 8.2) % 58.8 + 58.8) % 58.8 - 29.4, 0.004, -1.25); dummy.rotation.set(-Math.PI / 2, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix(); dashes.setMatrixAt(k, dummy.matrix); }
    for (let k = 0; k < 44; k++) { const s1 = (k * 0.618) % 1, s2 = (k * 0.414) % 1; dummy.position.set(((s1 * 26 - roll * (13 + s2 * 9)) % 26 + 26) % 26 - 13, 0.25 + s2 * 2.4, -2.4 - s1 * 3.4); dummy.rotation.set(0, 0, 0); dummy.scale.set(0.4 + p.speed * (1.6 + s2 * 2), 1, 1); dummy.updateMatrix(); streaks.setMatrixAt(k, dummy.matrix); }
    dashes.instanceMatrix.needsUpdate = streaks.instanceMatrix.needsUpdate = true; streaks.material.opacity = p.speed * 0.2; dashes.material.color.setScalar(0.12 + p.rim * 0.35);
    // exploded view
    for (const q of m.parts) q.object.position.copy(q.home).addScaledVector(q.out, p.explode);
    m.layCells(p.explode); const see = 1 - p.explode * 0.72;
    for (const f of m.faded) { f.opacity = see; f.depthWrite = see > 0.6; }
    mirror.visible = p.explode < 0.02; road.material.opacity = mirror.visible ? 0.9 : 1;
    for (let k = 0; k < 200; k++) { colour.copy(teal).lerp(amber, clamp(p.age * (0.25 + 0.75 * wear[k]) * (0.5 + 0.5 * Math.sin(t * 0.4 - 1.2)) * 1.25)).lerp(white, 0.05); m.cells.setColorAt(k, colour); }
    m.cells.instanceColor.needsUpdate = true; m.cells.material.emissive.copy(p.age > 0.5 ? amber : teal); m.cells.material.emissiveIntensity = 0.03 + p.power * 0.1;
    scan.material.uniforms.level.value = p.scan; scan.position.set(0.09, 0.55 + Math.sin(t * 1.3) * 0.26, 0);
    // energy
    const level = Math.max(p.flow, p.charge), curve = p.charge > p.flow ? CHARGE : DRIVE, pos = flowGeo.attributes.position;
    flow.material.opacity = level * 0.95; cable.visible = p.charge > 0.02; cable.material.opacity = p.charge;
    if (level > 0.01) { for (let k = 0; k < FLOW; k++) { const at = curve.getPoint((k / FLOW + t * (0.12 + p.speed * 0.3)) % 1); pos.setXYZ(k, at.x, at.y, at.z); } pos.needsUpdate = true; }
    const crack = p.spark > 0.02 && Math.sin(t * 31) + Math.sin(t * 17.3) > 0.1;
    sparkLight.intensity = crack ? p.spark * 7 : 0;
    arcs.forEach((l, n) => { l.visible = crack; if (!crack) return; const a = l.geometry.attributes.position; for (let k = 0; k < 28; k++) { const u = k / 27, e = Math.sin(u * Math.PI); a.setXYZ(k, mix(-0.85, 0.85, u), 0.62 + n * 0.12 + (Math.random() - 0.5) * 0.24 * e, 0.25 + (Math.random() - 0.5) * 0.2 * e); } a.needsUpdate = true; l.material.opacity = p.spark * 0.9; });
  }
  // Portrait screens see less sideways, so the camera steps back.
  const fit = (v) => { const a = camera.aspect; return a < 1.25 ? v.clone().sub(look).multiplyScalar(Math.min(1.9, 1.25 / a)).add(look) : v; };
  function step(time) {
    if (!alive) return;
    const dt = Math.min(0.5, (time - last) / 1000 || 0.016); // real time, so a slow device shows fewer frames and not a longer film
    last = time; clock += dt;
    if (mode === "intro") {
      Object.assign(now, introState(clock));
      let k = PATH.findIndex((x) => x[0] > clock); if (k < 1) k = clock >= PATH.at(-1)[0] ? PATH.length - 1 : 1;
      const u = ramp(clock, PATH[k - 1][0], PATH[k][0]);
      look.lerpVectors(PATH[k - 1][2], PATH[k][2], u); eye.lerpVectors(PATH[k - 1][1], PATH[k][1], u);
      onTime?.(clock);
      if (clock >= INTRO_SECONDS) { mode = "scene"; set("still"); onEnd?.(); }
    } else {
      const f = still ? 1 : 1 - Math.exp(-dt * 2.6);
      for (const key of Object.keys(now)) now[key] = mix(now[key], target[key], f);
      if (moving || !orbit.enabled) { eye.lerp(goal.eye, f); look.lerp(goal.look, f); if (eye.distanceTo(goal.eye) < 0.02) moving = false; }
    }
    if (mode === "scene" && orbit.enabled && !moving) { orbit.update(); eye.copy(camera.position); } else {
      camera.position.copy(fit(eye)); camera.lookAt(look); orbit.target.copy(look);
    }
    apply(clock, dt); renderer.render(scene, camera); api.onFrame?.();
    if (!still) frame = requestAnimationFrame(step);
  }
  function set(name) { goal = SCENES[name]; target = { ...REST, ...goal.state }; mode = "scene"; moving = true; if (still) redraw(); }
  function redraw() { cancelAnimationFrame(frame); frame = requestAnimationFrame((t) => { last = t; step(t); }); }
  function size() {
    const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); if (still) redraw();
  }
  const watch = new ResizeObserver(size); watch.observe(host);
  const visible = () => { cancelAnimationFrame(frame); if (!document.hidden && !still) redraw(); };
  document.addEventListener("visibilitychange", visible);
  orbit.addEventListener("start", () => { moving = false; }); if (still) orbit.addEventListener("change", redraw);
  const api = {
    set,
    intro(time, end) { onTime = time; onEnd = end; clock = 0; mode = "intro"; Object.assign(now, REST); redraw(); },
    skip() { if (mode === "intro") { onEnd = null; Object.assign(now, { ...REST, ...SCENES.still.state }); eye.copy(SCENES.still.eye); look.copy(SCENES.still.look); } set("still"); },
    inspect(on) { orbit.enabled = on; if (!on) moving = true; },
    turn(angle) { moving = false; const d = camera.position.clone().sub(orbit.target).applyAxisAngle(V(0, 1, 0), angle); camera.position.copy(orbit.target).add(d); eye.copy(camera.position); orbit.update(); if (still) redraw(); },
    // Where each named part is on the canvas, for HTML labels.
    labels() { return Object.entries(m.anchors).map(([name, [object, at]]) => { const p = object.localToWorld(at.clone()).project(camera); return { name, x: (p.x + 1) / 2 * host.clientWidth, y: (1 - p.y) / 2 * host.clientHeight }; }); },
    explode: () => now.explode, speed: () => now.speed, onFrame: null,
    dispose() { alive = false; cancelAnimationFrame(frame); watch.disconnect(); document.removeEventListener("visibilitychange", visible); orbit.dispose(); scene.traverse((o) => { o.geometry?.dispose(); [o.material].flat().forEach((x) => { x?.map?.dispose(); x?.dispose(); }); }); scene.environment.dispose(); renderer.dispose(); renderer.domElement.remove(); },
  };
  eye.copy(SCENES.still.eye); look.copy(SCENES.still.look); set("still"); size(); redraw();
  return api;
}
