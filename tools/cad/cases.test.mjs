// node --test tools/cad/cases.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { CASES, make } from './cases.mjs';

const near = (a, b, why) => assert.ok(Math.abs(a - b) < 1e-6 * Math.max(1, Math.abs(a)), `${why}: ${a} against ${b}`);
for (const c of CASES) test(`${c.name}: worked out by hand, built here, and written as features`, () => {
  for (const [changed, want] of [[false, c.want], [true, c.edit.want]]) {
    const { plan, macro, measured } = make(c, changed); near(want.volume, measured.volume, 'volume'); want.centroid?.forEach((x, i) => near(x, measured.centroid[i], 'xyz'[i]));
    assert.equal(plan.how, 'features', plan.because); assert.ok(macro.includes(c.name)); if (!changed) assert.ok(plan.plan.operations.some(o => o.name === c.edit.feature));
  }
});
