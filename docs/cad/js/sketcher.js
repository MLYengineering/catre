// The sketcher: draws on a plane in the view, sets constraints and keeps them solved.
import { to3, to2, arc3, dot, sub } from './geom.js';
import { table, curve, splinePoints, chains, crossings, sampled, ovalAt, ovalAngle } from './profile.js';
import { settle, KINDS, FIXED, wordOf, rimOf, reached } from './solver.js';

const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const hyp = Math.hypot, TAU = 2 * Math.PI;
let counter = 0;
const nid = p => `${p}${Date.now().toString(36)}${(counter++).toString(36)}`;

export const TOOLS = {
  select: { label: 'Select', hint: 'Click elements to select them, drag points to move them. Ctrl adds to the selection.' },
  profile: { label: 'Profile', hint: 'Click point after point. Press A for an arc that runs on smoothly. Click the first point to close, Esc to end.' },
  line: { label: 'Line', hint: 'Click the start, then the end.' },
  rect: { label: 'Rectangle', hint: 'Click one corner, then the opposite one.' },
  crect: { label: 'Centered rectangle', hint: 'Click the center, then a corner.' },
  circle: { label: 'Circle', hint: 'Click the center, then a point on the circle.' },
  arc: { label: 'Three point arc', hint: 'Click the start, the end, then a point between.' },
  slot: { label: 'Elongated hole', hint: 'Click both centers, then the width.' },
  hexagon: { label: 'Hexagon', hint: 'Click the center, then a corner.' },
  spline: { label: 'Spline', hint: 'Click points. Double click or press Enter to finish. A click on the first point closes it.' },
  point: { label: 'Point', hint: 'Click where a point belongs. Holes are drilled at points.' },
  axis: { label: 'Axis', hint: 'Click two points. A shaft turns about this axis.' },
  corner: { label: 'Corner', hint: 'Click the point where two lines meet.' },
  trim: { label: 'Quick trim', hint: 'Click the piece to take away.' },
  project: { label: 'Project edge', hint: 'Click an edge of the solid to copy it into the sketch.' },
  dim: { label: 'Constraint', hint: 'Click one or two elements, then the place for the dimension.' },
};

