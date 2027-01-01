// Closed outlines of a sketch. Works on plain sketch data and needs no kernel.
//
// A sketch holds points { id, type: 'point', x, y }, lines { p1, p2 }, circles { c, r },
// arcs { c, p1, p2 } against the clock from p1 to p2, and splines { pts }. Everything refers to points by id.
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
  if (e.type === 'spline') { const pts = e.pts.map(t.xy); return { id: e.id, kind: 'spline', pts, a: pts[0], b: pts[pts.length - 1] }; }
  return null;
}
export const reversed = c => c.kind === 'circle' ? c : {
  ...c, a: c.b, b: c.a, ...(c.kind === 'arc' ? { a0: c.a0 + c.sweep, sweep: -c.sweep } : {}), ...(c.pts ? { pts: [...c.pts].reverse() } : {}),
};

// Points along a curve, without its last one.
export function sampled(c, n = 24) {
  if (c.kind === 'line') return [c.a];
  if (c.kind === 'circle') return Array.from({ length: 2 * n }, (_, i) => [c.c[0] + c.r * Math.cos(Math.PI * i / n), c.c[1] + c.r * Math.sin(Math.PI * i / n)]);
  if (c.kind === 'arc') return Array.from({ length: n }, (_, i) => [c.c[0] + c.r * Math.cos(c.a0 + c.sweep * i / n), c.c[1] + c.r * Math.sin(c.a0 + c.sweep * i / n)]);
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
  const loops = curves.filter(c => c.kind === 'circle').map(c => [c]);
  const left = curves.filter(c => c.kind !== 'circle'), open = [], near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < TOL;
  const branch = left.flatMap(c => [c.a, c.b]).filter((p, _, all) => all.filter(q => near(p, q)).length > 2);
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
export function nested(loops) {
  const all = loops.map(l => { const poly = l.flatMap(c => sampled(c)); const s = area(poly); return { loop: s < 0 ? l.map(reversed).reverse() : l, poly, size: Math.abs(s) }; })
    .filter(l => l.size > 1e-9).sort((a, b) => b.size - a.size);
  all.forEach((l, i) => { l.up = all.slice(0, i).filter(k => inside(l.poly[0], k.poly)); l.depth = l.up.length; });
  return all.filter(l => l.depth % 2 === 0).map(l => ({
    outer: l.loop, size: l.size, depth: l.depth,
    holes: all.filter(k => k.depth === l.depth + 1 && k.up.includes(l)).map(k => k.loop),
  }));
}
