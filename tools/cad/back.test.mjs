// node --test tools/cad/back.test.mjs     needs Python with SciPy, PYTHON names it
// What is read goes into a CATPart again as the tree it was, and that file gives the same solid.
import test from 'node:test';
import assert from 'node:assert/strict';
import { back, plain } from './back.mjs';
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
test('what stands against it is said without names and numbers', () => {
  const r = back({ operations: [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: rect(-50, -40, 100, 80) }, { kind: 'pad', name: 'B', plane: 'XY', from: 5, to: 30, profile: rect(-20, -40, 40, 30) }, { kind: 'fillet', name: 'F', radius: 2, edges: [[{ feature: 'A', face: 'end' }, { feature: 'B', face: 'side', at: [[20, -10], [-20, -10]] }]] }] }); assert.ok(['features', 'shape', 'none'].includes(r.way));
  assert.equal(plain("operation 3: Fillet.1: a face of Pad.12 at 12.5 is not 'known'"), plain("operation 11: EdgeFillet.7: a face of Pad.3 at -4 is not 'known'"));
});
