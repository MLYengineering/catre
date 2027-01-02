// node --test tools/cad/skins.test.mjs
// What CloseSurface, ThickSurface and Split do with a surface as CATIA stored it (H-260). The surfaces are made here.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';

const { settle } = await lib('settle'), { loose } = await lib('planes');
const near = (a, b, by = 1e-6) => assert.ok(Math.abs(a - b) < by, `${a} and not ${b}`);
const line = (p, q) => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]); return { kind: 'line', a: p, b: [(q[0] - p[0]) / d, (q[1] - p[1]) / d], from: 0, to: d, turn: 1, radius: 0, knots: [] }; };
const flat = (tag, origin, u, v, a, b) => { const c = [[0, 0], [a, 0], [a, b], [0, b]], n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]; return { kind: 'plane', origin, x: u, y: v, z: n, scale: [1, 1], sign: 1, member: 1, tag, loops: [c.map((p, i) => line(p, c[(i + 1) % 4]))] }; };
const X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1];
// The sides of a block with the tags 11 to 16: below, above, front, back, left, right.
const sides = (x, y, z) => [[flat(11, [0, 0, 0], Y, X, y, x), x * y], [flat(12, [0, 0, z], X, Y, x, y), x * y], [flat(13, [0, 0, 0], X, Z, x, z), x * z], [flat(14, [0, y, 0], Z, X, z, x), x * z], [flat(15, [0, 0, 0], Z, Y, z, y), y * z], [flat(16, [x, 0, 0], Y, Z, y, z), y * z]];
const skin = (faces, free) => ({ shells: [faces.map(f => f[0])], area: faces.reduce((a, f) => a + f[1], 0), width: 0, free });
const built = ops => { const K = new Kernel(oc), m = settle(K, { schema: 'catre.plan/1', name: 'T', operations: ops }, null, loose); return { K, ...m }; };
const pad = (x, y, z) => ({ kind: 'pad', name: 'Pad.1', plane: 'XY', from: 0, to: z, profile: { points: [[0, 0], [x, 0], [x, y], [0, y]], edges: [0, 1, 2, 3].map(() => ['line']) } });

test('a closed surface becomes a solid, and its faces keep their records', () => {
  const m = built([{ kind: 'close', name: 'C', skin: skin(sides(30, 20, 10), 0) }]); near(m.K.volume(m.shape, true), 6000);
  const r = built([{ kind: 'close', name: 'C', skin: skin(sides(30, 20, 10), 0) }, { kind: 'fillet', name: 'F', radius: 2, edges: [[{ feature: 'C', face: 'stored', tag: 12 }, { feature: 'C', face: 'stored', tag: 13 }]] }]);
  assert.deepEqual(r.errors, {}); near(r.K.volume(r.shape, true), 6000 - 30 * 4 * (1 - Math.PI / 4), 1e-5);
});

test('flat lids close what is open', () => {
  const all = sides(30, 20, 10), tube = all.slice(2), cup = [all[0], ...tube];
  for (const s of [skin(tube, 8), skin(cup, 4)]) { const m = built([{ kind: 'close', name: 'C', skin: s }]); assert.deepEqual(m.errors, {}); near(m.K.volume(m.shape, true), 6000); assert.equal(m.K.faces(m.shape).length, 6); }
});

test('a rim that is not flat is refused, and so is a surface that is open elsewhere than it says', () => {
  const all = sides(30, 20, 10), bent = skin([all[1], all[2], all[4]], 6), m = built([{ kind: 'close', name: 'C', skin: bent }]); assert.match(Object.values(m.errors).join(), /not flat/);
  const w = built([{ kind: 'close', name: 'C', skin: skin(all.slice(1), 0) }]); assert.match(Object.values(w.errors).join(), /stay open/);
  const a = skin(all, 0); a.area *= 1.01; assert.match(Object.values(built([{ kind: 'close', name: 'C', skin: a }]).errors).join(), /another area/);
});

test('a flat surface is thickened to both sides, each by its own length', () => {
  const top = skin([sides(30, 20, 10)[1]], 4), m = built([{ kind: 'thick', name: 'T', skin: top, sides: [2, 1] }]), box = m.K.box(m.shape); near(m.K.volume(m.shape, true), 1800); near(box[0][2], 9, 1e-4); near(box[1][2], 12, 1e-4);
  const turned = built([{ kind: 'thick', name: 'T', skin: top, either: [{ sides: [1, 2] }, { sides: [2, 1] }] }]); near(turned.K.box(turned.shape)[0][2], 8, 1e-4);
});

