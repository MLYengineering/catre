// The 3D view: shows the solid, moves the camera and finds what lies under the pointer.
import * as THREE from '../vendor/three/three.module.min.js';
import { PLANES, to3, sub, dot, unit, cross, add, mul } from './geom.js';

const V3 = a => new THREE.Vector3(a[0], a[1], a[2]);
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export class View {
  constructor(box) {
    this.box = box;
    this.r = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.r.setPixelRatio(Math.min(2, devicePixelRatio));
    this.r.localClippingEnabled = true;
    box.append(this.r.domElement);
    this.scene = new THREE.Scene();
    this.cam = new THREE.OrthographicCamera(-1, 1, 1, -1, -1e5, 1e5);
    this.target = [0, 0, 10]; this.size = 180; this.rot = null;
    this.look([-0.62, -0.62, 0.48]);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x9aa4b1, 2.1));
    this.sun = new THREE.DirectionalLight(0xffffff, 2.0); this.scene.add(this.sun, this.sun.target);
    this.body = new THREE.Group(); this.extra = new THREE.Group(); this.marks = new THREE.Group(); this.datum = new THREE.Group();
    this.scene.add(this.body, this.extra, this.datum, this.marks);
    this.listeners = []; this.mode = 'edges'; this.clip = null; this.mesh = null; this.planeRefs = {};
    new ResizeObserver(() => this.resize()).observe(box);
    this.controls();
    this.resize();
  }
  onDraw(f) { this.listeners.push(f); }
  resize() {
    const w = this.box.clientWidth || 1, h = this.box.clientHeight || 1;
    this.w = w; this.h = h;
    this.r.setSize(w, h, false);
    this.draw();
  }
  draw() { if (this.asked) return; this.asked = true; requestAnimationFrame(() => { this.asked = false; this.render(); }); }
  render() {
    const a = this.w / this.h, s = this.size / 2;
    Object.assign(this.cam, { left: -s * a, right: s * a, top: s, bottom: -s });
    const { f, u } = this.rot, t = this.target;
    this.cam.position.set(...add(t, mul(f, -1000)));
    this.cam.up.set(...u); this.cam.lookAt(...t);
    this.cam.near = -2e4; this.cam.far = 4e4;
    this.cam.updateProjectionMatrix(); this.cam.updateMatrixWorld();
    const side = cross(f, u);
    this.sun.position.set(...add(t, add(mul(f, -1000), add(mul(u, 500), mul(side, 350))))); this.sun.target.position.set(...t);
    this.r.render(this.scene, this.cam);
    this.listeners.forEach(l => l());
  }

  // -------------------------------------------------------- camera
  // Looks along f with u up.
  look(from, up = [0, 0, 1]) {
    const f = unit(mul(from, -1)); let u = sub(up, mul(f, dot(up, f)));
    if (Math.hypot(...u) < 1e-6) u = [0, 1, 0];
    this.rot = { f, u: unit(u) };
  }
  aim(frame, slow = true) { this.glide({ f: mul(frame.n, -1), u: frame.v }, slow); }
  glide(to, slow = true) {
    if (!slow || matchMedia('(prefers-reduced-motion: reduce)').matches) { this.rot = to; this.draw(); return; }
    const m = r => new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(V3(cross(r.f, r.u)), V3(r.u), V3(mul(r.f, -1))));
    const a = m(this.rot), b = m(to), t0 = performance.now(), ticket = this.ticket = {};
    const step = now => {
      if (this.ticket !== ticket) return;
      const k = Math.min(1, (now - t0) / 260), q = a.clone().slerp(b, k * (2 - k)), g = (x, y, z) => new THREE.Vector3(x, y, z).applyQuaternion(q).toArray();
      this.rot = k < 1 ? { u: g(0, 1, 0), f: g(0, 0, -1) } : to;
      this.draw(); if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  preset(name) {
    const P = { iso: [[-0.62, -0.62, 0.48], [0, 0, 1]], front: [[0, -1, 0], [0, 0, 1]], back: [[0, 1, 0], [0, 0, 1]], left: [[-1, 0, 0], [0, 0, 1]], right: [[1, 0, 0], [0, 0, 1]], top: [[0, 0, 1], [0, 1, 0]], bottom: [[0, 0, -1], [0, 1, 0]] }[name];
    const keep = this.rot; this.look(...P); const to = this.rot; this.rot = keep; this.glide(to);
  }
  fit(box = this.bounds) {
    const b = box || [[-50, -50, -10], [50, 50, 40]];
    this.target = mul(add(b[0], b[1]), 0.5);
    const d = sub(b[1], b[0]), s = cross(this.rot.f, this.rot.u), ext = k => Math.abs(d[0] * k[0]) + Math.abs(d[1] * k[1]) + Math.abs(d[2] * k[2]);
    this.size = Math.max(5, 1.25 * Math.max(ext(this.rot.u), ext(s) * this.h / this.w));
    this.draw();
  }
  // The part alone from the corner, as RGB bytes of a small picture. What the view shows stays as it is.
  picture(w, h, ground, times = 4) {
    const { target, size, rot, listeners } = this, [W, H] = [this.w, this.h], ratio = this.r.getPixelRatio(), groups = [this.extra, this.marks, this.datum], shown = groups.map(g => g.visible), out = document.createElement('canvas'); Object.assign(out, { width: w, height: h });
    try {
      groups.forEach(g => { g.visible = false; }); this.listeners = []; this.r.setPixelRatio(1); this.r.setSize(w * times, h * times, false); this.w = w * times; this.h = h * times; this.look([0.62, -0.62, 0.48]); this.fit(); this.render();
      const c = out.getContext('2d'); c.fillStyle = `rgb(${ground})`; c.fillRect(0, 0, w, h); c.imageSmoothingQuality = 'high'; c.drawImage(this.r.domElement, 0, 0, w, h); return c.getImageData(0, 0, w, h).data.filter((_, i) => i % 4 < 3);
    } finally { groups.forEach((g, i) => { g.visible = shown[i]; }); Object.assign(this, { target, size, rot, listeners, w: W, h: H }); this.r.setPixelRatio(ratio); this.r.setSize(W, H, false); this.render(); }
  }
  pan(dx, dy) { const k = this.size / this.h, s = cross(this.rot.f, this.rot.u); this.target = add(this.target, add(mul(s, -dx * k), mul(this.rot.u, dy * k))); this.draw(); }
  turn(dx, dy) {
    this.ticket = null;
    const side = cross(this.rot.f, this.rot.u), q = new THREE.Quaternion().setFromAxisAngle(V3(this.rot.u), -dx * 0.008).multiply(new THREE.Quaternion().setFromAxisAngle(V3(side), -dy * 0.008));
    const g = v => V3(v).applyQuaternion(q).toArray();
    this.rot = { f: unit(g(this.rot.f)), u: unit(g(this.rot.u)) }; this.draw();
  }
  zoom(k, at) {
    const p = at && this.under(at), old = this.size; this.size = Math.min(2e5, Math.max(0.05, this.size * k));
    if (p) this.target = add(p, mul(sub(this.target, p), this.size / old));
    this.draw();
  }
  // The point below a pixel in the plane through the target.
  under([x, y]) { const k = this.size / this.h, s = cross(this.rot.f, this.rot.u); return add(this.target, add(mul(s, (x - this.w / 2) * k), mul(this.rot.u, (this.h / 2 - y) * k))); }
  ray(at) { return { o: add(this.under(at), mul(this.rot.f, -2e4)), d: this.rot.f }; }
  onPlane(at, frame) { const { o, d } = this.ray(at), k = dot(d, frame.n); if (Math.abs(k) < 1e-4) return null; return add(o, mul(d, dot(sub(frame.o, o), frame.n) / k)); }
  px(p) { const k = this.h / this.size, d = sub(p, this.target), s = cross(this.rot.f, this.rot.u); return [this.w / 2 + dot(d, s) * k, this.h / 2 - dot(d, this.rot.u) * k]; }

  // Middle button moves, middle with left or right held turns, as in CATIA. Right button turns as well. Wheel zooms.
  controls() {
    const el = this.box, touches = new Map();
    let held = 0, last = null, moved = 0, pinch = 0;
    const at = e => { const b = el.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    el.addEventListener('contextmenu', e => e.preventDefault());
    el.addEventListener('pointerdown', e => {
      if (e.pointerType === 'touch') { touches.set(e.pointerId, at(e)); el.setPointerCapture(e.pointerId); last = null; pinch = 0; moved = 0; return; }
      held = e.buttons; last = at(e);
      if (e.buttons & 6) { el.setPointerCapture(e.pointerId); e.preventDefault(); }
    });
    el.addEventListener('pointermove', e => {
      if (e.pointerType === 'touch') {
        if (!touches.has(e.pointerId)) return;
        const before = touches.get(e.pointerId), now = at(e); touches.set(e.pointerId, now);
        if (touches.size === 1 && !this.busy) { this.turn(now[0] - before[0], now[1] - before[1]); this.dragged = (moved += Math.hypot(now[0] - before[0], now[1] - before[1])) > 8; }
        if (touches.size === 2) {
          const [p, q] = [...touches.values()], d = Math.hypot(p[0] - q[0], p[1] - q[1]), m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
          if (pinch) { this.zoom(pinch / d, m); if (last) this.pan(m[0] - last[0], m[1] - last[1]); }
          pinch = d; last = m; this.dragged = true;
        }
        return;
      }
      if (!last || !(e.buttons & 6)) return;
      const now = at(e), dx = now[0] - last[0], dy = now[1] - last[1]; last = now;
      held = e.buttons;
      if (held & 4 && !(held & 3)) this.pan(dx, dy); else this.turn(dx, dy);
    });
    const up = e => { if (touches.delete(e.pointerId)) { pinch = 0; last = null; if (!touches.size) setTimeout(() => { this.dragged = false; }); } if (!e.buttons) last = null; };
    el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
    el.addEventListener('wheel', e => { e.preventDefault(); this.zoom(Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * 0.004), at(e)); }, { passive: false });
  }

  // -------------------------------------------------------- the solid
  show(mesh, { threads = [] } = {}) {
    const drop = g => { g.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); }); g.clear(); };
    drop(this.body); this.mesh = mesh; this.bounds = null; this.solid = null;
    if (!mesh) { this.section(this.clip); return; }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(mesh.positions, 3)); g.setAttribute('normal', new THREE.BufferAttribute(mesh.normals, 3));
    g.setIndex(new THREE.BufferAttribute(mesh.indices, 1)); g.computeBoundingBox();
    this.bounds = [g.boundingBox.min.toArray(), g.boundingBox.max.toArray()];
    this.solid = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: css('--solid') || '#9fb4c7', roughness: 0.62, metalness: 0.12, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));
    const seg = smooth => { const p = []; for (const e of mesh.edges) if (!!e.smooth === smooth) for (let i = e.start; i < e.start + e.count - 1; i++) for (let k = 0; k < 6; k++) p.push(mesh.points[3 * i + k]); const q = new THREE.BufferGeometry(); q.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); return q; };
    this.lines = new THREE.LineSegments(seg(false), new THREE.LineBasicMaterial({ color: css('--edge') || '#17212b' }));
    this.soft = new THREE.LineSegments(seg(true), new THREE.LineBasicMaterial({ color: css('--edge') || '#17212b', transparent: true, opacity: 0.25 }));
    this.body.add(this.solid, this.lines, this.soft);
    // Threads are drawn as a line that winds along the face. The solid stays smooth, as in CATIA.
    for (const t of threads) {
      const x = unit(cross(t.d, Math.abs(t.d[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0])), y = cross(t.d, x), n = Math.min(300, t.depth / t.pitch), m = Math.max(8, Math.ceil(n * 28)), r = t.r + (t.inner ? -1 : 1) * 0.004 * t.r, p = [];
      for (let i = 0; i <= m; i++) { const a = 2 * Math.PI * n * i / m * (t.left ? -1 : 1); p.push(...add(add(t.o, mul(t.d, t.depth * i / m)), add(mul(x, r * Math.cos(a)), mul(y, r * Math.sin(a))))); }
      const q = new THREE.BufferGeometry(); q.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); this.body.add(new THREE.Line(q, new THREE.LineBasicMaterial({ color: css('--edge') || '#17212b', transparent: true, opacity: 0.55 })));
    }
    this.style(this.mode); this.section(this.clip);
  }
  style(mode) {
    this.mode = mode;
    if (this.solid) {
      this.solid.visible = mode !== 'wire'; this.lines.visible = mode !== 'shaded'; this.soft.visible = mode !== 'shaded';
      const m = this.solid.material; m.transparent = mode === 'glass'; m.opacity = mode === 'glass' ? 0.35 : 1; m.depthWrite = mode !== 'glass'; m.needsUpdate = true;
    }
    this.draw();
  }
  section(clip) {
    this.clip = clip;
    const p = clip ? [new THREE.Plane(V3(mul(clip.n, clip.flip ? 1 : -1)), (clip.flip ? -1 : 1) * clip.at)] : null;
    for (const o of this.body.children) { o.material.clippingPlanes = p; o.material.needsUpdate = true; }
    this.draw();
  }
  // Planes of the origin and of the design, and sketches that are not being edited.
  scenery({ planes, sketches }) {
    this.datum.clear(); this.planeRefs = {};
    const b = this.bounds, s = Math.max(18, b ? 0.22 * Math.max(...sub(b[1], b[0])) : 30);
    for (const { id, frame, hot } of planes) {
      const q = [[-s, -s], [s, -s], [s, s], [-s, s]].map(c => to3(frame, ...c)), g = new THREE.BufferGeometry().setFromPoints(q.map(V3)); g.setIndex([0, 1, 2, 0, 2, 3]);
      const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: css(hot ? '--pick' : '--plane'), transparent: true, opacity: hot ? 0.3 : 0.1, side: THREE.DoubleSide, depthWrite: false }));
      const l = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(q.map(V3)), new THREE.LineBasicMaterial({ color: css(hot ? '--pick' : '--plane') }));
      m.userData.plane = id; this.datum.add(m, l); this.planeRefs[id] = { frame, s };
    }
    for (const { curves, hot } of sketches) for (const pts of curves) this.datum.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts.map(V3)), new THREE.LineBasicMaterial({ color: css(hot ? '--pick' : '--sketch'), depthTest: !hot })));
    this.draw();
  }

  // -------------------------------------------------------- picking
  pick(at, want = { face: true, edge: true, plane: true }) {
    const c = new THREE.Raycaster(), { o, d } = this.ray(at); c.ray.set(V3(o), V3(d)); c.far = 1e6;
    let face = null, depth = Infinity;
    if (this.solid && this.mesh) {
      const cut = this.clip && (p => (this.clip.flip ? -1 : 1) * (dot(p.toArray(), this.clip.n) - this.clip.at) < 1e-6);
      const hit = c.intersectObject(this.solid).find(h => !cut || cut(h.point));
      if (hit) { depth = hit.distance; const i = hit.faceIndex * 3, k = this.mesh.faces.findIndex(f => i >= f.start && i < f.start + f.count); if (k >= 0) face = { k: 'face', i: k, f: this.mesh.faces[k].name, at: this.mesh.faces[k].at, kind: this.mesh.faces[k].kind, info: this.mesh.faces[k] }; }
    }
    // A corner counts within a few pixels of it, before the edges that end there.
    if (want.vertex && this.mesh) {
      const all = this.mesh.corners ??= this.mesh.edges.reduce((list, e) => { const q = j => [0, 1, 2].map(i => this.mesh.points[3 * j + i]), a = q(e.start), b = q(e.start + e.count - 1); if (Math.hypot(...sub(a, b)) > 1e-4 || e.count < 4) for (const [i, p] of [a, b].entries()) { const at = e[i ? 'p2' : 'p1'] || p, on = list.find(c => Math.hypot(...sub(c.at, at)) < 1e-3) || (list.push({ at, f: new Set() }), list.at(-1)); e.f.forEach(n => on.f.add(n)); } return list; }, []).map(c => ({ at: c.at, f: [...c.f].sort() }));
      let best = null, near = want.edge || want.face ? 5 : 12; all.forEach((c, i) => { const q = this.px(c.at), w = Math.hypot(q[0] - at[0], q[1] - at[1]); if (w < near && dot(sub(c.at, o), d) < depth + this.size * 0.02) { near = w; best = { k: 'vertex', i, f: c.f, at: c.at, info: { at: c.at, kind: 'corner' } }; } }); if (best) return best;
    }
    if (want.edge && this.mesh) {
      let best = null, near = 7;
      this.mesh.edges.forEach((e, i) => {
        let a = null;
        for (let j = e.start; j < e.start + e.count; j++) {
          const p = [this.mesh.points[3 * j], this.mesh.points[3 * j + 1], this.mesh.points[3 * j + 2]], q = this.px(p);
          if (a) { const u = [q[0] - a.q[0], q[1] - a.q[1]], l = u[0] ** 2 + u[1] ** 2 || 1, t = Math.max(0, Math.min(1, ((at[0] - a.q[0]) * u[0] + (at[1] - a.q[1]) * u[1]) / l)), w = Math.hypot(a.q[0] + t * u[0] - at[0], a.q[1] + t * u[1] - at[1]);
            if (w < near) { const z = dot(sub(add(a.p, mul(sub(p, a.p), t)), o), d); if (z < depth + this.size * 0.02) { near = w; best = { k: 'edge', i, f: e.f, at: e.at, info: e }; } } }
          a = { p, q };
        }
      });
      if (best) return best;
    }
    if (face && want.face) return face;
    if (want.plane) { const h = c.intersectObjects(this.datum.children.filter(m => m.userData.plane)).filter(h => h.distance < depth)[0]; if (h) return { k: 'plane', id: h.object.userData.plane }; }
    return null;
  }
  mark(list) {
    this.marks.clear();
    for (const { ref, color } of list) {
      if (!this.mesh) break;
      if (ref.k === 'face') {
        const f = this.mesh.faces[ref.i] && this.mesh.faces[ref.i].name === ref.f ? this.mesh.faces[ref.i] : this.mesh.faces.find(f => f.name === ref.f);
        if (!f) continue;
        const g = new THREE.BufferGeometry(); g.setAttribute('position', this.solid.geometry.attributes.position); g.setIndex(new THREE.BufferAttribute(this.mesh.indices.subarray(f.start, f.start + f.count), 1));
        this.marks.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: css(color), transparent: true, opacity: 0.5, side: THREE.DoubleSide, depthFunc: THREE.LessEqualDepth })));
      } else if (ref.k === 'vertex') {
        const m = new THREE.Mesh(new THREE.SphereGeometry(this.size / this.h * 4.5, 16, 12), new THREE.MeshBasicMaterial({ color: css(color), depthTest: false })); m.position.copy(V3(ref.at)); this.marks.add(m);
      } else if (ref.k === 'edge') {
        const key = (ref.f || []).join('|'), e = this.mesh.edges.filter(e => e.f.join('|') === key).sort((a, b) => ref.at ? Math.hypot(...sub(a.at, ref.at)) - Math.hypot(...sub(b.at, ref.at)) : 0)[0];
        if (!e) continue;
        const w = this.size / this.h * 1.6, pts = []; for (let j = e.start; j < e.start + e.count; j++) pts.push(new THREE.Vector3(this.mesh.points[3 * j], this.mesh.points[3 * j + 1], this.mesh.points[3 * j + 2]));
        const path = new THREE.CurvePath(); for (let j = 0; j + 1 < pts.length; j++) path.add(new THREE.LineCurve3(pts[j], pts[j + 1]));
        this.marks.add(new THREE.Mesh(new THREE.TubeGeometry(path, Math.max(1, pts.length - 1) * 2, w, 6), new THREE.MeshBasicMaterial({ color: css(color), depthTest: false })));
      }
    }
    this.draw();
  }
}
