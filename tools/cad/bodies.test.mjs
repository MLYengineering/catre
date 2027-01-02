// node --test tools/cad/bodies.test.mjs
// Designs of several bodies as plans for the CATPart writer and back. Volumes by hand.
// With CATRE_BODIES=FILE the plans are also written there for tools.test_body224.
import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { oc, Kernel, lib, rect, circle, spot, sketch } from './load.mjs';

const { planFor, verify, toFeatures, solids } = await lib('plan'), plans = {};
const pad = (id, s, value, more = {}) => ({ id, type: 'pad', name: id, sketch: s, limit1: { value }, ...more }), body = id => ({ id, type: 'body', name: id });
const take = (type, b, more = {}) => ({ id: `${type} ${b}`, type, name: `${type}.${b}`, body: b, ...more }), disc = (id, x, y, r) => sketch(id, circle(x, y, r));
const block = [sketch('S1', rect(0, 0, 40, 30)), pad('P1', 'S1', 20)], rod = [body('B2'), disc('S2', 20, 15, 5), pad('P2', 'S2', 50)], far = [body('B3'), sketch('S3', rect(100, 0, 110, 10)), pad('P3', 'S3', 10)];
const make = (name, features, good = true) => { const K = new Kernel(oc), doc = { name, features, parameters: [] }, b = K.build(doc); if (good) assert.deepEqual(b.errors, {}, name); return { K, doc, b, r: planFor(K, doc, b) }; };
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-3, `${a} against ${b}`), kinds = r => r.plan?.operations.map(o => o.kind).join(' ') ?? JSON.stringify(r.tried);

