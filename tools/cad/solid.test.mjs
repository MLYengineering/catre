// node --test tools/cad/solid.test.mjs
// Solids rebuilt from trimmed faces. The chart of each surface is written out here again, after formats/h206.md, so that
// a wrong scale, direction or angle shows. With CATRE_SOLIDS=FILE the faces that Python read from parts are built too.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { oc, Kernel } from './load.mjs';

const K = new Kernel(oc), near = (a, b, t = 1e-6) => assert.ok(Math.abs(a - b) < t * Math.max(1, Math.abs(b)), `${a} against ${b}`);
const frame = { origin: [3, -4, 5], x: [0.6, 0.8, 0], y: [0, 0, 1], z: [0.8, -0.6, 0] }, mix = (o, ...l) => o.map((v, i) => v + l.reduce((s, [k, d]) => s + k * d[i], 0));
const at = (f, u, v) => {
  if (f.kind === 'plane') return mix(f.origin, [u, f.x], [v, f.y]);
  const a = u / f.scale[0], e = f.x.map((x, i) => Math.cos(a) * x + Math.sin(a) * f.y[i]); if (f.kind === 'cylinder') return mix(f.origin, [f.radius, e], [v, f.z]);
  const [r, h] = f.kind === 'cone' ? [f.radius + v * Math.cos(f.angle), v * Math.sin(f.angle)] : [f.radius + f.minor * Math.cos(v / f.scale[1]), f.minor * Math.sin(v / f.scale[1])]; return mix(f.origin, [r, e], [h, f.z]);
};
const line = (a, b) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]); return { kind: 'line', a, b: [(b[0] - a[0]) / l, (b[1] - a[1]) / l], radius: 0, turn: 1, knots: [], from: 0, to: l }; };
// The same way as one quintic, given by its position and two derivatives at both ends.
const jet = (a, b) => { const q = line(a, b), d = [...q.b, 0, 0]; return { ...q, kind: 'jet', a: [[...a, ...d], [...b, ...d]], b: [], knots: [0, q.to] }; };
const patch = (f, [u0, u1, v0, v1], side = line) => { const c = [[u0, v0], [u1, v0], [u1, v1], [u0, v1]], ring = c.map((p, i) => side(p, c[(i + 1) % 4])); return { ...f, sign: 1, member: 1, loops: [ring] }; };

for (const [f, box, area] of [
  [{ ...frame, kind: 'plane', radius: 0, minor: 0, angle: 0, scale: [1, 1] }, [1, 9, 2, 5], 24],
  [{ ...frame, kind: 'cylinder', radius: 7, minor: 0, angle: 0, scale: [7, 1] }, [2, 12, -3, 6], 90],
  [{ ...frame, kind: 'cone', radius: 6, minor: 0, angle: 1.1, scale: [6, 1] }, [1, 9, 2, 5], 8 / 6 * (6 * 3 + Math.cos(1.1) * (25 - 4) / 2)],
  [{ ...frame, kind: 'sphere', radius: 0, minor: 9, angle: 0, scale: [9, 9] }, [3, 12, -4, 6], 9 * 9 * (Math.sin(6 / 9) + Math.sin(4 / 9))],
  [{ ...frame, kind: 'torus', radius: 12, minor: 3, angle: 0, scale: [15, 3] }, [2, 12, 1, 4], 10 / 15 * 3 * (12 * 1 + 3 * (Math.sin(4 / 3) - Math.sin(1 / 3)))],
]) test(`a ${f.kind} is cut where its chart says`, () => {
  for (const side of [line, jet]) {
    const face = K.trimmed(patch(f, box, side)), p = new oc.GProp_GProps(); oc.BRepGProp.SurfaceProperties(face, p, false, false); near(p.Mass(), area, 1e-5);
    const ends = K.edges(face).flatMap(e => { const i = K.edgeInfo(e); return [i.p1, i.p2]; }); for (const u of box.slice(0, 2)) for (const v of box.slice(2)) { const q = at(f, u, v); assert.ok(ends.some(p => Math.hypot(...p.map((x, i) => x - q[i])) < 1e-6), `no corner at ${q}`); }
  }
});
const cube = () => { const side = (origin, x, y) => patch({ origin, x, y, z: [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]], kind: 'plane', radius: 0, minor: 0, angle: 0, scale: [1, 1] }, [0, 10, 0, 10]), X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1], O = [0, 0, 0];
  return { shells: [[side(O, Y, X), side([0, 0, 10], X, Y), side(O, X, Z), side([0, 10, 0], Z, X), side(O, Z, Y), side([10, 0, 0], Y, Z)]], volume: 1000, area: 600, centroid: [5, 5, 5] }; };
test('six faces close to a cube, five do not, and a wrong volume is noticed', () => {
  near(K.volume(K.fromFaces(cube())), 1000); const open = cube(); open.shells[0].pop(); assert.throws(() => K.fromFaces(open), /do not close/); assert.throws(() => K.fromFaces({ ...cube(), volume: 1001 }), /instead of/);
});
test('the solids Python read from parts', { skip: !process.env.CATRE_SOLIDS }, () => {
  for (const [name, d] of Object.entries(JSON.parse(readFileSync(process.env.CATRE_SOLIDS, 'utf8')))) { const p = K.props(K.fromFaces(d)); near(p.volume, d.volume, 1e-7); near(p.area, d.area, 1e-7); p.cog.forEach((x, i) => assert.ok(Math.abs(x - d.centroid[i]) < 1e-6, name)); }
});
