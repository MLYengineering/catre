// Closed outlines of a sketch. Works on plain sketch data and needs no kernel.
//
// A sketch holds points { id, type: 'point', x, y }, lines { p1, p2 }, circles { c, r },
// arcs { c, p1, p2 } against the clock from p1 to p2, splines { pts } and ellipses { c, r1, r2, turn }, where r1 lies along
// the direction `turn` and r2 across it. An arc of an ellipse has p1 and p2 like an arc. Everything refers to points by id.
const TOL = 1e-5;

export function table(sketch) {
  const at = new Map(sketch.entities.map(e => [e.id, e]));
  return { at, xy: id => { const p = at.get(id); if (!p) throw new Error('a point of the sketch is missing'); return [p.x, p.y]; } };
}

// One curve as { id, a, b, kind, via?, pts?, circle? }, in the direction it is drawn.
export function curve(e, t) {
  if (e.type === 'line') return { id: e.id, kind: 'line', a: t.xy(e.p1), b: t.xy(e.p2) };
  if (e.type === 'circle') return { id: e.id, kind: 'circle', c: t.xy(e.c), r: e.r };
  if (e.type === 'arc') {
    const c = t.xy(e.c), a = t.xy(e.p1), b = t.xy(e.p2), r = Math.hypot(a[0] - c[0], a[1] - c[1]);
    const a0 = Math.atan2(a[1] - c[1], a[0] - c[0]);
    let s = Math.atan2(b[1] - c[1], b[0] - c[0]) - a0;
    while (s <= 1e-9) s += 2 * Math.PI;
    return { id: e.id, kind: 'arc', a, b, c, r, a0, sweep: s, via: [c[0] + r * Math.cos(a0 + s / 2), c[1] + r * Math.sin(a0 + s / 2)] };
  }
  if (e.type === 'ellipse') {
    const g = { id: e.id, kind: 'ellipse', c: t.xy(e.c), r1: e.r1, r2: e.r2, turn: e.turn }; if (!e.p1) return g;
    const a = t.xy(e.p1), b = t.xy(e.p2), a0 = ovalAngle(g, a); let s = ovalAngle(g, b) - a0; while (s <= 1e-9) s += 2 * Math.PI;
    return { ...g, a, b, a0, sweep: s, via: ovalAt(g, a0 + s / 2) };
  }
  if (e.type === 'spline') { const pts = e.pts.map(t.xy); return { id: e.id, kind: 'spline', pts, a: pts[0], b: pts[pts.length - 1] }; }
  return null;
}
// The point of an ellipse at an angle, counted as CATIA counts it: c + r1 cos t along `turn` + r2 sin t across.
export const ovalAt = (c, t) => { const x = c.r1 * Math.cos(t), y = c.r2 * Math.sin(t), k = Math.cos(c.turn), s = Math.sin(c.turn); return [c.c[0] + x * k - y * s, c.c[1] + x * s + y * k]; };
export const ovalAngle = (c, p) => { const [x, y] = [p[0] - c.c[0], p[1] - c.c[1]], k = Math.cos(c.turn), s = Math.sin(c.turn); return Math.atan2((y * k - x * s) / c.r2, (x * k + y * s) / c.r1); };
// How far a point lies beside an ellipse, near enough for a click and zero on the curve.
export const ovalOff = (c, p) => { const t = ovalAngle(c, p), q = ovalAt(c, t); return Math.hypot(p[0] - q[0], p[1] - q[1]); };
// A curve that closes by itself.
export const whole = c => c.kind === 'circle' || (c.kind === 'ellipse' && !c.a);
export const reversed = c => whole(c) ? c : {
  ...c, a: c.b, b: c.a, ...(c.kind === 'arc' || c.kind === 'ellipse' ? { a0: c.a0 + c.sweep, sweep: -c.sweep } : {}), ...(c.pts ? { pts: [...c.pts].reverse() } : {}),
};

