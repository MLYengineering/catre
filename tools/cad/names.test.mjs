// node --test tools/cad/names.test.mjs
// How faces and edges of a part that was read are found again: by all names they have, by every piece, by the place they lay at.
// Volumes are worked out by hand.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';

const { toFeatures } = await lib('plan'), { settle } = await lib('settle'), PI = Math.PI;
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e * Math.max(1, Math.abs(b)), `${a} against ${b}`);
const box = (x0, y0, x1, y1) => ({ points: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], edges: [['line'], ['line'], ['line'], ['line']] });
const BLOCK = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: box(0, 0, 60, 40) }, V = 24000;
const side = (a, b, feature = 'A') => ({ feature, face: 'side', at: [a, b] }), cap = (feature, face = 'end') => ({ feature, face });
const fillet = (edges, radius = 2, name = 'F') => ({ kind: 'fillet', name, radius, edges }), chamfer = (edges, length = 2, more = {}) => ({ kind: 'chamfer', name: 'C', length, edges, ...more });
const S = [side([0, 0], [60, 0]), side([60, 0], [60, 40]), side([60, 40], [0, 40]), side([0, 40], [0, 0])], q = r => (1 - PI / 4) * r * r;
const built = (ops, places) => { const K = new Kernel(oc), { state, errors } = K.build({ features: toFeatures({ name: 'T', operations: ops, ...(places ? { places } : {}) }), parameters: [] }); return { K, state, shape: state.body.shape, errors: Object.values(errors), v: K.volume(state.body.shape) }; };
const gives = (ops, v, places) => { const r = built(ops, places); assert.deepEqual(r.errors, []); near(r.v, v); return r; };
const fails = (why, ops, v, places) => { const r = built(ops, places); assert.match(r.errors.join('; '), why); near(r.v, v); };
const slot = { kind: 'pocket', name: 'K', plane: 'XY', from: 4, to: 10, profile: box(25, -1, 35, 41) }, bore = { kind: 'pocket', name: 'K', plane: 'XY', from: 0, to: 10, profile: { circle: [30, 20, 5] } };

