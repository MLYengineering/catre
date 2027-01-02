// node --test tools/cad/chain.test.mjs
// What stands in the bodies of a part CATIA saved: switched off, moved as a whole, nested, behind the work object.
// Volumes and middles by hand.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures, planFor } = await lib('plan'), { settle } = await lib('settle'), { bodiesOf, workAfter } = await lib('features'), { macroFor } = await lib('macro'), freecad = await lib('freecad'), PI = Math.PI;
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e * Math.max(1, Math.abs(b)), `${a} against ${b}`);
const box = (x0, y0, x1, y1) => ({ points: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], edges: [['line'], ['line'], ['line'], ['line']] });
const prism = (name, profile, from, to, kind = 'pad', more = {}) => ({ kind, name, plane: 'XY', from, to, profile, ...more }), body = name => ({ kind: 'body', name }), take = (kind, name, of, into) => ({ kind, name, body: of, ...(into ? { into } : {}) });
const BLOCK = prism('A', box(0, 0, 60, 40), 0, 10), V = 24000, bore = prism('K', { circle: [10, 10, 4] }, 0, 10, 'pocket'), B = PI * 16 * 10;
const doc = ops => ({ name: 'T', features: toFeatures({ name: 'T', operations: ops }), parameters: [] });
const built = ops => { const K = new Kernel(oc), d = doc(ops), { state, errors } = K.build(d), all = Object.fromEntries(K.solids(state).map(([id, b]) => [id === 'main' ? id : d.features.find(f => f.id === id).name, K.volume(b.shape)])), shape = K.solids(state).find(([id]) => id === 'main')?.[1].shape; return { K, d, state, errors: Object.values(errors), all, shape, cog: shape && K.props(shape).cog }; };
const gives = (ops, all, cog) => { const r = built(ops); assert.deepEqual(r.errors, []); assert.deepEqual(Object.keys(r.all).sort(), Object.keys(all).sort()); for (const k in all) near(r.all[k], all[k]); if (cog) cog.forEach((x, i) => near(r.cog[i], x)); return r; };

