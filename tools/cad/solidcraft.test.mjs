// node --test tools/cad/solidcraft.test.mjs
// The designs here are written by hand after the open source format of SolidCraft (see docs/CAD.md).
import test from 'node:test';
import assert from 'node:assert/strict';
import { oc, Kernel, lib } from './load.mjs';

const { read, write } = await lib('solidcraft'), { unzip } = await lib('zip'), { EXAMPLES } = await lib('examples'), near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6 * b, `${a} against ${b}`);
const open = async d => { const r = await read(new Kernel(oc), d instanceof Uint8Array ? d : new TextEncoder().encode(JSON.stringify(d))), K = new Kernel(oc), b = K.build({ features: r.features, parameters: r.parameters }); assert.deepEqual(b.errors, {}); return { ...r, volume: K.volume(b.state.body.shape), box: K.box?.(b.state.body.shape), kinds: r.features.map(f => f.type).filter(t => t !== 'sketch' && t !== 'plane') }; };
const box = { id: 1, name: 'Box1', type: 'box', suppressed: false, operation: 'new_body', corner: [0, 0, 0], length: '40 mm', width: '30', height: 'h' }, file = (...features) => ({ format: 'solidcraft/40', name: 't', units: 'mm', params: [{ name: 'h', expr: '20 mm', unit: 'mm', model: false }], features: [box, ...features] }), full = 24000;
const circle = (id, plane, x, y, r) => ({ id, name: `Sketch${id}`, type: 'sketch', plane, sketch: { points: [{ id: 'origin', pos: [0, 0], fixed: true }, { id: 'm', pos: [x, y] }], curves: [{ id: 'c1', type: 'circle', c: 1, r }], constraints: [{ id: 'k', type: 'diameter', c: 0, value: 2 * r }] } });

