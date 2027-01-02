// node --test tools/cad/patterns.test.mjs
// Patterns of one feature stay patterns in the plan, all others become features in the order of CATIA (H-224).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { oc, Kernel, lib, rect, spot, sketch } from './load.mjs';

const { planFor, fromFeatures, verify, toFeatures, placeByPlace, SHOWN } = await lib('plan');
const top = { k: 'face', f: 'P1:end' }, near = (a, b) => assert.ok(Math.abs(a - b) < 1e-3, `${a} is not ${b}`), bore = 9 * Math.PI * 20, PLATE = 120 * 80 * 20;
const of = features => { const K = new Kernel(oc), doc = { name: 't', features, parameters: [] }, b = K.build(doc); assert.deepEqual(b.errors, {}); return { K, doc, b, v: K.volume(b.state.body.shape) }; };
const plan = features => { const q = of(features), r = planFor(q.K, q.doc, q.b); assert.equal(r.how, 'features', JSON.stringify(r)); return { ...q, ops: r.plan.operations, plan: r.plan }; };
const plate = (x, y) => [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }, sketch('S2', spot(x, y), top), { id: 'H', type: 'hole', name: 'H', sketch: 'S2', diameter: 6, limit: { mode: 'last' } }];
const row = more => ({ id: 'R', type: 'rectpattern', name: 'R', features: ['H'], dir1: 'X', count1: 4, step1: 30, ...more }), ring = more => ({ id: 'C', type: 'circpattern', name: 'C', features: ['H'], axis: 'Z', count: 3, mode: 'step', angle: 60, ...more });
const kinds = ops => ops.map(o => o.kind).join(' '), wrong = (q, change) => { const p = structuredClone(q.plan); Object.assign(p.operations.at(-1), change(p.operations.at(-1))); return verify(q.K, p, q.b.state.body.shape); };

