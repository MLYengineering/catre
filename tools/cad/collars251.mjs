// H-251. Run with node tools/cad/collars251.mjs. Only the initial plans know the picks.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { Kernel, oc, lib } from './load.mjs';

const { toFeatures, planFor } = await lib('plan');
const { same } = await lib('settle');
const { neutral } = await lib('neutral');
const { PI, abs } = Math;
const near = (a, b) => assert.ok(abs(a - b) < 1e-6, `${a} vs ${b}`);
const sorted = values => values.slice().sort((a, b) => a - b);

function reopen(input) {
  const r = spawnSync(process.env.PYTHON || 'python3', ['-m', 'tools.collars251'], {
    cwd: new URL('../..', import.meta.url), input: JSON.stringify(input) + '\n', encoding: 'utf8', maxBuffer: 8 << 20,
  });
  assert.equal(r.status, 0, r.stderr || r.error?.message);
  return JSON.parse(r.stdout);
}

function start(outer) {
  const points = [[0,-35], [10,-35], [10,-23], [18,-23], [18,-13], [10,-13],
    [10,13], [18,13], [18,23], [10,23], [10,35], [0,35]];
  const side = i => ({ feature: 'S', face: 'side', at: [points[i], points[i + 1]] });
  const edges = (outer ? [2, 7] : [3, 6]).map(i => [side(i), side(i + 1)]);
  return { schema: 'catre.plan/1', name: 'Collars', operations: [
    { kind: 'shaft', name: 'S', plane: 'YZ', axis: 'V', angles: [360, 0], profile: { points, edges: points.map(() => ['line']) } },
    { kind: 'fillet', name: 'F', radius: 1, edges },
  ] };
}

function build(K, doc) {
  const built = K.build(doc);
  assert.deepEqual(built.errors, {});
  return built;
}

// The edit has no access to the first plan. Never replace or regenerate the selected edges.
function edit(K, plan, step) {
  const features = toFeatures(plan), [sketch, , round] = features;
  const before = structuredClone(round.edges);
  if (step === 1) round.radius = 2;
  else {
    const moved = sketch.entities.filter(e => e.type === 'point' && abs(e.y) === 13);
    assert.equal(moved.length, 4);
    for (const p of moved) p.y = Math.sign(p.y) * 11;
  }
  const doc = { name: plan.name, features, parameters: [] };
  const built = build(K, doc);
  const out = planFor(K, doc, built);
  assert.deepEqual(round.edges, before);
  assert.equal(out.how, 'features', out.because);
  return { ...reopen(out.plan), beforeSave: built.state.body.shape };
}

// For this counterclockwise profile the left line arrives at the corner and the right one leaves.
export function checkPairs(pairs, inner, outer = false) {
  const station = outer ? 23 : inner, other = outer ? inner : 23;
  assert.equal(pairs.length, 2);
  const zs = pairs.map(([[a, b], [c, d]]) => {
    assert.deepEqual(b, c);
    near(b[0], 18);
    const radial = [10, b[1]], axial = [18, Math.sign(b[1]) * other];
    const expected = (b[1] > 0) !== outer ? [radial, axial] : [axial, radial];
    assert.deepEqual([a, d], expected);
    return b[1];
  });
  assert.deepEqual(sorted(zs), [-station, station]);
}

function checkCircles(K, doc, station) {
  const body = build(K, { ...doc, features: doc.features.slice(0, -1) }).state.body;
  const selected = K.pickedEdges(body, doc.features.at(-1).edges);
  const zs = selected.map(k => {
    const e = K.topology(body).edgeInfo[k];
    assert.equal(e.kind, 'circle');
    assert.ok(e.full);
    near(e.r, 18); near(e.length, 36 * PI);
    near(e.c[0], 0); near(e.c[1], 0); near(abs(e.d[2]), 1);
    return e.c[2];
  });
  assert.equal(zs.length, 2);
  sorted(zs).forEach((z, i) => near(z, i ? station : -station));
}

