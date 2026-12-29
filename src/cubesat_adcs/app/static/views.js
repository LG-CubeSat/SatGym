// The two 3D views. World axes are inertial J2000 with z up.
import * as THREE from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";
import { color } from "./charts.js";

const EARTH_KM = 6378.137;
const vec = (a) => new THREE.Vector3(...a);

class View {
  constructor(canvas, eye) {
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
    this.renderer.setClearColor(color("surface"));
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(38, 1, 0.01, 100);
    this.camera.up.set(0, 0, 1);
    this.camera.position.copy(vec(eye));
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;
    this.controls.enablePan = false;
  }

  draw() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    if (w !== this.w || h !== this.h) {
      [this.w, this.h] = [w, h];
      this.renderer.setPixelRatio(devicePixelRatio);
      this.renderer.setSize(w, h, false);
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
    }
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }
}

function label(text, size) {
  const canvas = document.createElement("canvas");
  canvas.width = 256; canvas.height = 64;
  const c = canvas.getContext("2d");
  c.font = "500 34px system-ui, sans-serif";
  c.fillStyle = color("text");
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.fillText(text, 128, 32);
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map, depthTest: false, transparent: true }));
  s.scale.set(size * 4, size, 1);
  return s;
}

class Arrow extends THREE.Group {
  constructor(text, hex, length) {
    super();
    const material = new THREE.MeshBasicMaterial({ color: hex });
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.009, length - 0.08, 10), material);
    shaft.position.y = (length - 0.08) / 2;
    const tip = new THREE.Mesh(new THREE.ConeGeometry(0.028, 0.08, 16), material);
    tip.position.y = length - 0.04;
    const name = label(text, 0.13);
    name.position.y = length + 0.09;
    this.add(shaft, tip, name);
    this.material = material;
  }
  point(v) { this.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.clone().normalize()); }
}

export class AttitudeView extends View {
  constructor(canvas) {
    super(canvas, [2.5, -2.3, 1.7]);
    this.frame = "inertial";
    this.world = new THREE.Group();
    this.body = new THREE.Group();
    this.world.add(this.body);
    this.scene.add(this.world, new THREE.AmbientLight(0xffffff, 0.9));
    this.sunLight = new THREE.DirectionalLight(0xffffff, 2.4);
    this.world.add(this.sunLight, this.sunLight.target);
    this.arrows = {
      sun: new Arrow("Sun", 0xd28e05, 1.15),
      field: new Arrow("Field", 0xe24d8b, 1.15),
      nadir: new Arrow("Earth", 0x9887ef, 1.15),
    };
    this.world.add(...Object.values(this.arrows));
  }

  load(meta) {
    this.body.clear();
    const s = 1.0 / Math.max(...meta.size_m), [x, y, z] = meta.size_m.map((v) => v * s);
    const box = new THREE.BoxGeometry(x, y, z);
    this.body.add(new THREE.Mesh(box, new THREE.MeshStandardMaterial({ color: 0x6d7681, roughness: 0.6 })));
    // Solar cells on the four long sides.
    const cell = new THREE.MeshStandardMaterial({ color: 0x1b2c4d, roughness: 0.35 });
    for (const [px, py, w] of [[x, 0, y], [-x, 0, y], [0, y, x], [0, -y, x]]) {
      const units = Math.max(1, Math.round(z / Math.min(x, y)));
      for (let i = 0; i < units; i++) {
        const long = (z / units) * 0.86;
        const size = px ? [0.006, w * 0.84, long] : [w * 0.84, 0.006, long];
        const panel = new THREE.Mesh(new THREE.BoxGeometry(...size), cell);
        panel.position.set(px / 2, py / 2, z * ((i + 0.5) / units - 0.5));
        this.body.add(panel);
      }
    }
    this.body.add(new THREE.LineSegments(new THREE.EdgesGeometry(box), new THREE.LineBasicMaterial({ color: 0xb8bec6 })));
    [["x", [1, 0, 0]], ["y", [0, 1, 0]], ["z", [0, 0, 1]]].forEach(([name, axis]) => {
      const a = new Arrow(name, color(name), 0.82);
      a.point(vec(axis));
      this.body.add(a);
    });
    this.cones = {};
    for (const sensor of meta.sensors) {
      if (!sensor.boresight) continue;
      const half = THREE.MathUtils.degToRad(Math.min(sensor.half_angle_deg ?? 8, 60)), long = 0.55;
      const shape = new THREE.ConeGeometry(long * Math.tan(half), long, 40, 1, true);
      shape.translate(0, -long / 2, 0);
      const cone = new THREE.Mesh(shape, new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.1, side: THREE.DoubleSide, depthWrite: false }));
      cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), vec(sensor.boresight));
      this.body.add(cone);
      this.cones[sensor.name] = cone;
    }
  }

  update(s) {
    // q_BN used as an active rotation turns body axes into inertial ones.
    this.body.quaternion.set(s.q[1], s.q[2], s.q[3], s.q[0]);
    const r = vec(s.r).normalize(), v = vec(s.v);
    this.arrows.sun.point(vec(s.sun));
    this.arrows.sun.material.color.set(s.lit > 0 ? 0xd28e05 : 0x5a5a5a);
    this.arrows.field.point(vec(s.field_N));
    this.arrows.nadir.point(r.clone().negate());
    this.sunLight.position.copy(vec(s.sun)).multiplyScalar(5);
    this.sunLight.intensity = 2.4 * s.lit;
    for (const [name, cone] of Object.entries(this.cones ?? {}))
      cone.material.color.set(s.sensors[name]?.valid ? 0x0aac23 : 0x777777);
    if (this.frame === "orbit") {
      const side = r.clone().cross(v).normalize(), ahead = side.clone().cross(r);
      this.world.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(ahead, side.negate(), r).transpose());
    } else this.world.quaternion.identity();
  }
}

