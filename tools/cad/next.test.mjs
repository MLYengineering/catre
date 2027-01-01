// node --test tools/cad/next.test.mjs
// Holes, pockets and pads that end at the next face, as most holes of public parts do (limit type 6 of H-194).
import test from 'node:test';
import assert from 'node:assert/strict';
import { oc, Kernel, lib, rect, circle, spot, sketch } from './load.mjs';

const { planFor, toFeatures, fromFeatures } = await lib('plan'), { macroFor } = await lib('macro'), fc = await lib('freecad'), sc = await lib('solidcraft'), { splinePoints } = await lib('profile'), PI = Math.PI, near = (a, b, t = 1e-6) => assert.ok(Math.abs(a - b) < t * Math.abs(b), `${a} against ${b}`);
const run = f => { const K = new Kernel(oc), doc = { name: 'T', features: f, parameters: [] }, b = K.build(doc); return { K, doc, b, v: b.state.body && K.volume(b.state.body.shape) }; }, build = f => { const m = run(f); assert.deepEqual(m.b.errors, {}); return m; };
const dim = value => ({ mode: 'dim', value }), next = { mode: 'next' };
// A bracket in the form of a U: two shelves 60 x 40 x 10 with 20 between them, on a wall of 10. Each shelf is 50 x 40 free.
const U = [sketch('S1', rect(0, 0, 60, 40)), { id: 'P', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: dim(40) }, sketch('S2', rect(-70, 10, -10, 30), 'ZX'), { id: 'K', type: 'pocket', name: 'Pocket.1', sketch: 'S2', symmetric: true, limit1: dim(90) }], solid = 60 * 40 * 40 - 50 * 20 * 40;
const top = { k: 'face', f: 'P:end' }, hole = more => [sketch('S3', spot(35, 20), top), { id: 'H', type: 'hole', name: 'Hole.1', sketch: 'S3', holeType: 'simple', diameter: 8, limit: next, bottom: 'flat', ...more }];

