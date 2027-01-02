// The sketch solver. Unknowns are point coordinates and circle radii. Constraints are residuals.
// Gauss-Newton with damping brings the residuals to zero and moves the drawing as little as possible.

const TAU = 2 * Math.PI;
// What each constraint takes. `dim` holds a value.
export const KINDS = {
  coincident: { label: 'Coincidence', sign: '●' }, horizontal: { label: 'Horizontal', sign: 'H' }, vertical: { label: 'Vertical', sign: 'V' },
  parallel: { label: 'Parallel', sign: '∥' }, perpendicular: { label: 'Perpendicular', sign: '⊥' }, tangent: { label: 'Tangency', sign: 'T' },
  equal: { label: 'Equal', sign: '=' }, concentric: { label: 'Concentricity', sign: '◎' }, midpoint: { label: 'Midpoint', sign: 'M' },
  symmetric: { label: 'Symmetry', sign: '⋈' }, equidistant: { label: 'Equidistance', sign: '⇔' }, fix: { label: 'Fix', sign: '⚓' },
  length: { label: 'Length', dim: true }, distance: { label: 'Distance', dim: true }, distanceX: { label: 'Horizontal distance', dim: true },
  distanceY: { label: 'Vertical distance', dim: true }, radius: { label: 'Radius', dim: true }, diameter: { label: 'Diameter', dim: true }, angle: { label: 'Angle', dim: true },
};
// A distance to the edge of a circle is a distance with `rim`: one number for each element, 0 for a point, a line or a
// center, and -1 or 1 for a circle whose radius is taken off or added. -1 is the edge towards the other element.
export const RIM = { label: 'Distance to edge', dim: true };
export const wordOf = c => c.type === 'rim' || c.rim ? RIM : KINDS[c.type];
// What it measures: the distance of the centers, or of a center and a line, with these radii.
export const reached = (d, rim, radii) => d + rim[0] * radii[0] + rim[1] * radii[1];
// The edges that face each other as it is drawn. Of two circles inside each other the far edge of the small one counts.
export const rimOf = (d, radii) => radii[0] && radii[1] && d < Math.abs(radii[0] - radii[1]) ? (radii[0] > radii[1] ? [-1, 1] : [1, -1]) : radii.map(r => r ? -1 : 0);
// The distance of two elements of a sketch from center to center, or to a line, and the radius of each, 0 for no circle.
export function spanOf(entities, refs) {
  const at = new Map(entities.map(e => [e.id, e])), P = id => { const e = at.get(id); return id === 'O' ? [0, 0] : e.type === 'point' ? [e.x, e.y] : P(e.c); }, line = id => id === 'H' ? [[0, 0], [1, 0]] : id === 'V' ? [[0, 0], [0, 1]] : at.get(id)?.type === 'line' ? [P(at.get(id).p1), P(at.get(id).p2)] : null;
  const radii = refs.map(r => { const e = at.get(r); if (!e || e.type === 'point' || e.type === 'line') return 0; const c = P(e.c), a = e.p1 && P(e.p1); return e.type === 'circle' ? e.r : Math.hypot(a[0] - c[0], a[1] - c[1]); });
  const i = refs.findIndex(line); if (i < 0) { const [p, q] = refs.map(P); return { d: Math.hypot(p[0] - q[0], p[1] - q[1]), radii }; }
  const [u, v] = line(refs[i]), p = P(refs[1 - i]); return { d: Math.abs((p[0] - u[0]) * (v[1] - u[1]) - (p[1] - u[1]) * (v[0] - u[0])) / Math.hypot(v[0] - u[0], v[1] - u[1]), radii };
}
// Objects every sketch has: its origin and its two axes.
export const FIXED = { O: { type: 'point' }, H: { type: 'line' }, V: { type: 'line' } };

