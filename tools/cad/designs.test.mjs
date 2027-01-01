// node --test tools/cad/designs.test.mjs
// The volumes of tools/designs225.py were summed by hand. The modeller of the program has to give the same.
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures } = await lib('plan'), r = spawnSync(process.env.PYTHON || 'python3', ['-c', 'import json\nfrom tools import designs225 as d\nprint(json.dumps({n: [d.plan(n), v[2]] for n, v in d.DESIGNS.items()}))'], { cwd: new URL('../..', import.meta.url).pathname, encoding: 'utf8' });
assert.equal(r.status, 0, r.stderr);
for (const [name, [plan, want]] of Object.entries(JSON.parse(r.stdout))) test(`${name} has the volume summed by hand`, () => {
  const K = new Kernel(oc), { state, errors } = K.build({ features: toFeatures(plan), parameters: [] }); assert.deepEqual(errors, {}); const v = K.volume(state.body.shape); assert.ok(Math.abs(v - want) < 1e-3, `${v} against ${want}`);
});
