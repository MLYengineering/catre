// node --test tools/cad/chamfers.test.mjs
// Two ways in which CATIA's chamfers differ from the plain ones of the modeller (rules chamfer-side and chamfer-corner, Corpus, 2 January 2027).
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures, planFor } = await lib('plan'), lines = (...points) => ({ points, edges: points.map(() => ['line']) }), side = (a, b) => ({ feature: 'A', face: 'side', at: [a, b] }), top = { feature: 'A', face: 'end' }, rad = Math.PI / 180;
const built = ops => { const K = new Kernel(oc), doc = { name: 'T', features: toFeatures({ name: 'T', operations: ops }), parameters: [] }, b = K.build(doc); assert.deepEqual(b.errors, {}); return { K, doc, b, v: K.volume(b.state.body.shape, true) }; }, near = (v, want) => assert.ok(Math.abs(v - want) < 1e-7 * want, `${v} against ${want}`);
test('the first length lies on one face and the angle stands at its end, also at 45 degrees', () => {
  // A wedge with 60 degrees at the origin and 90 at the far corner. The chamfer cuts a triangle with the length, its angle and those 60 degrees.
  const far = [20 * Math.cos(60 * rad), 20 * Math.sin(60 * rad)], A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: lines([0, 0], [20, 0], far) }, full = 10 * 20 * far[1] / 2;
  for (const angle of [45, 30, 70]) for (const first of [[0], [1]]) {
    const two = 2 * Math.sin(angle * rad) / Math.sin((60 + angle) * rad), r = built([A, { kind: 'chamfer', name: 'C', length: 2, ...(angle === 45 ? {} : { angle }), first, edges: [[side([0, 0], [20, 0]), side(far, [0, 0])]] }]); near(r.v, full - 10 * 2 * two * Math.sin(60 * rad) / 2);
    const p = planFor(r.K, r.doc, r.b); assert.equal(p.how, 'features', JSON.stringify(p.tried)); const op = p.plan.operations[1]; assert.equal(op.angle, angle); assert.equal(op.edges[0][op.first[0]].at[0][0] === 0 && op.edges[0][op.first[0]].at[1][1] === 0, first[0] === 0); near(built(p.plan.operations).v, r.v);
  }
});
test('two equal lengths are no 45 degrees where the faces do not meet at a right angle', () => {
  const far = [20 * Math.cos(60 * rad), 20 * Math.sin(60 * rad)], A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: lines([0, 0], [20, 0], far) }, r = built([A, { kind: 'chamfer', name: 'C', length: 2, length2: 2, first: [0], edges: [[side([0, 0], [20, 0]), side(far, [0, 0])]] }]);
  near(r.v, 10 * 20 * far[1] / 2 - 10 * 4 * Math.sin(60 * rad) / 2); const p = planFor(r.K, r.doc, r.b), op = p.plan.operations[1]; assert.equal(p.how, 'features'); assert.deepEqual([op.length, op.length2, op.first.length], [2, 2, 1]); near(built(p.plan.operations).v, r.v);
});
test('at a right angle 45 degrees are the same on both faces, and no side is told', () => { const A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: lines([0, 0], [20, 0], [20, 20], [0, 20]) }, r = built([A, { kind: 'chamfer', name: 'C', length: 2, edges: [[top, side([0, 0], [20, 0])]] }]); near(r.v, 4000 - 40); assert.equal(planFor(r.K, r.doc, r.b).plan.operations[1].first, undefined); });
test('three chamfers meet in a point', () => {
  const A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: lines([0, 0], [10, 0], [10, 10], [0, 10]) }, [s1, s2] = [side([0, 0], [10, 0]), side([10, 0], [10, 10])];
  // Each takes 2 x 2 / 2 x 10. At the corner two of them share 8/3 each, and all three share 2.
  for (const edges of [[[top, s1], [top, s2], [s1, s2]], [[s1, s2], [top, s2], [top, s1]]]) { const r = built([A, { kind: 'chamfer', name: 'C', length: 2, edges }]); near(r.v, 946); assert.ok(r.b.state.body.names.every(n => !/:\d+$/.test(n)), 'each face has its name'); assert.equal(planFor(r.K, r.doc, r.b).how, 'features'); }
  near(built([A, { kind: 'chamfer', name: 'C', length: 2, edges: [[top, s1], [top, s2]] }]).v, 1000 - 40 + 8 / 3);
});