// Points along a curve, without its last one.
export function sampled(c, n = 24) {
  if (c.kind === 'line') return [c.a];
  if (c.kind === 'circle') return Array.from({ length: 2 * n }, (_, i) => [c.c[0] + c.r * Math.cos(Math.PI * i / n), c.c[1] + c.r * Math.sin(Math.PI * i / n)]);
  if (c.kind === 'arc') return Array.from({ length: n }, (_, i) => [c.c[0] + c.r * Math.cos(c.a0 + c.sweep * i / n), c.c[1] + c.r * Math.sin(c.a0 + c.sweep * i / n)]);
  if (c.kind === 'ellipse') return Array.from({ length: c.a ? n : 2 * n }, (_, i) => ovalAt(c, c.a ? c.a0 + c.sweep * i / n : Math.PI * i / n));
  return splinePoints(c.pts, n).slice(0, -1);
}
// The curve of a spline through its points, as CATIA lays it: degree 5 over the lengths of the chords, every derivative up
// to the fourth runs on, and the third and the fourth are zero at both ends. Gives the lengths so far, and the first and
// second derivative at each point.
export function jets(p) {
  const n = p.length, N = 2 * n, u = [0];
  for (let i = 1; i < n; i++) u.push(u[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]));
  if (n < 2 || u.some((x, i) => i && x - u[i - 1] < 1e-12)) throw new Error('two points of the spline are one');
  const size = u[n - 1] / (n - 1), h = u.slice(1).map((x, i) => (x - u[i]) / size);
  if (n === 2) { const d = [0, 1].map(k => (p[1][k] - p[0][k]) / u[1]); return { u, d: [d, d], s: [[0, 0], [0, 0]] }; }
  // Each row says something about the third or fourth derivative of piece i at its near or far end. The unknowns are the
  // first and second derivative at each point.
  const M = Array.from({ length: N }, () => new Float64Array(N + 2));
  // Seen from the far end the odd derivatives change their sign.
  const put = (row, i, far, order, k) => {
    const g = h[i], a = 2 * (far ? i + 1 : i), b = 2 * (far ? i : i + 1), back = far ? -k : k, [odd, even] = order === 3 ? [k, back] : [back, k];
    const [da, db, sa, sb, c] = order === 3 ? [-36 / g ** 2, -24 / g ** 2, -9 / g, 3 / g, 60 / g ** 3] : [192 / g ** 3, 168 / g ** 3, 36 / g ** 2, -24 / g ** 2, -360 / g ** 4];
    M[row][a] += odd * da; M[row][b] += odd * db; M[row][a + 1] += even * sa; M[row][b + 1] += even * sb;
    for (const j of [0, 1]) M[row][N + j] -= odd * c * (p[i + 1][j] - p[i][j]);
  };
  for (const order of [3, 4]) {
    put(order - 3, 0, false, order, 1); put(N - 5 + order, n - 2, true, order, 1);
    for (let i = 1; i < n - 1; i++) { put(2 * i + order - 3, i - 1, true, order, 1); put(2 * i + order - 3, i, false, order, -1); }
  }
  // Only neighbours touch each other, so three rows below and seven columns beside are enough.
  for (let i = 0; i < N; i++) {
    const last = Math.min(N - 1, i + 3), wide = [...Array.from({ length: Math.min(N - i, 8) }, (_, k) => i + k), N, N + 1]; let q = i;
    for (let j = i + 1; j <= last; j++) if (Math.abs(M[j][i]) > Math.abs(M[q][i])) q = j;
    [M[i], M[q]] = [M[q], M[i]];
    for (let j = i + 1; j <= last; j++) { const c = M[j][i] / M[i][i]; if (c) for (const k of wide) M[j][k] -= c * M[i][k]; }
  }
  const x = Array.from({ length: N }, () => [0, 0]);
  for (let i = N - 1; i >= 0; i--) for (const j of [0, 1]) { let v = M[i][N + j]; for (let k = i + 1; k < Math.min(N, i + 8); k++) v -= M[i][k] * x[k][j]; x[i][j] = v / M[i][i]; }
  return { u, d: p.map((_, i) => x[2 * i].map(v => v / size)), s: p.map((_, i) => x[2 * i + 1].map(v => v / size ** 2)) };
}
// Six control points for each piece of the spline.
export function beziers(p) {
  const { u, d, s } = jets(p);
  return p.slice(1).map((q, i) => { const o = p[i], h = u[i + 1] - u[i], f = g => [0, 1].map(g); return [[...o], f(k => o[k] + h * d[i][k] / 5), f(k => o[k] + 2 * h * d[i][k] / 5 + h * h * s[i][k] / 20), f(k => q[k] - 2 * h * d[i + 1][k] / 5 + h * h * s[i + 1][k] / 20), f(k => q[k] - h * d[i + 1][k] / 5), [...q]]; });
}
const inPiece = (b, t) => { while (b.length > 1) b = b.slice(1).map((q, i) => [b[i][0] + (q[0] - b[i][0]) * t, b[i][1] + (q[1] - b[i][1]) * t]); return b[0]; };
// The point of a spline at a share of its chords, from 0 to 1.
export function splineAt(p, t) {
  const { u } = jets(p), x = t * u[u.length - 1], i = Math.max(0, Math.min(p.length - 2, u.findIndex(v => v > x) - 1 + (x >= u[u.length - 1] ? p.length : 0)));
  return inPiece(beziers(p)[i], (x - u[i]) / (u[i + 1] - u[i]));
}
// Points along the curve, n for each piece. While drawing two points may lie on one another: one of them is passed over.
export function splinePoints(all, n = 12) {
  const p = all.filter((q, i) => !i || Math.hypot(q[0] - all[i - 1][0], q[1] - all[i - 1][1]) > 1e-9);
  return p.length < 2 ? p : [...beziers(p).flatMap(b => Array.from({ length: n }, (_, i) => inPiece(b, i / n))), p[p.length - 1]];
}
// Where a spline crosses a line or a circle, given as a function that is zero on it.
export function crossings(p, f, n = 24) {
  const v = q => { const d = f(q); return Math.abs(d) < 1e-9 ? 0 : d; }, out = v(p[0]) ? [] : [p[0]];
  for (const b of beziers(p)) for (let i = 1, t0 = 0, v0 = v(b[0]); i <= n; i++) {
    const t1 = i / n, v1 = v(inPiece(b, t1));
    if (!v1) out.push(inPiece(b, t1)); else if (v0 * v1 < 0) { let lo = t0, hi = t1; for (let k = 0; k < 50; k++) { const m = (lo + hi) / 2; if (f(inPiece(b, m)) * v0 > 0) lo = m; else hi = m; } out.push(inPiece(b, lo)); }
    t0 = t1; v0 = v1;
  }
  return out;
}
export const area = poly => poly.reduce((s, [x, y], i) => { const [u, v] = poly[(i + 1) % poly.length]; return s + (x * v - u * y) / 2; }, 0);
export function inside([x, y], poly) {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [a, b] = poly[i], [p, q] = poly[j];
    if ((b > y) !== (q > y) && x < (p - a) * (y - b) / (q - b) + a) c = !c;
  }
  return c;
}

