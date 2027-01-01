// node --test tools/cad/planes.test.mjs
// Planes as features of a plan, and sketches that follow a plane or a flat face.
import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { oc, Kernel, lib, rect, circle, spot, sketch } from './load.mjs';

const { planFor, toFeatures, verify } = await lib('plan'), { natural, frameOf, loose, alone } = await lib('planes'), { frameFor, PLANES, dot } = await lib('geom');
const plans = {}, build = f => { const K = new Kernel(oc), doc = { name: 'T', features: f, parameters: [] }, b = K.build(doc); assert.deepEqual(b.errors, {}); return { K, doc, b, shape: b.state.body.shape, V: K.volume(b.state.body.shape) }; };
const make = (name, f) => { const m = build(f), r = planFor(m.K, m.doc, m.b); assert.equal(r.how, 'features', JSON.stringify([r.tried, r.because])); plans[name] = r.plan; return { ...m, r, op: n => r.plan.operations.find(o => o.name === n) }; };
const plate = () => [sketch('S1', rect(-60, -40, 60, 40)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }], top = { k: 'face', f: 'P1:end' };
const plane = (id, more) => ({ id, type: 'plane', name: id, ...more }), near = (a, b, d = 1e-6) => assert.ok(Math.abs(a - b) < d, `${a} ${b}`);
const back = (m, n) => { const f = toFeatures(m.r.plan), again = build(f); near(again.V, m.V, 1e-3); assert.ok(verify(again.K, m.r.plan, m.shape).ok); return f; };

