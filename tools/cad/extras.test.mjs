// node --test tools/cad/extras.test.mjs
// The tritangent fillet, and planes that follow other geometry.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib, rect, sketch } from './load.mjs';
const { planFor, toFeatures } = await lib('plan'), { macroFor } = await lib('macro'), fc = await lib('freecad'), sc = await lib('solidcraft');
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) < e * (1 + Math.abs(b)), `${a} is not ${b}`), close = (a, b) => a.forEach((x, i) => assert.ok(Math.abs(x - b[i]) < 1e-7, `${a} is not ${b}`));
const build = (features, K = new Kernel(oc)) => { const doc = { name: 't', features, parameters: [] }, b = K.build(doc); return { K, doc, b, errors: Object.values(b.errors), v: b.state.body && K.volume(b.state.body.shape, true) }; };
// A rib 60 long, 10 wide and 30 high. Its faces by where they lie.
const RIB = [sketch('S1', rect(-30, -5, 30, 5)), { id: 'P', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 30 } }], face = (...at) => ({ k: 'face', at }), edge = (...at) => ({ k: 'edge', at });
const three = (more = {}) => ({ id: 'T', type: 'tritangent', name: 'T', faces: [face(0, -5, 15), face(0, 5, 15)], middle: [face(0, 0, 30)], ...more });
test('a round over the whole width of a rib', async () => {
  const q = build([...RIB, three()]); assert.deepEqual(q.errors, []); near(q.v, 60 * (10 * 25 + Math.PI * 25 / 2)); near(q.b.state.seen.T.radius, 5); assert.ok(q.b.state.body.names.every(n => n !== 'P:end'));
  // It goes to every other program as a fillet of two edges, which CATIA stores so in a public part (design 342).
  const r = planFor(q.K, q.doc, q.b); assert.equal(r.how, 'features', JSON.stringify(r)); const op = r.plan.operations.at(-1); assert.deepEqual([op.kind, op.radius, op.edges.length], ['fillet', 5, 2]);
  const back = build(toFeatures(r.plan)); assert.deepEqual(back.errors, []); near(back.v, q.v);
  assert.match(macroFor(q.K, q.doc, q.b), /AddNewSolidEdgeFilletWithConstantRadius\(.*, 5(\.0)?\)/);
  const make = n => q.K.build(q.doc, n); assert.ok((await fc.write(q.K, q.doc, make)) && (await sc.write(q.K, q.doc, make)));
  const again = build([...RIB, three()], q.K); near(again.v, q.v);
});
test('walls that lean get the round that touches all three', () => {
  // A trapezium, 20 wide below, 10 above and 30 high: the round has the radius w / (2 tan(a / 2)), where a is the turn from the top to a wall.
  const P = [[-10, 0], [10, 0], [5, 30], [-5, 30]], ops = [{ kind: 'pad', name: 'A', plane: 'YZ', from: -20, to: 20, profile: { points: P, edges: P.map(() => ['line']) } }], a = Math.PI / 2 - Math.atan2(5, 30), r = 5 / Math.tan(a / 2);
  const q = build([...toFeatures({ name: 'T', operations: ops }), three({ faces: [face(0, -7.5, 15), face(0, 7.5, 15)] })]); assert.deepEqual(q.errors, []); near(q.b.state.seen.T.radius, r); near(q.v, 40 * (15 * 30 - 2 * r * r * (Math.tan(a / 2) - a / 2)));
});
test('a plan can hold it by the names of its faces', () => {
  const C = [[-30, -5], [30, -5], [30, 5], [-30, 5]], side = i => ({ feature: 'A', face: 'side', at: [C[i], C[i + 1]] }), ops = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 30, profile: { points: C, edges: C.map(() => ['line']) } }, { kind: 'tritangent', name: 'T', faces: [side(0), side(2), { feature: 'A', face: 'end' }] }];
  const q = build(toFeatures({ name: 'T', operations: ops })); assert.deepEqual(q.errors, []); near(q.v, 60 * (10 * 25 + Math.PI * 25 / 2));
});
test('what has no such round says why', () => {
  for (const [more, why] of [[{ faces: [face(0, -5, 15)] }, /two faces and the one between/], [{ middle: [] }, /two faces and the one between/], [{ faces: [face(0, -5, 15), face(0, 0, 0)] }, /has to meet both/]]) assert.match(build([...RIB, three(more)]).errors[0], why);
});
const plane = more => ({ id: 'E', type: 'plane', name: 'Plane.1', ref: 'XY', ...more }), laid = (more, before = RIB) => { const q = build([...before, plane(more)]); return q.errors.length ? q.errors[0] : q.b.state.planes.E; };
test('planes that follow other geometry', () => {
  let p = laid({ mode: 'middle', ref: face(0, -5, 15), ref2: face(0, 5, 15) }); close([p.o[1], Math.abs(p.n[1])], [0, 1]);
  p = laid({ mode: 'middle', ref: face(0, 5, 15), ref2: face(0, 0, 30) }); near(p.o.reduce((s, x, i) => s + x * p.n[i], 0), (5 - 30) * Math.SQRT1_2); close(p.n.map(Math.abs), [0, Math.SQRT1_2, Math.SQRT1_2]);
  p = laid({ mode: 'middle', ref: face(0, 5, 15), ref2: face(0, 0, 30), reverse: true }); near(p.o.reduce((s, x, i) => s + x * p.n[i], 0), 35 * Math.SQRT1_2);
  const rod = [{ ...sketch('S1', [{ id: 'c', type: 'point', x: 10, y: 4 }, { id: 'k', type: 'circle', c: 'c', r: 8 }]) }, RIB[1]], wall = { k: 'face', f: 'P:side:k' };
  close(laid({ mode: 'tangent', ref: 'YZ', round: [wall] }, rod).o, [18, 0, 0]); close(laid({ mode: 'tangent', ref: 'YZ', round: [wall], reverse: true }, rod).o, [2, 0, 0]); assert.match(laid({ mode: 'tangent', ref: 'XY', round: [wall] }, rod), /run along/);
  p = laid({ mode: 'normal', edges: [edge(0, 5, 30)], share: 25 }); close([Math.abs(p.o[0]), Math.abs(p.n[0])], [15, 1]); assert.match(laid({ mode: 'normal', edges: [edge(0, 5, 30)], share: 120 }), /between 0 and 100/);
  p = laid({ mode: 'lines', edges: [edge(0, 5, 30), edge(0, -5, 0)] }); near(Math.abs(p.n[1]), 30 / Math.hypot(10, 30)); near(p.o.reduce((s, x, i) => s + x * p.n[i], 0) * Math.sign(p.n[1]) * (p.n[1] * p.n[2] < 0 ? 1 : -1), 5 * 30 / Math.hypot(10, 30) - 30 * 10 / Math.hypot(10, 30), 1e-6);
  p = laid({ mode: 'lines', edges: [{ k: 'edge', f: ['P:end', 'P:side:k'] }] }, rod); close(p.o, [0, 0, 30]); assert.match(laid({ mode: 'lines', edges: [edge(0, 5, 30)] }), /alone gives no plane/); assert.match(laid({ mode: 'lines', edges: [edge(0, 5, 30), edge(30, 0, 0)] }), /do not lie in one plane/);
});
test('a sketch on such a plane goes into a CATPart with its place', () => {
  const q = build([...RIB, plane({ mode: 'middle', ref: face(0, 5, 15), ref2: face(0, 0, 30), reverse: true }), { ...sketch('S2', [], 'E'), entities: [{ id: 'c', type: 'point', x: 0, y: 0 }, { id: 'k', type: 'circle', c: 'c', r: 2 }] }, { id: 'B', type: 'pad', name: 'Pad.2', sketch: 'S2', limit1: { value: 5 }, limit2: { value: 5 } }]);
  assert.deepEqual(q.errors, []); const r = planFor(q.K, q.doc, q.b); assert.equal(r.how, 'features', JSON.stringify(r)); near(build(toFeatures(r.plan)).v, q.v);
});
test('corners are found by the faces that meet there', () => {
  const at = (...p) => ({ k: 'vertex', at: p }), q = build(RIB), names = q.K.corner(q.b.state.body, at(30, 5, 30)); close(names, [30, 5, 30]); const all = q.b.state.body.corners; assert.equal(all.length, 8); assert.ok(all.every(c => c.f.length === 3));
  let p = laid({ mode: 'through', ref: 'YZ', corners: [at(30, 5, 30)] }); close(p.o, [30, 0, 0]); p = laid({ mode: 'points', corners: [at(-30, -5, 0), at(30, -5, 0), at(-30, 5, 30)] }); near(Math.abs(p.n[2]), 10 / Math.hypot(10, 30)); near(p.o.reduce((s, x, i) => s + x * p.n[i], 0), [-30, -5, 0].reduce((s, x, i) => s + x * p.n[i], 0));
  assert.match(laid({ mode: 'points', corners: [at(-30, -5, 0), at(30, -5, 0)] }), /three corners/); assert.match(laid({ mode: 'through', corners: [at(1, 2, 3)] }), /no longer there/);
  // After the rib gets higher the corner goes along, by its names.
  const c = all.find(c => Math.hypot(...c.at.map((x, i) => x - [30, 5, 30][i])) < 1e-9), high = RIB.map(f => f.id === 'P' ? { ...f, limit1: { value: 45 } } : f); close(laid({ mode: 'through', ref: 'XY', corners: [{ k: 'vertex', f: c.f, at: c.at }] }, high).o, [0, 0, 45]);
});