export class Sketcher {
  constructor(app, view) {
    this.app = app; this.view = view;
    this.canvas = document.createElement('canvas'); this.canvas.className = 'sketch-layer'; this.canvas.hidden = true;
    view.box.append(this.canvas);
    this.g = this.canvas.getContext('2d');
    this.feature = null; this.tool = 'select'; this.picked = []; this.grid = true; this.steps = []; this.chain = null;
    view.onDraw(() => this.feature && this.paint());
    const at = e => { const b = this.canvas.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    // A field that opens under the pointer keeps the focus.
    this.canvas.addEventListener('mousedown', e => e.preventDefault());
    this.canvas.addEventListener('pointerdown', e => { if (e.button === 0) { this.down(at(e), e); this.canvas.setPointerCapture(e.pointerId); } });
    this.canvas.addEventListener('pointermove', e => { if (!(e.buttons & 6)) this.move(at(e), e); });
    this.canvas.addEventListener('pointerup', e => { if (e.button === 0) this.up(at(e), e); });
    this.canvas.addEventListener('dblclick', e => this.double(at(e)));
    this.canvas.addEventListener('pointerleave', () => { this.hover = null; this.paint(); });
  }
  open(feature, frame) {
    this.feature = feature; this.frame = frame; this.canvas.hidden = false; this.view.busy = true; this.picked = []; this.use('select');
    this.solve(); this.view.aim(frame);
    if (!feature.entities.length) { const s = this.view.size; void s; this.view.target = this.view.bounds ? this.view.target : [...frame.o]; }
  }
  close() { this.feature = null; this.canvas.hidden = true; this.view.busy = false; this.cancel(); }
  get ents() { return this.feature.entities; }
  get cons() { return this.feature.constraints; }
  use(tool) { this.cancel(); this.tool = tool; this.picked = tool === 'select' ? this.picked : []; this.canvas.style.cursor = tool === 'select' ? 'default' : 'crosshair'; this.app.changed('tool'); this.paint(); }
  cancel() { this.steps = []; this.chain = null; this.drag = null; this.box = null; this.arcNext = false; this.ghost = null; }
  value = v => this.app.value(v);
  solve(drag) { this.state = settle(this.feature, this.value, drag); return this.state; }
  commit(why) { this.solve(); this.app.edited(why); this.paint(); }

  // ------------------------------------------------------------ places
  px(p) { return this.view.px(to3(this.frame, p[0], p[1])); }
  plane(at) { const p = this.view.onPlane(at, this.frame); return p ? to2(this.frame, p) : null; }
  get scale() { return this.view.h / this.view.size; }
  get step() { const s = 12 / this.scale, e = 10 ** Math.floor(Math.log10(s)); return [1, 2, 5, 10].map(k => k * e).find(k => k >= s); }
  curves() { const t = table(this.feature); return this.ents.filter(e => e.type !== 'point').map(e => { try { return { e, c: curve(e, t) }; } catch { return null; } }).filter(Boolean); }
  near(p, { points = true, lines = true, skip = [] } = {}) {
    const r = 9 / this.scale; let best = null;
    if (points) {
      for (const q of [{ id: 'O', x: 0, y: 0 }, ...this.ents.filter(e => e.type === 'point')]) { const d = hyp(q.x - p[0], q.y - p[1]); if (d < r && !skip.includes(q.id) && (!best || d < best.d)) best = { id: q.id, d, x: q.x, y: q.y }; }
      if (best) return best;
    }
    if (lines) {
      for (const { e, c } of this.curves()) { if (skip.includes(e.id)) continue; const q = foot(c, p); if (q && q.d < r && (!best || q.d < best.d)) best = { id: e.id, d: q.d, x: q.x, y: q.y, on: true }; }
      if (!best) { if (Math.abs(p[1]) < r) best = { id: 'H', d: Math.abs(p[1]), x: p[0], y: 0, on: true }; else if (Math.abs(p[0]) < r) best = { id: 'V', d: Math.abs(p[0]), x: 0, y: p[1], on: true }; }
    }
    return best;
  }
  snap(at, from = null) {
    const p = this.plane(at); if (!p) return null;
    const n = this.near(p);
    if (n && !n.on) return { x: n.x, y: n.y, id: n.id };
    const s = { x: p[0], y: p[1] };
    if (this.grid) { s.x = Math.round(s.x / this.step) * this.step; s.y = Math.round(s.y / this.step) * this.step; s.x = +s.x.toFixed(6); s.y = +s.y.toFixed(6); }
    if (from) { const r = 8 / this.scale; if (Math.abs(p[1] - from.y) < r) { s.y = from.y; s.h = true; } else if (Math.abs(p[0] - from.x) < r) { s.x = from.x; s.v = true; } }
    if (n) { if (!s.h && !s.v) { s.x = n.x; s.y = n.y; if (n.id === 'H' || n.id === 'V') { if (this.grid) { if (n.id === 'H') s.x = +(Math.round(p[0] / this.step) * this.step).toFixed(6); else s.y = +(Math.round(p[1] / this.step) * this.step).toFixed(6); } } } s.on = n.id; if (s.h || s.v || ['spline', 'ellipse'].includes(this.kindOf(n.id))) delete s.on; }
    return s;
  }

  // ------------------------------------------------------------ making things
  add(e) { this.ents.push(e); return e.id; }
  tie(type, refs, value) { const c = { id: nid('k'), type, refs, ...(value !== undefined ? { value } : {}) }; this.cons.push(c); return c; }
  place(s) {
    if (s.id && s.id !== 'O') return s.id;
    const id = this.add({ id: nid('p'), type: 'point', x: s.x, y: s.y });
    if (s.id === 'O') this.tie('coincident', [id, 'O']); else if (s.on) this.tie('coincident', [id, s.on]);
    return id;
  }
  segment(a, b, s, more = {}) { const id = this.add({ id: nid('l'), type: 'line', p1: a, p2: b, ...more }); if (s?.h) this.tie('horizontal', [id]); if (s?.v) this.tie('vertical', [id]); return id; }
  pt(id) { return id === 'O' ? { x: 0, y: 0 } : this.ents.find(e => e.id === id); }
  rectangle(a, c, centre) {
    const q = [[a.x, a.y], [c.x, a.y], [c.x, c.y], [a.x, c.y]], ids = q.map(([x, y], i) => i === 0 && !centre ? this.place(a) : i === 2 ? this.place(c) : this.add({ id: nid('p'), type: 'point', x, y }));
    const l = ids.map((p, i) => this.add({ id: nid('l'), type: 'line', p1: p, p2: ids[(i + 1) % 4] }));
    this.tie('horizontal', [l[0]]); this.tie('vertical', [l[1]]); this.tie('horizontal', [l[2]]); this.tie('vertical', [l[3]]);
    if (centre) this.tie('symmetric', [ids[0], ids[2], centre]);
    return l;
  }

  down(at, e) {
    const from = this.steps[this.steps.length - 1], s = this.snap(at, from);
    if (!s) return;
    const p = this.plane(at), done = (why, next = true) => { this.steps = []; this.commit(why); if (!next) this.use('select'); };
    switch (this.tool) {
      case 'select': {
        const dim = this.dimAt(at);
        if (dim) { this.dragDim = { c: dim, at: p, off: dim.off || [0, 0] }; this.picked = [dim.id]; this.app.changed('selection'); this.paint(); return; }
        const n = this.near(p), multi = e.ctrlKey || e.metaKey || e.shiftKey;
        if (n) {
          if (multi) this.picked = this.picked.includes(n.id) ? this.picked.filter(i => i !== n.id) : [...this.picked, n.id];
          else if (!this.picked.includes(n.id)) this.picked = [n.id];
          this.drag = { id: n.id, from: p, moved: false };
        } else { if (!multi) this.picked = []; this.box = { a: p, b: p }; }
        this.app.changed('selection'); break;
      }
      case 'profile': {
        if (!this.chain) { const id = this.place(s); this.chain = { first: id, last: id, prev: null, at: s }; this.steps = [s]; this.app.edited(); break; }
        const c = this.chain; if (s.id === c.last) { this.cancel(); break; }
        const close = s.id === c.first, id = this.place(s);
        let made;
        if (this.arcNext && c.prev) made = this.smoothArc(c, id);
        made ??= this.segment(c.last, id, s);
        this.commit('Profile');
        if (close) { this.cancel(); break; }
        this.chain = { ...c, last: id, prev: made }; this.steps = [{ ...this.pt(id) }]; break;
      }
      case 'line': case 'axis':
        if (!this.steps.length) { this.steps.push(s); break; }
        { const a = this.place(from), b = this.place(s); if (a !== b) this.segment(a, b, s, this.tool === 'axis' ? { axis: true } : {}); done(TOOLS[this.tool].label, this.tool === 'line'); } break;
      case 'rect': if (!this.steps.length) this.steps.push(s); else if (Math.abs(s.x - from.x) > 1e-6 && Math.abs(s.y - from.y) > 1e-6) { this.rectangle(from, s); done('Rectangle'); } break;
      case 'crect': if (!this.steps.length) this.steps.push(s); else if (Math.abs(s.x - from.x) > 1e-6 && Math.abs(s.y - from.y) > 1e-6) { const c = from.id === 'O' ? 'O' : this.place(from); this.rectangle({ x: 2 * from.x - s.x, y: 2 * from.y - s.y }, { x: s.x, y: s.y }, c); done('Centered rectangle'); } break;
      case 'circle': if (!this.steps.length) this.steps.push(s); else { const r = hyp(s.x - from.x, s.y - from.y); if (r > 1e-6) { const c = this.place(from), id = this.add({ id: nid('c'), type: 'circle', c, r }); if (s.id) this.tie('coincident', [s.id, id]); done('Circle'); } } break;
      case 'arc': if (this.steps.length < 2) this.steps.push(s); else {
        const [a, b] = this.steps, q = arc3([a.x, a.y], [p[0], p[1]], [b.x, b.y]); if (!q) break;
        const c = this.add({ id: nid('p'), type: 'point', x: q.c[0], y: q.c[1] }), i = this.place(a), j = this.place(b); this.add({ id: nid('a'), type: 'arc', c, p1: q.sweep > 0 ? i : j, p2: q.sweep > 0 ? j : i }); done('Arc'); } break;
      case 'slot': if (this.steps.length < 2) { this.steps.push(s); break; } { const r = slotRadius(this.steps, p); if (r > 1e-6) { this.slot(...this.steps, r); done('Elongated hole'); } } break;
      case 'hexagon': if (!this.steps.length) this.steps.push(s); else {
        const r = hyp(s.x - from.x, s.y - from.y), a0 = Math.atan2(s.y - from.y, s.x - from.x); if (r < 1e-6) break;
        const c = this.place(from), k = this.add({ id: nid('c'), type: 'circle', c, r, construction: true }), ps = [0, 1, 2, 3, 4, 5].map(i => this.add({ id: nid('p'), type: 'point', x: from.x + r * Math.cos(a0 + i * TAU / 6), y: from.y + r * Math.sin(a0 + i * TAU / 6) }));
        const ls = ps.map((q, i) => this.add({ id: nid('l'), type: 'line', p1: q, p2: ps[(i + 1) % 6] })); ps.forEach(q => this.tie('coincident', [q, k])); ls.slice(1).forEach(l => this.tie('equal', [ls[0], l])); done('Hexagon'); } break;
      case 'spline': {
        const first = this.steps[0], close = this.steps.length > 2 && Math.min(hyp(p[0] - first.x, p[1] - first.y), hyp(s.x - first.x, s.y - first.y)) < 9 / this.scale;
        this.steps.push(close ? first : s); if (!close) break;
        this.finish(); this.app.say('The spline is closed. It has a corner at its first point, because its ends run out free.'); break;
      }
      case 'point': if (!s.id) { const id = this.place(s); this.pt(id).hole = true; done('Point'); } else if (s.id === 'O') { const id = this.place(s); this.pt(id).hole = true; done('Point'); } break;
      case 'corner': { const n = this.near(p, { lines: false }); if (n) this.corner(n.id); break; }
      case 'trim': this.trim(p); break;
      case 'project': { const hit = this.view.pick(at, { edge: true }); if (hit) this.project(hit.info); break; }
      case 'dim': this.dimClick(p, this.near(p)); break;
    }
    this.paint();
  }
  move(at, e) {
    const p = this.plane(at); if (!p) return;
    this.cursor = p;
    if (this.dragDim) { const d = this.dragDim; d.c.off = [d.off[0] + p[0] - d.at[0], d.off[1] + p[1] - d.at[1]]; d.moved = true; this.paint(); return; }
    if (this.drag && e.buttons & 1) {
      const d = this.drag, el = this.ents.find(x => x.id === d.id), s = el?.type === 'point' ? this.snapFree(p) : { x: p[0], y: p[1] };
      if (!d.moved && hyp(p[0] - d.from[0], p[1] - d.from[1]) * this.scale < 4) return;
      d.moved = true;
      if (el?.type === 'point') this.solve({ id: el.id, x: s.x, y: s.y });
      else if (el?.type === 'circle') { const c = this.pt(el.c), old = el.r; el.r = hyp(p[0] - c.x, p[1] - c.y); this.solve(); if (!this.state.ok) el.r = old; }
      else if (el) { const dx = p[0] - d.from[0], dy = p[1] - d.from[1]; d.from = p; const ids = [el.p1, el.p2, el.c, ...(el.pts || [])].filter(Boolean); ids.forEach(i => { const q = this.pt(i); q.x += dx; q.y += dy; }); this.solve(); }
      this.paint(); return;
    }
    if (this.box && e.buttons & 1) { this.box.b = p; this.paint(); return; }
    this.hover = this.near(p); this.ghost = this.snap(at, this.steps[this.steps.length - 1]);
    this.app.status(this.ghost || { x: p[0], y: p[1] });
    this.paint();
  }
  snapFree(p) { if (!this.grid) return { x: p[0], y: p[1] }; const s = this.step; return { x: +(Math.round(p[0] / s) * s).toFixed(6), y: +(Math.round(p[1] / s) * s).toFixed(6) }; }
  up(at) {
    if (this.dragDim) { if (this.dragDim.moved) this.app.edited('Move dimension'); this.dragDim = null; return; }
    if (this.drag?.moved) { const id = this.drag.id, p = this.plane(at), el = this.ents.find(x => x.id === id); this.drag = null;
      if (el?.type === 'point' && p) { const n = this.near(p, { skip: [id], lines: false }); if (n && !this.joined(id, n.id)) { const keep = structuredClone(this.cons); this.tie('coincident', [id, n.id]); if (!this.solve().ok) this.feature.constraints = keep; } }
      this.commit('Move'); return; }
    this.drag = null;
    if (this.box) {
      const { a, b } = this.box, lo = [Math.min(a[0], b[0]), Math.min(a[1], b[1])], hi = [Math.max(a[0], b[0]), Math.max(a[1], b[1])], t = table(this.feature), has = ([x, y]) => x >= lo[0] && x <= hi[0] && y >= lo[1] && y <= hi[1];
      if (hi[0] - lo[0] > 3 / this.scale) for (const el of this.ents) { const pts = el.type === 'point' ? [[el.x, el.y]] : el.type === 'circle' ? [[t.xy(el.c)[0] - el.r, t.xy(el.c)[1] - el.r], [t.xy(el.c)[0] + el.r, t.xy(el.c)[1] + el.r]] : el.type === 'ellipse' ? sampled(curve(el, t)) : [el.p1, el.p2, ...(el.pts || [])].filter(Boolean).map(t.xy); if (pts.every(has) && !this.picked.includes(el.id)) this.picked.push(el.id); }
      this.box = null; this.app.changed('selection');
    }
    this.paint();
  }
  joined(a, b) { return this.cons.some(c => c.type === 'coincident' && c.refs.includes(a) && c.refs.includes(b)); }
  double(at) {
    if (this.tool === 'spline') return this.finish();
    const d = this.dimAt(at); if (d) this.app.askValue(d, this.dimPlace(d));
  }
  finish() {
    if (this.tool === 'spline') { const s = this.steps.filter((q, i, a) => !i || hyp(q.x - a[i - 1].x, q.y - a[i - 1].y) > 1e-6); if (s.length > 2) { const ids = []; for (const q of s) ids.push(ids.length && q === s[0] ? ids[0] : this.place(q)); this.add({ id: nid('s'), type: 'spline', pts: ids }); this.steps = []; this.commit('Spline'); return; } }
    this.cancel(); this.paint();
  }
  key(e) {
    if (e.key === 'Escape') { if (this.steps.length || this.chain) this.cancel(); else if (this.tool !== 'select') this.use('select'); else { this.picked = []; this.app.changed('selection'); } this.paint(); return true; }
    if (e.key === 'Enter') { this.finish(); return true; }
    if (e.key === 'Delete' || e.key === 'Backspace') { this.remove(this.picked); return true; }
    if (e.key.toLowerCase() === 'a' && this.tool === 'profile' && this.chain?.prev) { this.arcNext = !this.arcNext; this.paint(); return true; }
    const keys = { l: 'line', p: 'profile', r: 'rect', c: 'circle', d: 'dim', s: 'select', t: 'trim' };
    if (!e.ctrlKey && !e.metaKey && keys[e.key.toLowerCase()]) { this.use(keys[e.key.toLowerCase()]); return true; }
    return false;
  }

  // An arc that leaves the last element of the profile in its own direction.
  tangentAt(c) { const t = table(this.feature), e = this.ents.find(x => x.id === c.prev), q = curve(e, t), end = c.last === e.p2 || (q.kind === 'line' && c.last === e.p2);
    if (q.kind === 'ellipse') { const s = end ? 1 : -1, t0 = q.a0 + (end ? q.sweep : 0), [x, y] = ovalAt({ ...q, c: [0, 0] }, t0 + Math.PI / 2), l = hyp(x, y); return [s * x / l, s * y / l]; }
    if (q.kind === 'line') { const s = end ? 1 : -1, l = hyp(q.b[0] - q.a[0], q.b[1] - q.a[1]); return [s * (q.b[0] - q.a[0]) / l, s * (q.b[1] - q.a[1]) / l]; }
    const p = t.xy(c.last), r = [(p[0] - q.c[0]) / q.r, (p[1] - q.c[1]) / q.r], s = end ? 1 : -1; return [-r[1] * s, r[0] * s]; }
  arcFrom(c, b) { const a = this.pt(c.last), d = this.tangentAt(c), n = [-d[1], d[0]], w = [b.x - a.x, b.y - a.y], k = 2 * (w[0] * n[0] + w[1] * n[1]); if (Math.abs(k) < 1e-9) return null; const r = (w[0] ** 2 + w[1] ** 2) / k; return { c: [a.x + n[0] * r, a.y + n[1] * r], left: r > 0 }; }
  smoothArc(c, id) {
    const q = this.arcFrom(c, this.pt(id)); if (!q) return null;
    const m = this.add({ id: nid('p'), type: 'point', x: q.c[0], y: q.c[1] }), a = this.add({ id: nid('a'), type: 'arc', c: m, p1: q.left ? c.last : id, p2: q.left ? id : c.last });
    this.tie('tangent', [c.prev, a]); this.arcNext = false; return a;
  }
  slot(a, b, r) {
    const d = [b.x - a.x, b.y - a.y], l = hyp(...d), n = [-d[1] / l * r, d[0] / l * r], A = this.place(a), B = this.place(b), P = (x, y) => this.add({ id: nid('p'), type: 'point', x, y });
    const p = [P(a.x - n[0], a.y - n[1]), P(b.x - n[0], b.y - n[1]), P(b.x + n[0], b.y + n[1]), P(a.x + n[0], a.y + n[1])];
    const l1 = this.segment(p[0], p[1]), l2 = this.segment(p[2], p[3]), e1 = this.add({ id: nid('a'), type: 'arc', c: B, p1: p[1], p2: p[2] }), e2 = this.add({ id: nid('a'), type: 'arc', c: A, p1: p[3], p2: p[0] });
    for (const [x, y] of [[l1, e1], [l2, e1], [l1, e2], [l2, e2]]) this.tie('tangent', [x, y]);
    this.tie('equal', [e1, e2]);
  }
  corner(id, r) {
    const ls = this.ents.filter(e => e.type === 'line' && !e.axis && (e.p1 === id || e.p2 === id));
    if (ls.length !== 2) { this.app.say('Two lines have to share this point.'); return; }
    if (r === undefined) { this.app.askNumber('Corner radius', this.lastCorner || 5, v => { this.lastCorner = v; this.corner(id, this.value(v)); }, this.px([this.pt(id).x, this.pt(id).y])); return; }
    const p = this.pt(id), far = ls.map(l => this.pt(l.p1 === id ? l.p2 : l.p1)), u = far.map(q => { const l = hyp(q.x - p.x, q.y - p.y); return [(q.x - p.x) / l, (q.y - p.y) / l, l]; });
    const half = Math.acos(Math.max(-1, Math.min(1, u[0][0] * u[1][0] + u[0][1] * u[1][1]))) / 2, t = r / Math.tan(half);
    if (!(t < Math.min(u[0][2], u[1][2])) || !(half > 1e-3)) { this.app.say('The radius does not fit between these lines.'); return; }
    const q = u.map(v => this.add({ id: nid('p'), type: 'point', x: p.x + v[0] * t, y: p.y + v[1] * t })), b = [u[0][0] + u[1][0], u[0][1] + u[1][1]], m = hyp(...b), k = r / Math.sin(half);
    const c = this.add({ id: nid('p'), type: 'point', x: p.x + b[0] / m * k, y: p.y + b[1] / m * k });
    ls.forEach((l, i) => { if (l.p1 === id) l.p1 = q[i]; else l.p2 = q[i]; });
    const left = u[0][0] * u[1][1] - u[0][1] * u[1][0] > 0, arc = this.add({ id: nid('a'), type: 'arc', c, p1: left ? q[1] : q[0], p2: left ? q[0] : q[1] });
    // The old corner stays as a point on both lines where other constraints still need it.
    const used = this.cons.some(x => x.refs.includes(id));
    if (used) { ls.forEach(l => this.tie('coincident', [id, l.id])); p.construction = true; } else this.feature.entities = this.ents.filter(e => e.id !== id);
    ls.forEach(l => this.tie('tangent', [l.id, arc])); this.tie('radius', [arc], r);
    this.cons.filter(x => x.type === 'length' && ls.some(l => l.id === x.refs[0])).forEach(x => { const l = ls.find(l => l.id === x.refs[0]), i = ls.indexOf(l), other = l.p1 === q[i] ? l.p2 : l.p1; if (used) { x.type = 'distance'; x.refs = [id, other]; } });
    this.commit('Corner');
  }
  trim(p) {
    const n = this.near(p, { points: false }), all = this.curves(), me = n && all.find(x => x.e.id === n.id); if (!me) return;
    const { e, c } = me, cuts = (c.kind === 'spline' || c.kind === 'ellipse' ? [] : all).filter(x => x.e.id !== e.id).flatMap(x => meet(c, x.c)).map(q => along(c, q)).filter(t => t !== null).sort((a, b) => a - b), t = along(c, [n.x, n.y]);
    const gone = () => { this.remove([e.id], true); };
    // A piece of this curve is no spline through the points that are left.
    if (c.kind === 'spline' || c.kind === 'ellipse') { gone(); this.app.say(`${c.kind === 'spline' ? 'A spline' : 'An ellipse'} is taken away as a whole. Lines and circles can be trimmed at it.`); return this.commit('Trim'); }
    const at = k => c.kind === 'line' ? [c.a[0] + (c.b[0] - c.a[0]) * k, c.a[1] + (c.b[1] - c.a[1]) * k] : [c.c[0] + c.r * Math.cos((c.a0 || 0) + (c.sweep || TAU) * k), c.c[1] + c.r * Math.sin((c.a0 || 0) + (c.sweep || TAU) * k)];
    const P = q => { const s = this.near(q, { lines: false }); if (s && hyp(s.x - q[0], s.y - q[1]) < 1e-5 && s.id !== 'O') return s.id; return this.add({ id: nid('p'), type: 'point', x: q[0], y: q[1] }); };
    if (c.kind === 'circle') {
      if (cuts.length < 2) { gone(); return this.commit('Trim'); }
      const hi = cuts.find(k => k > t) ?? cuts[0], lo = [...cuts].reverse().find(k => k < t) ?? cuts[cuts.length - 1], id = e.id, ctr = e.c, r = e.r;
      const a = P(at(hi)), b = P(at(lo)); Object.assign(e, { type: 'arc', p1: a, p2: b }); delete e.r; void id; void ctr; void r; return this.commit('Trim');
    }
    const inner = cuts.filter(k => k > 1e-6 && k < 1 - 1e-6), lo = [...inner].reverse().find(k => k < t), hi = inner.find(k => k > t);
    if (lo === undefined && hi === undefined) { gone(); return this.commit('Trim'); }
    this.feature.constraints = this.cons.filter(k => !(k.type === 'length' && k.refs[0] === e.id));
    const [p1, p2] = [e.p1, e.p2];
    if (lo !== undefined && hi !== undefined) { const a = P(at(lo)), b = P(at(hi)); e.p2 = a; const more = { ...e, id: nid(e.type[0]), p1: b, p2 }; this.add(more); if (e.type === 'line') this.tie('parallel', [e.id, more.id]); }
    else if (hi !== undefined) e.p1 = P(at(hi)); else e.p2 = P(at(lo));
    this.tidy([p1, p2]); this.commit('Trim');
  }
  project(info) {
    const f = this.frame, q = [info.p1, info.p2, info.at].map(p => to2(f, p)), flat = [info.p1, info.p2, info.at].every(p => Math.abs(dot(sub(p, f.o), f.n)) < 1e-6);
    const P = ([x, y]) => { const s = this.near([x, y], { lines: false }); if (s && hyp(s.x - x, s.y - y) < 1e-5 && s.id !== 'O') return s.id; const id = this.add({ id: nid('p'), type: 'point', x, y }); this.tie('fix', [id]); return id; };
    if (info.kind === 'line') { if (hyp(q[0][0] - q[1][0], q[0][1] - q[1][1]) < 1e-6) { const id = P(q[0]); this.pt(id).hole = false; } else this.add({ id: nid('l'), type: 'line', p1: P(q[0]), p2: P(q[1]), construction: true }); }
    else if (info.kind === 'circle' && Math.abs(Math.abs(dot(info.d, f.n)) - 1) < 1e-6) {
      const c = P(to2(f, info.c));
      if (info.full) { const id = this.add({ id: nid('c'), type: 'circle', c, r: info.r, construction: true }); this.tie('fix', [id]); }
      else { const a = arc3(q[0], q[2], q[1]), i = P(q[0]), j = P(q[1]); this.add({ id: nid('a'), type: 'arc', c, p1: a.sweep > 0 ? i : j, p2: a.sweep > 0 ? j : i, construction: true }); }
    } else { this.app.say('Only straight edges and circles parallel to the sketch can be projected.'); return; }
    void flat; this.commit('Project edge');
  }
  remove(ids, quiet) {
    const gone = new Set(ids); if (!gone.size) return;
    for (const e of this.ents) if (e.type !== 'point' && [e.p1, e.p2, e.c, ...(e.pts || [])].some(i => gone.has(i))) gone.add(e.id);
    const loose = this.ents.filter(e => gone.has(e.id) && e.type !== 'point').flatMap(e => [e.p1, e.p2, e.c, ...(e.pts || [])].filter(Boolean));
    this.feature.entities = this.ents.filter(e => !gone.has(e.id)); this.feature.constraints = this.cons.filter(c => !gone.has(c.id) && !c.refs.some(r => gone.has(r)));
    this.tidy(loose); this.picked = []; if (!quiet) { this.commit('Delete'); this.app.changed('selection'); }
  }
  tidy(points) {
    const used = new Set(this.ents.flatMap(e => [e.p1, e.p2, e.c, ...(e.pts || [])].filter(Boolean)));
    const gone = new Set(points.filter(p => p && !used.has(p) && !this.pt(p)?.hole));
    this.feature.entities = this.ents.filter(e => !gone.has(e.id)); this.feature.constraints = this.cons.filter(c => !c.refs.some(r => gone.has(r)));
  }
  toggle(key) { for (const id of this.picked) { const e = this.ents.find(x => x.id === id); if (e && (e.type !== 'point' || key === 'hole')) e[key] = !e[key]; } this.commit('Change element'); }

  // ------------------------------------------------------------ constraints
  kindOf(id) { if (FIXED[id]) return FIXED[id].type; const t = this.ents.find(e => e.id === id)?.type; return t === 'circle' || t === 'arc' ? 'round' : t; }
  // What fits the selected elements.
  offers() {
    const ids = this.picked.filter(i => this.kindOf(i)), k = ids.map(i => this.kindOf(i)).sort().join(), n = ids.length;
    const two = { 'point,point': ['coincident', 'horizontal', 'vertical', 'distance', 'distanceX', 'distanceY'], 'line,point': ['coincident', 'midpoint', 'distance'], 'line,line': ['parallel', 'perpendicular', 'equal', 'angle', 'distance'], 'line,round': ['tangent', 'distance', 'rim'], 'round,round': ['tangent', 'concentric', 'equal', 'distance', 'rim', 'distanceX', 'distanceY'], 'point,round': ['coincident', 'concentric', 'distance', 'rim', 'distanceX', 'distanceY'] };
    if (n === 1) return { point: ['fix'], line: ['horizontal', 'vertical', 'length', 'fix'], round: ['radius', 'diameter', 'fix'] }[k] || [];
    if (n === 2) return two[k] || [];
    const three = { 'line,point,point': ['symmetric'], 'point,point,point': ['symmetric', 'equidistant'], 'line,line,line': ['symmetric', 'parallel', 'equal'], 'line,line,point': ['equidistant'] }[k]; if (n === 3 && three) return three;
    if (n > 2 && /^(line,?)+$/.test(k)) return ['parallel', 'equal']; if (n > 2 && /^(round,?)+$/.test(k)) return ['equal', 'concentric'];
    return [];
  }
  constrain(type, ids = this.picked.filter(i => this.kindOf(i))) {
    if (type === 'symmetric' || type === 'equidistant') ids = this.ordered(type, ids);
    const many = ids.length > 2 && type !== 'symmetric' && type !== 'equidistant', keep = structuredClone([this.ents, this.cons]), before = this.state;
    const made = many ? ids.slice(1).map(i => this.tie(type, [ids[0], i])) : [this.tie(type === 'rim' ? 'distance' : type, ids)];
    if (type === 'rim') made[0].rim = rimOf(this.measure(made[0]), this.radii(made[0]));
    for (const c of made) { if (wordOf(c).dim) c.value = round(this.measure(c)); if (type === 'fix') { const e = this.pt(ids[0]); c.at = e.type === 'point' ? [e.x, e.y] : undefined; } }
    const r = this.solve();
    if (!r.ok && before?.ok !== false) { [this.feature.entities, this.feature.constraints] = keep; this.solve(); this.app.say(`This contradicts the other constraints: ${r.why}`); this.paint(); return null; }
    if (made.some(c => r.redundant.has(c.id))) this.app.say('This follows from the other constraints already.');
    this.commit(wordOf(made[0]).label);
    return made[0];
  }
  // The third element is the one the other two are mirrored at or measured from. That is the odd one out, else an axis or
  // the origin, else the one picked last.
  ordered(type, ids) {
    const k = ids.map(i => this.kindOf(i)), odd = k.findIndex(t => k.filter(q => q === t).length === 1 && new Set(k).size > 1), fixed = ids.findIndex(i => FIXED[i] || this.pt(i)?.axis), at = odd >= 0 ? odd : fixed >= 0 ? fixed : ids.length - 1;
    return [...ids.filter((_, i) => i !== at), ids[at]];
  }
  radii(c) { return c.refs.map(i => { if (this.kindOf(i) !== 'round') return 0; const e = this.pt(i), m = this.pt(e.c), a = this.pt(e.p1); return e.type === 'circle' ? e.r : hyp(a.x - m.x, a.y - m.y); }); }
  measure(c) {
    if (c.rim) return Math.abs(reached(this.measure({ ...c, rim: null }), c.rim, this.radii(c)));
    const P = i => this.kindOf(i) === 'round' ? this.pt(this.pt(i).c) : this.pt(i), R = i => { const e = this.pt(i); if (e.type === 'circle') return e.r; const a = this.pt(e.p1), m = this.pt(e.c); return hyp(a.x - m.x, a.y - m.y); };
    const E = i => i === 'H' ? [[0, 0], [1, 0]] : i === 'V' ? [[0, 0], [0, 1]] : [this.pt(this.pt(i).p1), this.pt(this.pt(i).p2)].map(p => [p.x, p.y]), [a, b] = c.refs;
    const off = (p, l) => { const [u, v] = E(l), d = hyp(v[0] - u[0], v[1] - u[1]); return Math.abs((p.x - u[0]) * (v[1] - u[1]) - (p.y - u[1]) * (v[0] - u[0])) / d; };
    switch (c.type) {
      case 'length': { const [u, v] = E(a); return hyp(u[0] - v[0], u[1] - v[1]); }
      case 'radius': return R(a); case 'diameter': return 2 * R(a);
      case 'distanceX': return Math.abs(P(a).x - P(b).x); case 'distanceY': return Math.abs(P(a).y - P(b).y);
      case 'angle': { const [u, v] = E(a), [s, t] = E(b), d = [v[0] - u[0], v[1] - u[1]], e = [t[0] - s[0], t[1] - s[1]], w = Math.abs(Math.atan2(d[0] * e[1] - d[1] * e[0], d[0] * e[0] + d[1] * e[1])) * 180 / Math.PI; return w; }
      case 'distance': { const k = [this.kindOf(a), this.kindOf(b)]; if (k[0] === 'line' && k[1] === 'line') { const m = b === 'H' || b === 'V' ? [a, b] : [b, a], [u] = E(m[0]); return off({ x: u[0], y: u[1] }, m[1]); } if (k[1] === 'line') return off(P(a), b); if (k[0] === 'line') return off(P(b), a); return hyp(P(a).x - P(b).x, P(a).y - P(b).y); }
    }
  }
  dimClick(p, n) {
    if (n && this.picked.length < 2 && !this.picked.includes(n.id)) { this.picked.push(n.id); this.app.changed('selection'); if (this.picked.length === 1) return; }
    else if (!this.picked.length) return;
    else this.dimPoint = p;
    if (this.picked.length === 2 && !this.dimPoint && n) { this.paint(); return; }
    const ids = this.picked, k = ids.map(i => this.kindOf(i));
    let type = k.length === 1 ? { line: 'length', round: this.pt(ids[0]).type === 'circle' ? 'diameter' : 'radius' }[k[0]] : null;
    if (k.length === 2) {
      if (k[0] === 'line' && k[1] === 'line') { const a = this.measure({ type: 'angle', refs: ids }); type = a < 0.01 || a > 179.99 ? 'distance' : 'angle'; }
      else if (k.includes('line')) type = 'distance';
      else { const q = ids.map(i => k[ids.indexOf(i)] === 'round' ? this.pt(this.pt(i).c) : this.pt(i)), x = [Math.min(q[0].x, q[1].x), Math.max(q[0].x, q[1].x)], y = [Math.min(q[0].y, q[1].y), Math.max(q[0].y, q[1].y)], inX = p[0] > x[0] && p[0] < x[1], inY = p[1] > y[0] && p[1] < y[1]; type = Math.abs(x[0] - x[1]) < 1e-6 ? 'distanceY' : Math.abs(y[0] - y[1]) < 1e-6 ? 'distanceX' : inX && !inY ? 'distanceX' : inY && !inX ? 'distanceY' : 'distance'; }
    }
    if (!type) { this.picked = []; this.dimPoint = null; return; }
    const c = this.constrain(type, [...ids]); this.picked = []; this.dimPoint = null;
    if (c) { const g = this.dimShape(c); c.off = [p[0] - g.base[0], p[1] - g.base[1]]; this.paint(); this.app.askValue(c, this.dimPlace(c)); }
  }
  setValue(c, text) {
    const old = c.value; c.value = text;
    try { this.value(text); } catch (e) { c.value = old; this.app.say(e.message); return false; }
    const keep = structuredClone(this.ents), r = this.solve();
    if (!r.ok) { c.value = old; this.feature.entities = keep; this.solve(); this.app.say(`The sketch cannot take this value: ${r.why}`); this.paint(); return false; }
    this.commit('Change dimension'); return true;
  }

  // ------------------------------------------------------------ dimensions on the drawing
  dimShape(c) {
    const P = i => { const e = this.pt(i); return this.kindOf(i) === 'round' ? [this.pt(e.c).x, this.pt(e.c).y] : [e.x, e.y]; }, E = i => i === 'H' ? [[0, 0], [1, 0]] : i === 'V' ? [[0, 0], [0, 1]] : [this.pt(this.pt(i).p1), this.pt(this.pt(i).p2)].map(p => [p.x, p.y]);
    const [a, b] = c.refs, u = 18 / this.scale, off = c.off || null, k = c.refs.map(i => this.kindOf(i)), val = () => { try { return this.value(c.value); } catch { return NaN; } };
    const text = (c.type === 'radius' ? 'R' : c.type === 'diameter' ? '⌀' : '') + fmt(val()) + (c.type === 'angle' ? '°' : '') + (typeof c.value === 'string' && !/^[\d.,]+$/.test(c.value.trim()) ? ' ƒ' : '');
    const lin = (p, q, dir) => {
      const m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], n = [-dir[1], dir[0]], o = off || [n[0] * u, n[1] * u], h = o[0] * n[0] + o[1] * n[1], at = r => { const s = (m[0] + n[0] * h - r[0]) * n[0] + (m[1] + n[1] * h - r[1]) * n[1]; return [r[0] + n[0] * s, r[1] + n[1] * s]; };
      const A = at(p), B = at(q); return { base: m, text, label: [m[0] + o[0], m[1] + o[1]], lines: [[p, A], [q, B], [A, B]], arrows: [[A, B], [B, A]] };
    };
    const un = d => { const l = hyp(...d) || 1; return [d[0] / l, d[1] / l]; };
    if (c.type === 'length') { const [p, q] = E(a); return lin(p, q, un([q[0] - p[0], q[1] - p[1]])); }
    if (c.type === 'distanceX') return lin(P(a), P(b), [1, 0]);
    if (c.type === 'distanceY') return lin(P(a), P(b), [0, -1]);
    if (c.rim) {
      // From edge to edge along the line between the centers, or across the line.
      const r = this.radii(c), i = k.indexOf('line'); let A = P(c.refs[i === 0 ? 1 : 0]), B, n = [1, 0];
      if (i >= 0) { const [s, t] = E(c.refs[i]), d = un([t[0] - s[0], t[1] - s[1]]), h = (A[0] - s[0]) * d[0] + (A[1] - s[1]) * d[1]; B = [s[0] + d[0] * h, s[1] + d[1] * h]; n = [d[1], -d[0]]; } else B = P(b);
      const u = hyp(B[0] - A[0], B[1] - A[1]) > 1e-9 ? un([B[0] - A[0], B[1] - A[1]]) : n, j = i === 0 ? 1 : 0, far = i >= 0 ? 0 : c.rim[1] * r[1], near = c.rim[j] * r[j];
      return lin([A[0] - u[0] * near, A[1] - u[1] * near], [B[0] + u[0] * far, B[1] + u[1] * far], u);
    }
    if (c.type === 'distance') {
      if (k[0] !== 'line' && k[1] !== 'line') { const p = P(a), q = P(b); return lin(p, q, un([q[0] - p[0], q[1] - p[1]])); }
      const l = k[1] === 'line' && !(k[0] === 'line' && (a === 'H' || a === 'V')) ? b : a, o = l === b ? a : b, [s, t] = E(l), d = un([t[0] - s[0], t[1] - s[1]]), p = this.kindOf(o) === 'line' ? mid(...E(o)) : P(o), h = (p[0] - s[0]) * d[0] + (p[1] - s[1]) * d[1];
      return lin(p, [s[0] + d[0] * h, s[1] + d[1] * h], un([d[1], -d[0]]));
    }
    if (c.type === 'radius' || c.type === 'diameter') { const e = this.pt(a), m = P(a), r = e.type === 'circle' ? e.r : hyp(this.pt(e.p1).x - m[0], this.pt(e.p1).y - m[1]), o = off || [r * 0.7 + u, r * 0.7 + u], d = un(o), tip = [m[0] + d[0] * r, m[1] + d[1] * r], lab = [m[0] + o[0], m[1] + o[1]], from = c.type === 'diameter' ? [m[0] - d[0] * r, m[1] - d[1] * r] : m; return { base: m, text, label: lab, lines: [[from, hyp(...o) > r ? lab : tip]], arrows: [[tip, from], ...(c.type === 'diameter' ? [[from, tip]] : [])] }; }
    if (c.type === 'angle') { const A = E(a), B = E(b), x = cross(A, B) || mid(...A), o = off || (() => { const p = mid(...A), q = mid(...B), d = un([p[0] + q[0] - 2 * x[0], p[1] + q[1] - 2 * x[1]]); return [d[0] * 2.5 * u, d[1] * 2.5 * u]; })(), r = hyp(...o); return { base: x, text, label: [x[0] + o[0], x[1] + o[1]], lines: [], arc: { c: x, r, d: [un([A[1][0] - A[0][0], A[1][1] - A[0][1]]), un([B[1][0] - B[0][0], B[1][1] - B[0][1]])], o }, arrows: [] }; }
  }
  dimPlace(c) { return this.px(this.dimShape(c).label); }
  dimAt(at) { for (const c of this.cons) if (KINDS[c.type]?.dim) { try { const g = this.dimShape(c), p = this.px(g.label), w = 5 + g.text.length * 4.2; if (Math.abs(at[0] - p[0]) < w && Math.abs(at[1] - p[1]) < 11) return c; } catch { /* broken constraint */ } } return null; }

