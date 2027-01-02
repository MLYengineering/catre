// node --test tools/cad/words.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { lib } from './load.mjs';

const { kindOf } = await lib('words');
test('every kind of operation a plan can hold has words in the list after saving', () => {
  const face = { feature: 'Pad.1', face: 'end' }, all = { pad: { plane: 'XY' }, pocket: { plane: 'face', on: face }, hole: { diameter: 5 }, shaft: {}, groove: {}, rib: {}, slot: {}, fillet: { radius: 2, edges: [[1, 2]] }, chamfer: { length: 1, edges: [[1], [1, 2], [1, 3]] }, mirror: { plane: 'YZ' }, rectpattern: { axis: 'X', sense: -1, count: 3, step: 10 }, circpattern: { axis: 'Z', count: 4 }, thread: { diameter: 10, pitch: 1.5 }, shell: { inside: 2, faces: [face] }, plane: { of: 'XY', offset: -5 }, solid: {}, body: {}, add: { body: 'Body.2' }, remove: { body: 'Body.2' }, intersect: { body: 'Body.2' } };
  for (const [kind, more] of Object.entries(all)) assert.doesNotMatch(kindOf({ kind, name: 'x', ...more }), /undefined|NaN/, kind);
  assert.equal(kindOf({ kind: 'pocket', ...all.pocket }), 'Pocket on a face of Pad.1'); assert.equal(kindOf({ kind: 'pad', plane: 'Plane.1' }), 'Pad on Plane.1'); assert.equal(kindOf({ kind: 'plane', ...all.plane }), 'Plane, -5 mm from xy');
  assert.match(kindOf({ kind: 'chamfer', ...all.chamfer }), /, 1 face and 2 edges$/); assert.match(kindOf({ kind: 'fillet', ...all.fillet }), /, 1 edge$/);
  assert.match(kindOf({ kind: 'chamfer', length: 6, length2: 3, edges: [[1, 2]] }), /6 × 3, 1 edge$/); assert.match(kindOf({ kind: 'chamfer', length: 6, angle: 30, edges: [[1, 2]] }), /6 × 30°/);
  assert.match(kindOf({ kind: 'rectpattern', ...all.rectpattern, dir2: [0, 0, -1], count2: 2, step2: 5 }), /, and 2 times along −Z, step 5$/);
  // The kinds the writer knows are read from its source, so that a new one cannot be forgotten here.
  const py = f => readFileSync(new URL(`../../${f}`, import.meta.url), 'utf8'), native = /^NATIVE = \((.*)\)/m.exec(py('catre/studio.py'))[1].match(/\w+/g); for (const kind of native) assert.ok(all[kind], kind);
});