test('the frame of a new sketch is that of the program, also on planes that are nearly level', () => {
  for (const p of Object.values(PLANES)) for (const k of 'ohvn') natural(p.o, p.n)[k].forEach((x, i) => near(x, p[k][i], 1e-15));
  for (const n of [[0, 0, -1], [1, 2, 3], [-1, 0.2, 0], [0.3, 0, -1]]) { const a = natural([5, 6, 7], n), b = frameFor([5, 6, 7], n); for (const k of 'ohvn') a[k].forEach((x, i) => near(x, b[k][i], 1e-12)); }
  for (const n of [[0, -0.01, 1], [0.01, 0, 1], [0, 2e-5, -1], [3e-7, 0, 1]]) { const a = natural([5, 6, 7], n), b = frameFor([5, 6, 7], n); for (const k of 'ohvn') a[k].forEach((x, i) => near(x, b[k][i], 1e-9)); near(dot(b.h, b.n), 0, 1e-15); }
  // The program and CATIA have their axes at the same place there, so an outline goes over as it was drawn.
  const m = make('nearly level', [...plate(), plane('Q', { mode: 'angle', ref: 'XY', axis: 'Y', angle: 0.3 }), sketch('S2', rect(5, 6, 20, 15), 'Q'), { id: 'K', type: 'pocket', name: 'K', sketch: 'S2', symmetric: true, limit1: { value: 50 } }]); assert.deepEqual(new Set(m.op('K').profile.points.map(p => p[0])), new Set([5, 20])); near(m.r.proof.more + m.r.proof.less, 0, 1e-5);
});
test('planes stay features, one on the other, and sketches stay on them', () => {
  const m = make('planes', [...plate(), plane('A', { mode: 'offset', ref: 'XY', offset: 30 }), plane('B', { mode: 'offset', ref: 'A', offset: 5, reverse: true }), plane('C', { mode: 'angle', ref: 'B', axis: 'X', angle: 30 }), plane('D', { mode: 'offset', ref: 'ZX', offset: 70, reverse: true }),
    sketch('S2', rect(0, 0, 10, 10), 'B'), { id: 'P2', type: 'pad', name: 'Down', sketch: 'S2', reverse: true, limit1: { value: 25 } }, sketch('S3', circle(0, 0, 4), 'C'), { id: 'K', type: 'pocket', name: 'Slant', sketch: 'S3', symmetric: true, limit1: { value: 100 } },
    sketch('S4', spot(-50, 10), 'D'), { id: 'H', type: 'hole', name: 'In', sketch: 'S4', reverse: true, diameter: 6, limit: { value: 50 } }, sketch('S5', spot(-20, -20), 'B'), { id: 'H2', type: 'hole', name: 'Down hole', sketch: 'S5', diameter: 6, limit: { value: 15 } }]);
  assert.deepEqual(m.r.plan.operations.filter(o => o.kind === 'plane'), [{ kind: 'plane', name: 'A', of: 'XY', offset: 30 }, { kind: 'plane', name: 'B', of: 'A', offset: -5 }, { kind: 'plane', name: 'C', of: 'B', axis: 'X', angle: 30 }, { kind: 'plane', name: 'D', of: 'ZX', offset: -70 }]);
  assert.deepEqual([m.op('Down').plane, m.op('Down').from, m.op('Down').to, m.op('Slant').plane, m.op('In').plane, m.op('In').down, m.op('Down hole').down, m.op('Down hole').depth], ['B', -25, 0, 'C', 'D', undefined, true, 15]);
  const f = back(m), g = f.filter(q => q.type === 'plane'); assert.deepEqual(g.map(q => [q.mode, !!q.reverse]), [['offset', false], ['offset', true], ['angle', false], ['offset', true]]);
  assert.equal(f.find(q => q.name === 'Down hole').reverse, false); assert.ok(f.filter(q => q.type === 'sketch').slice(1).every(q => g.some(p => p.id === q.support)));
  // Nothing follows in the second form, and it is the same solid.
  const still = loose(m.r.plan); assert.ok(still.operations.every(o => o.kind !== 'plane' && !o.on && !o.down)); near(build(toFeatures(still)).V, m.V, 1e-3);
  const moved = structuredClone(m.r.plan); moved.operations.find(o => o.name === 'A').offset = 31; assert.equal(verify(m.K, moved, m.shape).ok, false);
});
test('a sketch on a flat face follows it: top, bottom, side and the floor of a pocket', () => {
  const lines = rect(-60, -40, 60, 40); lines[5].id = 'x';
  const m = make('faces', [sketch('S1', lines), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }, sketch('S2', rect(-20, -10, 20, 10), top), { id: 'K', type: 'pocket', name: 'Recess', sketch: 'S2', limit1: { value: 8 } }, sketch('S3', rect(-5, -5, 9, 5), { k: 'face', f: 'K:start' }), { id: 'B', type: 'pad', name: 'Boss', sketch: 'S3', limit1: { value: 3 } },
    sketch('S4', spot(30, 10), { k: 'face', f: 'P1:side:x' }), { id: 'H', type: 'hole', name: 'Side', sketch: 'S4', diameter: 6, limit: { value: 12 } }, sketch('S5', rect(30, -30, 50, 5), { k: 'face', f: 'P1:start' }), { id: 'F', type: 'pad', name: 'Foot', sketch: 'S5', limit1: { value: 4 } }, sketch('S6', spot(-40, 20), top), { id: 'T', type: 'hole', name: 'Through', sketch: 'S6', diameter: 6, limit: { mode: 'last' } }]);
  assert.deepEqual(['Recess', 'Boss', 'Side', 'Foot'].map(n => [m.op(n).on.feature, m.op(n).on.face]), [['Pad.1', 'end'], ['Recess', 'start'], ['Pad.1', 'side'], ['Pad.1', 'start']]);
  assert.deepEqual([m.op('Side').down, m.op('Side').x, m.op('Side').y, m.op('Through').plane], [true, 30, 10, 'face']); near(m.V, 192000 - 6400 + 420 + 2800 - 9 * Math.PI * (12 + 20), 1e-3);
  const ops = new Map(m.r.plan.operations.map(o => [o.name, o])), foot = frameOf(m.op('Foot'), ops); assert.deepEqual([foot.o, foot.h, foot.v], [[0, 0, 0], [1, 0, 0], [0, -1, 0]]);
  const f = back(m); assert.equal(f.find(q => q.type === 'sketch' && q.support?.f?.endsWith(':start') && q.support.f !== `${f[1].id}:start`).support.k, 'face');
});
test('what a name does not reach keeps its place without following', () => {
  const beside = [...plate(), sketch('S2', rect(60, -10, 90, 10)), { id: 'P2', type: 'pad', name: 'Pad.2', sketch: 'S2', limit1: { value: 20 } }], cut = s => [s, { id: 'K', type: 'pocket', name: 'K', sketch: 'S3', limit1: { value: 5 } }];
  const a = make('joined', [...beside, ...cut(sketch('S3', rect(-5, -5, 5, 5), top))]); assert.equal(a.op('K').plane, 'XY'); assert.throws(() => alone({ feature: 'Pad.1', face: 'end' }, new Map(a.r.plan.operations.map(o => [o.name, o]))), /same plane/);
  const on = plane('Q', { mode: 'offset', ref: top, offset: 4 }), b = make('from a face', [...plate(), on, sketch('S3', rect(-5, -5, 5, 5), 'Q'), { id: 'K', type: 'pad', name: 'K', sketch: 'S3', reverse: true, limit1: { value: 4 } }]); assert.deepEqual([b.op('K').plane, b.r.plan.operations.length], ['XY', 2]);
  const c = make('across', [...plate(), plane('Q', { mode: 'angle', ref: 'XY', axis: 'Z', angle: 30 }), ...cut(sketch('S3', rect(-5, -5, 5, 5), 'Q'))]); assert.equal(c.r.plan.operations.filter(o => o.kind === 'plane').length, 0);
});
test('shafts about an axis of their plane, and copies in a pattern', () => {
  const m = make('turned', [plane('Q', { mode: 'offset', ref: 'YZ', offset: 15 }), sketch('S1', rect(5, 0, 20, 30), 'Q'), { id: 'R', type: 'shaft', name: 'Shaft.1', sketch: 'S1', axis: 'V' }, sketch('S2', rect(18, 10, 25, 14), 'Q'), { id: 'G', type: 'groove', name: 'Groove.1', sketch: 'S2', axis: 'V', angle1: 90, angle2: 20 }]);
  assert.deepEqual(m.r.plan.operations.map(o => [o.kind, o.plane, o.axis]), [['plane', undefined, undefined], ['shaft', 'Q', 'V'], ['groove', 'Q', 'V']]); near(m.V, Math.PI * (375 * 30 - 110 / 360 * 76 * 4), 1e-3); back(m);
  const r = make('copies', [...plate(), plane('Q', { mode: 'offset', ref: 'XY', offset: 20 }), sketch('S2', spot(25, 0), 'Q'), { id: 'H', type: 'hole', name: 'Hole.1', sketch: 'S2', diameter: 6, limit: { value: 9 } }, { id: 'C', type: 'rectpattern', name: 'RP', features: ['H'], dir1: 'X', count1: 2, step1: 20, dir2: 'Y', count2: 1, step2: 10 }]);
  assert.deepEqual(r.r.plan.operations.slice(2).map(o => [o.kind, o.plane, !!o.on, !!o.down]), [['hole', 'Q', false, true], ['rectpattern', undefined, false, false]]); near(r.V, 192000 - 2 * 81 * Math.PI, 1e-3); back(r);
});
test.after(() => { if (process.env.CATRE_PLANS224) writeFileSync(process.env.CATRE_PLANS224, JSON.stringify(plans)); });
