// node --test tools/cad/layers.test.mjs
// Solids taken over from elsewhere can be as thin as CATIA works, 0.001 mm. What is stored of them has to close, and measure what is stated.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc } from './load.mjs';

// A block as the records of a stored solid, each face a plane with four lines.
function block(x, y, z, more = {}) {
  const line = (p, q) => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]); return { kind: 'line', a: p, b: [(q[0] - p[0]) / d, (q[1] - p[1]) / d], from: 0, to: d, turn: 1, radius: 0, knots: [] }; };
  const face = (origin, u, v, a, b) => { const c = [[0, 0], [a, 0], [a, b], [0, b]], n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]; return { kind: 'plane', origin, x: u, y: v, z: n, scale: [1, 1], sign: 1, member: 1, loops: [c.map((p, i) => line(p, c[(i + 1) % 4]))] }; };
  const X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1];
  return { shells: [[face([0, 0, 0], Y, X, y, x), face([0, 0, z], X, Y, x, y), face([0, 0, 0], X, Z, x, z), face([0, y, 0], Z, X, z, x), face([0, 0, 0], Z, Y, z, y), face([x, 0, 0], Y, Z, y, z)]], volume: x * y * z, area: 2 * (x * y + y * z + z * x), width: 0, ...more };
}
const built = d => { const K = new Kernel(oc), s = K.fromFaces(d); return [K.faces(s).length, K.volume(s, true)]; }, near = (a, b, by) => assert.ok(Math.abs(a - b) < by, `${a} and not ${b}`);

test('a block comes back from its records', () => { const [n, v] = built(block(3, 2, 1)); assert.equal(n, 6); near(v, 6, 1e-9); });

test('what does not close as wide as its corners are stated apart is sewn finer', () => {
  // Six public designs need that: curved layers 0.001 mm high, where top and bottom become one. Plain ones like this close both ways.
  const d = block(3, 2, .002, { width: 1e-3, reach: .01 }), K = new Kernel(oc), sewn = K.sewn.bind(K), asked = [];
  K.sewn = (data, least = 0, sew = 0) => { asked.push([least, sew]); if (!sew) throw new Error('36 edges of the stored solid do not close'); return sewn(data, least, sew); };
  near(K.volume(K.fromFaces(d), true), .012, 1e-8); assert.deepEqual(asked, [[0, 0], [0, 1e-3]]);
  K.sewn = () => { throw new Error('36 edges of the stored solid do not close'); }; assert.throws(() => K.fromFaces(d), /36 edges/);
  K.sewn = (...a) => { asked.push(a); throw new Error('a face of the stored solid is refused'); }; asked.length = 0; assert.throws(() => K.fromFaces(d), /refused/); assert.equal(asked.length, 1);
});

test('a tiny solid may be off by what CATIA cannot tell, and a large one may not', () => {
  const tiny = block(.3, .2, .1), off = (d, v, a) => ({ ...d, volume: d.volume + v, area: d.area + a });
  built(off(tiny, 5e-6, 5e-4));
  assert.throws(() => built(off(tiny, 5e-5, 0)), /mm³ instead of/); assert.throws(() => built(off(tiny, 0, 5e-3)), /of surface instead of/);
  assert.throws(() => built(off(block(3, 2, 1), 2e-4, 0)), /mm³ instead of/);
});
