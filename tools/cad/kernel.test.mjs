// node --test tools/cad/kernel.test.mjs
// The volumes are what CATIA V5R21 measured on the same specimens in the second native session
// (state/native/2026-12-29-r21sp0-session2/session2_report.txt). The report is read here, not copied.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { oc, Kernel, rect, circle, spot, sketch, id } from './load.mjs';

const report = readFileSync(new URL('../../state/native/2026-12-29-r21sp0-session2/session2_report.txt', import.meta.url), 'latin1');
const native = (name, state = 'built') => { const m = report.match(new RegExp(`^h_${name}\\.${state}\\.volume=(.+)$`, 'm')); assert.ok(m, `no native value for ${name}`); return Number(m[1]) * 1e9; };
const base = (h = 20) => [sketch('S1', rect(-50, -30, 50, 30)), { id: 'P1', type: 'pad', name: 'Pad', sketch: 'S1', limit1: { value: h } }];
const hole = o => [...base(), sketch('S2', spot(0, 0)), { id: 'H', type: 'hole', sketch: 'S2', diameter: 10, limit: { value: 10 }, reverse: true, ...o }];
const plate = (r, limit, h = 16) => [sketch('S1', rect(-70, -40, 70, 40)), { id: 'P1', type: 'pad', sketch: 'S1', limit1: { value: h } }, sketch('S2', circle(0, 0, r)), { id: 'K', type: 'pocket', sketch: 'S2', reverse: true, limit1: limit }];
const top = { k: 'face', f: 'P1:end' };
const ring = () => [...rect(10, 0, 30, 20), { id: 'a0', type: 'point', x: 0, y: 0 }, { id: 'a1', type: 'point', x: 0, y: 40 }, { id: id(), type: 'line', p1: 'a0', p2: 'a1', axis: true }];
const block2 = (h) => [sketch('S1', rect(10, -30, 60, 30)), { id: 'P1', type: 'pad', sketch: 'S1', limit1: { value: h } }, { id: 'M', type: 'mirror', plane: 'YZ' }];
const shaped = (type, o) => [...base(), { id: 'F', type, ...o }];

const SPECIMENS = {
  pad_second: [[base()[0], { ...base()[1], sketch: 'S1', limit2: { value: 5 } }], [base()[0], { ...base()[1], limit2: { value: 8 } }]],
  pad_sym: [[base()[0], { ...base()[1], symmetric: true }], [base()[0], { ...base(25)[1], symmetric: true }]],
  pocket_depth: [plate(15, { value: 10 }), plate(15, { value: 12 })], pocket_through: [plate(15, { value: 10 }), plate(15, { mode: 'last' })], circle_radius: [plate(15, { value: 10 }), plate(18, { value: 10 })],
  hole_blind: [hole({}), hole({ diameter: 12 })], hole_depth: [hole({}), hole({ limit: { value: 14 } })], hole_v: [hole({ bottom: 'v' }), hole({ bottom: 'v', diameter: 12 })],
  hole_through: [hole({ limit: { mode: 'last' } }), hole({ limit: { mode: 'last' }, diameter: 12 })],
  hole_cbore: [hole({ holeType: 'counterbored', headDiameter: 18, headDepth: 5 }), hole({ holeType: 'counterbored', headDiameter: 18, headDepth: 7 })],
  hole_csink: [hole({ holeType: 'countersunk', headAngle: 90, headDepth: 3 }), hole({ holeType: 'countersunk', headAngle: 90, headDepth: 4 })],
  hole_cdrill: [hole({ holeType: 'counterdrilled', headDiameter: 18, headDepth: 5, headAngle: 120 }), hole({ holeType: 'counterdrilled', headDiameter: 18, headDepth: 7, headAngle: 120 })],
  hole_taper: [hole({ holeType: 'tapered', headAngle: 90 }), hole({ holeType: 'tapered', headAngle: 90, diameter: 12 })],
  shaft: [[sketch('S1', ring()), { id: 'R', type: 'shaft', sketch: 'S1' }], [sketch('S1', ring()), { id: 'R', type: 'shaft', sketch: 'S1', angle1: 270 }]],
  mirror: [block2(20), block2(25)],
  fillet: [shaped('fillet', { edges: [top], radius: 3 }), shaped('fillet', { edges: [top], radius: 4 })],
  chamfer: [shaped('chamfer', { edges: [top], length: 2, angle: 45 }), shaped('chamfer', { edges: [top], length: 3, angle: 45 })],
  shell: [shaped('shell', { faces: [top], thickness: 2 }), shaped('shell', { faces: [top], thickness: 3 })],
};
for (const [name, [built, edited]] of Object.entries(SPECIMENS)) test(`${name} has the volume CATIA measured, before and after the edit`, () => {
  // One modeller for both, so the second build also checks what is kept from the first.
  const K = new Kernel(oc);
  for (const [features, state] of [[built, 'built'], [edited, 'updated']]) {
    const r = K.build({ features, parameters: [] }), want = native(name, state);
    assert.deepEqual(r.errors, {});
    const got = K.volume(r.state.body.shape);
    assert.ok(Math.abs(got - want) < 1e-7 * want, `${state}: ${got} against ${want}`);
  }
});
test('a wrong convention would be seen: the depth of a pointed hole does not reach the tip', () => {
  const K = new Kernel(oc), r = K.build({ features: hole({ bottom: 'v', limit: { value: 10 - 5 / Math.tan(Math.PI / 3) } }), parameters: [] });
  assert.ok(Math.abs(K.volume(r.state.body.shape) - native('hole_v')) > 100);
});
test('an edge is found again after the sketch under it changed', () => {
  const K = new Kernel(oc), lines = rect(-50, -30, 50, 30), mk = w => { const e = structuredClone(lines); e[1].x = e[2].x = w; return [sketch('S1', e), base()[1], { id: 'F', type: 'fillet', radius: 5, edges: [{ k: 'edge', f: [`P1:side:${lines[4].id}`, `P1:side:${lines[5].id}`].sort(), at: [50, -30, 10] }] }]; };
  for (const w of [50, 80]) { const r = K.build({ features: mk(w), parameters: [] }); assert.deepEqual(r.errors, {}); const v = K.volume(r.state.body.shape), want = (w + 50) * 60 * 20 - (1 - Math.PI / 4) * 25 * 20; assert.ok(Math.abs(v - want) < 1e-6 * want, `${v} ${want}`); }
});
test('a feature that fails says why and leaves the part as it was', () => {
  const K = new Kernel(oc), r = K.build({ features: shaped('fillet', { edges: [top], radius: 300 }), parameters: [] });
  assert.match(r.errors.F, /radius/); assert.ok(Math.abs(K.volume(r.state.body.shape) - 120000) < 1e-6);
  const open = K.build({ features: [sketch('S', rect(0, 0, 9, 9).slice(0, 7)), { id: 'P', type: 'pad', sketch: 'S', limit1: { value: 5 } }], parameters: [] });
  assert.match(open.errors.P, /open/);
});
