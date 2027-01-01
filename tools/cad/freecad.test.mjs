// node --test tools/cad/freecad.test.mjs
// Files in examples/exchange were made by a script in FreeCAD 26.3. Their volumes are what FreeCAD reported.
// Files written here were opened in the same FreeCAD, touched, recomputed and compared. See docs/CAD.md.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { oc, Kernel, lib } from './load.mjs';

const { read, write, parse } = await lib('freecad'), { zip, unzip } = await lib('zip'), { EXAMPLES } = await lib('examples'), near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6 * b, `${a} against ${b}`);
const open = async bytes => { const K = new Kernel(oc), r = await read(K, bytes, 'x'), b = new Kernel(oc).build({ features: r.features, parameters: [] }); assert.deepEqual(b.errors, {}); return { ...r, volume: K.volume(b.state.body.shape), kinds: r.features.map(f => f.type).filter(t => t !== 'sketch' && t !== 'plane') }; };
const file = n => new Uint8Array(readFileSync(new URL(`../../examples/exchange/${n}.FCStd`, import.meta.url)));

for (const [name, volume, kinds] of [['pad_pocket_hole_fillet_pattern', 26884.614387538164, ['pad', 'pocket', 'hole', 'fillet', 'rectpattern']], ['chamfer_thickness', 4576.108279067559, ['pad', 'chamfer', 'shell']], ['revolution_groove_polar', 31466.977416518806, ['shaft', 'groove', 'pocket', 'circpattern']]])
  test(`FreeCAD file ${name} keeps its features and volume`, async () => { const r = await open(file(name)); near(r.volume, volume); assert.deepEqual(r.kinds, kinds); assert.deepEqual(r.notes, []); });
test('an unknown feature comes in as a solid and what follows stays editable', async () => { const r = await open(file('slot_box_pocket')); near(r.volume, 2977.9468311620644); assert.deepEqual(r.kinds, ['solid', 'pocket']); assert.match(r.notes[0], /AdditiveBox/); });
test('a value that contradicts the stored shape is noticed', async () => {
  const parts = await unzip(file('pad_pocket_hole_fillet_pattern')), xml = new TextDecoder().decode(parts.get('Document.xml'));
  const i = xml.indexOf('<Property name="Length"', xml.indexOf('<Object name="Pocket"', xml.indexOf('<ObjectData'))), changed = xml.slice(0, i) + xml.slice(i).replace('4.0000000000000000', '5.0000000000000000');
  assert.notEqual(changed, xml); parts.set('Document.xml', new TextEncoder().encode(changed));
  const r = await open(await zip([...parts])); near(r.volume, 26884.614387538164); assert.ok(r.notes.some(n => /instead of/.test(n)), r.notes.join()); assert.equal(r.kinds[0], 'solid');
});
for (const [name, d] of Object.entries(EXAMPLES)) test(`"${name}" goes to FreeCAD and back`, async () => {
  const K = new Kernel(oc), doc = { name, parameters: d.parameters, features: structuredClone(d.features) }, want = K.volume(K.build(doc).state.body.shape), { bytes, notes } = await write(K, doc, n => K.build(doc, n)); assert.deepEqual(notes, []);
  const r = await open(bytes); near(r.volume, want); assert.ok(!r.kinds.includes('solid'), r.notes.join()); assert.ok(r.features.filter(f => f.type === 'sketch').some(f => f.constraints.length > 1));
});
test('no archive, a damaged archive and no document are refused', async () => {
  const K = new Kernel(oc); await assert.rejects(read(K, new Uint8Array(30), 'x'), /ZIP/); await assert.rejects(read(K, await zip([['a.txt', 'x']]), 'x'), /no FreeCAD document/);
  assert.equal(parse('<a b="1 &lt; 2"><c/></a>').kids[0].at.b, '1 < 2');
});