test('a hole through the next wall leaves the one behind it', () => {
  const U0 = build(U).v; near(U0, solid); const m = build([...U, ...hole()]), all = build([...U, ...hole({ limit: { mode: 'last' } })]); near(U0 - m.v, 16 * PI * 10); near(U0 - all.v, 16 * PI * 20);
  assert.deepEqual([m.b.state.seen.H.depth, m.b.state.seen.H.alone, m.b.state.seen.H.shaped], [10, undefined, undefined]);
  // The file says up to next, as public holes do, and no depth.
  const r = planFor(m.K, m.doc, m.b); assert.equal(r.how, 'features', r.because); assert.deepEqual([r.plan.operations.at(-1).depth, r.plan.operations.at(-1).next], [null, true]); near(build(toFeatures(r.plan)).v, m.v);
});
test('with one wall it is a hole through everything', async () => {
  const f = [...U.slice(0, 2), ...hole({ holeType: 'counterbored', headDiameter: 14, headDepth: 4 })], m = build(f); assert.equal(m.b.state.seen.H.alone, true); near(m.v, 96000 - 16 * PI * 36 - 49 * PI * 4);
  assert.equal(planFor(m.K, m.doc, m.b).plan.operations.at(-1).depth, null); assert.match(macroFor(m.K, m.doc, m.b), /BottomLimit\.LimitMode = 1/);
  const file = await fc.write(m.K, m.doc, n => m.K.build(m.doc, n)), back = await fc.read(new Kernel(oc), file.bytes, 't'); near(build(back.features).v, m.v);
  const other = await sc.write(m.K, m.doc, n => m.K.build(m.doc, n)); near(build((await sc.read(new Kernel(oc), other.bytes)).features).v, m.v);
});
test('two holes of one sketch each end at their own wall', () => {
  const step = [...U.slice(0, 2), sketch('S4', rect(-1, -1, 30, 41), top), { id: 'T', type: 'pocket', name: 'Pocket.2', sketch: 'S4', limit1: dim(15) }], m = build([...step, sketch('S3', [...spot(10, 10), ...spot(45, 10)], 'XY'), { id: 'H', type: 'hole', name: 'H', sketch: 'S3', holeType: 'simple', diameter: 6, limit: next, reverse: true, bottom: 'flat' }]);
  near(build(step).v - m.v, 9 * PI * (25 + 40)); assert.equal(planFor(m.K, m.doc, m.b).how, 'features');
});
test('a hole beside the part says so', () => { assert.match(run([...U, sketch('S3', spot(200, 20), top), { id: 'H', type: 'hole', name: 'H', sketch: 'S3', diameter: 8, limit: next }]).b.errors.H, /meets no material/); });
test('what Python reads from a part comes back with its limits', () => {
  const outline = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] }), far = 10000;
  const base = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: outline(0, 0, 60, 40) }, { kind: 'pad', name: 'B', plane: 'XY', from: 30, to: 40, profile: outline(0, 0, 60, 40) }, { kind: 'pad', name: 'W', plane: 'XY', from: 0, to: 40, profile: outline(-10, 0, 10, 40) }], V = 2 * 24000 + 16000;
  const v = op => build(toFeatures({ name: 'T', operations: [...base, op] })).v, ring = { circle: [30, 20, 5] };
  near(v({ kind: 'hole', name: 'H', plane: 'XY', x: 30, y: 20, diameter: 10, depth: null, next: true }), V - 25 * PI * 10);
  near(v({ kind: 'pocket', name: 'K', plane: 'XY', from: 0, to: far, through: true, next: 'to', profile: ring }), V - 25 * PI * 10);
  const frame = [[0, 0, 40], [1, 0, 0], [0, 1, 0]]; near(v({ kind: 'pocket', name: 'K', plane: 'frame', frame, from: -far, to: 0, through: true, next: 'from', profile: ring }), V - 25 * PI * 10);
  // A post from the top of the lower shelf to the upper one, and from the middle plane to both by one length and the next face.
  near(v({ kind: 'pad', name: 'P', plane: 'frame', frame: [[0, 0, 10], [1, 0, 0], [0, 1, 0]], from: 0, to: far, through: true, next: 'to', profile: ring }), V + 25 * PI * 20);
  near(v({ kind: 'pad', name: 'P', plane: 'frame', frame: [[0, 0, 20], [1, 0, 0], [0, 1, 0]], from: -far, to: 4, through: true, next: 'from', profile: ring }), V + 25 * PI * 14);
});
test('an outline with a spline that Python read', () => {
  const pts = [[30, 0], [38, 6], [26, 13], [30, 20]], op = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 10, profile: { points: [[0, 0], [30, 0], [30, 20], [0, 20]], edges: [['line'], ['spline', [38, 6], [26, 13]], ['line'], ['line']] } };
  const drawn = [sketch('S', [['a', 0, 0], ['b', 30, 0], ['m', 38, 6], ['n', 26, 13], ['c', 30, 20], ['d', 0, 20]].map(([id, x, y]) => ({ id, type: 'point', x, y })).concat([{ id: 'ab', type: 'line', p1: 'a', p2: 'b' }, { id: 's', type: 'spline', pts: ['b', 'm', 'n', 'c'] }, { id: 'cd', type: 'line', p1: 'c', p2: 'd' }, { id: 'da', type: 'line', p1: 'd', p2: 'a' }])), { id: 'P', type: 'pad', name: 'P', sketch: 'S', limit1: dim(10) }];
  const v = build(drawn).v; near(build(toFeatures({ name: 'T', operations: [op] })).v, v); assert.ok(Math.abs(v - 6000) > 50);
  // The same on another plane, whose directions differ from those of the plan, and its bent side rounded.
  near(build(toFeatures({ name: 'T', operations: [{ ...op, plane: 'ZX' }] })).v, v); const r = build(toFeatures({ name: 'T', operations: [op, { kind: 'chamfer', name: 'C', length: 1, edges: [[{ feature: 'P', face: 'end' }, { feature: 'P', face: 'side', at: [[30, 20], [30, 0]] }]] }] })); const q = splinePoints(pts, 200), length = q.slice(1).reduce((n, p, i) => n + Math.hypot(p[0] - q[i][0], p[1] - q[i][1]), 0); assert.ok(Math.abs((v - r.v) / (length / 2) - 1) < 0.05, `${v - r.v} ${length / 2}`);
});
test('a mirror at any plane and a ring about a wall that Python read', () => {
  const box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: { points: [[0, 0], [60, 0], [60, 40], [0, 40]], edges: [['line'], ['line'], ['line'], ['line']] } }, V = 24000;
  const ring = [box, { kind: 'hole', name: 'H', plane: 'XY', x: 40, y: 20, diameter: 4, depth: null }, { kind: 'circpattern', name: 'R', count: 5, line: [[30, 20, 0], [0, 0, 1]] }], m = build(toFeatures({ name: 'T', operations: ring })); near(m.v, V - 5 * 4 * PI * 10); m.K.props(m.b.state.body.shape).cog.forEach((x, i) => near(x, [30, 20, 5][i]));
  const two = build(toFeatures({ name: 'T', operations: [box, { kind: 'mirror', name: 'M', plane: 'frame', frame: [[-5, 0, 0], [0, 1, 0], [0, 0, 1]] }] })); near(two.v, 2 * V); near(two.K.props(two.b.state.body.shape).cog[0], -5);
});
test('a mirror at a plane of the plan, there and back', () => {
  const box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: { points: [[0, 0], [60, 0], [60, 40], [0, 40]], edges: [['line'], ['line'], ['line'], ['line']] } };
  const features = toFeatures({ name: 'T', operations: [box, { kind: 'plane', name: 'Q', of: 'YZ', offset: -5 }, { kind: 'mirror', name: 'M', plane: 'Q' }] }), r = build(features); near(r.v, 48000); near(r.K.props(r.b.state.body.shape).cog[0], -5);
  const back = fromFeatures(r.K, { features, parameters: [] }, r.b).operations; assert.deepEqual(back.map(o => [o.kind, o.plane]), [['pad', 'XY'], ['plane', undefined], ['mirror', back[1].name]]);
});
test('uneven chamfers keep their first length on its face, there and back', () => {
  const box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: { points: [[0, 0], [60, 0], [60, 40], [0, 40]], edges: [['line'], ['line'], ['line'], ['line']] } };
  const top = { feature: 'A', face: 'end' }, side = (p, q) => ({ feature: 'A', face: 'side', at: [p, q] }), front = side([0, 0], [60, 0]), right = side([60, 0], [60, 40]);
  // 6 mm down from the top on one edge, 6 mm into the top on the other: the middle of the solid tells them apart.
  const middle = [];
  for (const first of [[0, 0], [1, 1], [0, 1]]) for (const more of [{ length2: 3 }, { angle: 30 }]) {
    const features = toFeatures({ name: 'T', operations: [box, { kind: 'chamfer', name: 'C', length: 6, ...more, edges: [[front, top], [right, top]], first }] }), r = build(features), p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b);
    assert.equal(p.how, 'features', JSON.stringify(p.tried)); const op = p.plan.operations[1]; near(op.length, 6);
    assert.deepEqual(op.edges.map((e, i) => e[op.first[i]].face).sort(), [front, right].map((_, i) => [front, right][i] && (first[i] ? 'end' : 'side')).sort());
    if (more.length2) { near(op.length2, 3); middle.push(r.K.props(r.b.state.body.shape).cog); } else near(op.angle, 30);
    features.at(-1).flip = true; const turned = build(features), q = planFor(turned.K, { name: 'T', features, parameters: [] }, turned.b).plan.operations[1]; near(q.length, more.length2 || 6 * Math.tan(Math.PI / 6));
  }
  assert.ok(Math.abs(middle[0][2] - middle[1][2]) > 1e-3);
});
test('splines and arcs of ellipses go into the plan, also in a pattern and under a fillet', () => {
  const wave = { points: [[0, 0], [40, 0], [40, 20], [0, 20]], edges: [['line'], ['line'], ['spline', [30, 26], [15, 15]], ['line']] }, cut = { points: [[30, 4], [36, 4]], edges: [['line'], ['ellipse', [33, 7], [33, 4], [36, 4], [33, 7]]] };
  const ops = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: wave }, { kind: 'pocket', name: 'B', plane: 'XY', from: 0, to: 10, profile: cut }], turned = [...ops, { kind: 'mirror', name: 'M', plane: 'YZ', features: ['B'] }];
  const features = toFeatures({ name: 'T', operations: ops }), r = build(features), p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b); assert.equal(p.how, 'features', JSON.stringify(p.tried));
  assert.deepEqual(p.plan.operations.map(o => o.profile.edges.map(e => e[0]).sort()), [['line', 'line', 'line', 'spline'], ['ellipse', 'line']]);
  const pattern = [...features, { id: 'R', type: 'rectpattern', name: 'R', features: [features.at(-1).id], dir1: 'X', flip1: true, count1: 2, step1: 10, dir2: 'Y', count2: 2, step2: 8 }], q = build(pattern), many = planFor(q.K, { name: 'T', features: pattern, parameters: [] }, q.b); assert.equal(many.how, 'features', JSON.stringify(many.tried)); assert.equal(many.plan.operations.at(-1).kind, 'rectpattern');
  const late = [...features, ...toFeatures({ name: 'U', operations: [{ kind: 'pocket', name: 'Z', plane: 'XY', from: 0, to: 2, profile: { circle: [20, 10, 2] } }] }).map(f => ({ ...f, id: `u${f.id}`, ...(f.sketch ? { sketch: `u${f.sketch}` } : {}) })), { ...pattern.at(-1) }], count = list => { const w = build(list), apart = planFor(w.K, { name: 'T', features: list, parameters: [] }, w.b); assert.equal(apart.how, 'features', JSON.stringify(apart.tried)); return [apart.plan.operations.filter(o => o.profile?.edges?.some(e => e[0] === 'ellipse')).length, apart.plan.operations.at(-1).features]; };
  // What stands between does not matter. A row along Z has no form here, so its copies go out with their curves.
  assert.deepEqual(count(late), [1, ['B']]); assert.deepEqual(count([...late.slice(0, -1), { ...late.at(-1), dir1: 'Z', dir2: '', count2: 1, step1: 2 }]), [2, undefined]);
  const wall = features[1].id, round = [...features, { id: 'F', type: 'fillet', name: 'F', radius: 1, edges: [{ k: 'edge', f: r.b.state.body.names.filter(n => /:end$/.test(n) || /side:s/.test(n)).slice(0, 2).sort(), all: true }] }], t = build(round); assert.deepEqual(t.b.errors, {});
  const named = planFor(t.K, { name: 'T', features: round, parameters: [] }, t.b); assert.equal(named.how, 'features', JSON.stringify(named.tried)); assert.ok(named.plan.operations.at(-1).edges[0].some(f => f.face === 'side'), wall);
});
test('ribs and slots along a sketch, there and back', () => {
  const ring = { circle: [0, 0, 3] }, line = (...points) => ({ points, edges: points.slice(1).map(() => ['line']), open: true }), box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: { points: [[-60, -40], [60, -40], [60, 40], [-60, 40]], edges: [['line'], ['line'], ['line'], ['line']] } };
  const high = { plane: 'frame', frame: [[0, 0, 12], [1, 0, 0], [0, 1, 0]] }, side = { plane: 'frame', frame: [[0, -40, 12], [1, 0, 0], [0, 0, 1]] };
  for (const [ops, v] of [
    [[{ kind: 'rib', name: 'R', plane: 'ZX', profile: ring, path: { plane: 'XY', points: [[0, 0], [0, 40], [20, 60], [60, 60]], edges: [['line'], ['arc', 20 - 10 * Math.SQRT2, 40 + 10 * Math.SQRT2], ['line']], open: true } }], 9 * PI * (80 + 10 * PI)],
    [[{ kind: 'rib', name: 'R', plane: 'ZX', profile: ring, path: { plane: 'XY', circle: [20, 0, 20] } }], 2 * PI * 20 * 9 * PI],
    [[{ kind: 'rib', name: 'R', plane: 'ZX', profile: { ellipse: [[0, 0], [4, 0], [0, 2]] }, path: { plane: 'XY', ...line([0, 0], [0, 50]) } }], 8 * PI * 50],
    [[box, { kind: 'slot', name: 'N', ...side, profile: ring, path: { ...high, ...line([0, -40], [0, 40]) } }], 120 * 80 * 20 - 9 * PI * 80]]) {
    const features = toFeatures({ name: 'T', operations: ops }), r = build(features); assert.deepEqual(r.b.errors, {}); near(r.v, v);
    const p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b); assert.equal(p.how, 'features', JSON.stringify(p.tried)); near(build(toFeatures(p.plan)).v, v); assert.equal(p.plan.operations.at(-1).kind, ops.at(-1).kind);
  }
});
test('outlines within another stay one feature, and an island stands in its pocket', () => {
  const plate = { points: [[-60, -40], [60, -40], [60, 40], [-60, 40]], edges: [['line'], ['line'], ['line'], ['line']] }, hole = [[-40, 5], [40, 5]].map(([x, r]) => ({ circle: [x, 0, r] })), pad = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: plate };
  for (const [ops, v, n] of [[[{ ...pad, inner: [...hole, { ellipse: [[0, 0], [9, 0], [0, 4]] }] }], 96000 - 10 * PI * (50 + 36), 3], [[pad, { kind: 'pocket', name: 'K', plane: 'XY', from: 4, to: 10, profile: { circle: [0, 0, 15] }, inner: [{ circle: [0, 0, 6] }] }], 96000 - 6 * PI * (225 - 36), 1]]) {
    const features = toFeatures({ name: 'T', operations: ops }), r = build(features), p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b); near(r.v, v); assert.equal(p.how, 'features', JSON.stringify(p.tried)); assert.equal(p.plan.operations.length, ops.length); assert.equal(p.plan.operations.at(-1).inner.length, n); near(build(toFeatures(p.plan)).v, v);
  }
  // A fillet on the rim of one of two round openings names which.
  const features = toFeatures({ name: 'T', operations: [{ ...pad, inner: hole }, { kind: 'fillet', name: 'F', radius: 1, edges: [[{ feature: 'A', face: 'side', circle: [40, 0, 5] }, { feature: 'A', face: 'end' }]] }] }), r = build(features), p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b); assert.deepEqual(r.b.errors, {}); assert.ok(r.v < 96000 - 500 * PI);
  assert.equal(p.how, 'features', JSON.stringify(p.tried)); assert.deepEqual(p.plan.operations[1].edges[0].find(f => f.face === 'side').circle, [40, 0, 5]);
});
test('a pattern and a mirror take a chamfer and a fillet along', () => {
  const box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: { points: [[-60, -40], [60, -40], [60, 40], [-60, 40]], edges: [['line'], ['line'], ['line'], ['line']] } }, bore = { kind: 'pocket', name: 'B', plane: 'XY', from: 0, to: 20, profile: { circle: [-40, 20, 5] } }, rim = [[{ feature: 'B', face: 'side' }, { feature: 'A', face: 'end' }]];
  const cone = PI * 25 * 20 + PI * (36 + 30 + 25) / 3 - 25 * PI, one = build(toFeatures({ name: 'T', operations: [box, bore, { kind: 'chamfer', name: 'C', length: 1, edges: rim }] })); near(one.v, 192000 - cone);
  const with_ = (dress, more) => build(toFeatures({ name: 'T', operations: [box, bore, dress, { name: 'R', features: ['B', dress.name], ...more }] }));
  const row = { kind: 'rectpattern', axis: 'X', sense: 1, count: 3, step: 30 }, r = with_({ kind: 'chamfer', name: 'C', length: 1, edges: rim }, row); assert.deepEqual(r.b.errors, {}); near(r.v, 192000 - 3 * cone);
  const ring = with_({ kind: 'chamfer', name: 'C', length: 1, edges: rim }, { kind: 'circpattern', axis: 'Z', count: 2 }); near(ring.v, 192000 - 2 * cone);
  const single = build(toFeatures({ name: 'T', operations: [box, bore, { kind: 'fillet', name: 'F', radius: 1, edges: rim }] })).v, m = with_({ kind: 'fillet', name: 'F', radius: 1, edges: rim }, { kind: 'mirror', plane: 'YZ' }); assert.deepEqual(m.b.errors, {}); near(m.v, 192000 - 2 * (192000 - single));
  // Without the hole there is no edge at the other places.
  const alone = new Kernel(oc).build({ features: toFeatures({ name: 'T', operations: [box, bore, { kind: 'chamfer', name: 'C', length: 1, edges: rim }, { name: 'R', ...row, features: ['C'] }] }), parameters: [] }); assert.match(Object.values(alone.errors)[0], /an edge of the chamfer is not there at each place/);
});
test('a pocket that takes away what lies outside its outline, there and back', () => {
  const box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: { points: [[-10, -10], [10, -10], [10, 10], [-10, 10]], edges: [['line'], ['line'], ['line'], ['line']] } }, pin = { kind: 'pocket', name: 'K', plane: 'XY', from: 5, to: 20, profile: { circle: [0, 0, 6] }, outside: true };
  for (const [op, v] of [[pin, 400 * 5 + 36 * PI * 15], [{ ...pin, inner: [{ circle: [0, 0, 2] }] }, 400 * 5 + 32 * PI * 15], [{ ...pin, through: true, from: 5, to: 1e4 }, 400 * 5 + 36 * PI * 15]]) {
    const features = toFeatures({ name: 'T', operations: [box, op] }), r = build(features); near(r.v, v); if (op.through) continue;
    const p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b); assert.equal(p.how, 'features', JSON.stringify(p.tried)); assert.equal(p.plan.operations[1].outside, true); near(build(toFeatures(p.plan)).v, v);
  }
  // Its round side and its floor have the names of any pocket.
  const round = build(toFeatures({ name: 'T', operations: [box, pin, { kind: 'fillet', name: 'F', radius: 1, edges: [[{ feature: 'K', face: 'side' }, { feature: 'A', face: 'end' }]] }] })); assert.ok(round.v < 2000 + 540 * PI && round.v > 2000 + 540 * PI - 20);
  const features = toFeatures({ name: 'T', operations: [box, pin] }), r = build(features); assert.throws(() => macroFor(r.K, { name: 'T', features, parameters: [] }, r.b), /what lies outside/);
});
test('the length of a smooth curve', () => {
  const K = new Kernel(oc), pts = [[0, 0], [14, 33], [20, 2], [45, 38], [50, 5], [77, 30], [80, 1], [101, 39]], e = new oc.BRepBuilderAPI_MakeEdge(K.spline(pts, p => K.pnt([...p, 0]))).Edge(), q = splinePoints(pts, 3000);
  near(K.edgeInfo(e).length / q.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - q[i][0], p[1] - q[i][1]), 0), 1, 1e-5);
});
test('limits at geometry stay limits, and what is switched off stays in the plan', () => {
  const sq = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] }), box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: sq(-30, -20, 60, 40) }, top = { feature: 'A', face: 'end' };
  const cut = { kind: 'pocket', name: 'K', plane: 'XY', profile: { circle: [0, 0, 5] } }, Q = { kind: 'plane', name: 'Q', of: 'XY', offset: 34 }, on = { plane: 'face', on: top };
  const go = ops => { const features = toFeatures({ name: 'T', operations: ops }), r = build(features), p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b); assert.equal(p.how, 'features', JSON.stringify(p.tried)); near(build(toFeatures(p.plan)).v, r.v); return [r, p.plan.operations.at(-1), p.plan]; };
  let [r, o] = go([box, { ...cut, from: 0, to: 1e4, through: true }]); near(r.v, 48000 - 500 * PI); assert.deepEqual([o.from, o.to, o.through], [0, 1e4, true]);
  // The same from the top, where the sketch looks up and the pocket goes down.
  [r, o] = go([box, { ...cut, ...on, from: -1e4, to: 0, through: true }]); near(r.v, 48000 - 500 * PI); assert.deepEqual([o.through, Math.max(Math.abs(o.from), Math.abs(o.to))], [true, 1e4]);
  // Up to next out of a slot through the middle, a boss up to a plane and up to a face.
  const groove = { kind: 'pocket', name: 'N', plane: 'YZ', from: -30, to: 30, profile: sq(-20, 8, 40, 4) };
  [r, o] = go([box, groove, { ...cut, from: 0, to: 1e4, through: true, next: 'to' }]); near(r.v, 48000 - 9600 - 200 * PI); assert.equal(o.next, 'to');
  [r, o] = go([box, Q, { ...cut, kind: 'pad', from: 0, to: 34, upto: { to: { plane: 'Q', at: [[0, 0, 34], [0, 0, 1]] } } }]); near(r.v, 48000 + 350 * PI); assert.deepEqual(o.upto, { to: { plane: 'Q' } });
  [r, o] = go([box, { ...cut, kind: 'pad', from: -9, to: 20, upto: { to: { face: top, at: [[0, 0, 20], [0, 0, 1]] } } }]); near(r.v, 48000 + 225 * PI); assert.deepEqual(o.upto.to.face, top);
  // A thicker block: the pocket follows, because its limit is no number.
  const thick = build(toFeatures({ name: 'T', operations: [{ ...box, to: 33 }, { ...cut, from: 0, to: 1e4, through: true }] })); near(thick.v, 2400 * 33 - 825 * PI);
  const bore = { kind: 'hole', name: 'H', x: 0, y: 0, diameter: 6, depth: null, plane: 'XY', next: true }; [r, o] = go([box, groove, bore]); near(r.v, 48000 - 9600 - 72 * PI); assert.deepEqual([o.next, o.depth], [true, null]);
  const off = { kind: 'fillet', name: 'F', radius: 2, edges: [[top]], off: true }, all = go([box, { ...cut, from: 0, to: 5, off: true }, off, { ...cut, name: 'L', from: 0, to: 9 }]); near(all[0].v, 48000 - 225 * PI);
  assert.deepEqual(all[2].operations.map(q => [q.kind, !!q.off]), [['pad', false], ['pocket', true], ['fillet', true], ['pocket', false]]); assert.equal(all[2].asleep, undefined);
});
test('a hole keeps its two distances, and one without stays free', () => {
  const box = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: { points: [[-60, -40], [60, -40], [60, 40], [-60, 40]], edges: [['line'], ['line'], ['line'], ['line']] } }, hole = { kind: 'hole', name: 'H', x: -25, y: 10, diameter: 6, depth: null };
  const back = op => { const features = toFeatures({ name: 'T', operations: [box, op] }), r = build(features); return [features.find(f => f.type === 'sketch' && f.entities.some(e => e.hole)), planFor(r.K, { name: 'T', features, parameters: [] }, r.b).plan.operations[1]]; };
  const [held, a] = back({ ...hole, held: true }); assert.deepEqual(held.constraints.map(c => [c.type, c.refs[1], c.value]), [['distance', 'V', 25], ['distance', 'H', 10]]); assert.equal(a.free, undefined);
  const [free, b] = back({ ...hole, free: true }); assert.deepEqual([free.constraints, b.free], [[], true]);
});
test('a thin wall goes into the plan as one', () => {
  const ops = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: { points: [[-40, -40], [40, -40], [40, 40], [-40, 40]], edges: [['line'], ['line'], ['line'], ['line']] } }, { kind: 'pad', name: 'W', plane: 'XY', from: 5, to: 30, profile: { points: [[-20, -15], [20, -15], [20, 15], [-20, 15]], edges: [['line'], ['line'], ['line'], ['line']] }, thin: [2, 1] }];
  const features = toFeatures({ name: 'T', operations: ops }), r = build(features), p = planFor(r.K, { name: 'T', features, parameters: [] }, r.b); assert.equal(p.how, 'features', JSON.stringify(p.tried)); assert.deepEqual(p.plan.operations[1].thin, [2, 1]);
  near(r.K.volume(r.b.state.body.shape), 80 * 80 * 5 + 25 * (42 * 32 - 36 * 26)); near(p.proof.volume, p.proof.planned);
  // Turned round it is another part.
  const other = build(toFeatures({ name: 'T', operations: [ops[0], { ...ops[1], thin: [1, 2] }] })); assert.ok(Math.abs(other.K.volume(other.b.state.body.shape) - r.K.volume(r.b.state.body.shape)) > 1);
  const shaft = [...features.map(f => f.id === features.at(-1).id ? { ...f, outside: true, type: 'pocket' } : f)], q = build(shaft); const n = planFor(q.K, { name: 'T', features: shaft, parameters: [] }, q.b); assert.notEqual(n.how, 'features');
});