export class Solver {
  constructor(sketch, value) {
    this.sketch = sketch;
    this.x = []; this.slot = new Map();
    this.at = new Map(sketch.entities.map(e => [e.id, e]));
    for (const e of sketch.entities) {
      if (e.type === 'point') { this.slot.set(e.id, this.x.length); this.x.push(e.x, e.y); }
      if (e.type === 'circle') { this.slot.set(e.id, this.x.length); this.x.push(e.r); }
    }
    this.rows = [];
    for (const e of sketch.entities) if (e.type === 'arc') this.rows.push({ id: null, f: x => { const c = this.p(x, e.c), a = this.p(x, e.p1), b = this.p(x, e.p2); return [Math.hypot(a[0] - c[0], a[1] - c[1]) - Math.hypot(b[0] - c[0], b[1] - c[1])]; }, on: [e.c, e.p1, e.p2] });
    // The ends of an arc of an ellipse stay on it. Its radii and its direction are no unknowns.
    for (const e of sketch.entities) if (e.type === 'ellipse' && e.p1) this.rows.push({ id: null, f: x => { const c = this.p(x, e.c), k = Math.cos(e.turn), s = Math.sin(e.turn); return [e.p1, e.p2].map(i => { const p = this.p(x, i), u = p[0] - c[0], v = p[1] - c[1]; return (Math.hypot((u * k + v * s) / e.r1, (v * k - u * s) / e.r2) - 1) * Math.min(e.r1, e.r2); }); }, on: [e.c, e.p1, e.p2] });
    this.bad = {};
    for (const c of sketch.constraints || []) {
      if (c.reference) continue;
      try { const row = this.row(c, value); if (row) this.rows.push({ id: c.id, ...row }); } catch (err) { this.bad[c.id] = err.message; }
    }
  }
  p(x, id) { if (id === 'O') return [0, 0]; const i = this.slot.get(id); return [x[i], x[i + 1]]; }
  ends(x, id) {
    if (id === 'H') return [[0, 0], [1, 0]];
    if (id === 'V') return [[0, 0], [0, 1]];
    const e = this.at.get(id);
    return [this.p(x, e.p1), this.p(x, e.p2)];
  }
  centre(x, id) { return this.p(x, this.at.get(id).c); }
  rad(x, id) { const e = this.at.get(id); if (e.type === 'circle') return x[this.slot.get(id)]; const c = this.p(x, e.c), a = this.p(x, e.p1); return Math.hypot(a[0] - c[0], a[1] - c[1]); }
  kind(id) { const t = FIXED[id]?.type || this.at.get(id)?.type; if (!t) throw new Error('it refers to an element that is gone'); return t === 'circle' || t === 'arc' ? 'round' : t; }
  vars(ids) {
    const out = new Set(), eat = id => { const e = this.at.get(id); if (!e) return; if (this.slot.has(id)) { const s = this.slot.get(id); out.add(s); if (e.type === 'point') out.add(s + 1); } for (const k of ['p1', 'p2', 'c']) if (e[k]) eat(e[k]); (e.pts || []).forEach(eat); };
    ids.forEach(eat);
    return [...out];
  }

