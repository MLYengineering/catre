// node --test tools/cad/volume.test.mjs
// Which integral of the modeller can be trusted on which faces. The fine measure has to hold on all of them.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures } = await lib('plan'), PI = Math.PI, K = new Kernel(oc), shape = ops => { const b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); assert.deepEqual(b.errors, {}); return b.state.body.shape; }, near = (v, want, e) => assert.ok(Math.abs(v / want - 1) < e, `${v} against ${want}`);
const ROD = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 100, profile: { circle: [0, 0, 50] } }, drill = (r, z) => ({ kind: 'hole', name: `H${z}`, plane: 'frame', frame: [[55, 0, z], [0, 1, 0], [0, 0, -1]], x: 0, y: 0, diameter: 2 * r, depth: null, down: false });
// What a bore of r takes right through a rod of R: twice the integral of the chord over the disc.
const through = (R, r) => { let s = 0; const n = 20000; for (let i = 0; i < n; i++) { const a = PI * (i + .5) / n, y = r * Math.cos(a); s += 2 * Math.sqrt(R * R - y * y) * 2 * r * Math.sin(a) * r * Math.sin(a) * PI / n; } return s; };
test('bores through a rod, where the quick measure is too rough', () => {
  const s = shape([ROD, drill(15, 20), drill(12, 50), drill(9, 80)]), want = PI * 2500 * 100 - through(50, 15) - through(50, 12) - through(50, 9);
  near(K.volume(s, true), want, 1e-8); near(K.props(s, true).volume, want, 1e-8); assert.ok(Math.abs(K.volume(s) / want - 1) > 1e-7);
});
test('a surface that is no simple one, where the adaptive measure is too rough', () => {
  const s = shape([{ kind: 'rib', name: 'R', plane: 'ZX', profile: { ellipse: [[0, 0], [4, 0], [0, 2]] }, path: { plane: 'XY', points: [[0, 0], [0, 50]], edges: [['line']], open: true } }]), g = new oc.GProp_GProps(); near(K.volume(s, true), 8 * PI * 50, 1e-9);
  oc.BRepGProp.VolumeProperties(s, g, 1e-7, false, false); assert.ok(Math.abs(g.Mass() / (8 * PI * 50) - 1) > 1e-6);
});
test('a ring, where the best measure would take seconds', () => { const s = shape([{ kind: 'shaft', name: 'S', plane: 'YZ', profile: { circle: [40, 0, 9] }, axis: 'V', angles: [360, 0] }]), t = performance.now(); near(K.volume(s, true), 2 * PI * PI * 40 * 81, 1e-9); assert.ok(performance.now() - t < 500); });