test('a row along X or Y goes out as one pattern, with its sense', () => {
  for (const [x, y, more, want] of [[-45, 10, {}, ['X', 1, 4, 30]], [45, 10, { flip1: true }, ['X', -1, 4, 30]], [45, 10, { step1: -30 }, ['X', -1, 4, 30]], [10, -30, { dir1: 'Y', count1: 3, step1: 25 }, ['Y', 1, 3, 25]], [10, 30, { dir1: 'Y', count1: 3, step1: 25, flip1: true }, ['Y', -1, 3, 25]], [-45, 10, { dir1: 'Y', count1: 1, step1: 9, dir2: 'X', count2: 4, step2: 30 }, ['X', 1, 4, 30]]]) {
    const q = plan([...plate(x, y), row(more)]), o = q.ops.at(-1), n = want[2];
    assert.equal(kinds(q.ops), 'pad hole rectpattern'); assert.deepEqual([o.axis, o.sense, o.count, o.step], want); near(q.v, PLATE - n * bore);
    // The counterexample: the other sense leaves the plate, so only the first hole stays.
    const bad = wrong(q, p => ({ sense: -p.sense })); assert.equal(bad.ok, false); near(bad.planned, PLATE - bore);
  }
});
test('a second direction goes along, whichever of the two comes first', () => {
  for (const [more, want] of [[{ count1: 2, dir2: 'Y', count2: 2, step2: -20 }, ['X', 1, 2, 30, [0, -1, 0], 2, 20]], [{ dir1: 'Y', step1: 20, flip1: true, count1: 2, dir2: 'X', count2: 3, step2: 30 }, ['X', 1, 3, 30, [0, -1, 0], 2, 20]]]) {
    const q = plan([...plate(-45, 10), row(more)]), o = q.ops.at(-1); assert.equal(kinds(q.ops), 'pad hole rectpattern'); assert.deepEqual([o.axis, o.sense, o.count, o.step, o.dir2, o.count2, o.step2], want); near(q.v, PLATE - want[2] * want[5] * bore);
    const bad = wrong(q, p => ({ dir2: p.dir2.map(x => -x) })); assert.equal(bad.ok, false);
  }
});
test('what the writer does not know goes out as separate features', () => {
  for (const [more, n] of [[{ dir1: 'Z', count1: 2, step1: 5 }, 2], [{ dir1: { k: 'edge', at: [60, 40, 10] }, count1: 2, step1: 5 }, 2]]) { const q = plan([...plate(-45, 10), row(more)]); assert.equal(kinds(q.ops), `pad${' hole'.repeat(n)}`); }
  const later = plan([...plate(-45, 10), sketch('S3', rect(-5, -5, 5, 5), top), { id: 'K', type: 'pocket', name: 'K', sketch: 'S3', limit1: { value: 4 } }, row()]); assert.equal(kinds(later.ops), 'pad hole pocket rectpattern'); assert.deepEqual(later.ops.at(-1).features, [later.ops[1].name]); near(later.v, PLATE - 400 - 4 * bore);
  const two = of([...plate(-45, 10), ring({ count: 4, mode: 'full', angle: 360 }), ring({ id: 'D', name: 'D', features: ['C'], axis: 'Z', count: 2, mode: 'full', angle: 360 })]); assert.equal(kinds(fromFeatures(two.K, two.doc, two.b).operations), 'pad hole circpattern hole hole hole hole');
});
test('a full turn stays a pattern, a partial one only where its side is known', () => {
  const full = plan([...plate(25, 0), ring({ count: 4, mode: 'full', angle: 360 })]); assert.deepEqual(full.ops.at(-1), { kind: 'circpattern', name: 'C', axis: 'Z', count: 4 }); near(full.v, PLATE - 4 * bore);
  // The writer and the program say the same of it.
  assert.equal(SHOWN.turn, !/^TURN = None/m.test(readFileSync(new URL('../pattern224.py', import.meta.url), 'utf8')));
  SHOWN.turn = true;
  try {
    for (const [more, count, step] of [[{}, 3, 60], [{ angle: -60 }, 3, -60], [{ mode: 'full', angle: 90 }, 3, 45]]) {
      const q = plan([...plate(25, 0), ring(more)]); assert.deepEqual(q.ops.at(-1), { kind: 'circpattern', name: 'C', axis: 'Z', count, step }); near(q.v, PLATE - 3 * bore);
      assert.equal(wrong(q, p => ({ step: -p.step })).ok, false);
      const back = toFeatures(q.plan).at(-1); assert.deepEqual([back.mode, back.angle, back.count], ['step', step, count]);
    }
    SHOWN.turn = false; assert.equal(kinds(plan([...plate(25, 0), ring()]).ops), 'pad hole hole hole');
  } finally { SHOWN.turn = true; }
});
test('a pattern of several features becomes one for each, where the order makes no difference', () => {
  assert.deepEqual(placeByPlace([['a', 'b'], ['c']], [1, 2], (list, T, i) => list.map(x => x + T + i)), ['a10', 'b10', 'c10', 'a21', 'b21', 'c21']);
  const boss = [sketch('S3', rect(-50, -5, -40, 5), top), { id: 'B', type: 'pad', name: 'Boss', sketch: 'S3', limit1: { value: 10 } }, sketch('S4', rect(-48, -3, -42, 3), { k: 'face', f: 'B:end' }), { id: 'K', type: 'pocket', name: 'Cut', sketch: 'S4', limit1: { value: 10 } }];
  const names = features => { const q = of(features); return fromFeatures(q.K, q.doc, q.b); }, p = names([...plate(50, 30).slice(0, 2), ...boss, row({ features: ['B', 'K'], count1: 3, step1: 20 })]);
  assert.deepEqual(p.operations.map(o => [o.name, ...(o.features || [])].join(' of ')), ['Pad.1', 'Boss', 'Cut', 'R of Boss', 'R_2 of Cut']);
  const again = new Kernel(oc), made = again.build({ features: toFeatures(p), parameters: [] }); assert.deepEqual(made.errors, {}); near(again.volume(made.state.body.shape), PLATE + 3 * (1000 - 360));
  // Bosses that overlap, 15 x 10 together: the second fills half of the first opening, 3 x 6 of it stay beside the second with 6 x 6.
  const close = names([...plate(50, 30).slice(0, 2), ...boss, row({ features: ['B', 'K'], count1: 2, step1: 5 })]), volume = p => { const b = new Kernel(oc).build({ features: toFeatures(p), parameters: [] }); assert.deepEqual(b.errors, {}); return new Kernel(oc).volume(b.state.body.shape); };
  near(volume(close), PLATE + 10 * (150 - 18 - 36));
  const [p0, b1, c1, b2, c2] = close.operations; near(volume({ ...close, operations: [p0, b1, b2, c1, c2] }), PLATE + 10 * (150 - 66));
});
test('a plan with patterns comes back as patterns of the document', () => {
  for (const features of [[...plate(-45, 10), row()], [...plate(10, 30), row({ dir1: 'Y', flip1: true, count1: 3, step1: 25 })], [...plate(25, 0), ring({ count: 5, mode: 'full', angle: 360 })]]) {
    const q = plan(features), again = toFeatures(q.plan), f = again.at(-1), hole = again.find(g => g.type === 'hole'), r = plan(again);
    assert.deepEqual(f.features, [hole.id]); assert.equal(kinds(r.ops), kinds(q.ops)); assert.deepEqual(r.ops.at(-1), q.ops.at(-1)); near(r.v, q.v);
  }
});
test('a pattern of the whole body stays one', () => {
  for (const [f, n] of [[row({ features: [], count1: 2, step1: 200 }), 2], [row({ features: [], dir1: 'Y', flip1: true, count1: 3, step1: 300 }), 3]]) { const q = plan([...plate(-45, 10), f]), o = q.ops.at(-1); assert.equal(kinds(q.ops), 'pad hole rectpattern'); assert.deepEqual(o.features, []); near(q.v, n * (PLATE - bore)); }
});
test('the feature can stand at any place of its pattern', () => {
  const place = (more, want) => { const b = K0.build({ features: [...plate(0, 0), { id: 'C', type: 'rectpattern', name: 'C', features: ['H'], dir1: 'X', count1: 3, step1: 12, ...more }], parameters: [] }); assert.deepEqual(b.errors, {}); assert.deepEqual(b.state.seen.C.shifts.map(s => s.map(x => Math.round(x))), want); return b; }, K0 = new Kernel(oc);
  place({ at1: 2 }, [[-12, 0, 0], [12, 0, 0]]); place({ at1: 3 }, [[-24, 0, 0], [-12, 0, 0]]); place({}, [[12, 0, 0], [24, 0, 0]]);
  place({ count1: 2, at1: 2, dir2: 'Y', count2: 2, step2: 10, at2: 1 }, [[-12, 0, 0], [-12, 10, 0], [0, 10, 0]]);
  assert.match(Object.values(K0.build({ features: [...plate(0, 0), { id: 'C', type: 'rectpattern', name: 'C', features: ['H'], dir1: 'X', count1: 3, step1: 12, at1: 4 }], parameters: [] }).errors)[0], /one of the places/);
  // The writer has no row of it that it could copy, so the copies go out one by one.
  const q = plan([...plate(0, 0), { id: 'C', type: 'rectpattern', name: 'C', features: ['H'], dir1: 'X', count1: 3, step1: 12, at1: 2 }]); assert.equal(kinds(q.ops), 'pad hole hole hole'); near(q.v, PLATE - 3 * bore);
  const back = toFeatures({ name: 'T', operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: { circle: [0, 0, 40] } }, { kind: 'hole', name: 'B', x: 0, y: 0, diameter: 4, depth: null }, { kind: 'rectpattern', name: 'R', axis: 'X', sense: 1, count: 3, step: 12, at: [2, 1] }] }); assert.deepEqual([back.at(-1).at1, back.at(-1).at2], [2, 1]);
});
