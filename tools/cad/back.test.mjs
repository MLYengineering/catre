// node --test tools/cad/back.test.mjs     needs Python with SciPy, PYTHON names it
// What is read goes into a CATPart again as the tree it was, and that file gives the same solid.
import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { Kernel, oc, lib } from './load.mjs';
import { back, compareRewrite, plain, readPart, summary } from './back.mjs';
const rect = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] }), again = { source: null, way: 'features', route: 'specification', same: true };
test('a pad up to a round wall keeps its limit', () => assert.deepEqual(back({ operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: rect(-50, -40, 100, 80) }, { kind: 'pad', name: 'B', plane: 'YZ', from: -30, to: 40, profile: { circle: [0, 45, 25] } }, { kind: 'pad', name: 'C', plane: 'frame', frame: [[0, 0, 5], [1, 0, 0], [0, 1, 0]], from: 0, to: 10000, through: true, next: 'to', profile: rect(10, -15, 5, 30) }] }), again));
test('a ring beside a further body', () => assert.deepEqual(back({ operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 42, profile: { circle: [0, 0, 12] }, inner: [{ circle: [0, 0, 10] }] }, { kind: 'body', name: 'B' }, { kind: 'pad', name: 'C', plane: 'YZ', from: -12, to: 12, profile: { circle: [0, 0, 8] }, inner: [{ circle: [0, 0, 3] }] }, { kind: 'add', name: 'D', body: 'B' }] }), again));
test('a chamfer on a face that two pads share', () => {
  const side = (f, a, b, also) => ({ feature: f, face: 'side', at: [a, b], ...(also ? { also } : {}) }), low = [[-50, 40], [-50, -40]], r = back({ operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: rect(-50, -40, 100, 80) }, { kind: 'pad', name: 'B', plane: 'XY', from: 5, to: 30, profile: rect(-50, -40, 30, 80) }, { kind: 'chamfer', name: 'C', length: 2, edges: [[{ feature: 'B', face: 'end' }, side('A', ...low, [side('B', ...low)])]] }] }); assert.deepEqual(r, again);
});
test('a turned part with rounds and bevels', () => {
  const P = [[0, 0], [20, 0], [20, 35], [32, 35], [32, 47], [15, 47], [15, 100], [0, 100]], side = i => ({ feature: 'S', face: 'side', at: [P[i], P[i + 1]] });
  for (const axis of ['V', 'H']) { const flip = p => axis === 'V' ? p : [p[1], p[0]], at = t => ({ ...t, at: t.at.map(flip) }), edge = (i, j) => [at(side(i)), at(side(j))];
    assert.deepEqual(back({ operations: [{ kind: 'shaft', name: 'S', plane: 'YZ', axis, angles: [360, 0], profile: { points: P.map(flip), edges: P.map(() => ['line']) } }, { kind: 'fillet', name: 'F', radius: 3, edges: [edge(1, 2), edge(4, 5)] }, { kind: 'chamfer', name: 'C', length: 2, edges: [edge(5, 6), edge(0, 1)] }] }), again, axis); }
});
test('a round between the walls of two features', () => {
  const tower = { kind: 'pad', name: 'T', plane: 'XY', from: 5, to: 30, profile: rect(-10, -10, 20, 20) }, side = (f, a, b) => ({ feature: f, face: 'side', at: [a, b] });
  assert.deepEqual(back({ operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: rect(-50, -40, 100, 80) }, tower, { ...tower, name: 'U', to: 20, profile: rect(10, -5, 20, 10) }, { kind: 'fillet', name: 'F', radius: 2, edges: [[side('U', [10, -5], [30, -5]), side('T', [10, -10], [10, 10])]] }] }), again);
});
test('bevels at the rims of holes, and a round in a groove', () => {
  const A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-50, -40, 100, 80) }, cap = { feature: 'A', face: 'start' }, far = { feature: 'A', face: 'end' }, w = { feature: 'H', face: 'wall' };
  for (const [hole, edges] of [[{}, [[cap, w], [far, w]]], [{ depth: 12, bottom: 120 }, [[cap, w]]], [{ counterbore: [16, 5] }, [[cap, { ...w, face: 'head' }], [w, { ...w, face: 'seat' }]]]])
    assert.deepEqual(back({ operations: [A, { kind: 'hole', name: 'H', x: 10, y: 5, diameter: 9, depth: null, ...hole }, { kind: 'chamfer', name: 'C', length: 1, edges }] }), again, JSON.stringify(hole));
  const turn = { plane: 'XY', axis: 'V', angles: [360, 0] }, g = (a, b) => ({ feature: 'G', face: 'side', at: [a, b] });
  assert.deepEqual(back({ operations: [{ kind: 'shaft', name: 'S', ...turn, profile: rect(0, 0, 20, 60) }, { kind: 'groove', name: 'G', ...turn, profile: rect(15, 20, 10, 8) },
    { kind: 'fillet', name: 'F', radius: 1, edges: [[g([15, 20], [25, 20]), g([15, 20], [15, 28])], [g([15, 28], [25, 28]), { feature: 'S', face: 'side', at: [[20, 0], [20, 60]] }]] }] }), again);
});
test('what stands against it is said without names and numbers', () => {
  const r = back({ operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: rect(-50, -40, 100, 80) }, { kind: 'pad', name: 'B', plane: 'XY', from: 5, to: 30, profile: rect(-20, -40, 40, 30) }, { kind: 'fillet', name: 'F', radius: 2, edges: [[{ feature: 'A', face: 'end' }, { feature: 'B', face: 'side', at: [[20, -10], [-20, -10]] }]] }] }); assert.ok(['features', 'shape', 'none'].includes(r.way));
  assert.equal(plain("operation 3: Fillet.1: a face of Pad.12 at 12.5 is not 'known'"), plain("operation 11: EdgeFillet.7: a face of Pad.3 at -4 is not 'known'"));
});

