// node --test tools/cad/bites.test.mjs
// What a pattern repeats: the piece a cut took from the part, or its whole tool at each place. DesignIntent 0 and 1 of CATIA (formats/h196.md).
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures, planFor } = await lib('plan'), PI = Math.PI, rect = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] });
// 10 thick on the left and 20 on the right, flat on top. The hole is 15 deep, so on the left it leaves the material.
const PART = [{ kind: 'pad', name: 'A', plane: 'XY', from: 10, to: 20, profile: rect(-30, -20, 60, 40) }, { kind: 'pad', name: 'B', plane: 'XY', from: 0, to: 10, profile: rect(0, -20, 30, 40) }], FULL = 60 * 40 * 10 + 30 * 40 * 10;
const hole = { kind: 'hole', name: 'H', plane: 'frame', frame: [[0, 0, 20], [1, 0, 0], [0, -1, 0]], x: -15, y: 0, diameter: 6, depth: 15, down: false }, pocket = { kind: 'pocket', name: 'H', plane: 'XY', from: 5, to: 20, profile: { circle: [-15, 0, 3] } };
const row = { kind: 'rectpattern', name: 'R', axis: 'X', sense: 1, count: 2, step: 30 }, ring = { kind: 'circpattern', name: 'R', axis: 'Z', count: 2 }, spots = { kind: 'userpattern', name: 'R', plane: 'XY', features: ['H'], points: [[15, 0]] };
const built = ops => { const K = new Kernel(oc), doc = { name: 'T', features: toFeatures({ name: 'T', operations: ops }), parameters: [] }, b = K.build(doc); assert.deepEqual(b.errors, {}); return { K, doc, b, v: K.volume(b.state.body.shape, true) }; }, near = (v, want) => assert.ok(Math.abs(v - want) < 1e-6 * want, `${v} against ${want}`);
for (const [what, cut] of Object.entries({ hole, pocket })) test(`a ${what} that leaves the material is repeated as the piece it took, or with its whole tool`, () => {
  for (const one of [row, ring, spots]) { near(built([...PART, cut, one]).v, FULL - 9 * PI * (10 + 10)); near(built([...PART, cut, { ...one, anew: true }]).v, FULL - 9 * PI * (10 + 15)); }
});
test('the other way round both are the same', () => { for (const anew of [false, true]) near(built([...PART, { ...pocket, profile: { circle: [15, 0, 3] } }, { ...row, sense: -1, ...(anew ? { anew } : {}) }]).v, FULL - 9 * PI * (15 + 10)); });
test('a part that is moved afterwards takes the piece along', () => { const { K, doc } = built([...PART, pocket]); doc.features.push({ id: 't', type: 'translate', name: 'T', dx: 5, dy: 0, dz: 0 }, { id: 'r', type: 'rectpattern', name: 'R', features: [doc.features.find(f => f.type === 'pocket').id], dir1: 'X', count1: 2, step1: 30, dir2: '', count2: 1, step2: 20 }); const b = K.build(doc); assert.deepEqual(b.errors, {}); near(K.volume(b.state.body.shape), FULL - 9 * PI * 20); });
test('the choice goes into the plan and comes back', () => { for (const anew of [undefined, true]) { const { K, doc, b } = built([...PART, pocket, { ...row, ...(anew ? { anew } : {}) }]), p = planFor(K, doc, b); assert.equal(p.how, 'features'); assert.equal(p.plan.operations.at(-1).anew, anew); } });
test('a pattern of a pattern repeats what the first one began with too', () => {
  const first = { ...pocket, profile: { circle: [-15, -10, 3] } }, again = { kind: 'rectpattern', name: 'Q', axis: 'Y', sense: 1, count: 2, step: 20 };
  const r = built([...PART, first, row, again]); near(r.v, FULL - 2 * 9 * PI * 20); near(built([...PART, first, row, { ...again, features: ['H', 'R'] }]).v, FULL - 2 * 9 * PI * 20);
  const p = planFor(r.K, r.doc, r.b); assert.ok(p.plan); near(built(p.plan.operations).v, r.v);
});
