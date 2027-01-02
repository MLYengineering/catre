// H-258. Two bevels and a round, edited from a specification and written again.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures, planFor } = await lib('plan'), { same } = await lib('settle');
const K = new Kernel(oc);
const near = (x, y) => assert.ok(Math.abs(x - y) < 1e-6, `${x} against ${y}`);

function files(plans) {
  const r = spawnSync(process.env.PYTHON || 'python3', ['-m', 'tools.nested258'], {
    cwd: new URL('../..', import.meta.url), input: JSON.stringify(plans) + '\n', encoding: 'utf8',
  });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}

function design(top, seam) {
  const points = [[0, 0], [60, 0], [60, 40], [0, 40]];
  const edge = [{ feature: 'A', face: 'side', at: points.slice(0, 2) }, { feature: 'A', face: 'end' }];
  const F = { feature: 'F', between: edge }, original = edge[Number(top)];
  const G = { feature: 'G', between: [F, original] };
  const last = seam === 'inner' ? F : seam === 'outer' ? original : edge[Number(!top)];
  return { schema: 'catre.plan/1', name: 'Test', operations: [
    { name: 'A', kind: 'pad', plane: 'XY', from: 0, to: 20, profile: { points, edges: points.map(() => ['line']) } },
    { name: 'F', kind: 'chamfer', length: 6, edges: [edge] },
    { name: 'G', kind: 'chamfer', length: 2, length2: 2, edges: [G.between] },
    { name: 'H', kind: 'fillet', radius: 1, edges: [[G, last]] },
  ] };
}

function checkNames(file, top, inner) {
  const f = 'F(side,top)', g = top ? 'G(F(side,top),top)' : 'G(side,F(side,top))';
  assert.equal(file.unruled, 0);
  assert.equal(file.mode, 0);
  assert.deepEqual(file.pairs, {
    F: ['side', 'top'],
    G: top ? ['F(top,side)', 'top'] : ['side', 'F(top,side)'],
    H: top ? (inner ? [f, g] : [g, 'top']) : (inner ? [g, f] : ['side', g]),
  });
  assert.equal(file.plan.operations[2].length2, 2);
}

const open = file => ({ name: 'Test', features: toFeatures(file.plan), parameters: [] });
function before(doc) {
  const b = K.build({ ...doc, features: doc.features.slice(0, -1) });
  assert.deepEqual(b.errors, {});
  return b.state.body;
}

// In the section use distance from the side and depth below the top. Reflection exchanges them.
const removed = 60 * (Math.tan(Math.PI / 16) - Math.PI / 16);
function build(doc, top, inner, length) {
  const body = before(doc), pick = K.pickedEdges(body, doc.features.at(-1).edges);
  assert.equal(pick.length, 1);
  const e = K.topology(body).edgeInfo[pick[0]];
  assert.equal(e.kind, 'line');
  const u = inner ? length - Math.SQRT2 : length + 2, v = inner ? Math.SQRT2 : 0;
  const [y, z] = top ? [u, 20 - v] : [v, 20 - u];
  [e.p1, e.p2].sort((a, b) => a[0] - b[0]).forEach((p, i) => {
    near(p[0], 60 * i); near(p[1], y); near(p[2], z);
  });
  const result = K.build(doc);
  assert.deepEqual(result.errors, {});
  // The R1 axis must be one radius from both planes, along their angle bisector.
  const rounds = K.topology(result.state.body).faceInfo.filter(f => f.kind === 'cylinder');
  assert.equal(rounds.length, 1);
  const [round] = rounds, half = Math.PI / 16, phi = inner ? 3 * half : half;
  const du = Math.sin(phi) / Math.cos(half), dv = Math.cos(phi) / Math.cos(half);
  near(round.r, 1); near(Math.abs(round.d[0]), 1);
  near(round.o[1], y + (top ? du : dv)); near(round.o[2], z - (top ? dv : du));
  near(round.area, 60 * Math.PI / 8);
  const shape = result.state.body.shape, volume = K.volume(shape, true);
  near(K.volume(body.shape, true), 60 * (40 * 20 - length ** 2 / 2 - Math.SQRT2));
  near(K.volume(body.shape, true) - volume, removed);
  return { result, shape, volume };
}

function compare([a, b]) {
  near(a.volume, b.volume);
  assert.equal(same(K, a.shape, b.shape), false);
  const cut = (x, y) => K.volume(new oc.BRepAlgoAPI_Cut(x.shape, y.shape).Shape(), true);
  const differences = [cut(a, b), cut(b, a)];
  differences.forEach(d => near(d, removed));
  return differences.map(d => +d.toFixed(9));
}

export function trial(top) {
  const source = files(['inner', 'outer', 'far'].map(s => design(top, s)));
  const far = source.pop();
  assert.equal(far.unruled, 1);
  const wrong = open(far), prefix = before(wrong);
  assert.throws(() => K.pickedEdges(prefix, wrong.features.at(-1).edges), /no longer there/);
  const docs = source.map(open);
  const initial = docs.map((doc, i) => {
    checkNames(source[i], top, !i);
    return build(doc, top, !i, 6);
  });
  const edited = docs.map((doc, i) => {
    doc.features.find(f => f.name === 'F').length = 9;
    const updated = build(doc, top, !i, 9);
    assert.equal(same(K, initial[i].shape, updated.shape), false);
    return updated;
  });
  const saved = files(edited.map(({ result }, i) => {
    const out = planFor(K, docs[i], result);
    assert.equal(out.how, 'features');
    return out.plan;
  }));
  const again = saved.map((file, i) => {
    checkNames(file, top, !i);
    const rebuilt = build(open(file), top, !i, 9);
    assert.ok(same(K, edited[i].shape, rebuilt.shape));
    return rebuilt;
  });
  return { against: top ? 'top' : 'side', sideNumbers: [source, saved].map(list => list.map(f => f.side)),
    initialModeFields: source.map(f => f.span),
    editedModeFields: saved.map(f => f.span), picks: saved.map(f => f.pairs.H),
    initialCuts: compare(initial), reopenedCuts: compare(again),
    volumes: [initial[0], again[0]].map(r => +r.volume.toFixed(9)), nonAdjacentPickRejected: true };
}

if (process.argv[1]?.endsWith('/nested258.mjs')) {
  console.log(JSON.stringify({ route: 'specification', units: 'mm³', trials: [trial(true), trial(false)] }, null, 2));
}