test('a bent surface splits a solid, on either side', () => {
  // A step that runs through the block: up to x = 12 at the height 4, then a wall, then at the height 7.
  const low = [flat(21, [-5, -5, 4], X, Y, 17, 30), 510], wall = [flat(22, [12, -5, 4], Z, Y, 3, 30), 90], high = [flat(23, [12, -5, 7], X, Y, 23, 30), 690];
  const under = 20 * (12 * 4 + 18 * 7), cut = { kind: 'split', name: 'S', skin: skin([low, wall, high], 8) };
  const volumes = [{}, { reverse: true }].map(way => { const m = built([pad(30, 20, 10), { ...cut, ...way }]); assert.deepEqual(m.errors, {}); return m.K.volume(m.shape, true); }); near(volumes[0] + volumes[1], 6000, 1e-5); near(Math.min(...volumes), 6000 - under, 1e-5);
  // The faces it leaves go by the records of the surface.
  const keep = volumes[0] > volumes[1] ? {} : { reverse: true }, r = built([pad(30, 20, 10), { ...cut, ...keep }, { kind: 'fillet', name: 'F', radius: 1, edges: [[{ feature: 'S', face: 'stored', tag: 22 }, { feature: 'S', face: 'stored', tag: 23 }]] }]);
  assert.deepEqual(r.errors, {}); near(r.K.volume(r.shape, true), under - 20 * (1 - Math.PI / 4), 1e-5);
  const beside = built([pad(30, 20, 10), { kind: 'split', name: 'S', skin: skin([[flat(21, [-5, -5, 40], X, Y, 50, 30), 1500]], 4) }]); assert.match(Object.values(beside.errors).join(), /does not split/);
});

test('a tube along a free curve in pieces, as CATIA stores it', () => {
  // An S in space of degree 6 in two pieces that go on smoothly. A round profile at right angles in its middle sweeps its area times the length.
  const P = [[0, 0, 0], [10, 0, 0], [20, 5, 0], [30, 12, 4], [40, 25, 9], [50, 30, 12], [60, 30, 15]], Q = P.slice().reverse().map(p => p.map((x, i) => 2 * P[6][i] - x)), at = (c, t) => { let q = c; while (q.length > 1) q = q.slice(1).map((b, i) => b.map((x, k) => q[i][k] + (x - q[i][k]) * t)); return q[0]; };
  const spots = [P, Q].flatMap(c => Array.from({ length: 4001 }, (_, i) => at(c, i / 4000))), long = spots.slice(1).reduce((s, p, i) => s + Math.hypot(...p.map((x, k) => x - spots[i][k])), 0), d = P[6].map((x, i) => x - P[5][i]), l = Math.hypot(...d), n = d.map(x => x / l), h = [0, 1, 0], v = [n[1] * h[2] - n[2] * h[1], n[2] * h[0] - n[0] * h[2], n[0] * h[1] - n[1] * h[0]];
  const m = built([{ kind: 'rib', name: 'R', plane: 'frame', frame: [P[6], h, v], profile: { circle: [0, 0, 3] }, path: { space: [['bezier', ...P], ['bezier', ...Q]], steps: true } }]); assert.deepEqual(m.errors, {});
  near(m.K.volume(m.shape, true) / (Math.PI * 9 * long), 1, 3e-5);
});

test('the area of a free surface is measured finely where it counts', () => {
  const d = skin([sides(30, 20, 10)[1]], 4), K = new Kernel(oc), flat = K.skin(d).shape; near(K.props(flat, true).area, 600, 1e-9); near(K.props(flat).area, 600, 1e-9);
});

test('a loft between two outlines of a plan is joined by straight lines', () => {
  const at = z => ({ plane: 'frame', frame: [[0, 0, z], [1, 0, 0], [0, 1, 0]] }), box = (w, d) => ({ points: [[-w, -d], [w, -d], [w, d], [-w, d]], edges: [0, 1, 2, 3].map(() => ['line']) });
  // A frustum: h/3 (A + B + √AB) for outlines of one shape. A cone by the same formula.
  for (const [one, two, A, B] of [[box(10, 10), box(5, 5), 400, 100], [{ circle: [0, 0, 4] }, { circle: [0, 0, 3] }, 16 * Math.PI, 9 * Math.PI]]) {
    const m = built([{ kind: 'loft', name: 'L', sections: [{ plane: 'XY', profile: one }, { ...at(12), profile: two }] }]); assert.deepEqual(m.errors, {}); near(m.K.volume(m.shape, true), 4 * (A + B + Math.sqrt(A * B)), 1e-3);
  }
  const c = built([pad(30, 20, 10), { kind: 'removedloft', name: 'L', sections: [{ plane: 'frame', frame: [[15, 10, 0], [1, 0, 0], [0, 1, 0]], profile: box(4, 4) }, { plane: 'frame', frame: [[15, 10, 10], [1, 0, 0], [0, 1, 0]], profile: box(2, 2) }] }]);
  assert.deepEqual(c.errors, {}); near(c.K.volume(c.shape, true), 6000 - 10 / 3 * (64 + 16 + 32), 1e-3);
});
