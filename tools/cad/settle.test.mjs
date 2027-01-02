import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures } = await lib('plan'), { settle, readings, same } = await lib('settle'), { loose } = await lib('planes'), PI = Math.PI;
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e * Math.max(1, Math.abs(b)), `${a} against ${b}`);
const box = (x0, y0, x1, y1) => ({ points: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], edges: [['line'], ['line'], ['line'], ['line']] });
const BLOCK = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: box(0, 0, 60, 40) }, V = 24000;
const side = (a, b, feature = 'A') => ({ feature, face: 'side', at: [a, b] });
const built = ops => { const K = new Kernel(oc), { state, errors } = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }), shape = state.body?.shape; return { K, state, errors: Object.values(errors), shape, v: shape ? K.volume(shape) : 0, cog: shape && K.props(shape).cog }; };
const gives = (ops, v, cog) => { const r = built(ops); assert.deepEqual(r.errors, []); near(r.v, v); if (cog) cog.forEach((x, i) => near(r.cog[i], x)); return r; };

test('openings belong to their outline and cut nothing else', () => {
  const ring = { kind: 'pad', name: 'B', plane: 'XY', from: 0, to: 20, profile: { circle: [30, 20, 9] }, inner: [{ circle: [30, 20, 5] }] };
  // Above the block a ring, in the block nothing is taken away. A pocket in its place would bore through the block.
  gives([BLOCK, ring], V + PI * (81 - 25) * 10);
  gives([BLOCK, { ...ring, kind: 'pocket', to: 10 }], V - PI * (81 - 25) * 10);
});
test('up to a plane, up to a face, and a plane that leans', () => {
  const at = [[0, 0, 14], [0, 0, 1]], boss = { kind: 'pad', name: 'B', plane: 'XY', from: 0, to: 14, profile: box(0, 0, 20, 20), upto: { to: { at } } };
  gives([BLOCK, boss], V + 1600);
  gives([BLOCK, { ...boss, from: -6, to: 0, upto: { from: { at: [[0, 0, -6], [0, 0, 1]] } } }], V + 2400);
  const on = { ...boss, plane: 'frame', frame: [[0, 0, -5], [1, 0, 0], [0, 1, 0]], from: 0, to: 15, upto: { to: { at: [[0, 0, 10], [0, 0, 1]], face: { feature: 'A', face: 'end' } } } };
  gives([BLOCK, on], V + 2000);
  // z = 10 + x / 10 over a square of 20: one more than flat in the middle.
  const n = [-0.1, 0, 1].map(x => x / Math.hypot(0.1, 1)); gives([BLOCK, { ...boss, upto: { to: { at: [[0, 0, 10], n] } } }], V + 400);
});
test('a rib and a slot along a path', () => {
  const path = { plane: 'XY', points: [[0, 0], [50, 0]], edges: [['line']], open: true }, ring = { plane: 'XY', circle: [-30, 0, 30] };
  gives([{ kind: 'rib', name: 'R', plane: 'YZ', profile: { circle: [0, 0, 3] }, path }], PI * 9 * 50, [25, 0, 0]);
  gives([BLOCK, { kind: 'slot', name: 'R', plane: 'YZ', profile: box(10, 4, 14, 12), path: { ...path, points: [[0, 0], [60, 0]] } }], V - 4 * 6 * 60);
  gives([{ kind: 'rib', name: 'R', plane: 'ZX', profile: { circle: [0, 0, 3] }, path: ring }], 2 * PI * 30 * PI * 9, [-30, 0, 0]);
});
test('features that are listed, and the whole solid', () => {
  const pin = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 15, profile: { circle: [10, 10, 2] } }, bore = { kind: 'hole', name: 'H', plane: 'XY', x: 10, y: 10, diameter: 2, depth: null };
  const mid = [[30, 0, 0], [0, 1, 0], [0, 0, 1]], one = V + PI * 20 - PI * 15;
  gives([BLOCK, pin, bore, { kind: 'mirror', name: 'M', plane: 'frame', frame: mid, features: ['P', 'H'] }], 2 * one - V);
  const row = { kind: 'rectpattern', name: 'R', axis: 'X', sense: 1, count: 3, step: 12 };
  gives([BLOCK, pin, bore, { ...row, features: ['P', 'H'] }], 3 * one - 2 * V);
  gives([BLOCK, pin, { ...row, features: ['P'], count2: 2, step2: 15, dir2: [0, 1, 0] }], V + 6 * PI * 20);
  gives([BLOCK, { ...row, count: 2, step: 100, features: [] }], 2 * V);
  gives([BLOCK, pin, { ...row, axis: undefined, sense: undefined, dir: [0.6, 0.8, 0], features: ['P'] }], V + 3 * PI * 20);
  gives([BLOCK, pin, { kind: 'userpattern', name: 'U', plane: 'XY', features: ['P'], points: [[10, 10], [40, 10], [20, 30]] }], V + 3 * PI * 20);
});
test('dress-ups of every kind', () => {
  const edge = [side([0, 0], [60, 0]), { feature: 'A', face: 'end' }];
  gives([BLOCK, { kind: 'chamfer', name: 'C', length: 2, length2: 3, edges: [edge] }], V - 3 * 60);
  gives([BLOCK, { kind: 'chamfer', name: 'C', length: 2, angle: 60, edges: [edge] }], V - 2 * 2 * Math.tan(PI / 3) / 2 * 60);
  gives([BLOCK, { kind: 'thickness', name: 'T', thickness: 2, faces: [side([60, 0], [60, 40])] }], V + 800);
  gives([BLOCK, { kind: 'split', name: 'S', at: [[20, 0, 0], [1, 0, 0]] }], V * 2 / 3); gives([BLOCK, { kind: 'split', name: 'S', at: [[20, 0, 0], [1, 0, 0]], reverse: true }], V / 3);
  const lean = [[], ['reverse']].map(k => built([BLOCK, { kind: 'draft', name: 'D', angle: 5, neutral: [[0, 0, 0], [0, 0, 1]], faces: [side([0, 0], [60, 0])], ...(k.length ? { reverse: true } : {}) }]).v - V).sort((a, b) => a - b), t = Math.tan(PI / 36) * 50 * 60; near(lean[0], -t); near(lean[1], t);
  // A fillet on the edge a chamfer made, and on the wall of a counterbored hole.
  const c = { kind: 'chamfer', name: 'C', length: 2, edges: [edge] }; const r = built([BLOCK, c, { kind: 'fillet', name: 'F', radius: 1, edges: [[{ feature: 'C', between: edge }, edge[1]]] }]); assert.deepEqual(r.errors, []); assert.ok(r.v < V - 120 && r.v > V - 130);
  const h = { kind: 'hole', name: 'H', plane: 'XY', x: 30, y: 20, diameter: 6, depth: 8, counterbore: [12, 3], down: false }; const q = built([BLOCK, h, { kind: 'fillet', name: 'F', radius: 1, edges: [[{ feature: 'H', face: 'seat' }, { feature: 'H', face: 'head' }]] }]); assert.deepEqual(q.errors, []); assert.ok(q.v > V - PI * (9 * 5 + 36 * 3));
});
test('heads of holes', () => {
  const hole = { kind: 'hole', name: 'H', plane: 'XY', x: 30, y: 20, diameter: 6, depth: null };
  gives([BLOCK, { ...hole, counterdrill: [12, 2, 90] }], V - PI * (36 * 2 + (36 + 18 + 9) * 3 / 3 + 9 * 5));
  // Tapered: the diameter is at the bottom and the angle is the whole one, as in CATIA's own section sketch.
  const R = 3 + 6 * Math.tan(PI / 12); gives([BLOCK, { ...hole, depth: 6, taper: 30 }], V - PI * 6 * (R * R + R * 3 + 9) / 3);
});
test('the stored solid says which reading is meant', () => {
  const pin = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 15, profile: { circle: [30, 20, 2] } }, row = { kind: 'rectpattern', name: 'R', features: ['P'], dir: [1, 0, 0], count: 2, step: 12, either: [{ dir: [1, 0, 0] }, { dir: [-1, 0, 0] }, { dir: [0, 1, 0] }, { dir: [0, -1, 0] }] };
  const edge = [side([0, 0], [60, 0]), { feature: 'A', face: 'end' }], cut = { kind: 'chamfer', name: 'C', length: 2, length2: 3, edges: [edge], either: [{}, { flip: true }] }, plan = { name: 'T', operations: [BLOCK, pin, row, cut] };
  assert.equal(readings(plan).length, 8); assert.ok(readings(plan).every(p => p.operations.every(o => !('either' in o))));
  for (const [dir, flip] of [[[0, -1, 0], true], [[1, 0, 0], false], [[-1, 0, 0], true]]) {
    const want = built([BLOCK, pin, { ...row, dir }, { ...cut, ...(flip ? { flip } : {}) }]), r = settle(new Kernel(oc), plan, want.shape);
    assert.equal(r.same, true); assert.deepEqual(r.plan.operations[2].dir, dir); assert.equal(!!r.plan.operations[3].flip, flip);
  }
  // Another solid settles nothing, and without one the first reading stands.
  const other = settle(new Kernel(oc), plan, built([BLOCK]).shape); assert.equal(other.same, false); assert.equal(other.tried, 8);
  const none = settle(new Kernel(oc), plan, null); assert.deepEqual([none.same, none.plan.operations[2].dir], [false, [1, 0, 0]]);
  const many = { name: 'T', operations: [BLOCK, pin, ...[1, 2, 3, 4].map(i => ({ ...row, name: `R${i}` }))] }; assert.equal(readings(many), null); assert.equal(settle(new Kernel(oc), many, null).tried, 1);
});
test('two cuts along one diagonal or the other are two solids', () => {
  const cut = (...at) => built([BLOCK, ...at.map(([x, y], i) => ({ kind: 'pocket', name: `K${i}`, plane: 'XY', from: 0, to: 10, profile: box(x, y, x + 4, y + 4) }))]), one = cut([0, 0], [56, 36]), two = cut([56, 0], [0, 36]);
  near(one.v, two.v); one.cog.forEach((x, i) => near(x, two.cog[i])); assert.equal(same(one.K, one.shape, two.shape), false); assert.equal(same(one.K, one.shape, one.shape), true);
});
test('a small hole in a large plate is not lost in the sums', () => {
  // 101 mm³ of 12,500,000: volume, middle and inertia agree for every direction far within what they may differ.
  const plate = { ...BLOCK, to: 50, profile: box(0, 0, 500, 500) }, bore = { kind: 'hole', name: 'H', plane: 'XY', x: 250, y: 250, diameter: 4, depth: 8 }, ways = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]];
  const row = { kind: 'rectpattern', name: 'R', features: ['H'], dir: ways[0], count: 2, step: 100, either: ways.map(dir => ({ dir })) };
  for (const dir of ways) { const r = settle(new Kernel(oc), { name: 'T', operations: [plate, bore, row] }, built([plate, bore, { ...row, dir }]).shape); assert.equal(r.same, true); assert.deepEqual(r.plan.operations[2].dir, dir); }
  const one = built([plate, bore]), deeper = built([plate, { ...bore, depth: 9 }]); assert.equal(same(one.K, one.shape, deeper.shape), false); assert.equal(same(one.K, one.shape, built([plate]).shape), false);
  // The same solid whose faces are divided in another way is the same.
  const half = built([{ ...plate, profile: box(0, 0, 250, 500) }, { ...plate, name: 'B', profile: box(250, 0, 500, 500) }, bore]); assert.equal(same(half.K, half.shape, one.shape), true);
  const arcs = { points: [[40, 50], [60, 50]], edges: [['arc', 50, 40], ['arc', 50, 60]] }, cut = { kind: 'pocket', name: 'K', plane: 'XY', from: 0, to: 50 }, a = built([plate, { ...cut, profile: arcs }]), b = built([plate, { ...cut, profile: { circle: [50, 50, 10] } }]); assert.equal(same(a.K, a.shape, b.shape), true);
});
test('a limit at a face that became part of another goes to its place', () => {
  const next = { ...BLOCK, name: 'B', profile: box(60, 0, 80, 40) }, on = (feature, more = {}) => ({ kind: 'pad', name: 'D', plane: 'XY', from: 0, to: 10, profile: box(20, 40, 30, 50), upto: { to: { at: [[0, 0, 10], [0, 0, 1]], face: { feature, face: 'end' } } }, ...more });
  // One that became part of another keeps its name. One that is covered is gone.
  for (const f of ['A', 'B']) gives([BLOCK, next, on(f)], 32000 + 1000);
  const ops = [BLOCK, { ...BLOCK, name: 'B', from: 10, to: 20 }, on('A')], r = settle(new Kernel(oc), { name: 'T', operations: ops }, null, loose); assert.equal(built(ops).errors.length, 1); assert.deepEqual(r.errors, {}); near(new Kernel(oc).volume(r.shape), 2 * V + 1000);
});
test('the inner wall of a tube is not its outer one', () => {
  const tube = { kind: 'pad', name: 'T', plane: 'XY', from: 0, to: 20, profile: { circle: [0, 0, 20] }, inner: [{ circle: [0, 0, 10] }] }, V = PI * 300 * 20;
  // A chamfer of 1: a ring of half a square, its middle a third from the edge.
  for (const [r, mid] of [[20, 20 - 1 / 3], [10, 10 + 1 / 3]]) gives([tube, { kind: 'chamfer', name: 'C', length: 1, edges: [[{ feature: 'T', face: 'end' }, { feature: 'T', face: 'side', circle: [0, 0, r] }]] }], V - 2 * PI * mid / 2);
});
test('a thread in a hole begins at the face that limits it', () => {
  const hole = { kind: 'hole', name: 'H', plane: 'XY', x: 30, y: 20, diameter: 6, depth: null }, cut = face => built([BLOCK, hole, { kind: 'thread', name: 'G', face: { feature: 'H', face: 'wall' }, limit: { feature: 'A', face }, diameter: 7, pitch: 1, depth: 4 }]);
  for (const [face, z] of [['end', 10], ['start', 0]]) { const r = cut(face); assert.deepEqual(r.errors, []); near(r.state.threads[0].o[2], z); }
});
test('ribs along a path that bends, with an outline beside it, at a slant and in its middle', () => {
  const rib = { kind: 'rib', name: 'R', plane: 'YZ', profile: box(-1, -2, 1, 2) }, line = (...points) => ({ plane: 'XY', points, edges: points.slice(1).map(() => ['line']), open: true }), s = Math.SQRT1_2 * 30, c = Math.cos(PI / 6);
  const quarter = { ...line([0, 0], [30, 30]), edges: [['arc', s, 30 - s]] }, turned = { ...rib, plane: 'frame', frame: [[0, 0, 0], [-0.5, c, 0], [0, 0, 1]] };
  gives([{ ...rib, path: line([-20, 0], [30, 0]) }], 400, [5, 0, 0]); gives([{ ...rib, profile: box(4, 0, 6, 4), path: line([0, 0], [30, 0], [30, 20]) }], 8 * (25 + 15));
  gives([{ ...rib, path: quarter }], 8 * PI / 2 * 30); gives([{ ...rib, profile: box(4, 0, 6, 4), path: quarter }], 8 * PI / 2 * 25);
  gives([{ ...turned, path: line([0, 0], [30, 0]) }], 8 * c * 30, [15, 0, 0]);
});
test('a broken solid is an error of the feature that broke it', () => {
  const K = new Kernel(oc), good = K.build({ features: toFeatures({ name: 'T', operations: [BLOCK] }), parameters: [] }).state;
  assert.equal(K.sound(good.body), true); const bad = { shape: good.body.shape, names: good.body.names, sound: false }, f = { id: 'x', type: 'fillet' };
  assert.equal(K.broke(f, good, { ...good, body: bad }), true); assert.equal(K.broke(f, good, good), false);
  // It was broken before, or the tool itself touches itself.
  assert.equal(K.broke(f, { ...good, body: bad }, { ...good, body: { ...bad } }), false); assert.equal(K.broke(f, good, { ...good, body: bad, tools: { x: { tools: [bad] } } }), false);
  const edge = [side([0, 0], [60, 0]), { feature: 'A', face: 'end' }]; gives([BLOCK, { kind: 'fillet', name: 'F', radius: 2, edges: [edge] }], V - (4 - PI) * 60);
});
test('without a stored solid the displayed mesh decides', () => {
  const shown = r => { const m = r.K.mesh(r.state.body), points = [], at = new Map(), ids = []; for (let i = 0; i < m.positions.length; i += 3) { const p = [...m.positions.slice(i, i + 3)], k = p.map(x => x.toFixed(4)).join(); if (!at.has(k)) { at.set(k, points.length); points.push(p); } ids.push(at.get(k)); } const triangles = []; for (let i = 0; i < m.indices.length; i += 3) triangles.push([...m.indices.slice(i, i + 3)].map(j => ids[j])); return { points, triangles, closed: true }; };
  const cut = { kind: 'chamfer', name: 'C', length: 2, length2: 3, edges: [[side([0, 0], [60, 0]), { feature: 'A', face: 'end' }]], either: [{}, { flip: true }] }, plan = { name: 'T', operations: [BLOCK, cut] };
  for (const flip of [false, true]) { const r = settle(new Kernel(oc), plan, null, undefined, 1, shown(built([BLOCK, { ...cut, either: undefined, ...(flip ? { flip } : {}) }]))); assert.deepEqual([r.same, r.by, r.judged, !!r.plan.operations[1].flip], [true, 'mesh', true, flip]); }
  const other = settle(new Kernel(oc), plan, null, undefined, 1, shown(built([BLOCK]))); assert.deepEqual([other.same, other.judged], [false, true]);
  // No mesh, or one of nothing, says nothing.
  for (const mesh of [null, { points: [], triangles: [] }]) { const r = settle(new Kernel(oc), plan, null, undefined, 1, mesh); assert.deepEqual([r.same, r.judged, r.tried], [false, false, 2]); }
});
test('a cut to the last or next face that meets nothing ahead goes the other way', () => {
  const stored = ops => { const r = built(ops); assert.deepEqual(r.errors, []); return [r.K, r.shape]; }, cut = { kind: 'pocket', name: 'B', plane: 'XY', through: true, profile: { circle: [20, 20, 5] } }, bore = { kind: 'hole', name: 'H', x: 20, y: 20, diameter: 10, depth: null, plane: 'XY' };
  const want = built([BLOCK, { ...cut, from: 0, to: 1e4 }]).v; near(want, V - 250 * PI);
  // The sketch lies on the floor of the block. Down from there is nothing.
  for (const op of [{ ...cut, from: -1e4, to: 0 }, { ...cut, from: -1e4, to: 0, next: 'from' }, { ...bore, plane: 'frame', frame: [[0, 0, 0], [0, 1, 0], [1, 0, 0]] }]) {
    const [K, shape] = stored([BLOCK, { ...cut, from: 0, to: 1e4 }]), plan = { name: 'T', operations: [BLOCK, op] };
    for (const solid of [shape, null]) { const r = settle(K, plan, solid, loose); assert.deepEqual(r.errors, {}, JSON.stringify(op)); near(K.volume(r.shape), want); if (solid) assert.equal(r.same, true); assert.equal(r.features.at(-1).reverse, !toFeatures(plan).at(-1).reverse); }
  }
  // One that cuts something stays as it is, and so does one that meets nothing either way.
  const [K, shape] = stored([BLOCK, { ...cut, from: 0, to: 1e4 }]);
  for (const op of [{ ...cut, plane: 'frame', frame: [[0, 0, 5], [1, 0, 0], [0, 1, 0]], from: -1e4, to: 0 }, { ...cut, profile: { circle: [200, 0, 5] }, from: -1e4, to: 0 }]) { const plan = { name: 'T', operations: [BLOCK, op] }, r = settle(K, plan, shape, loose); assert.equal(r.same, false); assert.equal(r.features.at(-1).reverse, toFeatures(plan).at(-1).reverse); }
});
test('a piece ahead that does not close the outline is no wall, where the stored solid says so', () => {
  // A public design: four circles on a plate that lies behind the sketch. In front of two of them stands a part of a rib. CATIA bores the plate four times.
  const plate = { ...BLOCK, from: -8, to: 0 }, rib = to => ({ kind: 'pad', name: 'R', plane: 'XY', from: 0, to: 3, profile: box(0, 20, to, 40) }), spots = [[10, 10], [30, 10], [10, 30], [30, 30]];
  const cut = way => spots.map(([x, y], i) => ({ kind: 'pocket', name: i ? `B_${i + 1}` : 'B', plane: 'XY', through: true, profile: { circle: [x, y, 2.5] }, ...(way ? { from: 0, to: 1e4, next: 'to' } : { from: -1e4, to: 0, next: 'from' }) }));
  // Two circles meet nothing in front, two a rib that ends within them.
  const half = [plate, { ...rib(30), profile: box(8, 20, 30, 40) }], want = built([...half, ...spots.map(([x, y], i) => ({ kind: 'pocket', name: `C${i}`, plane: 'XY', from: -8, to: 0, profile: { circle: [x, y, 2.5] } }))]);
  const r = settle(want.K, { name: 'T', operations: [...half, ...cut(true)] }, want.shape, loose); assert.equal(r.same, true); near(want.K.volume(r.shape), want.v);
  // Where the rib covers two of the circles, those would have a wall of their own. The profile turns as a whole all the same, 94,214 mm³ of Corpus.
  const over = [plate, rib(40)], turnedAll = built([...over, ...spots.map(([x, y], i) => ({ kind: 'pocket', name: `C${i}`, plane: 'XY', from: -8, to: 0, profile: { circle: [x, y, 2.5] } }))]);
  const w = settle(turnedAll.K, { name: 'T', operations: [...over, ...cut(true)] }, turnedAll.shape, loose); assert.equal(w.same, true); assert.equal(new Set(w.features.filter(f => f.type === 'pocket').map(f => f.reverse)).size, 1);
  // Circles that are features of their own are decided one by one.
  const walled = [plate, rib(40)], mixed = built([...walled, ...spots.map(([x, y], i) => ({ kind: 'pocket', name: `C${i}`, plane: 'XY', ...(i < 2 ? { from: -8, to: 0 } : { from: 0, to: 3 }), profile: { circle: [x, y, 2.5] } }))]);
  const q = settle(mixed.K, { name: 'T', operations: [...walled, ...cut(true).map((o, i) => ({ ...o, name: `Q${'abcd'[i]}` }))] }, mixed.shape, loose); assert.equal(q.same, true); near(mixed.K.volume(q.shape), mixed.v);
  // Without a stored solid nothing bears a piece out as no wall, and on its own it is cut as before. One profile turns by its circles that meet nothing.
  const alone = cut(true).map((o, i) => ({ ...o, name: `Q${'abcd'[i]}` })), free = ops => want.K.volume(settle(want.K, { name: 'T', operations: [...half, ...ops] }, null, loose).shape);
  assert.ok(Math.abs(free(alone) - want.v) > 1); near(free(cut(true)), want.v);
});