// Curves chained end to end. Gives closed loops, open chains and the places where more than two curves meet.
export function chains(curves) {
  const loops = curves.filter(whole).map(c => [c]);
  const left = curves.filter(c => !whole(c)), open = [], near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < TOL;
  const branch = left.flatMap(c => [c.a, c.b]).filter((p, _, all) => all.filter(q => near(p, q)).length > 2), apart = branch.length ? untied(left, near) : null;
  if (apart) return { loops: [...loops, ...apart], open, branch: [] };
  while (left.length) {
    const chain = [left.pop()];
    for (let grown = true; grown;) {
      grown = false;
      const end = chain[chain.length - 1].b, start = chain[0].a;
      if (near(end, start)) break;
      for (let i = 0; i < left.length; i++) {
        const c = left[i];
        if (near(c.a, end)) chain.push(c);
        else if (near(c.b, end)) chain.push(reversed(c));
        else if (near(c.b, start)) chain.unshift(c);
        else if (near(c.a, start)) chain.unshift(reversed(c));
        else continue;
        left.splice(i, 1); grown = true; break;
      }
    }
    (near(chain[chain.length - 1].b, chain[0].a) ? loops : open).push(chain);
  }
  return { loops, open, branch };
}

// Outlines that touch each other in single points, as loops of their own. Null where a curve ends free, or where two of
// them meet twice or cross.
function untied(curves, near) {
  const nodes = [], node = p => { let i = nodes.findIndex(q => near(p, q)); if (i < 0) i = nodes.push(p) - 1; return i; }, rest = curves.map(c => [c, node(c.a), node(c.b)]), rings = [];
  if (nodes.some((_, n) => rest.reduce((k, [, a, b]) => k + (a === n) + (b === n), 0) % 2)) return null;
  while (rest.length) {
    const path = [], trail = [rest[0][1]];
    for (;;) {
      const n = trail[trail.length - 1], i = trail.indexOf(n);
      if (i < trail.length - 1) { rings.push({ loop: path.splice(i), on: trail.splice(i + 1) }); }
      const k = rest.findIndex(([, a, b]) => a === n || b === n); if (k < 0) break;
      const [[c, a, b]] = rest.splice(k, 1); path.push(a === n ? c : reversed(c)); trail.push(a === n ? b : a);
    }
  }
  const poly = rings.map(r => r.loop.flatMap(c => sampled(c)));
  return rings.some((r, i) => rings.slice(0, i).some((q, j) => r.on.filter(n => q.on.includes(n)).length > 1 || cuts(poly[i], poly[j]))) ? null : rings.map(r => r.loop);
}
// Do two closed rows of points cut each other? To touch is not to cut.
export function cuts(p, q) {
  const side = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]), far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  return p.some((a, i) => { const b = p[(i + 1) % p.length]; return q.some((c, j) => {
    const d = q[(j + 1) % q.length]; if (p === q && (i === j || (i + 1) % p.length === j || (j + 1) % p.length === i)) return false;
    const w = [side(a, b, c), side(a, b, d), side(c, d, a), side(c, d, b)], lim = 1e-7 * (far(a, b) + far(c, d)); return w[0] * w[1] < 0 && w[2] * w[3] < 0 && Math.min(...w.map(Math.abs)) > lim; }); });
}