test('a name stands for every piece of what was divided', () => {
  gives([BLOCK, slot, fillet([[S[0], cap('A')]])], V - 10 * 40 * 6 - q(2) * 50);
  // The top in two plates of 25 x 40, each 2 lower at its rim: a prismatoid.
  const ring = 2 * (25 * 40 * 2 - 2 / 6 * (25 * 40 + 4 * 23 * 38 + 21 * 36)); gives([BLOCK, slot, chamfer([[cap('A')]])], V - 2400 - ring);
});
test('one piece of several is told by its place', () => {
  const piece = { one: true, on: [[[0, 0, 10], [10, 0, 10], [25, 0, 10]]] }, cut = fillet([[S[0], cap('A')]]);
  gives([BLOCK, slot, cut], V - 2400 - q(2) * 25, { F: [piece] });
  fails(/only one piece of an edge is meant/, [BLOCK, slot, cut], V - 2400, { F: [{ one: true }] });
  gives([BLOCK, cut], V - q(2) * 60, { F: [{ one: true }] });
});
test('faces that became one keep all their names', () => {
  const B = { kind: 'pad', name: 'B', plane: 'XY', from: 0, to: 10, profile: box(60, 10, 80, 40) }, edge = [cap('B'), side([60, 10], [80, 10], 'B')];
  gives([BLOCK, B, fillet([edge])], V + 6000 - q(2) * 20);
  const r = built([BLOCK, B, chamfer([edge]), fillet([[{ feature: 'C', between: edge }, cap('B')]], .5)]); assert.deepEqual(r.errors, []); assert.ok(r.v < V + 6000 - 40 && r.v > V + 6000 - 41);
  const tall = { kind: 'pad', name: 'B', plane: 'XY', from: 10, to: 30, profile: box(0, 0, 20, 40) };
  gives([BLOCK, tall, fillet([[side([0, 40], [0, 0], 'B'), side([0, 0], [20, 0], 'B')]], 3)], V + 16000 - q(3) * 30);
});
test('an edge without a name is found by its place, and no other one is', () => {
  const copy = [BLOCK, { kind: 'mirror', name: 'M', plane: 'YZ' }], at = on => ({ F: [{ on }] });
  gives([...copy, fillet([[]])], 2 * V - q(2) * 40, at([[[-60, 0, 10], [-60, 20, 10], [-60, 40, 10]]]));
  // CATIA keeps a circle as two halves, here it is one edge.
  gives([BLOCK, bore, { ...chamfer([[]], 1), name: 'F' }], V - 250 * PI - .5 * 2 * PI * (5 + 1 / 3), at([[[35, 20, 10], [30, 25, 10], [25, 20, 10]], [[25, 20, 10], [30, 15, 10], [35, 20, 10]]]));
  for (const on of [[[[1, 0, 10], [1, 20, 10], [1, 40, 10]]], [[[0, 0, 10], [30, 3, 10], [60, 0, 10]]], [[[0, 0, 0], [0, 0, 5], [0, 0, 12]]]]) fails(/no longer there/, [BLOCK, fillet([[]])], V, at(on));
});
test('a face without a name is found by its place', () => {
  const wall = kind => ({ T: [{ on: [{ kind, points: [[-60, 0, 0], [-60, 40, 0], [-60, 40, 10]] }] }] }), ops = [BLOCK, { kind: 'mirror', name: 'M', plane: 'YZ' }, { kind: 'thickness', name: 'T', thickness: 2, faces: [{}] }];
  gives(ops, 2 * V + 800, wall('plane')); fails(/no longer there/, ops, 2 * V, wall('cylinder'));
  // Points on a corner that two faces share do not tell one of them.
  fails(/no longer there/, [BLOCK, { kind: 'thickness', name: 'T', thickness: 2, faces: [{}] }], V, { T: [{ on: [{ kind: 'plane', points: [[0, 0, 0], [0, 0, 10]] }] }] });
});
test('copies in a list keep the names of what they copy', () => {
  const pin = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 15, profile: { circle: [10, 10, 3] } }, row = { kind: 'rectpattern', name: 'R', axis: 'X', sense: 1, count: 3, step: 15, features: ['P'] };
  const rim = [{ ...cap('P'), copy: ['R', 2] }, { feature: 'P', face: 'side', copy: ['R', 2] }], r = gives([BLOCK, pin, row, chamfer([rim], 1)], V + 3 * 45 * PI - .5 * 2 * PI * (3 - 1 / 3));
  near(r.K.props(r.shape).box[1][2], 15); fails(/no longer there/, [BLOCK, pin, { ...row, count2: 2, step2: 15, dir2: [0, 1, 0] }, chamfer([rim], 1)], V + 6 * 45 * PI);
});
test('an arc and the line between its ends are two sides', () => {
  const half = { ...BLOCK, profile: { points: [[0, -10], [0, 10]], edges: [['line'], ['arc', -10, 0]] } }, edge = via => [cap('A'), { ...side([0, 10], [0, -10]), via }], v = 50 * PI * 10;
  // Along the line a wedge that the round wall clips, along the arc half a turn of a triangle whose middle is 1/3 from the wall.
  const wedge = 2 * (.5 * Math.sqrt(99) + 50 * Math.asin(.1) - (1000 - 99 ** 1.5) / 3);
  gives([half, chamfer([edge([0, 0])], 1)], v - wedge); gives([half, chamfer([edge([-10, 0])], 1)], v - .5 * PI * (10 - 1 / 3));
});
test('the two ends of a partial turn', () => {
  // A quarter of a tube of 5 and 25, 40 high, from 30 degrees before its sketch. The round edge at 20 high of its end stands on a straight line.
  const tube = { kind: 'shaft', name: 'A', plane: 'YZ', axis: 'V', angles: [60, 30], profile: box(5, 0, 25, 40) }, v = PI * 600 * 40 / 4, wall = side([25, 40], [5, 40]), ends = ['end', 'start'].map(w => built([tube, chamfer([[cap('A', w), wall]])]));
  for (const r of ends) { assert.deepEqual(r.errors, []); near(r.v, v - 2 * 20, 2e-4); }
  assert.ok(Math.hypot(...ends[0].K.props(ends[0].shape).cog.map((x, i) => x - ends[1].K.props(ends[1].shape).cog[i])) > 1e-3);
  // Turned the other way, the end is where the start was. The stored solid says which.
  const want = built([{ ...tube, angles: [30, 60] }, chamfer([[cap('A', 'start'), wall]])]), r = settle(new Kernel(oc), { name: 'T', operations: [{ ...tube, either: [{}, { angles: [30, 60], swapped: true }] }, chamfer([[cap('A'), wall]])] }, want.shape);
  assert.equal(r.same, true);
});
test('a saved document calls every face of a turn to both sides its end', () => {
  // The round wall, picked before the two ends had names of their own. It is found by its place, not taken for the flat end.
  const tube = { kind: 'shaft', name: 'A', plane: 'YZ', axis: 'V', angles: [60, 30], profile: box(5, 0, 25, 40) }, features = toFeatures({ name: 'T', operations: [tube] }), id = features.at(-1).id, K = new Kernel(oc);
  const first = K.build({ features, parameters: [] }).state.body, wall = K.topology(first).faceInfo.find(f => f.kind === 'cylinder' && f.r > 20);
  features.push({ id: 'd', type: 'draft', name: 'D', faces: [{ k: 'face', f: `${id}:end`, at: wall.at, kind: 'cylinder' }], neutral: 'XY', angle: 2 });
  const { state, errors } = K.build({ features, parameters: [] }); assert.deepEqual(errors, {}); assert.equal(state.seen.d.faces[0].kind, 'cylinder');
});
test('a round on a sharp edge takes more than one on a square edge', () => {
  // A wedge of 4 degrees. The round takes r * r * (tan(a / 2) - a / 2) of its section, a = 176 degrees.
  const a = 176 * PI / 180, h = 100 * Math.tan(PI - a), wedge = { ...BLOCK, to: 200, profile: { points: [[0, 0], [100, 0], [100, h]], edges: [['line'], ['line'], ['line']] } };
  for (const r of [.3, 3]) gives([wedge, fillet([[side([0, 0], [100, 0]), side([0, 0], [100, h])]], r)], 200 * (50 * h - r * r * (Math.tan(a / 2) - a / 2)));
});
test('two rounds that meet in one line', () => {
  const bar = { ...BLOCK, profile: box(0, 0, 60, 10) }, both = [[cap('A'), side([0, 0], [60, 0])], [cap('A'), side([60, 10], [0, 10])]];
  gives([bar, fillet(both, 5)], 6000 - 2 * q(5) * 60); const r = built([bar, chamfer(both, 5)]); assert.deepEqual(r.errors, []); near(r.v, 4500, 5e-6); fails(/radius does not fit/, [bar, fillet(both, 5.1)], 6000);
});
test('a chamfer of two lengths has the first on the face its edges share', () => {
  const rim = S.map(s => [cap('A'), s]), v = (a, b) => V - (60 * 40 * b - b / 6 * (60 * 40 + 4 * (60 - a) * (40 - a) + (60 - 2 * a) * (40 - 2 * a)));
  const one = built([BLOCK, chamfer(rim, 2, { length2: 3 })]), two = built([BLOCK, chamfer(rim, 2, { length2: 3, flip: true })]); near(one.v, v(2, 3)); near(two.v, v(3, 2));
});
test('a thread starts at the face that limits it', () => {
  const rod = { kind: 'shaft', name: 'A', plane: 'YZ', axis: 'V', angles: [360, 0], profile: box(5, 0, 20, 40) }, thread = { kind: 'thread', name: 'T', face: side([20, 0], [20, 40]), depth: 10, pitch: 1 };
  const at = (limit, more) => built([rod, { ...thread, limit, ...more }]).state.threads[0]; const top = at(side([5, 40], [20, 40]), { left: true }), low = at(side([5, 0], [20, 0]));
  assert.deepEqual([top.o[2], top.left, low.o[2], low.left], [40, true, 0, false]);
  // A bore through the block has no face at its ends but those of the block.
  for (const [plane, axis] of [['XY', 2], ['YZ', 0]]) for (const [face, z] of [['end', 10], ['start', 0]]) {
    const { errors, state } = built([{ ...BLOCK, plane }, { ...bore, plane }, { ...thread, depth: 6, face: cap('K', 'side'), limit: cap('K', face) }]); assert.deepEqual(errors, []); assert.equal(state.threads[0].o[axis], z);
  }
});
test('a ring about a flat face: the stored solid says through which point', () => {
  const pin = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 15, profile: { circle: [40, 20, 2] } }, ring = { kind: 'circpattern', name: 'R', features: ['P'], count: 4, line: [[0, 0, 0], [0, 0, 1]] };
  const plan = { name: 'T', operations: [BLOCK, pin, { ...ring, either: [{}, { line: [[30, 20, 0], [0, 0, 1]] }] }] }, want = built([BLOCK, pin, { ...ring, line: [[30, 20, 7], [0, 0, -1]] }]); near(want.v, V + 4 * 4 * PI * 5);
  const r = settle(new Kernel(oc), plan, want.shape); assert.deepEqual([r.same, r.plan.operations[2].line[0]], [true, [30, 20, 0]]);
});
test('a hole that may stand in two places', () => {
  const hole = { kind: 'hole', name: 'H', x: 12, y: 7, diameter: 4, depth: 6 }, frame = [[0, 0, 10], [1, 0, 0], [0, -1, 0]], plan = { name: 'T', operations: [BLOCK, { ...hole, either: [{}, { x: 20, y: -5, plane: 'frame', frame, on: null, down: null }] }] };
  const want = built([BLOCK, { ...hole, x: 20, y: -5, plane: 'frame', frame }]); near(want.v, V - 24 * PI); const r = settle(new Kernel(oc), plan, want.shape); assert.deepEqual([r.same, r.plan.operations[1].x], [true, 20]);
  const left = built([BLOCK, { ...hole, thread: { diameter: 5, pitch: .8, depth: 4, left: true } }]); assert.equal(left.state.threads[0].left, true);
});
test('where names lead to another solid, the places decide', () => {
  // The names find both pieces. The solid has one of them rounded.
  const cut = fillet([[S[0], cap('A')]]), places = { F: [{ on: [[[35, 0, 10], [45, 0, 10], [60, 0, 10]]] }] }, want = built([BLOCK, slot, cut], { F: [{ one: true, ...places.F[0] }] });
  const r = settle(new Kernel(oc), { name: 'T', operations: [BLOCK, slot, cut], places }, want.shape); assert.equal(r.same, true); near(r.K?.volume?.(r.shape) ?? want.v, V - 2400 - q(2) * 25);
  assert.equal(settle(new Kernel(oc), { name: 'T', operations: [BLOCK, slot, cut] }, want.shape).same, false);
});
