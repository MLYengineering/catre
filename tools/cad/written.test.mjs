// node --test tools/cad/written.test.mjs     needs Python for the other side, PYTHON names it
// Balls, free surfaces and free edges all the way: plain data, a CATPart of one solid by catre.studio, read back, built by the modeller and measured.
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { Kernel, oc, lib } from './load.mjs';
const { neutral } = await lib('neutral'), { toFeatures } = await lib('plan'), R = Math.SQRT1_2 * 10;
const rect = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] }), end = { feature: 'A', face: 'end' }, side = (a, b) => ({ feature: 'A', face: 'side', at: [a, b] });
const B = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-30, -20, 60, 40) }, back = side([-30, 20], [30, 20]), right = side([30, 20], [30, -20]), round = (radius, edges) => ({ kind: 'fillet', name: 'F', radius, edges });
const rod = (name, plane, r, from, to, kind = 'pad') => ({ kind, name, plane, from, to, profile: { circle: [0, 0, r] } }), turn = (points, edges) => [{ kind: 'shaft', name: 'S', axis: 'V', angles: [360, 0], plane: 'XY', profile: { points, edges } }];
// The part that two rods which cross at right angles share, r in R, by many narrow strips.
const shared = (R, r, n = 20000) => { let s = 0; for (let i = 0; i < n; i++) { const t = (i + .5) * Math.PI / 2 / n; s += (r * Math.cos(t)) ** 2 * Math.sqrt(R * R - (r * Math.sin(t)) ** 2); } return 8 * s * Math.PI / 2 / n; };
// Shape, its volume worked out by hand, or null where only the modeller says it.
const CASES = {
  'a round corner': [[B, round(5, [[end, back], [end, right], [back, right]])], 48000 - (1 - Math.PI / 4) * 25 * (55 + 35 + 15) - 125 * (1 - Math.PI / 6)],
  'a dome': [turn([[0, 0], [10, 0], [0, 10]], [['line'], ['arc', R, R], ['line']]), 2000 * Math.PI / 3],
  'a ball': [turn([[0, -10], [10, 0], [0, 10]], [['arc', R, -R], ['arc', R, R], ['line']]), 4000 * Math.PI / 3],
  'a bore across a rod': [[rod('A', 'XY', 15, -30, 30), rod('B', 'YZ', 6, -40, 40, 'pocket')], Math.PI * 225 * 60 - shared(15, 6)],
  'two rounds that meet in a curve': [[B, round(5, [[end, back], [end, right]])], null],
  'a wall along a spline': [[{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: { points: [[0, 0], [40, 0], [40, 20], [0, 20]], edges: [['line'], ['line'], ['spline', [30, 28], [20, 18], [10, 26]], ['line']] } }], null],
};
const built = ops => { const K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); assert.deepEqual(b.errors, {}); return [K, K.explore(b.state.body.shape, 'SOLID')[0]]; };
const ASK = 'import json, sys\nfrom catre import studio\nprint(json.dumps({k: studio.solid(studio.one_solid(d, "T")[0]) for k, d in json.load(sys.stdin).items()}))';
test('what the modeller gives is written, read and built again as the same solid', () => {
  const sent = {}; for (const [name, [ops]] of Object.entries(CASES)) { const [K, s] = built(ops), p = K.props(s, true); sent[name] = { ...neutral(K, s), volume: p.volume, area: p.area, centre: p.cog }; }
  const r = spawnSync(process.env.PYTHON || 'python3', ['-c', ASK], { cwd: new URL('../..', import.meta.url).pathname, input: JSON.stringify(sent), encoding: 'utf8', maxBuffer: 1 << 28 }); assert.equal(r.status, 0, r.stderr.slice(-800));
  for (const [name, d] of Object.entries(JSON.parse(r.stdout))) {
    const K = new Kernel(oc), again = K.explore(K.fromFaces(d), 'SOLID'); assert.equal(again.length, 1, name); const p = K.props(again[0]), fine = K.volume(again[0], true), by = CASES[name][1];
    // The writer and the reader against the sum by hand. The modeller adds up a spline more coarsely.
    if (by) assert.ok(Math.abs(d.volume / by - 1) < 1e-8, `${name}: ${d.volume} against ${by}`);
    assert.ok(Math.abs(fine / (by ?? d.volume) - 1) < 1e-6, `${name}: ${fine}`); assert.ok(Math.abs(p.area / sent[name].area - 1) < 2e-5, `${name}: area`); assert.equal(K.faces(again[0]).length, sent[name].faces.length, name);
  }
});