  // ------------------------------------------------------------ drawing
  paint() {
    if (!this.feature) return;
    const { canvas: k, g, view } = this, d = Math.min(2, devicePixelRatio);
    if (k.width !== Math.round(view.w * d) || k.height !== Math.round(view.h * d)) { k.width = Math.round(view.w * d); k.height = Math.round(view.h * d); }
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, view.w, view.h); g.lineJoin = g.lineCap = 'round';
    const C = { free: css('--sk-free'), done: css('--sk-done'), bad: css('--sk-bad'), twice: css('--sk-twice'), help: css('--sk-help'), pick: css('--pick'), dim: css('--sk-dim'), hover: css('--hover'), paper: css('--paper') };
    const path = (pts, color, width = 1.8, dash = []) => { g.beginPath(); pts.forEach((p, i) => { const q = this.px(p); i ? g.lineTo(...q) : g.moveTo(...q); }); g.strokeStyle = color; g.lineWidth = width; g.setLineDash(dash); g.stroke(); g.setLineDash([]); };
    // Grid and axes.
    if (this.grid && Math.abs(dot(view.rot.f, this.frame.n)) > 0.99) {
      const s = this.step * 2, c = this.plane([view.w / 2, view.h / 2]), r = hyp(view.w, view.h) / this.scale / 2; if (c) { const x0 = Math.ceil((c[0] - r) / s), x1 = (c[0] + r) / s, y0 = Math.ceil((c[1] - r) / s), y1 = (c[1] + r) / s; for (let i = x0; i <= x1; i++) path([[i * s, c[1] - r], [i * s, c[1] + r]], css(i % 5 ? '--grid' : '--grid5'), 1); for (let i = y0; i <= y1; i++) path([[c[0] - r, i * s], [c[0] + r, i * s]], css(i % 5 ? '--grid' : '--grid5'), 1); }
    }
    const L = 1e4 / this.scale; for (const [id, a, b] of [['H', [-L, 0], [L, 0]], ['V', [0, -L], [0, L]]]) path([a, b], this.picked.includes(id) ? C.pick : this.hover?.id === id ? C.hover : css(id === 'H' ? '--ax' : '--ay'), 1.2);
    const st = this.state || {}, settled = st.settled || new Set(), bad = st.ok === false, ok = e => e.type === 'point' ? settled.has(e.id) : [e.p1, e.p2, e.c, ...(e.pts || [])].filter(Boolean).every(i => settled.has(i)) && (e.type !== 'circle' || settled.has(e.id));
    for (const { e, c } of this.curves()) {
      const pts = trace(c), base = bad ? C.bad : ok(e) ? C.done : C.free, color = this.picked.includes(e.id) ? C.pick : this.hover?.id === e.id ? C.hover : e.axis || e.construction ? C.help : base;
      path(pts, color, this.picked.includes(e.id) ? 3 : e.construction || e.axis ? 1.4 : 2.1, e.axis ? [14, 4, 3, 4] : e.construction ? [6, 5] : []);
    }
    for (const e of [{ id: 'O', x: 0, y: 0 }, ...this.ents.filter(e => e.type === 'point')]) { const [x, y] = this.px([e.x, e.y]), on = this.picked.includes(e.id); g.beginPath(); if (e.hole) { g.moveTo(x - 6, y); g.lineTo(x + 6, y); g.moveTo(x, y - 6); g.lineTo(x, y + 6); g.strokeStyle = on ? C.pick : settled.has(e.id) ? C.done : C.free; g.lineWidth = 2; g.stroke(); } else { g.arc(x, y, on || this.hover?.id === e.id ? 4.6 : 3, 0, TAU); g.fillStyle = on ? C.pick : this.hover?.id === e.id ? C.hover : e.id === 'O' ? C.dim : settled.has(e.id) ? C.done : C.free; g.fill(); } }
    // Dimensions and signs.
    g.font = '600 12px "Helvetica Neue",Arial,sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
    const spots = new Map(), twice = st.redundant || new Set();
    for (const c of this.cons) {
      const color = this.picked.includes(c.id) ? C.pick : st.bad?.[c.id] ? C.bad : twice.has(c.id) ? C.twice : C.dim;
      try {
        if (KINDS[c.type]?.dim) {
          const s = this.dimShape(c); s.lines.forEach(l => path(l, color, 1));
          if (s.arc) { const { c: m, r, d: [u, v], o } = s.arc, A = Math.atan2(o[1], o[0]), best = [u, v].map(w => { const t = Math.atan2(w[1], w[0]), q = [t, t + Math.PI].map(x => A + wrap(x - A)); return Math.abs(q[0] - A) < Math.abs(q[1] - A) ? q[0] : q[1]; }); const lo = Math.min(...best), hi = Math.max(...best), n = 24; path(Array.from({ length: n + 1 }, (_, i) => { const t = lo + (hi - lo) * i / n; return [m[0] + r * Math.cos(t), m[1] + r * Math.sin(t)]; }), color, 1); }
          for (const [tip, from] of s.arrows) { const p = this.px(tip), q = this.px(from), l = hyp(q[0] - p[0], q[1] - p[1]); if (l < 14) continue; const u = [(q[0] - p[0]) / l, (q[1] - p[1]) / l]; g.beginPath(); g.moveTo(...p); g.lineTo(p[0] + u[0] * 9 - u[1] * 3, p[1] + u[1] * 9 + u[0] * 3); g.lineTo(p[0] + u[0] * 9 + u[1] * 3, p[1] + u[1] * 9 - u[0] * 3); g.fillStyle = color; g.fill(); }
          const p = this.px(s.label), w = g.measureText(s.text).width + 8; g.fillStyle = C.paper; g.fillRect(p[0] - w / 2, p[1] - 9, w, 18); g.fillStyle = color; g.fillText(s.text, ...p);
        } else if (!(c.type === 'coincident' && c.refs.every(r => this.kindOf(r) === 'point'))) {
          const r = c.refs[0], e = this.pt(r), at = !e ? [0, 0] : e.type === 'point' ? [e.x, e.y] : mid2(trace(curve(e, table(this.feature)))), q = this.px(at), key = q.map(x => Math.round(x / 12)).join(), n = spots.get(key) || 0; spots.set(key, n + 1);
          const x = q[0] + 11 + n * 15, y = q[1] - 12; g.fillStyle = color; g.fillText(KINDS[c.type]?.sign || '?', x, y);
        }
      } catch { /* refers to something that is gone: listed in the panel */ }
    }
    this.preview(path, C);
    if (this.box) { const { a, b } = this.box; path([a, [b[0], a[1]], b, [a[0], b[1]], a], C.pick, 1, [4, 4]); }
  }
  preview(path, C) {
    const s = this.ghost, f = this.steps[this.steps.length - 1]; if (!s || this.tool === 'select') return;
    const p = [s.x, s.y], a = f && [f.x, f.y], go = pts => path(pts, C.pick, 1.6);
    if (this.chain) { const q = this.arcNext && this.chain.prev && this.arcFrom(this.chain, s); if (q) { const r = hyp(a[0] - q.c[0], a[1] - q.c[1]), t0 = Math.atan2(a[1] - q.c[1], a[0] - q.c[0]); let w = Math.atan2(p[1] - q.c[1], p[0] - q.c[0]) - t0; if (q.left) while (w < 0) w += TAU; else while (w > 0) w -= TAU; go(Array.from({ length: 33 }, (_, i) => [q.c[0] + r * Math.cos(t0 + w * i / 32), q.c[1] + r * Math.sin(t0 + w * i / 32)])); } else go([a, p]); }
    else if (f) switch (this.tool) {
      case 'line': case 'axis': go([a, p]); break;
      case 'rect': go([a, [p[0], a[1]], p, [a[0], p[1]], a]); break;
      case 'crect': { const b = [2 * a[0] - p[0], 2 * a[1] - p[1]]; go([b, [p[0], b[1]], p, [b[0], p[1]], b]); break; }
      case 'circle': go(trace({ kind: 'circle', c: a, r: hyp(p[0] - a[0], p[1] - a[1]) })); break;
      case 'hexagon': { const r = hyp(p[0] - a[0], p[1] - a[1]), t = Math.atan2(p[1] - a[1], p[0] - a[0]); go([0, 1, 2, 3, 4, 5, 6].map(i => [a[0] + r * Math.cos(t + i * TAU / 6), a[1] + r * Math.sin(t + i * TAU / 6)])); break; }
      case 'arc': if (this.steps.length === 1) go([a, p]); else { const b = this.steps[0], q = arc3([b.x, b.y], this.cursor, a); if (q) go(trace({ kind: 'arc', ...q })); } break;
      case 'slot': if (this.steps.length === 1) go([a, p]); else { const [u, v] = this.steps, r = slotRadius(this.steps, this.cursor), d = [v.x - u.x, v.y - u.y], t = Math.atan2(d[1], d[0]); go([...trace({ kind: 'arc', c: [v.x, v.y], r, a0: t - Math.PI / 2, sweep: Math.PI }), ...trace({ kind: 'arc', c: [u.x, u.y], r, a0: t + Math.PI / 2, sweep: Math.PI }), [v.x + r * Math.cos(t - Math.PI / 2), v.y + r * Math.sin(t - Math.PI / 2)]]); } break;
      case 'spline': go(splinePoints([...this.steps.map(q => [q.x, q.y]), p])); break;
    }
    const q = this.px(p); this.g.beginPath(); this.g.arc(...q, s.id ? 7 : 4, 0, TAU); this.g.strokeStyle = C.pick; this.g.lineWidth = 1.6; this.g.stroke();
    if (s.h || s.v) { this.g.fillStyle = C.pick; this.g.fillText(s.h ? 'H' : 'V', q[0] + 14, q[1] - 12); }
  }
  // Where the profile is open, for the panel.
  closed() { try { const t = table(this.feature), { open, loops, branch } = chains(this.ents.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, t))); return { open: open.length, loops: loops.length, branch: branch.length }; } catch { return { open: 0, loops: 0, branch: 0 }; } }
}