  row(c, value) {
    const [a, b, s] = c.refs, k = c.refs.map(r => this.kind(r)), V = () => value(c.value);
    const dir = (x, id) => { const [p, q] = this.ends(x, id), d = [q[0] - p[0], q[1] - p[1]], n = Math.hypot(...d) || 1e-9; return [d[0] / n, d[1] / n]; };
    const off = (x, pt, id) => { const [p] = this.ends(x, id), d = dir(x, id); return (pt[0] - p[0]) * d[1] - (pt[1] - p[1]) * d[0]; };
    const size = (x, id) => { const [p, q] = this.ends(x, id); return Math.hypot(q[0] - p[0], q[1] - p[1]); };
    const on = f => ({ f, on: c.refs });
    const no = () => { throw new Error(`${KINDS[c.type]?.label || c.type} does not fit these elements`); };
    switch (c.type) {
      case 'coincident':
        if (k[0] === 'point' && k[1] === 'point') return on(x => { const p = this.p(x, a), q = this.p(x, b); return [p[0] - q[0], p[1] - q[1]]; });
        if (k[0] !== 'point' && k[1] === 'point') return this.row({ ...c, refs: [b, a] }, value);
        if (k[1] === 'line') return on(x => [off(x, this.p(x, a), b)]);
        if (k[1] === 'round') return on(x => { const p = this.p(x, a), q = this.centre(x, b); return [Math.hypot(p[0] - q[0], p[1] - q[1]) - this.rad(x, b)]; });
        return no();
      case 'horizontal': case 'vertical': {
        const i = c.type === 'horizontal' ? 1 : 0;
        if (k.length === 2 && k[0] === 'point' && k[1] === 'point') return on(x => [this.p(x, a)[i] - this.p(x, b)[i]]);
        if (k[0] !== 'line') return no();
        return on(x => { const [p, q] = this.ends(x, a); return [q[i] - p[i]]; });
      }
      case 'parallel': case 'perpendicular':
        if (k[0] !== 'line' || k[1] !== 'line') return no();
        return on(x => { const d = dir(x, a), e = dir(x, b), w = Math.min(size(x, a), 1e3); return [(c.type === 'parallel' ? d[0] * e[1] - d[1] * e[0] : d[0] * e[0] + d[1] * e[1]) * w]; });
      case 'tangent': {
        if (k[0] === 'round' && k[1] === 'line') return this.row({ ...c, refs: [b, a] }, value);
        // Where the two share an end point, the radius there stands on the line, or both radii run along one line.
        // The distance to the center would say nothing new to first order.
        const [ea, eb] = [this.at.get(a), this.at.get(b)], joint = ea && eb && [ea.p1, ea.p2].find(q => q && (q === eb.p1 || q === eb.p2));
        if (joint && k[1] === 'round') {
          const arm = (x, id) => { const q = this.p(x, joint), m = this.centre(x, id), n = Math.hypot(q[0] - m[0], q[1] - m[1]) || 1e-9; return [(q[0] - m[0]) / n, (q[1] - m[1]) / n]; };
          if (k[0] === 'line') return on(x => { const r = arm(x, b), d = dir(x, a); return [(r[0] * d[0] + r[1] * d[1]) * Math.min(this.rad(x, b), 1e3)]; });
          return on(x => { const r = arm(x, a), q = arm(x, b); return [(r[0] * q[1] - r[1] * q[0]) * Math.min(this.rad(x, b), 1e3)]; });
        }
        if (k[0] === 'line' && k[1] === 'round') { const side = Math.sign(off(this.x, this.centre(this.x, b), a)) || 1; return on(x => [off(x, this.centre(x, b), a) - side * this.rad(x, b)]); }
        if (k[0] === 'round' && k[1] === 'round') {
          const d0 = (() => { const p = this.centre(this.x, a), q = this.centre(this.x, b); return Math.hypot(p[0] - q[0], p[1] - q[1]); })(), ra = this.rad(this.x, a), rb = this.rad(this.x, b);
          const inner = Math.abs(d0 - Math.abs(ra - rb)) < Math.abs(d0 - ra - rb), s0 = Math.sign(ra - rb) || 1;
          return on(x => { const p = this.centre(x, a), q = this.centre(x, b), d = Math.hypot(p[0] - q[0], p[1] - q[1]); return [inner ? d - s0 * (this.rad(x, a) - this.rad(x, b)) : d - this.rad(x, a) - this.rad(x, b)]; });
        }
        return no();
      }
      case 'equal':
        if (k[0] === 'line' && k[1] === 'line') return on(x => [size(x, a) - size(x, b)]);
        if (k[0] === 'round' && k[1] === 'round') return on(x => [this.rad(x, a) - this.rad(x, b)]);
        return no();
      case 'concentric': {
        const q = (x, i) => k[i] === 'point' ? this.p(x, c.refs[i]) : this.centre(x, c.refs[i]);
        if (k.includes('line')) return no();
        return on(x => { const p = q(x, 0), r = q(x, 1); return [p[0] - r[0], p[1] - r[1]]; });
      }
      case 'midpoint':
        if (k[0] === 'line') return this.row({ ...c, refs: [b, a] }, value);
        if (k[1] !== 'line') return no();
        return on(x => { const p = this.p(x, a), [u, v] = this.ends(x, b); return [p[0] - (u[0] + v[0]) / 2, p[1] - (u[1] + v[1]) / 2]; });
      case 'symmetric':
        // Two lines: the image of both ends of the first lies on the second. So the ends may slide.
        if (k.join() === 'line,line,line') {
          const image = (x, p) => { const d = dir(x, s), h = 2 * off(x, p, s); return [p[0] - h * d[1], p[1] + h * d[0]]; };
          return on(x => this.ends(x, a).map(p => off(x, image(x, p), b)));
        }
        if (k[0] !== 'point' || k[1] !== 'point') return no();
        if (k[2] === 'point') return on(x => { const p = this.p(x, a), q = this.p(x, b), m = this.p(x, s); return [p[0] + q[0] - 2 * m[0], p[1] + q[1] - 2 * m[1]]; });
        if (k[2] !== 'line') return no();
        return on(x => { const p = this.p(x, a), q = this.p(x, b), d = dir(x, s); return [off(x, [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], s), (q[0] - p[0]) * d[0] + (q[1] - p[1]) * d[1]]; });
      case 'equidistant': {
        // Two lines or two points, as far from the third element, a point. Each line stays on its side.
        if (k[2] !== 'point' || k[0] !== k[1] || (k[0] !== 'line' && k[0] !== 'point')) return no();
        if (k[0] === 'point') return on(x => { const p = this.p(x, s), [q, r] = [a, b].map(i => this.p(x, i)); return [Math.hypot(q[0] - p[0], q[1] - p[1]) - Math.hypot(r[0] - p[0], r[1] - p[1])]; });
        const [u, w] = [a, b].map(l => Math.sign(off(this.x, this.p(this.x, s), l)) || 1);
        return on(x => [u * off(x, this.p(x, s), a) - w * off(x, this.p(x, s), b)]);
      }
      case 'fix': {
        const v = this.vars([a]), x0 = c.at && c.at.length === v.length ? c.at : v.map(i => this.x[i]);
        return on(x => v.map((i, n) => x[i] - x0[n]));
      }
      case 'length': { if (k[0] !== 'line') return no(); const v = this.positive(V()); return on(x => [size(x, a) - v]); }
      case 'distance': {
        const v = V();
        if (c.rim) {
          if (!k.includes('round') || k.some((t, i) => !['point', 'line', 'round'].includes(t) || (t === 'round' ? ![-1, 0, 1].includes(c.rim[i]) : c.rim[i]))) return no();
          const at = (x, i) => k[i] === 'round' ? this.centre(x, c.refs[i]) : this.p(x, c.refs[i]), l = k.indexOf('line'), wide = x => c.refs.map((r, i) => c.rim[i] ? this.rad(x, r) : 0);
          const side = l < 0 ? 1 : Math.sign(off(this.x, at(this.x, 1 - l), c.refs[l])) || 1;
          const gap = l < 0 ? x => { const p = at(x, 0), q = at(x, 1); return Math.hypot(p[0] - q[0], p[1] - q[1]); } : x => side * off(x, at(x, 1 - l), c.refs[l]);
          // Inside the circle the radius is the larger one, so the sign as drawn is kept.
          const way = Math.sign(reached(gap(this.x), c.rim, wide(this.x))) || 1; this.positive(v);
          return on(x => [way * reached(gap(x), c.rim, wide(x)) - v]);
        }
        if (k[0] === 'point' && k[1] === 'point') return on(x => { const p = this.p(x, a), q = this.p(x, b); return [Math.hypot(p[0] - q[0], p[1] - q[1]) - this.positive(v)]; });
        if (k[0] !== 'point' && k[1] === 'point') return this.row({ ...c, refs: [b, a] }, value);
        if (k[0] === 'round' || k[1] === 'round') {
          const mid = (x, i) => k[i] === 'round' ? this.centre(x, c.refs[i]) : this.p(x, c.refs[i]), l = k.indexOf('line');
          if (l < 0) return on(x => { const p = mid(x, 0), q = mid(x, 1); return [Math.hypot(p[0] - q[0], p[1] - q[1]) - this.positive(v)]; });
          const side = Math.sign(off(this.x, mid(this.x, 1 - l), c.refs[l])) || 1;
          return on(x => [off(x, mid(x, 1 - l), c.refs[l]) - side * v]);
        }
        if (k[0] === 'line' && k[1] === 'line') {
          // Between parallel lines: both ends of the second keep the distance from the first.
          const mover = b === 'H' || b === 'V' ? a : b, base = mover === b ? a : b, side = Math.sign(off(this.x, this.ends(this.x, mover)[0], base)) || 1;
          return on(x => [off(x, this.ends(x, mover)[0], base) - side * v]);
        }
        const side = Math.sign(off(this.x, this.p(this.x, a), b)) || 1;
        return on(x => [off(x, this.p(x, a), b) - side * v]);
      }
      case 'distanceX': case 'distanceY': {
        const i = c.type === 'distanceX' ? 0 : 1, v = V(), q = (x, n) => k[n] === 'round' ? this.centre(x, c.refs[n]) : this.p(x, c.refs[n]);
        if (k.includes('line')) return no();
        const side = Math.sign(q(this.x, 1)[i] - q(this.x, 0)[i]) || 1;
        return on(x => [q(x, 1)[i] - q(x, 0)[i] - side * v]);
      }
      case 'radius': case 'diameter': { if (k[0] !== 'round') return no(); const v = this.positive(V()) / (c.type === 'diameter' ? 2 : 1); return on(x => [this.rad(x, a) - v]); }
      case 'angle': {
        if (k[0] !== 'line' || k[1] !== 'line') return no();
        const v = V() * Math.PI / 180, turn = (x) => { const d = dir(x, a), e = dir(x, b); return Math.atan2(d[0] * e[1] - d[1] * e[0], d[0] * e[0] + d[1] * e[1]); };
        // The angle is the one between the undirected lines that was drawn.
        const now = turn(this.x), choices = [v, -v, Math.PI - v, v - Math.PI].sort((p, q) => Math.abs(wrap(now - p)) - Math.abs(wrap(now - q)));
        const goal = choices[0];
        return on(x => [wrap(turn(x) - goal) * Math.min(size(x, b), 1e3)]);
      }
      default: throw new Error(`unknown constraint ${c.type}`);
    }
  }
  positive(v) { if (!(v > 0)) throw new Error('the value has to be positive'); return v; }