// The regions of a sketch: [{ outer, holes }], outlines against the clock, holes inside them.
export function regions(sketch, what = 'The sketch') {
  const t = table(sketch);
  const curves = sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, t)).filter(Boolean);
  if (!curves.length) throw new Error(`${what} holds no profile`);
  const { loops, open, branch } = chains(curves);
  if (branch.length) throw new Error(`${what}: more than two curves meet at ${branch[0].map(x => x.toFixed(2)).join(', ')}`);
  if (open.length) throw new Error(`${what}: the profile is open at ${open[0][0].a.map(x => x.toFixed(2)).join(', ')}`);
  return nested(loops);
}
// Most of an outline lies in another. They can touch, so one point says too little.
function within(p, q) { const d = Math.max(1, Math.floor(p.length / 7)), spots = p.flatMap((a, i) => { const b = p[(i + 1) % p.length]; return i % d ? [] : [a, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]]; }); return 2 * spots.filter(s => inside(s, q)).length > spots.length; }
export function nested(loops) {
  const all = loops.map(l => { const poly = l.flatMap(c => sampled(c)); const s = area(poly); return { loop: s < 0 ? l.map(reversed).reverse() : l, poly, size: Math.abs(s) }; })
    .filter(l => l.size > 1e-9).sort((a, b) => b.size - a.size);
  all.forEach((l, i) => { l.up = all.slice(0, i).filter(k => within(l.poly, k.poly)); l.depth = l.up.length; });
  return all.filter(l => l.depth % 2 === 0).map(l => ({
    outer: l.loop, size: l.size, depth: l.depth,
    holes: all.filter(k => k.depth === l.depth + 1 && k.up.includes(l)).map(k => k.loop),
  }));
}