// Both circular boundaries of each new torus, including the direction away from the picked corner.
function checkRounds(K, shape, station, r, outer) {
  const rounds = K.faces(shape).filter(face => K.faceInfo(face).kind === 'torus');
  assert.equal(rounds.length, 2);
  const zs = rounds.map(face => {
    const circles = K.edges(face).map(e => K.edgeInfo(e)).filter(e => e.full).sort((a, b) => a.r - b.r);
    assert.equal(circles.length, 2);
    const [rim, wall] = circles, z = rim.c[2];
    near(rim.r, 18 - r); near(wall.r, 18);
    near(wall.c[2], z + Math.sign(z) * (outer ? -r : r));
    return z;
  });
  sorted(zs).forEach((z, i) => near(z, i ? station : -station));
}

function measure(K, file, inner, r, outer) {
  const { plan, pairs, route } = file, station = outer ? 23 : inner;
  assert.equal(route, 'specification');
  assert.deepEqual(plan.operations.map(o => o.kind), ['shaft', 'fillet']);
  near(plan.operations[1].radius, r);
  checkPairs(pairs, inner, outer);
  for (const i of [0, 1]) {
    const swapped = structuredClone(pairs);
    swapped[i].reverse();
    assert.throws(() => checkPairs(swapped, inner, outer), assert.AssertionError);
  }
  if (outer) assert.throws(() => checkPairs(pairs, inner), assert.AssertionError);
  const doc = { name: plan.name, features: toFeatures(plan), parameters: [] };
  checkCircles(K, doc, station);
  const shape = build(K, doc).state.body.shape;
  if (file.beforeSave) assert.ok(same(K, file.beforeSave, shape));
  checkRounds(K, shape, station, r, outer);
  const props = K.props(shape, true);
  const { volume, area, cog } = props;
  // A second file with just the resulting solid, independent of the specification file.
  const solid = reopen({ ...neutral(K, K.explore(shape, 'SOLID')[0]), volume, area, centre: cog });
  assert.equal(solid.route, 'solid');
  const patches = solid.stored.shells.flat().filter(f => f.kind === 'torus');
  const centres = new Set();
  for (const patch of patches) {
    near(patch.minor, r); near(patch.radius, 18 - r);
    const [x, y, z] = patch.origin;
    near(x, 0); near(y, 0); near(abs(z), station + (outer ? -r : r));
    centres.add(Math.sign(z));
  }
  assert.equal(centres.size, 2);
  const reread = K.fromFaces(solid.stored);
  assert.ok(same(K, shape, reread));
  return { props, shape, reread };
}

export function survey() {
  const K = new Kernel(oc), results = [];
  let files = [false, true].map(outer => reopen(start(outer)));
  for (const [step, [inner, r]] of [[13, 1], [13, 2], [11, 2]].entries()) {
    if (step) files = files.map(f => edit(K, f.plan, step));
    const [a, b] = files.map((f, i) => measure(K, f, inner, r, !!i));
    const removed = 4 * PI * ((18 - r) * r ** 2 * (1 - PI / 4) + r ** 3 / 6);
    near(a.props.volume, PI * (7000 + 2 * (23 - inner) * (18 ** 2 - 100)) - removed);
    for (const key of ['volume', 'area']) near(a.props[key], b.props[key]);
    a.props.cog.forEach((v, i) => near(v, b.props.cog[i]));
    assert.deepEqual(a.props.box, b.props.box);
    assert.equal(same(K, a.shape, b.shape), false);
    assert.equal(same(K, a.reread, b.reread), false);
    const cut = (x, y) => K.volume(new oc.BRepAlgoAPI_Cut(x, y).Shape(), true);
    const ab = cut(a.shape, b.shape), ba = cut(b.shape, a.shape);
    near(ab, removed); near(ba, removed);
    const mm = n => Number(n.toFixed(6));
    results.push({ inner, radius: r, volume: mm(a.props.volume), innerOnly: mm(ab), outerOnly: mm(ba) });
  }
  return results;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  console.log(JSON.stringify(survey(), null, 2));
