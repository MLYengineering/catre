// node --test tools/cad/solid.test.mjs
// Solids rebuilt from trimmed faces. The chart of each surface is written out here again, after formats/h206.md, so that
// a wrong scale, direction or angle shows. With CATRE_SOLIDS=FILE the faces that Python read from parts are built too.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { oc, Kernel, lib } from './load.mjs';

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
test('faces a few thousandths apart are sewn at the second try, and measured as strictly as the others', () => {
  const shifted = (by, k) => { const c = cube(); c.shells[0][1].origin = c.shells[0][1].origin.map((x, i) => x + (i === k) * by); return c; };
  near(K.volume(K.fromFaces(shifted(4e-3, 0))), 1000, 1e-4); assert.throws(() => K.fromFaces(shifted(4e-2, 0)), /do not close/);
  // Lifted by as much the cube has another volume than the one that is stored.
  assert.throws(() => K.fromFaces(shifted(4e-3, 2)), /do not close/);
});
// ------------------------------------------------------------ solids as operations of a plan
const { settle, imported } = await lib('settle'), { planFor } = await lib('plan'), { macroFor } = await lib('macro');
// A block with its corner at p, whose faces have the records t + 1 to t + 6: low and high along x, y, z. `way` -1 makes the wall of a cavity.
const block = (p, [a, b, c], t = 0, way = 1) => {
  const side = (o, x, y, tag, member, [l, m]) => ({ ...patch({ origin: o.map((v, i) => v + p[i]), x, y, z: [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]], kind: 'plane', radius: 0, minor: 0, angle: 0, scale: [1, 1] }, [0, l, 0, m]), member: member * way, tag: t + tag }), X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1], O = [0, 0, 0];
  return [side(O, Y, Z, 1, -1, [b, c]), side([a, 0, 0], Y, Z, 2, 1, [b, c]), side(O, Z, X, 3, -1, [c, a]), side([0, b, 0], Z, X, 4, 1, [c, a]), side(O, X, Y, 5, -1, [a, b]), side([0, 0, c], X, Y, 6, 1, [a, b])];
};
const size = ([a, b, c]) => a * b * c, skin = ([a, b, c]) => 2 * (a * b + b * c + c * a), stored = (p, d, tags = [1]) => ({ shells: [block(p, d)], lumps: [[0]], volume: size(d), area: skin(d), box: [p.map(x => x - 0.1), p.map((x, i) => x + d[i] + 0.1)], tags, bodies: 1 });
const S = { kind: 'solid', name: 'Solid.1', solid: stored([5, 6, 7], [60, 40, 10]) }, face = (tag, feature = 'Solid.1') => ({ feature, face: 'stored', tag }), run = (ops, solid = null, bodies = 1) => { const k = new Kernel(oc); return { k, ...settle(k, { name: 'T', operations: ops }, solid, p => p, bodies) }; };
const gives = (ops, v, ...more) => { const r = run(ops, ...more); assert.deepEqual(Object.values(r.errors), []); near(r.k.volume(r.shape), v); return r; };