test('a box with a parameter, a fillet, a chamfer and holes', async () => {
  const r = await open(file({ id: 2, name: 'F', type: 'fillet', edges: [[0, 0, 10]], radius: '3' }, { id: 3, name: 'H', type: 'hole', position: [20, 15, 20], direction: [0, 0, -1], diameter: '6', depth: '10', hole: { type: 'counterbore', cb_diameter: '10', cb_depth: '4' } }, { id: 4, name: 'T', type: 'hole', position: [30, 15, 20], direction: [0, 0, -1], diameter: '5', hole: { type: 'simple' } }));
  near(r.volume, full - 20 * 9 * (1 - Math.PI / 4) - Math.PI * (9 * 6 + 25 * 4) - Math.PI * 6.25 * 20); assert.deepEqual(r.kinds, ['pad', 'fillet', 'hole', 'hole']); assert.equal(r.parameters[0].name, 'h'); assert.equal(r.features.find(f => f.type === 'pad').limit1.value, 'h'); assert.deepEqual(r.notes, []);
});
test('the XZ plane turned over at format 6', async () => {
  // At (x, 5) the boss stands at z = -5 in the newer form and at z = 5 in the older one, where it hides in the box.
  const boss = { id: 3, name: 'E', type: 'extrude', sketch: 2, profiles: { type: 'all' }, extent: { distance: '30', direction: 'symmetric', convention: 'total_distance' }, operation: 'join' }, s = circle(2, { type: 'origin', name: 'XZ' }, 20, 5, 3), now = await open(file(s, boss)), old = await open({ ...file(s, boss), format: 'solidcraft/5' });
  near(now.volume, full + Math.PI * 9 * 30); near(old.volume, full + Math.PI * 9 * 15);
});
test('distances to both sides, with an offset and below zero', async () => {
  const s = circle(2, { type: 'offset', base: { type: 'origin', name: 'XY' }, distance: 'h' }, 20, 15, 5), e = (extent, operation) => file(s, { id: 3, name: 'E', type: 'extrude', sketch: 2, profiles: { type: 'curves', loops: [['c1']] }, extent, operation }), A = Math.PI * 25;
  near((await open(e({ distance: '-8', direction: 'positive' }, 'cut'))).volume, full - 8 * A); near((await open(e({ distance: '8', direction: 'negative' }, 'cut'))).volume, full - 8 * A); near((await open(e({ distance: '7', direction: 'positive', start_offset: '-2' }, 'join'))).volume, full + 5 * A); near((await open(e({ distance: '6', distance2: '4', direction: 'positive' }, 'join'))).volume, full + 6 * A); near((await open(e({ distance: '5', direction: 'symmetric' }, 'cut'))).volume, full - 5 * A);
});
test('a pattern and a mirror repeat their feature', async () => {
  const s = circle(2, { type: 'origin', name: 'XY' }, 5, 5, 2), e = { id: 3, name: 'E', type: 'extrude', sketch: 2, profiles: { type: 'all' }, extent: { distance: '20', direction: 'positive' }, operation: 'cut' }, A = Math.PI * 4 * 20;
  near((await open(file(s, e, { id: 4, name: 'P', type: 'pattern', features: [3], pattern: { type: 'rectangular', dir1: [1, 0, 0], count1: '3', spacing1: '10', dir2: [0, 1, 0], count2: '2', spacing2: '10' } }))).volume, full - 6 * A);
  near((await open(file(s, e, { id: 4, name: 'M', type: 'mirror', features: ['E'], plane: { type: 'offset', base: { type: 'origin', name: 'YZ' }, distance: '20' } }))).volume, full - 2 * A);
});
test('what is not known ends the reading and is named', async () => {
  const r = await open(file({ id: 2, name: 'Dome1', type: 'dome' }, { id: 3, name: 'F', type: 'fillet', edges: [[0, 0, 10]], radius: '3' })); near(r.volume, full); assert.match(r.notes[0], /^Dome1: dome is not read yet\. Reading stopped here, 1 later/);
  await assert.rejects(read(new Kernel(oc), new TextEncoder().encode('{"format":"other/1"}')), /not a SolidCraft design/); await assert.rejects(read(new Kernel(oc), new TextEncoder().encode(JSON.stringify({ ...file(), units: 'in' }))), /lengths in in/);
});
for (const [name, d] of Object.entries(EXAMPLES)) test(`"${name}" goes to SolidCraft and back`, async () => {
  const K = new Kernel(oc), doc = { name, parameters: d.parameters, features: structuredClone(d.features) }, want = K.volume(K.build(doc).state.body.shape), { bytes } = await write(K, doc, n => K.build(doc, n)), r = await open(bytes); near(r.volume, want); assert.deepEqual(r.notes, []);
  const j = JSON.parse(new TextDecoder().decode((await unzip(bytes)).get('document.json'))); assert.ok(j.features.every((f, i) => f.id === i + 1)); for (const f of j.features) if (f.type === 'sketch') for (const c of f.sketch.curves) for (const k of ['a', 'b', 'c']) if (c[k] !== undefined) assert.ok(f.sketch.points[c[k]]);
});
test('a shell opens every piece of a face that was divided', async () => {
  // A part that was read names both pieces at once. The room below is 23 x 38 x 9 on each side and 12 x 38 x 2 below the slot.
  const { toFeatures } = await lib('plan'), rect = (a, b, c, d) => ({ points: [[a, b], [c, b], [c, d], [a, d]], edges: [['line'], ['line'], ['line'], ['line']] }), K = new Kernel(oc);
  const doc = { name: 'T', parameters: [], features: toFeatures({ name: 'T', operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: rect(0, 0, 60, 40) }, { kind: 'pocket', name: 'K', plane: 'XY', from: 4, to: 10, profile: rect(25, -1, 35, 41) }, { kind: 'shell', name: 'S', inside: 1, outside: 0, faces: [{ feature: 'A', face: 'end' }] }] }) };
  const made = await write(K, doc, n => K.build(doc, n)); near((await open(made.bytes)).volume, 24000 - 2400 - 2 * 23 * 38 * 9 - 12 * 38 * 2);
});