// ------------------------------------------------------------ thin walls
// The regions of a thin wall along every outline of a sketch, closed or open: `one` is how thick it is inside a closed
// outline or to the left of an open one, seen along the element that was drawn first, `two` on the other side. Corners stay sharp.
export function walls(sketch, what, one, two) {
  if (!(one >= 0 && two >= 0 && one + two > 1e-6)) throw new Error('a thin wall needs a thickness');
  const t = table(sketch), curves = sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, t)).filter(Boolean);
  if (!curves.length) throw new Error(`${what} holds no profile`);
  const { loops, open, branch } = chains(curves); if (branch.length) throw new Error(`${what}: more than two curves meet at ${branch[0].map(x => x.toFixed(2)).join(', ')}`);
  const size = l => area(l.flatMap(c => sampled(c))), named = (l, k) => l.map(c => ({ ...c, id: `${c.id}:${k}` }));
  // No piece of the other side may come closer to the outline than the wall is thick, and no outline may turn over.
  const good = (run, d, closed) => { const l = beside(run, d, closed); if (d && (l.flatMap(c => [...sampled(c, 12), ...(c.kind === 'line' ? [[(c.a[0] + c.b[0]) / 2, (c.a[1] + c.b[1]) / 2]] : [])]).some(p => run.some(c => off(c, p) < Math.abs(d) * (1 - 1e-6) - 1e-6)) || closed && size(l) <= 0)) throw new Error('the wall is too thick for its outline'); return l; };
  const out = loops.map(l => {
    const s = size(l), run = s < 0 ? l.map(reversed).reverse() : l;
    return { outer: named(good(run, -two, true), 2), holes: [named(good(run, one, true), 1)] };
  });
  for (const l of open) {
    const first = curves.find(c => l.some(q => q.id === c.id)), run = l.find(q => q.id === first.id).a === first.a ? l : l.map(reversed).reverse();
    const left = named(good(run, one, false), 1).map(reversed).reverse(), right = named(good(run, -two, false), 2), cap = (a, b, k) => ({ id: `${first.id}:${k}`, kind: 'line', a, b });
    const ring = [...right, cap(right[right.length - 1].b, left[0].a, 'till'), ...left, cap(left[left.length - 1].b, right[0].a, 'from')]; out.push({ outer: ring, holes: [] });
  }
  // Far from every point looked at above, two pieces of a wall can still run through each other.
  for (const r of out) { const all = [r.outer, ...r.holes].map(l => l.flatMap(c => sampled(c))); if (all.some((p, i) => all.slice(i).some(q => cuts(p, q)))) throw new Error('the wall is too thick for its outline'); }
  return out.map(r => ({ ...r, size: Math.abs(size(r.outer)), depth: 0 })).sort((a, b) => b.size - a.size);
}
// The curves that run at a distance to the left of a chain, each up to where it meets the next.
export function beside(chain, d, closed) {
  if (!d) return chain;
  const thick = () => new Error('the wall is too thick for its outline'), near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
  const made = chain.map(c => {
    if (c.kind === 'line') { const l = near(c.a, c.b), n = [-(c.b[1] - c.a[1]) / l * d, (c.b[0] - c.a[0]) / l * d]; return { ...c, a: [c.a[0] + n[0], c.a[1] + n[1]], b: [c.b[0] + n[0], c.b[1] + n[1]] }; }
    if (c.kind !== 'circle' && c.kind !== 'arc') throw new Error(`a thin wall along ${c.kind === 'ellipse' ? 'an ellipse' : 'a spline'} is not built yet`);
    const r = c.r - d * (c.kind === 'circle' ? 1 : Math.sign(c.sweep)); if (r < 1e-6) throw thick();
    const on = p => [c.c[0] + (p[0] - c.c[0]) * r / c.r, c.c[1] + (p[1] - c.c[1]) * r / c.r]; return c.kind === 'circle' ? { ...c, r } : { ...c, r, a: on(c.a), b: on(c.b) };
  });
  if (whole(chain[0])) return made;
  const ends = made.map(c => [c.a, c.b]);
  for (let i = 0; i < made.length - (closed ? 0 : 1); i++) {
    const j = (i + 1) % made.length, p = made[i].b, q = made[j].a; if (near(p, q) < 1e-6) { ends[i][1] = ends[j][0] = p; continue; }
    const [x] = met(made[i], made[j]).sort((a, b) => near(a, chain[i].b) - near(b, chain[i].b)); if (!x && near(p, q) > 1e-3) throw new Error('the wall does not close at a corner of its outline');
    ends[i][1] = ends[j][0] = x || p;
  }
  return made.map((c, i) => {
    const [a, b] = ends[i], was = chain[i];
    if (c.kind === 'line') { if ((b[0] - a[0]) * (was.b[0] - was.a[0]) + (b[1] - a[1]) * (was.b[1] - was.a[1]) <= 1e-9) throw thick(); return { ...c, a, b }; }
    const [s, e] = [a, b].map(p => Math.atan2(p[1] - c.c[1], p[0] - c.c[0])), turn = 2 * Math.PI, sweep = e - s + turn * Math.round((was.sweep - (e - s)) / turn);
    if (sweep * was.sweep <= 1e-12) throw thick(); return { ...c, a, b, a0: s, sweep, via: [c.c[0] + c.r * Math.cos(s + sweep / 2), c.c[1] + c.r * Math.sin(s + sweep / 2)] };
  });
}
// How far a point lies from a line, an arc or a circle.
function off(c, p) {
  const near = q => Math.hypot(p[0] - q[0], p[1] - q[1]);
  if (c.kind === 'line') { const u = [c.b[0] - c.a[0], c.b[1] - c.a[1]], t = Math.max(0, Math.min(1, ((p[0] - c.a[0]) * u[0] + (p[1] - c.a[1]) * u[1]) / (u[0] ** 2 + u[1] ** 2))); return near([c.a[0] + u[0] * t, c.a[1] + u[1] * t]); }
  const turn = 2 * Math.PI, a = ((Math.atan2(p[1] - c.c[1], p[0] - c.c[0]) - (c.a0 || 0)) * Math.sign(c.sweep || 1) % turn + turn) % turn; return c.kind === 'circle' || a <= Math.abs(c.sweep) ? Math.abs(near(c.c) - c.r) : Math.min(near(c.a), near(c.b));
}
// Where the whole lines or circles of two curves meet.
function met(a, b) {
  if (a.kind !== 'line' && b.kind === 'line') return met(b, a);
  if (a.kind === 'line') {
    const l = Math.hypot(a.b[0] - a.a[0], a.b[1] - a.a[1]), u = [(a.b[0] - a.a[0]) / l, (a.b[1] - a.a[1]) / l], on = t => [a.a[0] + u[0] * t, a.a[1] + u[1] * t];
    if (b.kind === 'line') { const v = [b.b[0] - b.a[0], b.b[1] - b.a[1]], k = u[0] * v[1] - u[1] * v[0]; return Math.abs(k) < 1e-9 * Math.hypot(...v) ? [] : [on(((b.a[0] - a.a[0]) * v[1] - (b.a[1] - a.a[1]) * v[0]) / k)]; }
    const w = [b.c[0] - a.a[0], b.c[1] - a.a[1]], h = w[0] * u[0] + w[1] * u[1], q = b.r ** 2 - (w[0] * u[1] - w[1] * u[0]) ** 2; return q < 0 ? [] : [on(h - Math.sqrt(q)), on(h + Math.sqrt(q))];
  }
  const e = [b.c[0] - a.c[0], b.c[1] - a.c[1]], l = Math.hypot(...e); if (l < 1e-9) return [];
  const x = (l * l + a.r ** 2 - b.r ** 2) / (2 * l), q = a.r ** 2 - x * x; if (q < 0) return [];
  return [-1, 1].map(k => [a.c[0] + (e[0] * x - k * e[1] * Math.sqrt(q)) / l, a.c[1] + (e[1] * x + k * e[0] * Math.sqrt(q)) / l]);
}
