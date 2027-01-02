// node --test tools/cad/back.test.mjs     needs Python with SciPy, PYTHON names it
// What is read goes into a CATPart again as the tree it was, and that file gives the same solid.
import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { Kernel, oc, lib } from './load.mjs';
import { back, compareRewrite, plain, readPart, summary } from './back.mjs';
const { toFeatures, planFor } = await lib('plan');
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
test('one piece of an edge that is divided', () => {
  // A slot divides the rim of a round pad, and the arc at its floor is there twice, between the same two walls. Only the way the edge runs tells both apart.
  const A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: { circle: [0, 0, 30] } }, B = { kind: 'pocket', name: 'B', plane: 'XY', from: 12, to: 20, profile: rect(-4, -70, 14, 140) }, wall = x => [{ feature: 'B', face: 'side', at: [[x, -70], [x, 70]] }], faces = [{ feature: 'B', face: 'start' }, { feature: 'A', face: 'side' }], seen = [];
  for (const edge of [faces, faces.toReversed()]) for (const ends of [[wall(-4), wall(10)], [wall(10), wall(-4)]]) {
    const plan = { operations: [A, B, { kind: 'chamfer', name: 'F', length: 1, edges: [edge] }], places: { F: [{ one: true, bounds: { ends, left: 0 } }] } }, K = new Kernel(oc);
    seen.push(Math.sign(K.props(K.build({ features: toFeatures({ name: 'T', ...plan }), parameters: [] }).state.body.shape, true).cog[1])); assert.deepEqual(back(plan), again); }
  assert.deepEqual(seen, [-1, 1, 1, -1]);
});
test('a round or a bevel beside another one', () => {
  const side = (a, b) => ({ feature: 'A', face: 'side', at: [a, b] }), A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-50, -40, 100, 80) }, end = { feature: 'A', face: 'end' }, long = side([-50, -40], [50, -40]), short = side([50, -40], [50, 40]), new_ = { feature: 'F', between: [end, long] };
  const put = (kind, name, size, ...edges) => ({ kind, name, [kind === 'fillet' ? 'radius' : 'length']: size, edges });
  for (const [first, second, edge] of [['chamfer', 'fillet', [end, new_]], ['chamfer', 'fillet', [new_, long]], ['chamfer', 'chamfer', [new_, short]], ['fillet', 'fillet', [short, new_]], ['fillet', 'chamfer', [new_, short]]])
    assert.deepEqual(back({ operations: [A, put(first, 'F', 4, [end, long]), put(second, 'G', 1, edge)] }), again, `${first} ${second}`);
});
test('a work object before later features', () => {
  // The part shows the solid up to the pocket. The pad behind it is in the file and not in that solid (designs 261 and 442).
  const ops = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-50, -40, 100, 80) }, { kind: 'pocket', name: 'B', plane: 'XY', from: 10, to: 20, profile: rect(-10, -50, 20, 100) }, { kind: 'pad', name: 'C', plane: 'XY', from: 20, to: 30, profile: rect(20, 0, 10, 10) }], K = new Kernel(oc), doc = { name: 'T', features: toFeatures({ name: 'T', operations: ops }), parameters: [] }, built = K.build(doc), id = n => doc.features.find(f => f.name === n).id;
  for (const [n, want] of [['A', 'A'], ['B', 'B'], ['C', undefined], [doc.features.find(f => f.id === doc.features.at(-1).sketch).name, 'B']]) assert.equal(planFor(K, { ...doc, current: id(n) }, built).plan.current, want, n);
  assert.deepEqual(back({ operations: ops, current: 'B' }), again);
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
test('a blind and a through Hole keep separate position constraints', () => {
  for (const free of [false, true]) {
    const plan = { operations: [
      { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 20, profile: rect(-30, -30, 60, 60) },
      { kind: 'hole', name: 'A', x: -12, y: 5, diameter: 4, depth: 7, free, held: !free },
      { kind: 'hole', name: 'B', x: 12, y: 5, diameter: 4, depth: null, free: !free, held: free }
    ] };
    assert.deepEqual(back(plan), { ...again, route: 'complete' });
  }
});