test('a body that is added or taken away stays a body in the plan', () => {
  const a = make('added', [...block, ...rod, take('booladd', 'B2')]).r; assert.equal(a.how, 'features', a.because); assert.equal(kinds(a), 'pad body pad add'); assert.equal(a.plan.operations[3].body, 'B2'); near(a.proof.volume, 24000 + Math.PI * 25 * 30); plans.added = a.plan;
  const c = make('cut', [...block, ...rod, take('boolremove', 'B2'), disc('S4', 5, 5, 2), pad('P4', 'S4', 30)]).r; assert.equal(kinds(c), 'pad body pad remove pad'); near(c.proof.volume, 24000 - Math.PI * 25 * 20 + Math.PI * 4 * 10); plans.cut = c.plan;
});
test('bodies side by side are compared one by one', () => {
  const { K, b, r } = make('beside', [...block, ...far, ...rod, take('boolremove', 'B2')]); assert.equal(kinds(r), 'pad body pad remove body pad'); near(r.proof.volume, 24000 - Math.PI * 25 * 20 + 1000); plans.beside = r.plan;
  const { main, others } = solids(b.state), wrong = structuredClone(r.plan); wrong.operations[5].profile.points.forEach(p => { p[0] += 5; });
  assert.equal(verify(K, r.plan, main.shape, others).ok, true); const p = verify(K, wrong, main.shape, others); assert.equal(p.ok, false); near(p.more, 500); near(p.less, 500); near(p.volume, p.planned);
  assert.match(verify(K, r.plan, main.shape).why, /1 further bodies were built, not 0/);
  assert.equal(make('open', [...block, ...far]).r.how, 'features');
});
test('later features of the PartBody stand in it, also behind an operation that is switched off', () => {
  const { r } = make('off', [...block, ...rod, take('boolremove', 'B2', { suppressed: true }), disc('S4', 5, 5, 2), pad('P4', 'S4', 30)]); assert.equal(kinds(r), 'pad pad body pad'); assert.deepEqual(r.plan.operations.map(o => o.name), ['P1', 'P4', 'B2', 'P2']);
});
test('holes, shafts, rings, mirrors and fillets work inside a body', () => {
  const axis = [{ id: 'a', type: 'point', x: 0, y: 0 }, { id: 'b', type: 'point', x: 0, y: 9 }, { id: 'l', type: 'line', p1: 'a', p2: 'b', axis: true }], hole = { id: 'H', type: 'hole', name: 'H', sketch: 'S3', diameter: 2, limit: { mode: 'last' }, reverse: true };
  const r = make('rich', [sketch('S1', rect(-50, -50, 50, 50)), pad('P1', 'S1', 5), body('B'), sketch('S2', [...rect(0, -10, 20, 10), ...axis], 'YZ'), { id: 'T', type: 'shaft', name: 'T', sketch: 'S2' }, sketch('S3', spot(15, 0)), hole, { id: 'C', type: 'circpattern', name: 'C', features: ['H'], axis: 'Z', count: 4, mode: 'full', angle: 360 }, { id: 'M', type: 'mirror', name: 'M', plane: 'YZ' }, take('booladd', 'B')]).r;
  assert.equal(r.how, 'features', r.because); assert.equal(kinds(r), 'pad body shaft hole circpattern mirror add'); near(r.proof.volume, 50000 + Math.PI * (400 * 15 - 4 * 5)); plans.rich = r.plan;
});
test('a dress-up reaches an added body and no removed one', () => {
  const foot = b => ({ k: 'edge', f: [b === 'B2' ? 'P2:end' : 'P1:end', 'P2:side:' + rod[1].entities[1].id].sort() });
  const a = make('rounded', [...block, ...rod, take('booladd', 'B2'), { id: 'F', type: 'fillet', name: 'F', radius: 1, edges: [foot('B2')] }]).r; assert.equal(kinds(a), 'pad body pad add fillet', a.because); plans.rounded = a.plan;
  const c = make('sunk', [...block, ...rod, take('boolremove', 'B2'), { id: 'F', type: 'chamfer', name: 'F', mode: 'angle', angle: 45, length: 1, edges: [foot('P1')] }]).r; assert.match(c.because ?? c.tried[0], /F: one of its faces comes from a body that was taken away/);
});
test('what the writer cannot hold is refused or read from the solid, with the reason', () => {
  const i = make('common', [...block, ...rod, take('boolintersect', 'B2')]).r; assert.equal(i.how, 'features'); assert.equal(i.plan.operations.at(-1).kind, 'intersect'); near(i.proof.volume, Math.PI * 25 * 20);
  const both = make('common beside', [...block, ...rod, take('boolintersect', 'B2'), ...far]).r; assert.equal(both.how, 'features');
  const first = make('first', [...rod, take('booladd', 'B2')]).r; assert.equal(first.how, 'features'); assert.deepEqual(first.plan.operations.map(o => o.kind), ['body', 'pad', 'add']);
  const K = new Kernel(oc), doc = { name: 'x', features: rod, parameters: [] }; const alone = planFor(K, doc, K.build(doc)); assert.equal(alone.how, 'features'); assert.deepEqual(alone.plan.operations.map(o => o.kind), ['body', 'pad']);
  // With nothing to take it from, the modeller refuses it already.
  const L = new Kernel(oc); assert.match(Object.values(L.build({ name: 'x', features: [...rod, take('boolremove', 'B2')], parameters: [] }).errors)[0], /PartBody is empty/);
  const none = make('none', [...block, body('E')]).r; assert.equal(none.how, 'solid'); assert.match(none.because, /E: the body is empty/);
});
test('a plan with bodies comes back as a document of the same bodies', () => {
  for (const [n, plan] of Object.entries(plans)) { const again = make(n, toFeatures(plan)).r; assert.equal(again.how, 'features', n); assert.equal(kinds(again), plan.operations.map(o => o.kind).join(' '), n); }
  // An intersection is read from older parts, so it has a counterpart here.
  const ops = structuredClone(plans.added); ops.operations[3].kind = 'intersect'; const { b, K } = make('read', toFeatures(ops)); near(K.volume(b.state.body.shape), Math.PI * 25 * 20);
});
test.after(() => { if (process.env.CATRE_BODIES) writeFileSync(process.env.CATRE_BODIES, JSON.stringify(plans)); });