test('what is switched off is in the document and changes nothing', () => {
  const r = gives([BLOCK, { ...bore, off: true }], { main: V }); assert.equal(r.d.features.at(-1).suppressed, true); assert.equal(r.d.features.at(-2).suppressed, undefined);
  // Switched on again it cuts.
  delete r.d.features.at(-1).suppressed; near(r.K.volume(r.K.build(r.d).state.body.shape), V - B);
  gives([{ ...BLOCK, name: 'Z', off: true }, BLOCK, { kind: 'translate', name: 'T', by: [5, 0, 0], off: true }], { main: V }, [30, 20, 5]);
  // The body of an operation that is off stays beside, and what follows stands in the PartBody.
  gives([BLOCK, body('B'), prism('P', box(0, 0, 10, 10), 0, 30), { ...take('remove', 'R', 'B'), off: true }, bore], { main: V - B, B: 3000 });
});
test('a part that leaves open whether a feature is on takes what its solid says', () => {
  const plan = { name: 'T', operations: [BLOCK, { ...bore, either: [{ off: true }, {}] }] };
  for (const [ops, off] of [[[BLOCK], true], [[BLOCK, bore], undefined]]) { const r = settle(new Kernel(oc), plan, built(ops).shape); assert.equal(r.same, true); assert.equal(r.plan.operations[1].off, off); }
});
test('the whole solid is moved, turned, mirrored and scaled', () => {
  const at = [30, 20, 5], turn = (p, a) => [p[0] * Math.cos(a) - p[1] * Math.sin(a), p[0] * Math.sin(a) + p[1] * Math.cos(a), p[2]];
  gives([BLOCK, { kind: 'translate', name: 'T', by: [3, -4, 5] }], { main: V }, [33, 16, 10]);
  gives([BLOCK, { kind: 'rotate', name: 'T', line: [[0, 0, 0], [0, 0, 1]], angle: 30 }], { main: V }, turn(at, PI / 6));
  // About a line at (60, 0) along -z by a right angle: (x, y) goes to (60 + y, 60 - x).
  gives([BLOCK, { kind: 'rotate', name: 'T', line: [[60, 0, 0], [0, 0, -1]], angle: 90 }], { main: V }, [80, 30, 5]);
  gives([BLOCK, { kind: 'symmetry', name: 'T', at: [[60, 7, 0], [1, 0, 0]] }], { main: V }, [90, 20, 5]);
  gives([BLOCK, { kind: 'scaling', name: 'T', about: [0, 0, 0], ratio: 2 }], { main: 8 * V }, [60, 40, 10]);
  // About the middle it stays there.
  gives([BLOCK, { kind: 'scaling', name: 'T', about: at, ratio: 0.5 }], { main: V / 8 }, at);
  // Features behind it work on the moved solid, and only the body it stands in is moved.
  gives([BLOCK, { kind: 'translate', name: 'T', by: [-20, 0, 0] }, prism('K', { circle: [-15, 10, 4] }, 0, 10, 'pocket')], { main: V - B });
  gives([BLOCK, body('B'), prism('P', box(0, 0, 10, 10), 0, 30), { kind: 'translate', name: 'T', by: [100, 0, 0] }, take('add', 'R', 'B')], { main: V + 3000 }, [(V * 30 + 3000 * 105) / (V + 3000), (V * 20 + 3000 * 5) / (V + 3000), (V * 5 + 3000 * 15) / (V + 3000)]);
});
test('the stored solid tells to which side a solid was moved', () => {
  const by = [0, 0, 25], back = [0, 0, -25], T = { kind: 'translate', name: 'T', by, either: [{}, { by: back }] };
  for (const want of [by, back]) { const r = settle(new Kernel(oc), { name: 'T', operations: [BLOCK, T] }, built([BLOCK, { ...T, by: want }]).shape); assert.equal(r.same, true); assert.deepEqual(r.plan.operations[1].by, want); }
  // At the end of a HybridBody it can be a copy beside the body. Then the solid is where it was.
  for (const [want, off] of [[{}, undefined], [{ off: true }, true]]) { const S = { kind: 'symmetry', name: 'T', at: [[0, 0, 0], [1, 0, 0]] }, r = settle(new Kernel(oc), { name: 'T', operations: [BLOCK, { ...S, either: [{}, { off: true }] }] }, built([BLOCK, { ...S, ...want }]).shape); assert.equal(r.same, true); assert.equal(r.plan.operations[1].off, off); near(new Kernel(oc).props(r.shape).cog[0], off ? 30 : -30); }
  // A part that was not moved is not settled by either.
  assert.equal(settle(new Kernel(oc), { name: 'T', operations: [BLOCK, T] }, built([BLOCK]).shape).same, false);
});
test('a body inside a further body', () => {
  const rod = [body('B'), prism('P', box(0, 0, 20, 20), 0, 30)], pin = [body('C'), prism('Q', { circle: [10, 10, 4] }, 0, 30)], all = [BLOCK, ...rod, ...pin], hole = PI * 16 * 30;
  // The pin is taken from the rod, the rod is added. The block closes the hole as far as it reaches.
  const r = gives([...all, take('remove', 'R', 'C', 'B'), take('add', 'S', 'B')], { main: V + 400 * 20 - PI * 16 * 20 });
  // Flat, the pin would cut the block too.
  gives([...all.slice(0, 3), take('add', 'S', 'B'), ...pin, take('remove', 'R', 'C')], { main: V + 400 * 20 - hole });
  // What follows the inner operation stands in the further body.
  gives([...all, take('remove', 'R', 'C', 'B'), prism('E', box(0, 0, 20, 20), 30, 31)], { main: V, B: 12000 - hole + 400 });
  gives([...all, { ...take('remove', 'R', 'C', 'B'), off: true }, prism('E', box(0, 0, 20, 20), 30, 31), take('add', 'S', 'B')], { main: V + 400 * 21, C: hole });
  gives([BLOCK, body('B'), ...pin, take('add', 'R', 'C', 'B'), take('remove', 'S', 'B')], { main: V - PI * 160 });
  const of = bodiesOf(r.d.features), id = n => r.d.features.find(f => f.name === n).id; assert.deepEqual(['P', 'R', 'S'].map(n => of.get(id(n))), [id('B'), id('B'), 'main']);
  const wrong = built([...all, take('remove', 'R', 'C', 'B'), take('add', 'S', 'B')]).d; wrong.features.find(f => f.name === 'R').into = wrong.features.find(f => f.name === 'C').id; assert.match(Object.values(new Kernel(oc).build(wrong).errors)[0], /choose the body to take/);
  // A body that starts with another one has no record. The writer says so and writes the solid.
  const e = built([BLOCK, body('B'), ...pin, take('add', 'R', 'C', 'B'), take('remove', 'S', 'B')]), again = new Kernel(oc), p = planFor(again, e.d, again.build(e.d)); assert.equal(p.how, 'solid'); assert.match(p.because, /R: a further body that starts with a body cannot be written yet/);
  // The others go as they are, each body right before what takes it.
  const q = built([...all, take('remove', 'R', 'C', 'B'), prism('E', box(0, 0, 20, 20), 30, 31), take('add', 'S', 'B')]), L = new Kernel(oc), w = planFor(L, q.d, L.build(q.d)); assert.equal(w.how, 'features');
  assert.deepEqual(w.plan.operations.map(o => o.into ? `${o.name}>${o.into}` : o.name), ['A', 'B', 'P', 'C', 'Q', 'R>B', 'E', 'S']);
});
test('where the further body and what works in it are both switched off, the part is written from its features', () => {
  const r = built([BLOCK, body('B'), prism('P', box(0, 0, 20, 20), 0, 30), body('C'), prism('Q', box(0, 0, 5, 5), 0, 30), { ...take('remove', 'R', 'C', 'B'), off: true }, bore]), f = r.d.features;
  for (const name of ['B', 'P']) f.find(q => q.name === name).suppressed = true;
  const K = new Kernel(oc), p = planFor(K, r.d, K.build(r.d)); assert.equal(p.how, 'features'); assert.deepEqual(p.plan.operations.map(o => o.name), ['A', 'K', 'C', 'Q']);
});
test('a step back does not leave the work object in another document', () => {
  const of = s => [...s].map(id => ({ id }));
  assert.equal(workAfter(of('abcdef'), 4, of('xy')), null); assert.equal(workAfter(of('abcdef'), 2, of('abcde')), 2); assert.equal(workAfter(of('abcdef'), 3, of('abdef')), 2);
  assert.equal(workAfter(of('abc'), 2, of('ab')), null); assert.equal(workAfter(of('abc'), null, of('ab')), null);
});
test('other formats keep the order of bodies', async () => {
  const all = [BLOCK, body('B'), prism('P', box(0, 0, 20, 20), 0, 30), body('C'), prism('Q', { circle: [10, 10, 4] }, 0, 30), take('remove', 'R', 'C', 'B')], last = take('add', 'S', 'B');
  for (const ops of [all, [...all, last, prism('E', box(0, 0, 5, 5), 30, 31)]]) {
    const { K, d, all: want } = built(ops), { bytes } = await freecad.write(K, d, n => K.build(d, n)), back = await freecad.read(new Kernel(oc), bytes, 'x'), L = new Kernel(oc), r = L.build({ features: back.features, parameters: [] });
    assert.deepEqual(r.errors, {}); assert.deepEqual(L.solids(r.state).map(([, b]) => Math.round(L.volume(b.shape))).sort(), Object.values(want).map(Math.round).sort());
  }
  const said = ops => { const { K, d } = built(ops); return macroFor(K, d, K.build(d)).split('\n').map(l => l.trim()).filter(l => /^Set Body = |AddNew(Add|Remove|Pad)/.test(l)).map(l => l.replace(/\(.*/, '')).join('; '); };
  assert.match(said([...all, last]), /Set Body = (F\d+); Set F\d+ = Solid.AddNewRemove; Set Body = Part.MainBody; Set F\d+ = Solid.AddNewAdd; /);
  assert.match(said([...all.slice(0, 3), { ...last, off: true }, prism('E', box(0, 0, 5, 5), 10, 31)]), /Set Body = Part.MainBody; Set F\d+ = Solid.AddNewPad/);
});
test('the work object before later features', () => {
  const plan = { name: 'T', operations: [BLOCK, prism('P', box(0, 0, 10, 10), 10, 20), bore], current: 'P' }, n = f => f.features.findIndex(q => q.name === 'P') + 1;
  // The stored solid is that up to the work object, or the whole one.
  let r = settle(new Kernel(oc), plan, built(plan.operations.slice(0, 2)).shape); assert.equal(r.same, true); assert.equal(r.upto, n(r)); assert.equal(r.features.at(-1).name, 'K'); near(new Kernel(oc).volume(r.shape), V + 1000);
  r = settle(new Kernel(oc), plan, built(plan.operations).shape); assert.equal(r.same, true); assert.equal(r.upto, undefined);
  r = settle(new Kernel(oc), plan, built([BLOCK]).shape); assert.equal(r.same, false); assert.equal(r.upto, n(r));
  r = settle(new Kernel(oc), { ...plan, current: undefined }, built(plan.operations.slice(0, 2)).shape); assert.equal(r.same, false);
});
