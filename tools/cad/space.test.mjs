import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures } = await lib('plan'), { settle } = await lib('settle'), PI = Math.PI;
const built = ops => { const K = new Kernel(oc), { state, errors } = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }), shape = state.body?.shape; return { K, state, errors: Object.values(errors), shape, v: shape ? K.volume(shape) : 0, cog: shape && K.props(shape).cog }; };
const gives = (ops, v, e = 1e-4) => { const r = built(ops); assert.deepEqual(r.errors, []); assert.ok(Math.abs(r.v - v) < e * v, `${r.v} against ${v}`); return r; };
// A wire of a spring: a round section across the axis plane, which leans against the curve. By Cavalieri the volume is the
// section times the way its middle goes at right angles to it.
const coil = (hand, more = { twist: true }) => ({ kind: 'rib', name: 'R', plane: 'ZX', profile: { circle: [-20, 0, 2] }, path: { space: [['helix', [0, 0, 0], [0, 0, 1], [20, 0, 0], 10, 25, hand]], ...more } });
test('a spring, right and left', () => {
  const turns = 2.5, v = PI * 4 * 2 * PI * 20 * turns; gives([coil(1, {})], v);
  const [a, b] = [1, -1].map(h => gives([coil(h)], v)), ends = r => r.K.box(r.shape);
  assert.ok(Math.abs(ends(a)[0][2] + 2) < 0.1 && Math.abs(ends(a)[1][2] - 27) < 0.1, JSON.stringify(ends(a)));
  assert.ok(Math.abs(a.cog[1] + b.cog[1]) < 1e-3 && Math.abs(a.cog[1]) > 0.1, `${a.cog} ${b.cog}`);
});
test('a path of lines and arcs that lies in no plane', () => {
  const s = 10 * (1 - Math.SQRT1_2), space = [['line', [0, 0, 0], [30, 0, 0]], ['arc', [30, 0, 0], [40 - s, s, 0], [40, 10, 0]], ['line', [40, 10, 0], [40, 30, 0]], ['arc', [40, 30, 0], [40, 40 - s, s], [40, 40, 10]], ['line', [40, 40, 10], [40, 40, 25]]];
  for (const twist of [false, true]) gives([{ kind: 'rib', name: 'R', plane: 'YZ', profile: { circle: [0, 0, 3] }, path: { space, ...(twist ? { twist } : {}) } }], PI * 9 * (30 + 20 + 15 + 10 * PI));
});
test('pieces of degree 5', () => {
  const at = k => [k * 10, 0, 0];
  gives([{ kind: 'rib', name: 'R', plane: 'YZ', profile: { circle: [0, 0, 3] }, path: { space: [['bezier', ...[0, 1, 2, 3, 4, 5].map(at)], ['bezier', ...[5, 6, 7, 8, 9, 10].map(at)]] } }], PI * 900);
});
test('the stored solid says to which hand a spring turns', () => {
  const K = new Kernel(oc), want = built([coil(-1)]), op = coil(1), plan = { name: 'T', operations: [{ ...op, either: [{}, { path: coil(-1).path }] }] };
  const made = settle(K, plan, want.shape); assert.equal(made.same, true); assert.equal(made.plan.operations[0].path.space[0][6], -1);
});
test('a path that is broken is said', () => {
  const r = built([{ ...coil(1), path: { space: [['line', [0, 0, 0], [5, 0, 0]], ['line', [9, 0, 0], [20, 0, 0]]] } }]); assert.equal(r.errors.length, 1); assert.match(r.errors[0], /broken/);
});