export class OrbitView extends View {
  constructor(canvas) {
    super(canvas, [2.7, -2.5, 1.7]);
    this.controls.minDistance = 1.4;
    this.controls.maxDistance = 12;
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.35));
    this.sun = new THREE.DirectionalLight(0xffffff, 3);
    const shape = new THREE.SphereGeometry(1, 96, 64);
    shape.rotateX(Math.PI / 2); // poles along z, longitude 0 along x
    this.earth = new THREE.Mesh(shape, new THREE.MeshLambertMaterial({ color: 0xffffff }));
    this.earth.matrixAutoUpdate = false;
    this.path = new THREE.LineLoop(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0x9c9c9c }));
    this.craft = new THREE.Mesh(new THREE.SphereGeometry(0.022, 16, 12), new THREE.MeshBasicMaterial({ color: 0xffffff }));
    this.scene.add(this.sun, this.earth, this.path, this.craft);
    this.paint();
  }

  async paint() {
    const land = await (await fetch("vendor/land.json")).json();
    const canvas = document.createElement("canvas");
    canvas.width = 2048; canvas.height = 1024;
    const c = canvas.getContext("2d");
    c.fillStyle = "#1c3a5c";
    c.fillRect(0, 0, 2048, 1024);
    const X = (lon) => ((lon + 180) / 360) * 2048, Y = (lat) => ((90 - lat) / 180) * 1024;
    c.fillStyle = "#66785a";
    for (const ring of land) {
      c.beginPath();
      for (const [lon, lat] of ring) c.lineTo(X(lon), Y(lat));
      c.fill();
    }
    c.strokeStyle = "rgba(255,255,255,.13)";
    for (let d = -150; d < 180; d += 30) { c.beginPath(); c.moveTo(X(d), 0); c.lineTo(X(d), 1024); c.stroke(); }
    for (let d = -60; d < 90; d += 30) { c.beginPath(); c.moveTo(0, Y(d)); c.lineTo(2048, Y(d)); c.stroke(); }
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 8;
    this.earth.material.map = map;
    this.earth.material.needsUpdate = true;
  }

  update(s) {
    if (!this.aimed) { // start on the side of the Earth where the spacecraft is
      this.aimed = true;
      const up = vec(s.r).normalize();
      this.camera.position.copy(up.multiplyScalar(3.6)).add(new THREE.Vector3(0.9, -0.9, 1.1));
    }
    const e = s.earth; // rows: Earth-fixed axes in inertial components
    this.earth.matrix.makeBasis(vec(e.slice(0, 3)), vec(e.slice(3, 6)), vec(e.slice(6, 9)));
    this.earth.matrixWorldNeedsUpdate = true;
    this.sun.position.copy(vec(s.sun)).multiplyScalar(10);
    this.craft.position.copy(vec(s.r)).divideScalar(EARTH_KM);
    this.craft.material.color.set(s.lit > 0 ? 0xffffff : 0x8a8a8a);
    this.path.geometry.setFromPoints(ellipse(vec(s.r), vec(s.v)));
  }
}

// The unperturbed orbit through this state, in Earth radii.
function ellipse(r, v) {
  const mu = 398600.4418, h = r.clone().cross(v), dist = r.length();
  const e = v.clone().cross(h).divideScalar(mu).sub(r.clone().divideScalar(dist)), ecc = e.length();
  const p = h.lengthSq() / mu, x = ecc > 1e-6 ? e.clone().normalize() : r.clone().normalize();
  const y = h.clone().normalize().cross(x), out = [];
  for (let i = 0; i < 240; i++) {
    const f = (i / 240) * 2 * Math.PI, d = p / (1 + ecc * Math.cos(f)) / EARTH_KM;
    out.push(x.clone().multiplyScalar(d * Math.cos(f)).addScaledVector(y, d * Math.sin(f)));
  }
  return out;
}