  residual(x, drag) { const r = []; for (const q of this.rows) r.push(...q.f(x)); if (drag) { const i = this.slot.get(drag.id); r.push((x[i] - drag.x) * 1e-3, (x[i + 1] - drag.y) * 1e-3); } return r; }
  jacobian(x, r0, drag) {
    const J = r0.map(() => new Float64Array(x.length));
    let at = 0;
    for (const q of this.rows) {
      q.vars ??= this.vars(q.on);
      const base = q.f(x);
      for (const i of q.vars) { const h = 1e-6 * Math.max(1, Math.abs(x[i])), old = x[i]; x[i] = old + h; const up = q.f(x); x[i] = old - h; const down = q.f(x); x[i] = old; up.forEach((u, k) => { J[at + k][i] = (u - down[k]) / (2 * h); }); }
      at += base.length;
    }
    if (drag) { const i = this.slot.get(drag.id); J[at][i] = 1e-3; J[at + 1][i + 1] = 1e-3; }
    return J;
  }
  // { ok, free, x }: free counts what can still move.
  solve(drag = null) {
    const x = [...this.x], norm = r => Math.sqrt(r.reduce((s, v) => s + v * v, 0));
    if (drag && !this.slot.has(drag.id)) drag = null;
    if (drag) { const i = this.slot.get(drag.id); x[i] = drag.x; x[i + 1] = drag.y; }
    let r = this.residual(x, drag), mu = 1e-9, e = norm(r);
    for (let it = 0; it < 80 && e > 1e-10; it++) {
      const J = this.jacobian(x, r, drag), step = leastNorm(J, r, mu), y = x.map((v, i) => v - step[i]), s = this.residual(y, drag), f = norm(s);
      if (f < e) { const slow = e - f < 1e-13 * (1 + e); for (let i = 0; i < x.length; i++) x[i] = y[i]; r = s; e = f; mu = Math.max(mu / 10, 1e-12); if (slow) break; }
      else { mu = Math.max(mu * 20, 1e-8); if (mu > 1e4) break; }
    }
    const own = this.residual(x), miss = Math.max(0, ...own.map(Math.abs));
    return { ok: miss < 1e-5 && !Object.keys(this.bad).length, miss, x };
  }
  // How many directions remain free, and which constraints say only what others say already.
  analyse(x = this.x) {
    const r = this.residual(x), J = this.jacobian([...x], r), rank = [], redundant = new Set();
    let at = 0;
    for (const q of this.rows) {
      const n = q.f(x).length; let news = 0;
      for (let k = 0; k < n; k++) {
        const v = Float64Array.from(J[at + k]);
        for (let pass = 0; pass < 2; pass++) for (const b of rank) { let d = 0; for (let i = 0; i < v.length; i++) d += v[i] * b[i]; for (let i = 0; i < v.length; i++) v[i] -= d * b[i]; }
        const m = Math.hypot(...v), m0 = Math.hypot(...J[at + k]);
        if (m > 1e-7 * Math.max(1, m0)) { rank.push(v.map(a => a / m)); news++; }
      }
      if (q.id && !news) redundant.add(q.id);
      at += n;
    }
    // A point that no free direction moves is settled.
    const settled = new Set();
    for (const [id, i] of this.slot) { const w = this.at.get(id).type === 'point' ? 2 : 1; let fixed = true; for (let k = 0; k < w; k++) { let s = 0; for (const b of rank) s += b[i + k] * b[i + k]; if (1 - s > 1e-6) fixed = false; } if (fixed) settled.add(id); }
    return { free: x.length - rank.length, redundant, settled };
  }
  store(x) { for (const [id, i] of this.slot) { const e = this.at.get(id); if (e.type === 'point') { e.x = x[i]; e.y = x[i + 1]; } else e.r = Math.abs(x[i]); } }
}
const wrap = a => { a = (a + Math.PI) % TAU; return (a < 0 ? a + TAU : a) - Math.PI; };