const wrap = a => { a = (a + Math.PI) % TAU; return (a < 0 ? a + TAU : a) - Math.PI; };
const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], mid2 = p => p.length === 2 ? mid(...p) : p[p.length >> 1];
const round = v => Math.round(v * 1e4) / 1e4, fmt = v => Number.isFinite(v) ? String(Math.round(v * 1e3) / 1e3) : '?';
const slotRadius = ([a, b], p) => { const d = [b.x - a.x, b.y - a.y], l = hyp(...d) || 1; return Math.abs((p[0] - a.x) * d[1] - (p[1] - a.y) * d[0]) / l; };
function cross([a, b], [c, d]) { const u = [b[0] - a[0], b[1] - a[1]], v = [d[0] - c[0], d[1] - c[1]], k = u[0] * v[1] - u[1] * v[0]; if (Math.abs(k) < 1e-9) return null; const t = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / k; return [a[0] + u[0] * t, a[1] + u[1] * t]; }
export function trace(c, n = 48) {
  if (c.kind === 'line') return [c.a, c.b];
  if (c.kind === 'spline') return splinePoints(c.pts);
  if (c.kind === 'ellipse') return Array.from({ length: n + 1 }, (_, i) => ovalAt(c, (c.a0 || 0) + (c.sweep || TAU) * i / n));
  const a0 = c.a0 || 0, s = c.sweep || TAU; return Array.from({ length: n + 1 }, (_, i) => [c.c[0] + c.r * Math.cos(a0 + s * i / n), c.c[1] + c.r * Math.sin(a0 + s * i / n)]);
}
function foot(c, p) {
  if (c.kind === 'line') { const u = [c.b[0] - c.a[0], c.b[1] - c.a[1]], t = Math.max(0, Math.min(1, ((p[0] - c.a[0]) * u[0] + (p[1] - c.a[1]) * u[1]) / (u[0] ** 2 + u[1] ** 2 || 1))), x = c.a[0] + u[0] * t, y = c.a[1] + u[1] * t; return { x, y, d: hyp(x - p[0], y - p[1]) }; }
  if (c.kind === 'spline' || c.kind === 'ellipse') { const q = c.kind === 'spline' ? splinePoints(c.pts) : trace(c, 96); return q.slice(1).map((b, i) => foot({ kind: 'line', a: q[i], b }, p)).reduce((m, f) => !m || f.d < m.d ? f : m, null); }
  const r = hyp(p[0] - c.c[0], p[1] - c.c[1]) || 1e-9, x = c.c[0] + (p[0] - c.c[0]) / r * c.r, y = c.c[1] + (p[1] - c.c[1]) / r * c.r;
  if (c.kind === 'arc' && along(c, [x, y]) === null) return null; return { x, y, d: Math.abs(r - c.r) };
}
// The place of a point along a curve from 0 to 1, or null where it lies outside.
function along(c, p) {
  if (c.kind === 'line') { const u = [c.b[0] - c.a[0], c.b[1] - c.a[1]], t = ((p[0] - c.a[0]) * u[0] + (p[1] - c.a[1]) * u[1]) / (u[0] ** 2 + u[1] ** 2); return t > -1e-7 && t < 1 + 1e-7 ? t : null; }
  let a = ((c.kind === 'ellipse' ? ovalAngle(c, p) : Math.atan2(p[1] - c.c[1], p[0] - c.c[0])) - (c.a0 || 0)) % TAU; if (a < 0) a += TAU; const t = a / (c.sweep || TAU); if (t > 1 && TAU - a < 1e-6) return 0; return t <= 1 + 1e-7 ? t : null;
}
function meet(a, b) {
  let pts = [];
  if (b.kind === 'ellipse') { const n = 192, r = trace(b, n), f = a.kind === 'line' ? q => (q[0] - a.a[0]) * (a.b[1] - a.a[1]) - (q[1] - a.a[1]) * (a.b[0] - a.a[0]) : q => hyp(q[0] - a.c[0], q[1] - a.c[1]) - a.r, at = i => ovalAt(b, (b.a0 || 0) + (b.sweep || TAU) * i / n); return r.slice(1).flatMap((q, i) => { let lo = i, hi = i + 1, v = f(r[i]); if (v * f(q) > 0) return []; for (let k = 0; k < 50; k++) { const m = (lo + hi) / 2; if (f(at(m)) * v > 0) lo = m; else hi = m; } return [at(lo)]; }); }
  if (b.kind === 'spline') { const u = a.kind === 'line' && [a.b[0] - a.a[0], a.b[1] - a.a[1]], n = u && hyp(...u); try { return crossings(b.pts, u ? q => ((q[0] - a.a[0]) * u[1] - (q[1] - a.a[1]) * u[0]) / n : q => hyp(q[0] - a.c[0], q[1] - a.c[1]) - a.r); } catch { return []; } }
  if (a.kind === 'line' && b.kind === 'line') { const x = cross([a.a, a.b], [b.a, b.b]); pts = x ? [x] : []; }
  else if (a.kind === 'line' || b.kind === 'line') { const [l, k] = a.kind === 'line' ? [a, b] : [b, a], u = [l.b[0] - l.a[0], l.b[1] - l.a[1]], n = hyp(...u), e = [u[0] / n, u[1] / n], w = [k.c[0] - l.a[0], k.c[1] - l.a[1]], h = w[0] * e[0] + w[1] * e[1], d2 = w[0] ** 2 + w[1] ** 2 - h * h, q = k.r ** 2 - d2; if (q >= 0) pts = [h - Math.sqrt(q), h + Math.sqrt(q)].map(t => [l.a[0] + e[0] * t, l.a[1] + e[1] * t]); }
  else { const d = [b.c[0] - a.c[0], b.c[1] - a.c[1]], l = hyp(...d), x = (l * l + a.r ** 2 - b.r ** 2) / (2 * l), q = a.r ** 2 - x * x; if (l > 1e-9 && q >= 0) { const e = [d[0] / l, d[1] / l], s = Math.sqrt(q); pts = [[a.c[0] + e[0] * x - e[1] * s, a.c[1] + e[1] * x + e[0] * s], [a.c[0] + e[0] * x + e[1] * s, a.c[1] + e[1] * x - e[0] * s]]; } }
  return pts.filter(p => along(b, p) !== null);
}
