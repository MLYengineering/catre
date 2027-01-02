// node --test tools/cad/collars251.test.mjs      PYTHON names Python with SciPy
import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { checkPairs, survey } from './collars251.mjs';

test('a stale shoulder and a swapped pair both fail even if the radius is right', () => {
  const edges = [
    [[[18,-23], [18,-11]], [[18,-11], [10,-11]]],
    [[[10,11], [18,11]], [[18,11], [18,23]]],
  ];
  checkPairs(edges, 11);
  assert.throws(() => checkPairs(edges, 13), assert.AssertionError);
  const swapped = [edges[0], edges[1].slice().reverse()];
  assert.throws(() => checkPairs(swapped, 11), assert.AssertionError);
  edges[0][0][0][1] = -22;
  assert.throws(() => checkPairs(edges, 11), assert.AssertionError);
});

test('both inner picks follow two edits and both outer picks fail the inner target', () => {
  const recorded = JSON.parse(readFileSync(new URL('../../state/h251.json', import.meta.url)));
  assert.deepEqual(survey(), recorded);
});