test('every face keeps the record it came from', () => {
  const { shape, tags } = K.fromStored(stored([5, 6, 7], [60, 40, 10], [77])), at = { 1: [5, 26, 12], 2: [65, 26, 12], 3: [35, 6, 12], 4: [35, 46, 12], 5: [35, 26, 7], 6: [35, 26, 17] };
  assert.equal(new Set(tags).size, 6); K.faces(shape).forEach((f, i) => K.faceInfo(f).at.forEach((x, k) => near(x, at[tags[i]][k])));
});
test('features stand on a solid that has none', () => {
  const V = 24000, r = gives([S], V); assert.deepEqual([r.features.map(f => f.type), imported(r.plan), r.doubts], [['solid'], true, []]);
  const bore = { kind: 'hole', name: 'H', plane: 'XY', x: 30, y: 20, diameter: 6, depth: null }, edge = [face(2), face(6)];
  gives([S, bore], V - Math.PI * 90); assert.equal(imported({ operations: [S, bore] }), false);
  gives([S, { kind: 'chamfer', name: 'C', length: 2, edges: [edge] }], V - 2 * 40);
  gives([S, { kind: 'fillet', name: 'F', radius: 3, edges: [edge] }], V - (1 - Math.PI / 4) * 9 * 40);
  gives([S, { kind: 'chamfer', name: 'C', length: 2, edges: [[face(1), face(5)]] }], V - 2 * 40);
  gives([S, { kind: 'shell', name: 'W', inside: 1, outside: 0, faces: [face(6)] }], V - 58 * 38 * 9);
  gives([S, { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 17, profile: { circle: [30, 20, 4] }, upto: { to: { at: [[0, 0, 17], [0, 0, 1]], face: face(6) } } }], V + Math.PI * 16 * 7);
  // A fillet on a face that is not there says so. It is never put on another one.
  assert.match(Object.values(run([S, { kind: 'fillet', name: 'F', radius: 3, edges: [[face(2), face(9)]] }]).errors)[0], /no longer there/);
});
test('solids in bodies of their own, and what takes them', () => {
  const T = { kind: 'solid', name: 'Solid.2', solid: stored([15, 16, 0], [10, 10, 30], [2]) }, body = { kind: 'body', name: 'B' };
  gives([S, body, T, { kind: 'remove', name: 'R', body: 'B' }], 24000 - 1000); gives([S, body, T, { kind: 'add', name: 'R', body: 'B' }], 24000 + 2000);
  // The only body need not be the PartBody. Two side by side are compared together.
  gives([body, T], 3000, K.fromFaces(T.solid)); const both = K.together([S, T].map(o => ({ shape: K.fromFaces(o.solid) })));
  assert.equal(run([S, body, T], both, 2).same, true); assert.equal(run([S, body, T], K.fromFaces(S.solid), 2).same, false); assert.equal(run([S, body, T], K.fromFaces(S.solid)).same, true);
  // The import stands unseen beside a body that was drawn again, and that one is stored as what is shown. A public design.
  const drawn = { kind: 'pad', name: 'P', plane: 'XY', from: 0, to: 30, profile: { points: [[15, 16], [25, 16], [25, 26], [15, 26]], edges: [['line'], ['line'], ['line'], ['line']] } };
  assert.equal(run([S, body, drawn], K.fromFaces(T.solid)).same, true); assert.equal(run([S, body, { ...drawn, to: 29 }], K.fromFaces(T.solid)).same, false);
  // The PartBody can be empty, and an import stand unseen beside the same one with more features. Three public designs.
  const two = [{ kind: 'body', name: 'C' }, S, body, drawn], tall = { ...drawn, to: 29 }; assert.equal(run(two, K.fromFaces(T.solid)).same, true); assert.equal(run([{ kind: 'body', name: 'C' }, S, body, tall], K.fromFaces(T.solid)).same, false);
  assert.equal(run([{ kind: 'body', name: 'C' }, { ...drawn, name: 'Q', to: 40 }, body, drawn], K.fromFaces(T.solid)).same, false);
  // Where the PartBody has features of its own the shown solid has to be theirs.
  assert.equal(run([S, { ...drawn, name: 'Q', to: 40 }, body, drawn], K.fromFaces(T.solid)).same, false);
});
test('two parts with the same records and the same volume stay two', () => {
  // The program keeps one modeller for all files it opens. A plate turned by 90 degrees, or with its hole moved, has equal records, volume and area.
  const k = new Kernel(oc); for (const d of [[60, 40, 10], [40, 60, 10], [60, 40, 10]]) { const s = k.fromFaces(stored([0, 0, 0], d)), box = k.box(s); near(k.volume(s), 24000); d.forEach((x, i) => near(box[1][i], x)); }
  const s = stored([1, 2, 3], [60, 40, 10]); assert.equal(k.fromFaces(s), k.fromFaces(structuredClone(s))); for (let n = 1; n < 20; n++) k.fromFaces(stored([n, 0, 0], [5, 5, 5])); assert.equal(k.stored.size, 8);
});
test('several volumes, and a cavity', () => {
  const two = { ...stored([0, 0, 0], [10, 10, 10]), tags: [3, 4], shells: [block([0, 0, 0], [10, 10, 10]), block([20, 0, 0], [3, 3, 3], 10)], lumps: [[0], [1]], volume: 1027, area: 654 };
  const r = gives([{ ...S, solid: two }], 1027); assert.equal(r.k.explore(r.shape, 'SOLID').length, 2);
  const hollow = { ...two, tags: [5], shells: [block([0, 0, 0], [10, 10, 10]), block([2, 2, 2], [3, 3, 3], 10, -1)], lumps: [[0, 1]], volume: 973 }; gives([{ ...S, solid: hollow }], 973);
  const wrong = { ...hollow, tags: [6], shells: [hollow.shells[0], block([20, 2, 2], [3, 3, 3], 10, -1)] }; assert.match(Object.values(run([{ ...S, solid: wrong }]).errors)[0], /does not lie inside/);
});
test('what is not that solid gives no solid', () => {
  for (const [bad, why] of [[{ volume: 24001 }, /mm³ instead/], [{ area: 6001 }, /of surface instead/], [{ shells: [S.solid.shells[0].slice(1)] }, /do not close/]]) {
    const r = run([{ ...S, solid: { ...S.solid, ...bad, tags: [9] } }]); assert.match(Object.values(r.errors)[0], why); assert.equal(r.shape, null);
  }
  const r = run([{ ...S, solid: { ...S.solid, box: [[0, 0, 0], [60, 60, 60]] } }]); assert.match(r.doubts[0], /reach out of the box/);
});
test('a spline patch with weights is the cylinder it stands for', () => {
  // A quarter of a round bar, radius 5 and length 7. The round face is rational, its rims are straight in its chart.
  const w = Math.SQRT1_2, flat = (origin, x, y, loop, member, tag) => ({ kind: 'plane', origin, x, y, z: [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]], radius: 0, minor: 0, angle: 0, scale: [1, 1], sign: 1, member, tag, loops: [loop] }), ring = c => c.map((p, i) => line(p, c[(i + 1) % c.length]));
  const arc = { kind: 'circle', a: [0, 0], b: [], radius: 5, turn: 1, knots: [], from: 0, to: 5 * Math.PI / 2 }, end = [line([0, 0], [5, 0]), arc, line([0, 5], [0, 0])], X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1];
  const round = { kind: 'spline', degree: [2, 1], u: { knots: [0, 1], times: [3, 3] }, v: { knots: [0, 7], times: [2, 2] }, poles: [[5, 0], [5, 5], [0, 5]].map(([x, y]) => [[x, y, 0], [x, y, 7]]), weights: [[1, 1], [w, w], [1, 1]], sign: 1, member: 1, tag: 1, loops: [ring([[0, 0], [1, 0], [1, 7], [0, 7]])] };
  const bar = { shells: [[round, flat([0, 0, 0], X, Y, end, -1, 2), flat([0, 0, 7], X, Y, end, 1, 3), flat([0, 0, 0], Y, Z, ring([[0, 0], [5, 0], [5, 7], [0, 7]]), -1, 4), flat([0, 0, 0], Z, X, ring([[0, 0], [7, 0], [7, 5], [0, 5]]), -1, 5)]], lumps: [[0]], volume: 25 * Math.PI / 4 * 7, area: 5 * Math.PI / 2 * 7 + 2 * 25 * Math.PI / 4 + 70, tags: [8] };
  near(K.volume(K.fromFaces(bar)), bar.volume); assert.throws(() => K.fromFaces({ ...bar, tags: [9], shells: [[{ ...round, weights: undefined }, ...bar.shells[0].slice(1)]] }));
});
test('an imported solid has no steps for a macro', () => {
  const r = gives([S], 24000), k = new Kernel(oc), doc = { name: 'T', features: r.features, parameters: [] }; assert.throws(() => macroFor(k, doc, k.build(doc)), /no steps/);
  assert.ok(planFor(k, doc, k.build(doc)).plan);           // the writer may take the shape of the block, as layers
});
test('the solids Python read from parts', { skip: !process.env.CATRE_SOLIDS }, () => {
  for (const [name, d] of Object.entries(JSON.parse(readFileSync(process.env.CATRE_SOLIDS, 'utf8')))) { const p = K.props(K.fromFaces(d)); near(p.volume, d.volume, 1e-7); near(p.area, d.area, 1e-7); p.cog.forEach((x, i) => assert.ok(Math.abs(x - d.centroid[i]) < 1e-6, name)); }
});
test('corners that two edges state apart are one corner, as far as the part itself says', () => {
  // A cube of 10 mm. Each side of each face is moved a little, every one another way, as older parts state their corners.
  const side = (origin, x, y, z) => ({ kind: 'plane', origin, x, y, z, radius: 0, minor: 0, angle: 0, scale: [1, 1] }), X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1], m = v => v.map(c => -c);
  const cube = gap => { let n = 0; const moved = p => p.map(c => c + gap * Math.sin(++n * 2.4)), apart = (a, b) => line(moved(a), moved(b)), face = f => patch(f, [0, 10, 0, 10], apart);
    return { volume: 1000, area: 600, width: 2 * gap, shells: [[side([0, 0, 0], Y, X, m(Z)), side([0, 0, 10], X, Y, Z), side([0, 0, 0], X, Z, m(Y)), side([0, 10, 0], Z, X, Y), side([0, 0, 0], Z, Y, m(X)), side([10, 0, 0], Y, Z, X)].map(face)] }; };
  for (const gap of [0, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 5e-3]) near(K.volume(K.fromFaces(cube(gap))), 1000, 1e-6 + 2 * gap);
  // What stands further apart than the part says is no loop.
  assert.throws(() => K.fromFaces({ ...cube(5e-3), width: 0 }), /a loop of the stored solid is refused/);
  near(oc.BRepLib.Precision(), 1e-7, 1e-12);
});
