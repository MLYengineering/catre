// H-253. Check the two alternatives at each divided edge before and after the edit.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { Kernel, oc, lib } from './load.mjs';

const { toFeatures, planFor } = await lib('plan');
const { same } = await lib('settle');
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} vs ${b}`);
const sorted = a => a.slice().sort((x, y) => x - y);
const round = x => Number(x.toFixed(6));

function python(args, input = []) {
  const r = spawnSync(process.env.PYTHON || 'python3', ['-m', 'tools.piece253', ...args], {
    cwd: new URL('../..', import.meta.url), input: JSON.stringify(input) + '\n', encoding: 'utf8',
  });
  assert.equal(r.status, 0, r.stderr || r.error?.message);
  return JSON.parse(r.stdout);
}

function build(K, features) {
  const doc = { name: 'Piece', features, parameters: [] };
  const built = K.build(doc);
  assert.deepEqual(built.errors, {});
  return { doc, built, body: built.state.body };
}

// The quick integral differs by a few millionths of a cubic mm on mirrored arcs.
function cubic(shape) {
  const props = new oc.GProp_GProps();
  oc.BRepGProp.VolumeProperties(shape, props, 1e-10, false, false);
  return props.Mass();
}

function check(K, plan, kind, opposite, moved) {
  const features = toFeatures(plan);
  const { body } = build(K, features.slice(0, -1));
  const refs = features.at(-1).edges;
  const picked = K.pickedEdges(body, refs);
  assert.equal(picked.length, 1);
  const e = K.topology(body).edgeInfo[picked[0]];
  const unbounded = structuredClone(refs);
  delete unbounded[0].bounds;
  assert.throws(() => K.pickedEdges(body, unbounded), /only one piece/);
  delete unbounded[0].one;
  assert.equal(K.pickedEdges(body, unbounded).length, 2);

  const { doc, built, body: result } = build(K, features);
  const shape = result.shape, volume = cubic(shape);
  const x = sorted([e.p1[0], e.p2[0]]);
  if (kind === 'arc') {
    const half = moved ? 3 : 4;
    const sign = opposite ? 1 : -1;
    assert.equal(e.kind, 'circle');
    near(e.r, 5);
    near(x[0], 30 - half); near(x[1], 30 + half);
    for (const p of [e.p1, e.p2]) {
      near(p[1], 20 + sign * Math.sqrt(25 - half ** 2));
      near(p[2], 4);
    }
    near(e.at[1], 20 + sign * 5);
    const changed = structuredClone(refs);
    delete changed[0].bounds.left;
    assert.throws(() => K.pickedEdges(body, changed), /only one piece/);
    changed[0].bounds.left = 1 - refs[0].bounds.left;
    const reverse = K.pickedEdges(body, changed);
    assert.equal(reverse.length, 1);
    near(K.topology(body).edgeInfo[reverse[0]].at[1], 20 - sign * 5);
    // Material is removed on the selected half of the part.
    assert.ok((K.props(shape, true).cog[1] - 20) * sign < -1e-5);
  } else {
    assert.equal(e.kind, 'line');
    const start = moved ? 20 : 25;
    near(x[0], opposite ? start + 10 : 0); near(x[1], opposite ? 60 : start);
    for (const p of [e.p1, e.p2]) { near(p[1], 0); near(p[2], 10); }
    // A 2 mm chamfer removes a triangle. R2 removes a square less a quarter disc.
    const area = kind === 'fillet' ? 4 - Math.PI : 2;
    near(volume, 60 * 40 * 10 - 10 * 40 * 6 - area * (x[1] - x[0]));
  }
  return { shape, volume, midpoint: e.at.map(round), doc, built };
}

export function survey(rewrite = false) {
  const K = new Kernel(oc), series = python([]), measurements = [], checks = [];
  for (const kind of ['fillet', 'chamfer', 'arc']) {
    const twins = series.filter(row => row.kind === kind);
    assert.deepEqual(twins.map(r => r.opposite), [false, true]);
    for (const moved of [false, true]) {
      const both = twins.map(row => {
        const plan = row.states[Number(moved)];
        const seen = check(K, plan, kind, row.opposite, moved);
        if (rewrite) {
          const out = planFor(K, seen.doc, seen.built);
          assert.equal(out.how, 'features', out.because);
          assert.ok(out.plan.operations.at(-1).pieces?.[0], 'needs the divided edge writer from #202');
          checks.push({ kind, moved, opposite: row.opposite, seen, plan: out.plan });
        }
        return seen;
      });
      const [a, b] = both;
      if (!moved || kind === 'arc') near(a.volume, b.volume);
      assert.equal(same(K, a.shape, b.shape), false);
      const cut = (x, y) => cubic(new oc.BRepAlgoAPI_Cut(x.shape, y.shape).Shape());
      const only = [cut(a, b), cut(b, a)];
      assert.ok(only.every(d => d > 0));
      near(only[0] - only[1], a.volume - b.volume);
      measurements.push({ kind, moved, midpoints: both.map(r => r.midpoint),
        volumes: both.map(r => round(r.volume)), difference: only.map(round) });
    }
  }
  if (!rewrite) return measurements;
  const saved = python(['rewrite'], checks.map(c => c.plan));
  assert.equal(saved.length, checks.length);
  return saved.map(({ plan, locations }, i) => {
    const { kind, moved, opposite, seen } = checks[i];
    const again = check(K, plan, kind, opposite, moved);
    assert.deepEqual(again.midpoint, seen.midpoint);
    assert.ok(same(K, again.shape, seen.shape));
    return { kind, moved, opposite, midpoint: again.midpoint, locations };
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  console.log(JSON.stringify(survey(process.argv.includes('--rewrite')), null, 2));
