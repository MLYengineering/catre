// node --test tools/cad/plan.test.mjs
// Plans for the CATPart writer. With CATRE_PLANS=FILE the plans are also written there for the Python tests.
import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { oc, Kernel, lib, rect, circle, spot, sketch } from './load.mjs';

const { planFor, verify, recognise, toFeatures } = await lib('plan'), { EXAMPLES } = await lib('examples'), { settle } = await lib('solver'), { evaluate, scopeOf } = await lib('expr');
const top = { k: 'face', f: 'P1:end' }, plans = {};
const make = (name, features, parameters = []) => { const K = new Kernel(oc), doc = { name, features, parameters }, b = K.build(doc); assert.deepEqual(b.errors, {}, name); return { K, b, r: planFor(K, doc, b) }; };

for (const [name, d] of Object.entries(EXAMPLES)) test(`example "${name}" is solved, built and planned as it says`, () => {
  const { scope } = scopeOf(d.parameters), features = structuredClone(d.features);
  for (const f of features.filter(f => f.type === 'sketch')) { assert.equal(new Set(f.constraints.map(c => c.id)).size, f.constraints.length, 'constraint ids'); const s = settle(f, v => evaluate(v, scope)); assert.ok(s.ok, `${f.name}: ${s.why}`); assert.equal(s.free, 0, `${f.name} is fully constrained`); assert.equal(s.redundant.size, 0, `${f.name} has no constraint twice`); }
  const { r } = make(name, features, d.parameters);
  if (name.startsWith('Turned')) { assert.equal(r.plan, null); assert.ok(r.tried.length); } else { assert.ok(r.proof.ok); plans[name] = r.plan; }
});
test('features on top, from the side and in patterns keep their names', () => {
  const { r } = make('mixed', [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }, sketch('S2', rect(-20, -10, 20, 10), top), { id: 'K', type: 'pocket', name: 'Recess', sketch: 'S2', limit1: { value: 8 } },
    sketch('S3', spot(45, 25), top), { id: 'H', type: 'hole', name: 'Hole.1', sketch: 'S3', diameter: 8, limit: { mode: 'last' }, holeType: 'counterbored', headDiameter: 14, headDepth: 5 }, { id: 'RP', type: 'rectpattern', name: 'RP', features: ['H'], dir1: 'X', flip1: true, count1: 2, step1: 90, dir2: 'Y', flip2: true, count2: 2, step2: 50 },
    sketch('S4', circle(0, 10, 3), 'YZ'), { id: 'C', type: 'pocket', name: 'Cross', sketch: 'S4', symmetric: true, limit1: { value: 70 } }]);
  assert.equal(r.how, 'features'); assert.ok(r.plan.operations.some(o => o.name === 'Cross' && o.plane === 'YZ')); plans.mixed = r.plan;
});
test('threads, heads and pointed bottoms stay holes from every side, and sketches stay on slanted planes', () => {
  const side = { k: 'face', f: 'P1:side:x' }, lines = rect(-60, -40, 60, 40); lines[5].id = 'x';
  const { r } = make('sides', [sketch('S1', lines), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 30 } },
    sketch('S2', spot(-40, 20), top), { id: 'H1', type: 'hole', name: 'Tapped', sketch: 'S2', diameter: 8.376, limit: { value: 18 }, bottom: 'v', bottomAngle: 120, thread: { designation: 'M10', pitch: 1.5, depth: 12 } },
    sketch('S3', spot(10, 15), side), { id: 'H2', type: 'hole', name: 'Side', sketch: 'S3', diameter: 6, limit: { value: 12 }, holeType: 'counterbored', headDiameter: 10, headDepth: 3 },
    { id: 'M', type: 'mirror', name: 'M', plane: 'YZ', features: ['H1', 'H2'] },
    { id: 'Q', type: 'plane', name: 'Plane.1', mode: 'angle', ref: 'XY', axis: 'X', angle: 30 }, sketch('S4', rect(-5, -10, 15, 10), 'Q'), { id: 'K', type: 'pocket', name: 'Slanted', sketch: 'S4', symmetric: true, limit1: { value: 4 } }]);
  assert.equal(r.how, 'features', JSON.stringify(r.because)); const o = n => r.plan.operations.find(q => q.name === n);
  assert.deepEqual([o('Tapped').plane, o('Tapped').thread.diameter, o('Tapped').bottom, o('Side').counterbore], ['frame', 10, 120, [10, 3]]);
  assert.equal(o('Slanted').plane, 'frame'); assert.equal(r.plan.operations.filter(q => q.kind === 'hole').length, 4); plans.sides = r.plan;
});
test('the constraints of a sketch go along by edge, corner and centre', () => {
  const s = structuredClone(EXAMPLES['Mounting bracket'].features.find(f => f.name === 'Sketch.3')); s.support = 'XY'; const { r } = make('kept', [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 9 } }, s, { id: 'K', type: 'pocket', name: 'K', sketch: s.id, reverse: true, limit1: { mode: 'last' } }]);
  const kinds = r.plan.operations[1].profile.constraints.map(c => c[0]).sort(); assert.deepEqual(kinds, ['distance', 'distance', 'horizontal', 'radius']);
});
test('a rounded plate is read from its solid, a fillet along the top is refused', () => {
  const plate = [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }];
  const { r } = make('rounded', [...plate, { id: 'F', type: 'fillet', name: 'F', radius: 10, edges: [[60, 40], [-60, 40], [60, -40], [-60, -40]].map(([x, y]) => ({ k: 'edge', at: [x, y, 10] })) }]);
  assert.equal(r.how, 'solid'); assert.equal(r.plan.operations.length, 1); assert.equal(r.plan.operations[0].profile.edges.filter(e => e[0] === 'arc').length, 4); plans.rounded = r.plan;
  assert.equal(make('domed', [...plate, { id: 'F', type: 'fillet', name: 'F', radius: 3, edges: [top] }]).r.plan, null);
});
test('the comparison sees a pocket at the wrong place although the volume is the same', () => {
  const { K, b, r } = make('moved', [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }, sketch('S2', circle(20, 0, 8)), { id: 'K', type: 'pocket', name: 'K', sketch: 'S2', reverse: true, limit1: { value: 8 } }]);
  const wrong = structuredClone(r.plan); wrong.operations[1].profile.circle[0] = -20;
  const p = verify(K, wrong, b.state.body.shape); assert.equal(p.ok, false); assert.ok(Math.abs(p.volume - p.planned) < 1e-6 && p.more > 100 && p.less > 100);
});
test('a solid goes through STEP and comes back as features', () => {
  const { K, b } = make('step', structuredClone(EXAMPLES['Flange with bolt circle'].features), EXAMPLES['Flange with bolt circle'].parameters), text = K.step(b.state.body.shape, 'Flange');
  assert.match(text, /ISO-10303-21/);
  const again = new Kernel(oc), shape = again.fromStep(new TextEncoder().encode(text)), plan = recognise(again, shape, 'Flange'); assert.ok(verify(again, plan, shape).ok);
  const r = new Kernel(oc).build({ features: toFeatures(plan), parameters: [] }); assert.deepEqual(r.errors, {}); plans.fromStep = plan;
});
test.after(() => { if (process.env.CATRE_PLANS) writeFileSync(process.env.CATRE_PLANS, JSON.stringify(plans)); });
