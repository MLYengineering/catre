// The displayed mesh as a judge (H-234). The meshes are made here, coarse as CATIA makes them.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { Kernel, oc, rect, circle, sketch } from './load.mjs';
import { judge } from './shown.mjs';

const K = new Kernel(oc);
const plate = (r = 4, high = 10, holes = [[10, 8]]) => K.build({ features: [sketch('s', rect(0, 0, 30, 20)), { id: 'p', type: 'pad', name: 'p', sketch: 's', limit1: { mode: 'dim', value: high }, limit2: { mode: 'dim', value: 0 } },
  ...holes.flatMap(([x, y], i) => [sketch(`h${i}`, circle(x, y, r)), { id: `c${i}`, type: 'pocket', name: `c${i}`, sketch: `h${i}`, limit1: { mode: 'dim', value: high + 1 }, limit2: { mode: 'dim', value: 0 }, reverse: true }])], parameters: [] });

// A plate with a hole of eight sides: walls, an octagon, and both faces as a ring around it.
function mesh(r = 4, high = 10, n = 8) {
  const points = [], at = p => points.push(p) - 1, box = [[0, 0], [30, 0], [30, 20], [0, 20]], triangles = [], face = [];
  const O = [0, high].map(z => box.map(([x, y]) => at([x, y, z]))), R = [0, high].map(z => Array.from({ length: n }, (_, k) => at([10 + r * Math.cos(2 * Math.PI * k / n), 8 + r * Math.sin(2 * Math.PI * k / n), z])));
  for (let i = 0; i < 4; i++) triangles.push([O[0][i], O[0][(i + 1) % 4], O[1][i]], [O[0][(i + 1) % 4], O[1][(i + 1) % 4], O[1][i]]);
  face.push(triangles.length);
  for (let i = 0; i < n; i++) triangles.push([R[0][i], R[0][(i + 1) % n], R[1][i]], [R[0][(i + 1) % n], R[1][(i + 1) % n], R[1][i]]);
  face.push(triangles.length);
  const near = k => [2, 3, 0, 1][Math.floor(4 * k / n)];
  for (const z of [0, 1]) for (let k = 0; k < n; k++) { triangles.push([R[z][k], R[z][(k + 1) % n], O[z][near(k)]]); if (near(k) !== near((k + 1) % n)) triangles.push([R[z][(k + 1) % n], O[z][near(k)], O[z][near((k + 1) % n)]]); }
  return { points, triangles, face };
}
const shape = ({ state, errors }) => { assert.deepEqual(errors, {}); return state.body.shape; };

test('an octagon in place of a circle is the same solid', () => {
  const s = shape(plate()), r = judge(K, s, mesh());
  assert.equal(r.verdict, 'same', JSON.stringify(r));
  assert.ok(r.edges >= 12);
});

test('a mesh that lacks a face is the same solid', () => {
  const m = mesh(); m.triangles.splice(0, 2);
  assert.equal(judge(K, shape(plate()), m).verdict, 'same');
});

test('each change is another solid, and the count says which', () => {
  const none = judge(K, shape(plate(4, 10, [])), mesh()), more = judge(K, shape(plate(4, 10, [[10, 8], [22, 12]])), mesh());
  assert.equal(none.verdict, 'other'); assert.ok(none.torn > 0 && none.off === 0 && none.bare === 0, 'a hole that is missing leaves torn walls');
  assert.equal(more.verdict, 'other'); assert.ok(more.bare > 0 && more.off === 0 && more.torn === 0, 'a hole too many has bare edges');
  for (const other of [plate(4.1), plate(4, 10.1), plate(4, 10, [[10.1, 8]])]) assert.equal(judge(K, shape(other), mesh()).verdict, 'other');
});

test('a seam between two faces of one plane is no corner that is missing', () => {
  const T = () => new oc.Message_ProgressRange(), box = (z, h, x = 0) => new oc.BRepPrimAPI_MakeBox(K.pnt([x, 0, z]), 30, 20, h).Shape(), cut = s => new oc.BRepAlgoAPI_Cut(s, new oc.BRepPrimAPI_MakeCylinder(new oc.gp_Ax2(K.pnt([10, 8, -1]), new oc.gp_Dir(0, 0, 1)), 4, 20).Shape(), T()).Shape();
  const two = cut(new oc.BRepAlgoAPI_Fuse(box(0, 4), box(4, 6), T()).Shape()), r = judge(K, two, mesh());
  assert.ok(K.faces(two).length > 7, 'the seam is there'); assert.equal(r.verdict, 'same', JSON.stringify(r));
  const moved = cut(new oc.BRepAlgoAPI_Fuse(box(0, 4), box(4, 6, 1), T()).Shape()); assert.equal(judge(K, moved, mesh()).verdict, 'other');
});

test('without a mesh or a solid there is no verdict', () => {
  assert.equal(judge(K, shape(plate()), { points: [], triangles: [] }).verdict, null);
  assert.equal(judge(K, null, mesh()).verdict, null);
});

test('the mesh of a shipped plate is that of its solid', () => {
  const run = a => { const r = spawnSync(process.env.PYTHON || 'python3', a, { cwd: new URL('../..', import.meta.url).pathname, encoding: 'utf8', maxBuffer: 1 << 28 }); assert.equal(r.status, 0, r.stderr); return JSON.parse(r.stdout); };
  const part = 'examples/native/K5_13.CATPart', m = run(['-m', 'tools.shown234', part]);
  const data = run(['-c', `import json\nfrom catre import studio\nprint(json.dumps(studio.solid(open('${part}','rb').read())))`]);
  const r = judge(K, K.fromFaces(data), m);
  assert.equal(r.verdict, 'same', JSON.stringify(r)); assert.equal(m.closed, true);
  // A hole nobody sees: every corner, triangle and edge of the mesh still fits.
  const box = new oc.BRepPrimAPI_MakeBox(K.pnt([-60, -30, 4]), 20, 20, 8).Shape(), hollow = new oc.BRepAlgoAPI_Cut(K.fromFaces(data), box, new oc.Message_ProgressRange()).Shape(), h = judge(K, hollow, m);
  assert.equal(h.verdict, 'other', JSON.stringify(h)); assert.ok(h.blank > 0 && h.spare > 1); assert.deepEqual([h.off, h.torn], [0, 0]);
});
