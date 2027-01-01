// node --test tools/cad/rounded.test.mjs
// Fillets and chamfers on whole faces, and on a face that several features share. Volumes are worked out by hand.
import test from 'node:test';
import assert from 'node:assert/strict';
import { oc, Kernel, lib, rect, circle, sketch } from './load.mjs';

const { alike, planFor, toFeatures } = await lib('plan'), PI = Math.PI, near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) < e * Math.abs(b), `${a} against ${b}`);
const build = f => { const K = new Kernel(oc), doc = { name: 'T', features: f, parameters: [] }, b = K.build(doc); assert.deepEqual(b.errors, {}); return { K, doc, b, v: K.volume(b.state.body.shape) }; };
const made = f => { const m = build(f), r = planFor(m.K, m.doc, m.b); assert.equal(r.how, 'features', String(r.because || r.tried)); near(build(toFeatures(r.plan)).v, m.v); return { ...m, plan: r.plan, op: r.plan.operations.at(-1) }; };
const dim = value => ({ mode: 'dim', value }), rod = [sketch('S1', circle(0, 0, 20)), { id: 'P', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: dim(30) }], top = { k: 'face', f: 'P:end' };
const block = [sketch('S1', rect(0, 0, 60, 40)), { id: 'P', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: dim(20) }], side = (s, n) => block[0].entities.filter(e => e.type === 'line')[n].id;

test('a whole face goes out and comes back as one face', () => {
  const c = made([...rod, { id: 'C', type: 'chamfer', name: 'Chamfer.1', mode: 'angle', length: 3, angle: 45, edges: [top] }]); assert.deepEqual(c.op.edges, [[{ feature: 'Pad.1', face: 'end' }]]);
  // The ring that a chamfer takes from a rod: a triangle 3 x 3 turned about the axis, its middle 19 from it.
  near(c.v, PI * 400 * 30 - 4.5 * 2 * PI * 19); assert.deepEqual(toFeatures(c.plan).at(-1).edges[0].k, 'face');
  const f = made([...block, { id: 'F', type: 'fillet', name: 'EdgeFillet.1', radius: 2, edges: [top] }]); assert.equal(f.op.edges.length, 1); near(f.v, build([...block, { id: 'F', type: 'fillet', name: 'F', radius: 2, edges: [0, 1, 2, 3].map(n => ({ k: 'edge', f: ['P:end', `P:side:${side(0, n)}`].sort() })) }]).v);
});
test('a whole face beside single edges', () => {
  const one = { k: 'edge', f: [`P:side:${side(0, 0)}`, 'P:start'].sort() }, m = made([...block, { id: 'C', type: 'chamfer', name: 'C', mode: 'angle', length: 2, angle: 45, edges: [one, top] }]);
  assert.deepEqual(m.op.edges.map(e => e.length), [1, 2]);
  // The top 2 mm are a prismatoid between 60 x 40 and 56 x 36 with 58 x 38 in the middle. Below one prism is gone.
  near(m.v, 48000 - (4800 - 2 / 6 * (2400 + 4 * 2204 + 2016)) - 2 * 60);
});
test('a face that was divided is named edge by edge', () => {
  const f = made([...block, sketch('S2', rect(20, -5, 30, 45)), { id: 'K', type: 'pocket', name: 'Pocket.1', sketch: 'S2', reverse: true, limit1: dim(0), limit2: dim(0) }].slice(0, 2).concat([sketch('S2', rect(20, 10, 30, 30)), { id: 'K', type: 'pocket', name: 'Pocket.1', sketch: 'S2', reverse: true, limit1: { mode: 'last' } }, { id: 'F', type: 'fillet', name: 'F', radius: 1, edges: [top] }]));
  assert.deepEqual(f.op.edges, [[{ feature: 'Pad.1', face: 'end' }]]);
  const two = build([...block, sketch('S2', rect(20, -5, 30, 45)), { id: 'K', type: 'pocket', name: 'Pocket.1', sketch: 'S2', reverse: true, limit1: { mode: 'last' } }]); assert.equal(two.b.state.body.names.filter(n => n === 'P:end').length, 2); assert.deepEqual(two.K.wholes(two.b.state.body, [top]).faces, [null]);
});
test('any name of a shared face finds it', () => {
  const plan = { name: 'T', operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 15, profile: { points: [[0, 0], [60, 0], [60, 40], [0, 40]], edges: [['line'], ['line'], ['line'], ['line']] } }, { kind: 'pad', name: 'B', plane: 'XY', from: 15, to: 50, profile: { points: [[0, 0], [10, 0], [10, 40], [0, 40]], edges: [['line'], ['line'], ['line'], ['line']] } }] };
  const a = { feature: 'A', face: 'side', at: [[0, 40], [0, 0]] }, b = { ...a, feature: 'B' }, V = 36000 + 14000;
  for (const wall of [{ ...a, also: [b] }, { ...b, also: [a] }]) near(build(toFeatures({ ...plan, operations: [...plan.operations, { kind: 'chamfer', name: 'C', length: 4, edges: [[{ feature: 'B', face: 'end' }, wall]] }] })).v, V - 8 * 40);
});
test('a side of a pocket with all its edges rounded', { timeout: 20000 }, () => {
  // Cutting this solid from its own copy kept the kernel busy for ever, and with it the button that saves a CATPart.
  const lines = rect(-13.5, 2.5, 0.5, 14.5), wall = lines.filter(e => e.type === 'line')[3].id;
  const m = made([sketch('S1', circle(0, 0, 35)), { id: 'P', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: dim(27.75) }, sketch('S3', lines, top), { id: 'K', type: 'pocket', name: 'Pocket.1', sketch: 'S3', limit1: dim(6.25) }, { id: 'F', type: 'fillet', name: 'F', radius: 0.75, edges: [{ k: 'face', f: `K:side:${wall}` }] }]);
  assert.deepEqual(m.op.edges.map(e => e.map(t => [t.feature, t.face])), [[['Pocket.1', 'side']]]);
});
test('alike means the same faces at the same places', () => {
  const cut = (x, y) => build([...block, sketch('S2', circle(x, y, 5)), { id: 'K', type: 'pocket', name: 'K', sketch: 'S2', reverse: true, limit1: dim(6) }]), a = cut(15, 20), b = cut(45, 20), c = cut(15, 20), K = a.K; near(a.v, b.v);
  assert.equal(alike(K, a.b.state.body.shape, c.b.state.body.shape), true); assert.equal(alike(K, a.b.state.body.shape, b.b.state.body.shape), false); assert.equal(alike(K, a.b.state.body.shape, build(block).b.state.body.shape), false);
});
