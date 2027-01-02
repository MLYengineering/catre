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
test('one piece of several is told by the faces it ends at', () => {
  const wall = x => side([x, -1], [x, 41], 'K'), ends = (a, b, more = {}) => ({ F: [{ one: true, bounds: { ends: [a, b], ...more } }] }), cut = fillet([[S[0], cap('A')]]), x = r => r.K.props(r.shape).cog[0];
  const left = gives([BLOCK, slot, cut], V - 2400 - q(2) * 25, ends([S[3]], [wall(25)])), right = gives([BLOCK, slot, cut], V - 2400 - q(2) * 25, ends([wall(35)], [S[1]])); assert.ok(x(left) > 30 && x(right) < 30);
  // A face that is not here tells nothing, and what fits no piece leaves it open.
  assert.ok(x(gives([BLOCK, slot, cut], V - 2400 - q(2) * 25, ends([S[3]], [cap('gone')].slice(1)))) > 30); fails(/only one piece of an edge is meant/, [BLOCK, slot, cut], V - 2400, ends([S[2]], [S[2]]));
  // Both halves of a circle run between the same two walls. Which comes first, seen along the edge with one face on its left, tells them apart.
  const deep = { ...slot, profile: box(26, -1, 34, 41) }, round = { ...bore, name: 'B' }, rim = fillet([[{ feature: 'B', face: 'side' }, cap('K', 'start')]], 1), w = [26, 34].map(v => [side([v, -1], [v, 41], 'K')]);
  const y = (a, b, n) => { const r = built([BLOCK, deep, round, rim], ends(w[a], w[b], n === undefined ? {} : { left: n })); return r.errors.length ? r.errors[0] : Math.sign(r.K.props(r.shape).cog[1] - 20); };
  assert.deepEqual([y(0, 1, 0), y(1, 0, 0), y(0, 1, 1), y(1, 0, 1)], [-1, 1, 1, -1]); assert.match(y(0, 1), /only one piece of an edge/);
});
test('one piece of a face is told by the faces beside it', () => {
  const thick = { kind: 'thickness', name: 'F', thickness: 1, faces: [cap('A')] }, beside = (...list) => ({ F: [{ one: true, bounds: { beside: [list] } }] });
  const r = gives([BLOCK, slot, thick], V - 2400 + 25 * 40, beside(S[0], S[3])); assert.ok(r.K.props(r.shape).cog[0] < 30); fails(/only one piece of a face is meant/, [BLOCK, slot, thick], V - 2400, beside(S[0], S[2]));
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
test('the image of a face in a mirrored body, and the image of an image', () => {
  const M = { kind: 'mirror', name: 'M', plane: 'YZ' }, N = { kind: 'mirror', name: 'N', plane: 'ZX' }, pin = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 15, profile: { circle: [30, 20, 3] } };
  const top = { ...cap('A'), also: [{ ...cap('A'), copy: ['M', 1] }] }, far = { ...side([60, 0], [60, 40]), copy: ['M', 1] }, r = gives([BLOCK, M, fillet([[top, far]])], 2 * V - q(2) * 40);
  near(r.K.props(r.shape).cog[0], q(2) * 40 * 60 / (2 * V), 2e-2);
  const rim = (...copy) => [[{ ...cap('P'), copy }, { feature: 'P', face: 'side', copy }]], all = 4 * (V + 45 * PI) - .5 * 2 * PI * (3 - 1 / 3), at = (x, y, ...copy) => { const r = gives([BLOCK, pin, M, N, chamfer(rim(...copy), 1)], all), c = r.K.props(r.shape).cog; assert.ok(c[0] * x < 0 && c[1] * y < 0, `${c}`); };
  at(-1, 1, 'M', 1); at(1, -1, 'N', 1); at(-1, -1, 'N', 1, 'M', 1);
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

// ------------------------------------------------------------ places and what stands between the pick and the operation
const RIM = [[0, 0, 10], [30, 0, 10], [60, 0, 10]], at = (after, on = [RIM]) => ({ F: [{ on, ...(after ? { after } : {}) }] }), round = fillet([[]]);
const shift = by => ({ kind: 'translate', name: 'T', by }), cog = r => r.K.props(r.shape).cog;
test('what moved the solid since takes a place along', () => {
  // The same edge of 60 in five positions, and twice as long. Picked behind the move it lies where it was picked.
  const moves = [[shift([100, 0, 7]), p => [p[0] + 100, p[1], p[2] + 7], 1], [{ kind: 'rotate', name: 'T', line: [[10, 0, 0], [0, 0, 2]], angle: 90 }, ([x, y, z]) => [10 - y, x - 10, z], 1],
    [{ kind: 'symmetry', name: 'T', at: [[-5, 0, 0], [3, 0, 0]] }, ([x, y, z]) => [-10 - x, y, z], 1], [{ kind: 'scaling', name: 'T', about: [10, 0, 0], ratio: 2 }, ([x, y, z]) => [2 * x - 10, 2 * y, 2 * z], 2]];
  for (const [move, to, k] of moves) {
    const v = k ** 3 * V - q(2) * 60 * k; gives([BLOCK, move, round], v, at('A')); gives([BLOCK, move, round], v, at('T', [RIM.map(to)])); gives([BLOCK, move, round], v, at(null, [RIM.map(to)]));
    fails(/no longer there/, [BLOCK, move, round], k ** 3 * V, at(null));
    // A move that is switched off takes nothing along.
    gives([BLOCK, { ...move, off: true }, round], V - q(2) * 60, at('A'));
  }
  // Two in a row, and a name that goes with the solid.
  gives([BLOCK, moves[1][0], { ...moves[0][0], name: 'U' }, round], V - q(2) * 60, at('A')); gives([BLOCK, moves[1][0], fillet([[S[0], cap('A')]])], V - q(2) * 60);
  // One that shifts by the length of the block leads the old place to another edge. The round has to go with the solid, to x = -61 to -2.
  const two = [{ ...BLOCK, profile: box(0, 0, 120, 40) }, { kind: 'pocket', name: 'K', plane: 'XY', from: 4, to: 10, profile: box(59, -1, 61, 41) }, shift([-61, 0, 0])], left = [[0, 0, 10], [29.5, 0, 10], [59, 0, 10]];
  const r = gives([...two, round], 48000 - 480 - q(2) * 59, at('K', [left])), bare = built(two); assert.ok(cog(r)[0] > cog(bare)[0]);
});
test('either way of a move: the places follow the reading', () => {
  const plan = { name: 'T', operations: [BLOCK, { ...shift([0, 0, 25]), either: [{}, { by: [0, 0, -25] }] }, round], places: at('A') }, want = built([BLOCK, shift([0, 0, -25]), fillet([[S[0], cap('A')]])]);
  const r = settle(new Kernel(oc), plan, want.shape); assert.deepEqual([r.same, r.plan.operations[1].by[2]], [true, -25]); near(want.v, V - q(2) * 60);
});
test('a place lies in the body whose solid it was picked on', () => {
  const body = name => ({ kind: 'body', name }), C = { ...BLOCK, name: 'C', profile: box(0, 0, 60, 40), from: 20, to: 30 }, rim = [RIM.map(([x, y]) => [x, y, 30])], add = (name, of, more = {}) => ({ kind: 'add', name, body: of, ...more });
  // Moved in its own body, then added, then moved with all.
  const ops = [BLOCK, body('B'), C, { ...shift([0, 0, 5]), name: 'T1' }, add('J', 'B'), { ...shift([0, 9, 0]), name: 'T2' }, round]; gives(ops, 2 * V - q(2) * 60, at('C', rim));
  // What moved the other body is nothing to it, and what was switched off led nowhere.
  gives([BLOCK, body('B'), C, { ...shift([0, 0, 5]), name: 'T1' }, add('J', 'B'), round], 2 * V - q(2) * 60, at('A'));
  fails(/no longer there/, [BLOCK, body('B'), C, add('J', 'B', { off: true }), round], V, at('C', rim));
  // In a body inside a further one.
  const deep = [BLOCK, body('B'), { ...C, name: 'D', from: 40, to: 50 }, body('E'), C, add('I', 'E', { into: 'B' }), { ...shift([0, 0, 1]), name: 'T1' }, add('J', 'B'), round]; gives(deep, 3 * V - q(2) * 60, at('C', rim));
  // The result of a later feature of the same body does, unless the solid was moved there first.
  gives([BLOCK, round, slot], V - q(2) * 60 - (10 * 40 * 6 - q(2) * 10), at('K')); fails(/no longer there/, [BLOCK, round, shift([0, 0, 1])], V, at('T')); fails(/no longer there/, [BLOCK, round], V, at('gone'));
});
test('places on a solid without features', () => {
  const r = built([BLOCK]), solid = { kind: 'solid', name: 'I', brep: r.K.brep(r.shape), tags: [11, 12, 13, 14, 15, 16] }, stored = tag => ({ feature: 'I', face: 'stored', tag });
  const sides = r.K.topology({ shape: r.shape, names: solid.tags }), k = sides.edgeInfo.findIndex(e => e.kind === 'line' && Math.hypot(...e.at.map((x, i) => x - RIM[1][i])) < 1e-9), pair = sides.sides[k].map(i => stored(solid.tags[i]));
  gives([solid, fillet([pair])], V - q(2) * 60); gives([solid, round], V - q(2) * 60, at('I')); gives([solid, shift([3, 4, 5]), round], V - q(2) * 60, at('I')); gives([solid, shift([3, 4, 5]), fillet([pair])], V - q(2) * 60);
  // Divided by a slot, the two faces have two edges, and the place says which.
  gives([solid, slot, fillet([pair])], V - 2400 - q(2) * 50); gives([solid, slot, fillet([pair])], V - 2400 - q(2) * 25, { F: [{ one: true, on: [[[0, 0, 10], [12.5, 0, 10], [25, 0, 10]]] }] });
});
test('one piece that is not told by its places is not guessed', () => {
  const both = [[[0, 0, 10], [12.5, 0, 10], [25, 0, 10]], [[35, 0, 10], [47.5, 0, 10], [60, 0, 10]]], F = on => ({ F: [{ one: true, on }] });
  fails(/only one piece of an edge is meant/, [BLOCK, slot, fillet([[S[0], cap('A')]])], V - 2400, F(both)); gives([BLOCK, slot, fillet([[S[0], cap('A')]])], V - 2400 - q(2) * 50, { F: [{ on: both }] });
  // Two halves of a circle are one edge here.
  gives([BLOCK, bore, { ...chamfer([[cap('A'), { ...cap('K', 'side') }]], 1), name: 'F' }], V - 250 * PI - .5 * 2 * PI * (5 + 1 / 3), F([[[35, 20, 10], [30, 25, 10], [25, 20, 10]], [[25, 20, 10], [30, 15, 10], [35, 20, 10]]]));
});
test('the wall of a thin pad has no name and is found by its place', () => {
  const thin = { ...BLOCK, thin: [2, 0] }, v = (60 * 40 - 56 * 36) * 10; gives([thin], v);
  gives([thin, { kind: 'thickness', name: 'F', thickness: 3, faces: [{}] }], v + 56 * 10 * 3, { F: [{ on: [{ kind: 'plane', points: [[2, 2, 0], [58, 2, 10], [2, 2, 10]] }] }] });
});
test('the end of a thin wall that is turned in part', () => {
  // A quarter of a frame of 2 about a box from 5 to 25, and a plate of 3 on its flat end.
  const tube = { kind: 'shaft', name: 'A', plane: 'YZ', axis: 'V', angles: [60, 30], profile: box(5, 0, 25, 40), thin: [2, 0] }, v = PI / 4 * (600 * 40 - (23 ** 2 - 7 ** 2) * 36);
  for (const end of ['start', 'end']) gives([tube, { kind: 'thickness', name: 'F', thickness: 3, faces: [cap('A', end)] }], v + 3 * (20 * 40 - 16 * 36));
});
test('the ends of several outlines behind a move', () => {
  const B = { ...BLOCK, name: 'A_2', profile: box(100, 0, 120, 40), to: 30 }, all = fillet([[cap('A')], [cap('A_2')]], 1), ring = (a, b) => q(1) * 2 * (a + b) - 4 * (5 / 3 - PI / 2);
  gives([BLOCK, B, shift([0, 0, 4]), all], V + 24000 - ring(60, 40) - ring(20, 40));
  // One of them alone, which the place tells.
  const one = fillet([[{ ...cap('A'), also: [cap('A_2')] }]], 1), top = { kind: 'plane', points: [[100, 0, 30], [120, 40, 30]] }, low = { kind: 'plane', points: [[0, 0, 10], [60, 40, 10]] };
  gives([BLOCK, B, shift([0, 0, 4]), one], V + 24000 - ring(20, 40), { F: [{ one: true, on: [top], after: 'A_2' }] });
  for (const on of [[top, low], undefined]) fails(/only one piece of a face is meant/, [BLOCK, B, one], V + 24000, { F: [{ one: true, ...(on ? { on } : {}) }] });
});
test('half an ellipse and the line between its ends', () => {
  const half = { ...BLOCK, profile: { points: [[0, -5], [0, 5]], edges: [['line'], ['ellipse', [-10, 0], [0, 0], [10, 0], [0, 5]]] } }, v = PI * 50 / 2 * 10, face = via => ({ ...side([0, 5], [0, -5]), via });
  gives([half, { kind: 'thickness', name: 'F', thickness: 3, faces: [face([0, 0])] }], v + 300); fails(/only flat faces/, [half, { kind: 'thickness', name: 'F', thickness: 3, faces: [face([-10, 0])] }], v);
});
test('where the work object stands before the last feature, places count too', () => {
  const cut = fillet([[S[0], cap('A')]]), places = { F: [{ on: [[[35, 0, 10], [45, 0, 10], [60, 0, 10]]] }] }, one = { F: [{ one: true, ...places.F[0] }] }, want = built([BLOCK, slot, cut], one);
  const r = settle(new Kernel(oc), { name: 'T', operations: [BLOCK, slot, cut, { ...bore, name: 'L' }], places, current: 'F' }, want.shape); assert.deepEqual([r.same, r.upto < r.features.length], [true, true]); near(want.v, V - 2400 - q(2) * 25);
});
test('a thread in a bore that was turned over', () => {
  const thread = { kind: 'thread', name: 'F', face: cap('K', 'side'), limit: cap('K'), depth: 6, pitch: 1 }, over = { kind: 'symmetry', name: 'T', at: [[0, 0, 0], [0, 0, 1]] };
  for (const [ops, z] of [[[BLOCK, bore, thread], 10], [[BLOCK, bore, over, thread], -10], [[BLOCK, bore, { ...over, off: true }, thread], 10]]) { const { errors, state } = built(ops); assert.deepEqual(errors, []); assert.equal(state.threads[0].o[2], z); }
});
test('a thread on a copy of a through bore starts at the end of the copy', () => {
  // The wall of the copy reaches from face to face, so the copy has no end face of its own. Turned over, its end lies at 0.
  const hole = { ...bore, profile: { circle: [10, 20, 5] } }, on = (name, i) => ({ kind: 'thread', name: 'F', face: { ...cap('K', 'side'), copy: [name, i] }, limit: { ...cap('K'), copy: [name, i] }, depth: 4, pitch: 1 });
  const ring = (d, more) => ({ kind: 'circpattern', name: 'M', features: ['K'], count: 2, line: [[30, 20, 5], d], ...more }), lift = { kind: 'translate', name: 'U', by: [0, 0, 7] };
  for (const [copy, x, z] of [[{ kind: 'rectpattern', name: 'M', features: ['K'], axis: 'X', sense: 1, count: 2, step: 20 }, 30, 10], [{ kind: 'mirror', name: 'M', features: ['K'], frame: [[30, 0, 0], [0, 1, 0], [0, 0, 1]] }, 50, 10], [ring([0, 1, 0]), 50, 0], [ring([0, 0, 1]), 50, 10], [ring([0, -1, 0], { step: 180 }), 50, 0]])
    for (const [ops, up] of [[[BLOCK, hole, copy], 0], [[BLOCK, hole, copy, lift], 7]]) { const { errors, state, v } = built([...ops, on('M', 1)]); assert.deepEqual(errors, []); near(v, V - 500 * PI); near(state.threads[0].o[0], x); near(state.threads[0].o[2], z + up); near(state.threads[0].d[2], z ? -1 : 1); }
  // Of a pattern by points no end is known, and a wall found by its place alone gets none.
  const spots = { kind: 'userpattern', name: 'M', features: ['K'], plane: 'XY', points: [[30, 20]] }, r = built([BLOCK, hole, spots, on('M', 1)], { F: [{ on: [{ kind: 'cylinder', points: [[35, 20, 0], [30, 25, 10]] }] }] }); assert.match(r.errors.join(), /no longer there/); assert.equal(r.state.threads.length, 0);
  // Mirrored at the middle of the block onto itself.
  const { errors, state } = built([BLOCK, hole, { kind: 'mirror', name: 'M', features: ['K'], frame: [[0, 0, 5], [1, 0, 0], [0, 1, 0]] }, on('M', 1)]); assert.deepEqual(errors, []); near(state.threads[0].o[2], 0);
});
test('copies that were made behind a move have the names of what they copy', () => {
  const pin = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 15, profile: { circle: [10, 10, 3] } }, row = { kind: 'rectpattern', name: 'R', axis: 'X', sense: 1, count: 3, step: 15, features: ['P'] }, rim = [{ ...cap('P'), copy: ['R', 2] }, { feature: 'P', face: 'side', copy: ['R', 2] }];
  gives([BLOCK, pin, shift([0, 0, 5]), row, chamfer([rim], 1)], V + 3 * 45 * PI - .5 * 2 * PI * (3 - 1 / 3));
});
test('a round on the sharp rim of a cone', () => {
  // Between the rim and the round lies a kite without a sector. Both turn about the axis, by the distance of their middles.
  for (const deg of [20, 6, 4]) {
    const r = .3, b = deg * PI / 360, a = PI / 2 - b, D = r / Math.sin(b), L = r / Math.tan(b), kite = r * L, part = r * r * a, far = (L * Math.cos(b) + D) / 3, near_ = D - 2 * r * Math.sin(a) / (3 * a);
    const cone = { kind: 'shaft', name: 'A', plane: 'YZ', axis: 'V', angles: [360, 0], profile: { points: [[0, 0], [50, 0], [0, 50 * Math.tan(2 * b)]], edges: [['line'], ['line'], ['line']] } };
    gives([cone, fillet([[side([0, 0], [50, 0]), side([50, 0], [0, 50 * Math.tan(2 * b)])]], r)], PI * 2500 * 50 * Math.tan(2 * b) / 3 - 2 * PI * (50 * (kite - part) - Math.cos(b) * (kite * far - part * near_)));
  }
});
test('where a name has one piece, a place from before it was cut shorter is not asked', () => {
  // Picked 60 long, then a pocket took the last 10.
  const end = { kind: 'pocket', name: 'K', plane: 'XY', from: 0, to: 10, profile: box(50, -1, 61, 41) }, v = V - 4000;
  gives([BLOCK, end, fillet([[S[0], cap('A')]])], v - q(2) * 50, { F: [{ one: true, on: [RIM] }] });
  gives([BLOCK, end, { kind: 'thickness', name: 'F', thickness: 2, faces: [cap('A')] }], v + 4000, { F: [{ one: true, on: [{ kind: 'plane', points: [[0, 0, 10], [60, 40, 10]] }] }] });
});
