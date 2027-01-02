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
  assert.deepEqual([o('Tapped').plane, o('Tapped').thread.diameter, o('Tapped').bottom, o('Side').counterbore], ['face', 10, 120, [10, 3]]);
  assert.equal(o('Slanted').plane, 'Plane.1'); assert.deepEqual(o('Side').on, { feature: 'Pad.1', face: 'side', at: [[60, -40], [60, 40]] }); assert.equal(r.plan.operations.filter(q => q.kind === 'hole').length, 4); plans.sides = r.plan;
});
test('the constraints of a sketch go along by edge, corner and centre', () => {
  const s = structuredClone(EXAMPLES['Mounting bracket'].features.find(f => f.name === 'Sketch.3')); s.support = 'XY'; const { r } = make('kept', [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 9 } }, s, { id: 'K', type: 'pocket', name: 'K', sketch: s.id, reverse: true, limit1: { mode: 'last' } }]);
  const kinds = r.plan.operations[1].profile.constraints.map(c => c[0]).sort(); assert.deepEqual(kinds, ['distance', 'distance', 'horizontal', 'radius']);
});
const plate = () => [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }], kinds = r => r.plan.operations.map(o => o.kind).join(' ');
test('fillets and chamfers stay features, or become part of the outline when asked for', () => {
  const corners = [...plate(), { id: 'F', type: 'fillet', name: 'F', radius: 10, edges: [[60, 40], [-60, 40], [60, -40], [-60, -40]].map(([x, y]) => ({ k: 'edge', at: [x, y, 10] })) }], { K, b, r } = make('rounded', corners);
  assert.equal(r.how, 'features'); assert.equal(kinds(r), 'pad fillet'); assert.equal(r.plan.operations[1].edges.length, 4); plans.rounded = r.plan;
  const simple = planFor(K, { name: 'rounded', features: corners, parameters: [] }, b, true); assert.equal(simple.how, 'solid'); assert.equal(simple.plan.operations.length, 1); assert.equal(simple.plan.operations[0].profile.edges.filter(e => e[0] === 'arc').length, 4); plans.simple = simple.plan;
  const pocket = [sketch('S2', rect(-20, -10, 20, 10), top), { id: 'K', type: 'pocket', name: 'K', sketch: 'S2', limit1: { value: 8 } }], foot = { k: 'face', f: 'K:start' };
  const d = make('domed', [...plate(), ...pocket, { id: 'F', type: 'fillet', name: 'F', radius: 1.5, edges: [top] }, { id: 'C', type: 'chamfer', name: 'C', mode: 'angle', angle: 45, length: 2, edges: [foot] }]).r;
  assert.ok(d.plan, JSON.stringify(d.tried)); assert.equal(kinds(d), 'pad pocket fillet chamfer'); assert.deepEqual(d.plan.operations.slice(2).map(o => o.edges.map(e => e.length)), [[1], [1]]); plans.domed = d.plan;
  assert.equal(make('two radii', [...plate(), { id: 'F', type: 'fillet', name: 'F', radius: 3, radius2: 5, variable: true, edges: [{ k: 'edge', at: [0, 40, 20] }] }]).r.plan, null);
  const uneven = make('uneven', [...plate(), { id: 'C', type: 'chamfer', name: 'C', mode: 'lengths', length: 3, length2: 5, edges: [{ k: 'edge', at: [60, 40, 10] }] }]).r; assert.equal(uneven.how, 'features'); assert.deepEqual([uneven.plan.operations.at(-1).length, uneven.plan.operations.at(-1).length2].sort(), [3, 5]); plans.uneven = uneven.plan;
});
test('shafts about drawn and given axes, grooves, mirrors, rings and countersunk holes', () => {
  const ring = [...rect(10, 0, 30, 20), { id: 'a0', type: 'point', x: 0, y: 0 }, { id: 'a1', type: 'point', x: 0, y: 40 }, { id: 'ax', type: 'line', p1: 'a0', p2: 'a1', axis: true }], tilted = [...rect(14, 0, 34, 10), { id: 'b0', type: 'point', x: 3, y: 0 }, { id: 'b1', type: 'point', x: 3, y: -9 }, { id: 'bx', type: 'line', p1: 'b0', p2: 'b1', axis: true }];
  const one = make('shaft', [sketch('S1', ring, 'YZ'), { id: 'R', type: 'shaft', name: 'Shaft.1', sketch: 'S1' }, sketch('S2', rect(5, 26, 9, 34), 'YZ'), { id: 'G', type: 'groove', name: 'Groove.1', sketch: 'S2', axis: 'H' }]).r; assert.ok(one.plan, JSON.stringify(one.tried)); assert.equal(kinds(one), 'shaft groove'); assert.deepEqual(one.plan.operations.map(o => [o.plane, o.axis]), [['YZ', 'V'], ['YZ', 'H']]); plans.shaft = one.plan;
  const off = make('off', [{ id: 'Q', type: 'plane', name: 'Plane.1', mode: 'angle', ref: 'XY', axis: 'X', angle: 30 }, sketch('S1', tilted, 'Q'), { id: 'R', type: 'shaft', name: 'Shaft.1', sketch: 'S1' }]).r; assert.deepEqual(off.plan.operations.map(o => o.plane), [undefined, 'frame']); plans.off = off.plan;
  const hole = { id: 'H', type: 'hole', name: 'Hole.1', sketch: 'S2', diameter: 6, limit: { mode: 'last' }, holeType: 'countersunk', headDepth: 2, headAngle: 90 };
  const r = make('ring', [...plate(), sketch('S2', spot(25, 0), top), hole, { id: 'C', type: 'circpattern', name: 'CircPattern.1', features: ['H'], axis: 'Z', count: 4, mode: 'full', angle: 360 }, { id: 'M', type: 'mirror', name: 'Mirror.1', plane: 'XY' }]).r; assert.equal(kinds(r), 'pad hole circpattern mirror'); assert.deepEqual(r.plan.operations[1].countersink, [2, 90]); plans.ring = r.plan;
  const part = make('part ring', [...plate(), sketch('S2', spot(25, 0), top), hole, { id: 'C', type: 'circpattern', name: 'CircPattern.1', features: ['H'], axis: 'Z', count: 3, mode: 'step', angle: 60 }]).r; assert.equal(kinds(part), 'pad hole circpattern'); assert.equal(part.plan.operations[2].step, 60); plans.part = part.plan;
});
test('counterdrilled and tapered holes, also repeated', () => {
  const hole = { id: 'H', type: 'hole', name: 'Hole.1', sketch: 'S2', diameter: 6, limit: { value: 9 } }, drill = { ...hole, holeType: 'counterdrilled', headDiameter: 10, headDepth: 2, headAngle: 90 }, cone = { ...hole, holeType: 'tapered', headAngle: 30 }, row = { id: 'C', type: 'circpattern', name: 'CircPattern.1', features: ['H'], axis: 'Z', count: 4, mode: 'full', angle: 360 };
  const a = make('counterdrilled', [...plate(), sketch('S2', spot(25, 0), top), drill, row]).r; assert.equal(a.how, 'features'); assert.deepEqual(a.plan.operations[1].counterdrill, [10, 2, 90]); plans.drilled = a.plan;
  const b = make('tapered', [...plate(), sketch('S2', spot(25, 0), top), cone]).r; assert.equal(b.how, 'features'); assert.equal(b.plan.operations[1].taper, 30); plans.tapered = b.plan;
  const c = make('tapered through', [...plate(), sketch('S2', spot(25, 0), top), { ...cone, limit: { mode: 'last' } }]).r; assert.ok(c.tried.some(t => /written with a depth/.test(t)) || c.how !== 'features');
});
test('a shell opens faces of pads and pockets', () => {
  const r = make('shell', [...plate(), { id: 'S', type: 'shell', name: 'Shell.1', thickness: 3, faces: [top] }]).r; assert.equal(kinds(r), 'pad shell'); assert.deepEqual(r.plan.operations[1].faces, [{ feature: 'Pad.1', face: 'end' }]); plans.shell = r.plan;
});
test('threads on round pads and pockets go along, one without a known face is named', () => {
  const thread = { id: 'T', type: 'thread', name: 'Thread.1', depth: 12, pitch: 1.5 }, bolt = [sketch('S1', circle(0, 0, 5)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 40 } }], wall = f => { const K = new Kernel(oc), b = K.build({ features: f, parameters: [] }), t = K.topology(b.state.body), i = t.faceInfo.findIndex(q => q.kind === 'cylinder'); return [{ k: 'face', f: b.state.body.names[i], at: t.faceInfo[i].at }]; };
  const a = make('bolt', [...bolt, { ...thread, faces: wall(bolt) }]).r; assert.equal(kinds(a), 'pad thread'); assert.deepEqual([a.plan.operations[1].limit.face, a.plan.operations[1].diameter], ['end', 10]); plans.bolt = a.plan;
  const b = make('bolt from below', [...bolt, { ...thread, faces: wall(bolt), reverse: true }]).r; assert.equal(b.plan.operations[1].limit.face, 'start'); plans.below = b.plan;
  const nut = [...plate(), sketch('S2', circle(0, 0, 4.188), top), { id: 'K', type: 'pocket', name: 'K', sketch: 'S2', limit1: { value: 20 } }], c = make('nut', [...nut, { ...thread, faces: wall(nut) }]).r; assert.equal(kinds(c), 'pad pocket thread'); assert.equal(c.plan.operations[2].diameter, 10); plans.nut = c.plan;
  const d = make('left', [...bolt, { ...thread, faces: wall(bolt), left: true }]).r; assert.equal(kinds(d), 'pad'); assert.deepEqual(d.plan.left, ['Thread.1']);
});
test('a plan with every kind of feature comes back as a document of the same shape', () => {
  for (const n of ['domed', 'shell', 'shaft', 'off', 'ring', 'bolt', 'below', 'nut']) { const K = new Kernel(oc), doc = { name: n, features: toFeatures(plans[n]), parameters: [] }, b = K.build(doc); assert.deepEqual(b.errors, {}, n); const again = planFor(K, doc, b); assert.equal(again.how, 'features', n); assert.equal(kinds(again), plans[n].operations.map(o => o.kind).join(' ')); }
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
