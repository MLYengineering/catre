// Run from the repository root. See docs/REFERENCES.md for the two FreeCAD runs.
import { mkdirSync, writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { oc, Kernel, lib } from '../../tools/cad/load.mjs';

const { EXAMPLES } = await lib('examples');
const { write } = await lib('freecad');
const folder = process.env.CATRE_HOST;
assert(folder, 'Set CATRE_HOST to a new directory');
mkdirSync(folder);
const cases = [
  ['Flange with bolt circle', 'Hole015', 'Diameter', 'h1', 11, 12],
  ['Mounting bracket', 'Pocket016', 'Length', 'k2', 40, 35],
  ['Milled housing', 'Hole016', 'Diameter', 'h1', 9, 10],
  ['Turned shaft with fillets', 'Fillet010', 'Radius', 'f1', 3, 2]
];
function volume(doc) {
  const kernel = new Kernel(oc), built = kernel.build(doc);
  assert.deepEqual(built.errors, {});
  return kernel.volume(built.state.body.shape);
}
const rows = [];
for (const [name, object, prop, id, start, end] of cases) {
  const doc = structuredClone({ ...EXAMPLES[name], name });
  const before = volume(doc);
  const K = new Kernel(oc);
  K.build(doc);
  const { bytes, notes } = await write(K, doc, n => K.build(doc, n));
  assert.deepEqual(notes, []);
  writeFileSync(folder + '/' + object + '.FCStd', bytes, { flag: 'wx' });
  const feature = doc.features.find(f => f.id === id);
  if (prop === 'Length') feature.limit1.value = end;
  else feature[prop.toLowerCase()] = end;
  const after = volume(doc);
  assert(Math.abs(before - after) > 1, name);
  rows.push({ name, object, prop, start, end, before, after });
}
writeFileSync(folder + '/targets.json', JSON.stringify(rows, null, 2), { flag: 'wx' });
