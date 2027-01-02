// node --test tools/cad/free.test.mjs
// Balls, free surfaces and free edges as plain data: every edge lies on both faces beside it and is used once each way, and every loop closes.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { neutral } = await lib('neutral'), { toFeatures } = await lib('plan'), R = Math.SQRT1_2 * 10;
const rect = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] }), side = (a, b) => ({ feature: 'A', face: 'side', ...(a ? { at: [a, b] } : {}) }), end = { feature: 'A', face: 'end' };
const B = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-30, -20, 60, 40) }, back = side([-30, 20], [30, 20]), right = side([30, 20], [30, -20]), rod = (name, plane, r, from, to, kind = 'pad') => ({ kind, name, plane, from, to, profile: { circle: [0, 0, r] } }), round = (radius, edges) => ({ kind: 'fillet', name: 'F', radius, edges });
const turn = (points, edges) => [{ kind: 'shaft', name: 'S', axis: 'V', angles: [360, 0], plane: 'XY', profile: { points, edges } }];
// What each of them is made of, by the kinds of its faces.
const CASES = {
  'a round corner': [[B, round(5, [[end, back], [end, right], [back, right]])], { plane: 6, cylinder: 3, sphere: 1 }],
  'two rounds that meet in a curve': [[B, round(5, [[end, back], [end, right]])], { plane: 6, cylinder: 2 }],
  'a bore across a rod': [[rod('A', 'XY', 15, -30, 30), rod('B', 'YZ', 6, -40, 40, 'pocket')]],
  'a rod on a rod, with a round foot': [[rod('A', 'XY', 15, -30, 30), rod('B', 'YZ', 8, 0, 40), round(2, [[side(), { feature: 'B', face: 'side' }]])]],
  'a wall along a spline': [[{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: { points: [[0, 0], [40, 0], [40, 20], [0, 20]], edges: [['line'], ['line'], ['spline', [30, 28], [20, 18], [10, 26]], ['line']] } }], { plane: 5, patch: 1 }],
  'a spline that is turned': [turn([[5, 0], [20, 0], [20, 30], [5, 30]], [['line'], ['spline', [16, 10], [24, 20]], ['line'], ['line']])],
  'a dome': [turn([[0, 0], [10, 0], [0, 10]], [['line'], ['arc', R, R], ['line']]), { plane: 1, sphere: 2 }],
  'a ball': [turn([[0, -10], [10, 0], [0, 10]], [['arc', R, -R], ['arc', R, R], ['line']]), { sphere: 4 }],
};
const D = (a, b) => Math.hypot(...a.map((x, i) => x - b[i])), dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0);
// By the definition of a spline, without the modeller.
const basis = (knots, many, p, t) => { const U = knots.flatMap((k, i) => Array(many[i]).fill(k)), n = U.length - p - 1; let k = p; while (k < n - 1 && t >= U[k + 1]) k++; let N = [1]; for (let d = 1; d <= p; d++) { const M = Array(d + 1).fill(0); for (let i = 0; i < d; i++) { const lo = U[k - d + 1 + i], hi = U[k + 1 + i], r = N[i] / (hi - lo); M[i] += (hi - t) * r; M[i + 1] += (t - lo) * r; } N = M; } return [k - p, N]; };
const along = (c, t) => { const [i, N] = basis(c.knots, c.many, c.degree, t); return [0, 1, 2].map(k => N.reduce((s, x, j) => s + x * c.poles[i + j][k], 0)); };
const patch = (q, u, v) => { const [i, A] = basis(q.knots[0], q.many[0], q.degree[0], u), [j, C] = basis(q.knots[1], q.many[1], q.degree[1], v), s = [0, 0, 0, 0]; A.forEach((a, m) => C.forEach((b, n) => { const w = (q.weights?.[i + m][j + n] ?? 1) * a * b; s[3] += w; q.poles[i + m][j + n].forEach((x, k) => s[k] += w * x); })); return s.slice(0, 3).map(x => x / s[3]); };
const off = (q, p) => {
  if (q.kind !== 'patch') { const w = p.map((x, i) => x - q.at[i]), h = dot(w, q.axis), r = Math.sqrt(Math.max(dot(w, w) - h * h, 0)); return Math.abs({ plane: () => h, cylinder: () => r - q.radius, sphere: () => Math.hypot(r, h) - q.radius, torus: () => Math.hypot(r - q.radius, h) - q.minor }[q.kind]()); }
  const lo = q.knots.map(k => k[0]), hi = q.knots.map(k => k.at(-1)), N = 20; let best = [Infinity]; for (let i = 0; i <= N; i++) for (let j = 0; j <= N; j++) { const u = lo[0] + (hi[0] - lo[0]) * i / N, v = lo[1] + (hi[1] - lo[1]) * j / N, d = D(patch(q, u, v), p); if (d < best[0]) best = [d, u, v]; }
  for (let h = 1 / N; h > 1e-9;) { let go = false; for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1]]) { const x = Math.min(Math.max(best[1] + a * h * (hi[0] - lo[0]), lo[0]), hi[0]), y = Math.min(Math.max(best[2] + b * h * (hi[1] - lo[1]), lo[1]), hi[1]), d = D(patch(q, x, y), p); if (d < best[0]) { best = [d, x, y]; go = true; } } if (!go) h /= 2; } return best[0];
};
const built = ops => { const K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); assert.deepEqual(b.errors, {}); return [K, K.explore(b.state.body.shape, 'SOLID')[0]]; };
for (const [name, [ops, want]] of Object.entries(CASES)) test(name, () => {
  const d = neutral(...built(ops)), uses = {}, kinds = {}; let inner = 0;
  for (const [q, loops] of d.faces) {
    kinds[q.kind] = (kinds[q.kind] || 0) + 1; inner += loops.length - 1; if (q.kind === 'patch') { assert.equal(typeof q.outside, 'boolean'); [0, 1].forEach(i => assert.equal(q.many[i].reduce((a, b) => a + b) - q.degree[i] - 1, i ? q.poles[0].length : q.poles.length)); }
    for (const l of loops) l.forEach(([e, forward], i) => {
      (uses[e] ||= []).push(forward); const [next, way] = l[(i + 1) % l.length], [a, b, c] = d.edges[e]; assert.equal(d.edges[e][forward ? 1 : 0], d.edges[next][way ? 0 : 1]); for (const p of [a, b]) assert.ok(off(q, d.points[p]) < 1e-5, `corner ${off(q, d.points[p])} beside a ${q.kind}`);
      if (c?.poles) { assert.ok(D(c.poles[0], d.points[a]) < 1e-5 && D(c.poles.at(-1), d.points[b]) < 1e-5); for (const x of [.17, .5, .81]) { const t = off(q, along(c, c.knots[0] + (c.knots.at(-1) - c.knots[0]) * x)); assert.ok(t < 1e-5, `an edge ${t} beside a ${q.kind}`); } }
    });
  }
  assert.ok(Object.values(uses).every(u => u.length === 2 && u[0] !== u[1])); if (want) assert.deepEqual(kinds, want);
  // Corners, edges and faces count as on a ball, and two less for each way through.
  assert.equal(Object.keys(d.points).length - Object.keys(d.edges).length + d.faces.length - inner, name === 'a bore across a rod' || name === 'a spline that is turned' ? 0 : 2);
});