const example = name => readPart(fileURLToPath(new URL(`../../examples/features/${name}.CATPart`, import.meta.url)));
test('a misplaced Hole can round-trip exactly and disagree with the stored part twice', () => {
  const { plan, solid, notes } = example('K19_pocket_hole');
  assert.deepEqual(notes, []);
  const hole = plan.operations.find(op => op.kind === 'hole');
  assert.equal(hole.free, true);
  const original = back(plan, solid);
  assert.deepEqual(original, { way: 'features', route: 'complete', same: true,
    source: true, outputMatchesStored: true });
  hole.x = -hole.x;
  const moved = back(plan, solid);
  assert.deepEqual(moved, { ...original, source: false, outputMatchesStored: false });
  const table = summary([original, moved]);
  assert.match(table, /1\tfeatures, round trip match, input vs stored mismatch, output vs stored mismatch/);
  assert.match(table, /0\tHoles reported as dimensioned/);
  assert.match(summary([{ dimensioned: 2 }, { dimensioned: 1 }]), /3\tHoles reported as dimensioned/);
});
test('a held Hole keeps its dimensions, with no change reported', () => {
  const { plan, solid } = example('K20_positioned');
  assert.equal(plan.operations.find(op => op.kind === 'hole').held, true);
  assert.deepEqual(back(plan, solid), { way: 'features', route: 'complete', same: true,
    source: true, outputMatchesStored: true });
});
test('plans and historical rows lacking a stored comparison stay unverified', () => {
  assert.match(summary([again]), /round trip match, input vs stored unverified, output vs stored unverified/);
  assert.match(summary([{ ...again, source: false }]), /input vs stored mismatch, output vs stored unverified/);
  assert.match(summary([{ ...again, inputMatchesStored: true }]), /input vs stored match, output vs stored unverified/);
  assert.match(summary([{ way: 'none', why: 'unknown face' }]), /1\tunknown face/);
});

test('two shifts within tolerance can accumulate past it', async () => {
  const { settle } = await lib('settle');
  const K = new Kernel(oc);
  const build = (x, target) => settle(new Kernel(oc), { operations: [
    { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: rect(x, 0, 60, 40) }
  ] }, target);
  const stored = build(0, null).shape;
  const first = build(0.002, stored);
  const second = build(0.004, first.shape);
  assert.equal(first.same, true);
  assert.deepEqual(compareRewrite(K, stored, second, []), { same: true, outputMatchesStored: false });
  assert.deepEqual(compareRewrite(K, stored, second, ['partial read']), { same: false });
});
