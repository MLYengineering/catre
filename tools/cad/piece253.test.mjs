// node --test tools/cad/piece253.test.mjs     PYTHON names Python with SciPy
import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { survey } from './piece253.mjs';

test('named limits keep one straight segment or one of two arcs after moving the slot', () => {
  const expected = JSON.parse(readFileSync(new URL('../../state/h253.json', import.meta.url)));
  const results = survey();
  assert.equal(results.length, expected.length);
  for (const [i, row] of results.entries()) {
    const { volumes, difference, ...position } = row;
    const { volumes: v, difference: d, ...location } = expected[i];
    assert.deepEqual(position, location);
    [...volumes, ...difference].forEach((value, j) => assert.ok(Math.abs(value - [...v, ...d][j]) < 2e-6));
  }
});