// The shortest step d with J d = r, damped: d = Jt (J Jt + mu)^-1 r.
function leastNorm(J, r, mu) {
  const m = J.length, n = J[0]?.length || 0, A = Array.from({ length: m }, () => new Float64Array(m + 1));
  for (let i = 0; i < m; i++) { for (let j = i; j < m; j++) { let s = 0; for (let k = 0; k < n; k++) s += J[i][k] * J[j][k]; A[i][j] = A[j][i] = s; } A[i][m] = r[i]; }
  const scale = Math.max(1e-12, ...A.map((a, i) => a[i]));
  for (let i = 0; i < m; i++) A[i][i] += mu * scale + 1e-13 * scale;
  for (let i = 0; i < m; i++) {
    let p = i;
    for (let j = i + 1; j < m; j++) if (Math.abs(A[j][i]) > Math.abs(A[p][i])) p = j;
    [A[i], A[p]] = [A[p], A[i]];
    const d = A[i][i];
    if (Math.abs(d) < 1e-300) continue;
    for (let j = i + 1; j < m; j++) { const q = A[j][i] / d; if (q) for (let k = i; k <= m; k++) A[j][k] -= q * A[i][k]; }
  }
  const y = new Float64Array(m), d = new Float64Array(n);
  for (let i = m - 1; i >= 0; i--) { let s = A[i][m]; for (let k = i + 1; k < m; k++) s -= A[i][k] * y[k]; y[i] = Math.abs(A[i][i]) < 1e-300 ? 0 : s / A[i][i]; }
  for (let i = 0; i < m; i++) for (let k = 0; k < n; k++) d[k] += J[i][k] * y[i];
  return d;
}

// Brings a sketch to its constraints. Keeps the drawing where that is impossible.
export function settle(sketch, value, drag = null) {
  const s = new Solver(sketch, value), r = s.solve(drag);
  if (r.miss < 1e-5) s.store(r.x);
  const a = s.analyse(r.miss < 1e-5 ? r.x : s.x);
  return { ok: r.ok, ...a, bad: s.bad, why: r.ok ? null : Object.values(s.bad)[0] || 'the constraints contradict each other' };
}
