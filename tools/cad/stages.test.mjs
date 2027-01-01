// Where the program and the stored solids part ways.
import test from 'node:test';
import assert from 'node:assert/strict';
import { stages } from './stages.mjs';

const block = h => ({ kind: 'pad', name: 'Pad.1', plane: 'XY', from: 0, to: h, profile: { points: [[0, 0], [30, 0], [30, 20], [0, 20]], edges: [['line'], ['line'], ['line'], ['line']] } });
const bore = { kind: 'pocket', name: 'Pocket.1', plane: 'XY', from: 0, to: 10, profile: { circle: [10, 8, 4] } };
const plan = { schema: 'catre.plan/1', name: 'p', operations: [block(10), bore] }, hole = Math.PI * 16 * 10;

test('each step is held against what the part keeps', async () => {
  const good = await stages(plan, [6000, hole, 6000 - hole]);
  assert.deepEqual(good.map(r => r[3]), [true, true]);
  const bad = await stages(plan, [6000, 6000 - hole / 2]);                       // CATIA cut half as deep
  assert.deepEqual(bad.map(r => r[3]), [true, false]);
  assert.ok(Math.abs(bad[1][2] - (6000 - hole / 2)) < 1e-6);
});

test('without a stored solid nothing is said to agree', async () => {
  assert.deepEqual((await stages(plan, [null])).map(r => r[3]), [false, false]);
});
