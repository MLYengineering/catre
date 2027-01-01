// node --test tools/cad/model.test.mjs
// What the modeller does as CATIA does it: patterns place by place, the curve of a spline, the frame of a sketch, three
// more constraints, and bodies side by side. The values are worked out by hand, others are named where they stand.
// With CATRE_FREECAD=FOLDER the FreeCAD files are written there too, to be opened in FreeCAD.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { oc, Kernel, lib } from './load.mjs';

const { jets, beziers, splinePoints, splineAt, crossings } = await lib('profile'), { frameFor, dot, cross, PLANES } = await lib('geom'), { settle, spanOf, rimOf, reached } = await lib('solver'), { bodiesOf } = await lib('features');
const { planFor } = await lib('plan'), { macroFor } = await lib('macro'), fc = await lib('freecad'), sc = await lib('solidcraft');
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e * Math.max(1, Math.abs(b)), `${a} against ${b}`), close = (a, b, e = 1e-9) => [a].flat(9).forEach((x, i) => assert.ok(Math.abs(x - [b].flat(9)[i]) < e, `${[a]} against ${[b]}`));
const P = (id, x, y, more) => ({ id, type: 'point', x, y, ...more }), L = (id, p1, p2, more) => ({ id, type: 'line', p1, p2, ...more }), C = (type, refs, value, more) => ({ id: type + refs, type, refs, ...(value === undefined ? {} : { value }), ...more });
const on = (id, entities, support = 'XY', constraints = []) => ({ id, type: 'sketch', name: id, support, entities, constraints });
const rect = (id, x, y, w, h, support) => on(id, [P('a', x, y), P('b', x + w, y), P('c', x + w, y + h), P('d', x, y + h), L('ab', 'a', 'b'), L('bc', 'b', 'c'), L('cd', 'c', 'd'), L('da', 'd', 'a')], support);
const disc = (id, x, y, r, support) => on(id, [P('m', x, y), { id: 'k', type: 'circle', c: 'm', r }], support), dim = value => ({ mode: 'dim', value });
const pad = (id, sketch, h, more) => ({ id, type: 'pad', name: id, sketch, limit1: dim(h), limit2: dim(0), ...more }), pocket = (id, sketch, h, more) => ({ ...pad(id, sketch, h, more), type: 'pocket' }), level = (id, offset) => ({ id, type: 'plane', name: id, mode: 'offset', ref: 'XY', offset });
const build = (...features) => { const K = new Kernel(oc), b = K.build({ features, parameters: [] }); return { K, ...b, doc: { name: 'Test', features, parameters: [] }, sum: K.solids(b.state).length ? K.volume(K.together(K.solids(b.state).map(([, q]) => q))) : 0, each: Object.fromEntries(K.solids(b.state).map(([id, q]) => [id, K.volume(q.shape)])) }; };
const good = (...f) => { const b = build(...f); assert.deepEqual(b.errors, {}); return b; };
const freecad = async (b, name) => { const r = await fc.write(b.K, b.doc, n => b.K.build(b.doc, n)); if (process.env.CATRE_FREECAD) writeFileSync(`${process.env.CATRE_FREECAD}/${name}.FCStd`, r.bytes); const back = await fc.read(new Kernel(oc), r.bytes, name); return { notes: r.notes, back: good(...back.features), features: back.features, read: back.notes }; };
const kinds = list => list.map(f => f.type).filter(t => t !== 'sketch' && t !== 'plane');

// ------------------------------------------------------------ 1. order of a pattern
// A boss 20 long with a window 6 x 10 in it, three times 10 apart. Each boss fills the window before it, so one window is left.
const windows = [rect('s1', 0, 0, 60, 20), pad('base', 's1', 10), level('q1', 10), rect('s2', 0, 0, 20, 20, 'q1'), pad('boss', 's2', 10), level('q2', 20), rect('s3', 12, 5, 6, 10, 'q2'), pocket('window', 's3', 10)];
const row = { id: 'r', type: 'rectpattern', name: 'Row', features: ['boss', 'window'], dir1: 'X', count1: 3, step1: 10 }, left = 12000 + 8000 - 600, other = 12000 + 8000 - 1200;
test('a pattern of several features goes place by place', () => {
  const b = good(...windows, row); near(b.sum, left); near(good(...windows, { ...row, features: ['boss'] }, { ...row, id: 'r2', features: ['window'] }).sum, other);
  // Mirrored at x = 15: the boss to 10 .. 30 fills the window, its own one is at 12 .. 18 again. Only the base and 30 of boss stay, less one window.
  const q = { id: 'm', type: 'plane', name: 'm', mode: 'offset', ref: 'YZ', offset: 15 }; near(good(...windows, q, { id: 'x', type: 'mirror', name: 'Mirror', plane: 'm', features: ['boss', 'window'] }).sum, 12000 + 6000 - 600);
  assert.equal(b.K.apart(b.doc.features, [], b.doc.features.at(-1)).length, 2); assert.equal(b.K.apart(b.doc.features, [], { ...row, features: ['boss'] }), null);
  const apart = good(...windows, { ...row, step1: 20 }); near(apart.sum, 12000 + 12000 - 1800); assert.equal(apart.K.apart(apart.doc.features, [], apart.doc.features.at(-1)), null);
});
test('the plan and the macro write the copies in the same order', () => {
  const b = good(...windows, row), r = planFor(b.K, b.doc, b); assert.equal(r.how, 'features'); assert.ok(r.proof.ok);
  assert.deepEqual(r.plan.operations.filter(o => o.kind !== 'plane').map(o => o.name), ['base', 'boss', 'window', 'boss_2', 'window_2', 'boss_3', 'window_3']);
  const made = macroFor(b.K, b.doc, b).match(/Set F9_\w+ = Solid\.AddNew\w+/g); assert.deepEqual(made.map(t => t.replace(/ = Solid\.AddNew/, ' ')), ['Set F9_F5_1 Pad', 'Set F9_F8_1 Pocket', 'Set F9_F5_2 Pad', 'Set F9_F8_2 Pocket']);
});
test('FreeCAD and SolidCraft repeat one feature after the other, and that is not hidden', async () => {
  const b = good(...windows, row), r = await freecad(b, 'order'); near(r.back.sum, left); assert.ok(!kinds(r.features).includes('solid')); assert.equal(kinds(r.features).length, 7);
  await assert.rejects(async () => sc.write(b.K, b.doc, n => b.K.build(b.doc, n)), /one after the other/);
  // Made by a script in FreeCAD 26.3, which reports 18800 and 1822.1237.
  const f = await fc.read(new Kernel(oc), new Uint8Array(readFileSync(new URL('../../examples/exchange/pattern_of_two_bodies.FCStd', import.meta.url))), 'x'), g = good(...f.features);
  assert.deepEqual(Object.values(g.each).map(v => Math.round(v * 1e4) / 1e4), [18800, 1822.1237]); assert.deepEqual(kinds(f.features), ['pad', 'pad', 'pocket', 'rectpattern', 'rectpattern', 'body', 'pad']); assert.match(f.notes.join(), /one pattern for each of its features/);
  assert.deepEqual(f.features.at(-2).constraints.filter(c => c.rim).map(c => [c.value, c.rim]), [[80, [-1, 0]], [3, [-1, -1]]]);
});

// ------------------------------------------------------------ 2. splines
// Through these three points the rule gives the parabola y = 5 - (x - 10)^2 / 20: nothing above the second power is left
// when the third and the fourth derivative vanish at the ends and the curve is the same from both sides.
const arch = [[0, 0], [10, 5], [20, 0]], bow = (id, pts, more = []) => on(id, [...pts.map(([x, y], i) => P(`p${i}`, x, y)), { id: 's', type: 'spline', pts: pts.map((_, i) => `p${i}`) }, ...more]);
test('three points in an arch give a parabola', () => {
  for (const [x, y] of splinePoints(arch, 16)) near(y, 5 - (x - 10) ** 2 / 20, 1e-12);
  const h = Math.sqrt(125), { u, d, s } = jets(arch); close(u, [0, h, 2 * h]); close(d, [[10 / h, 10 / h], [10 / h, 0], [10 / h, -10 / h]]); close(s, [[0, -10 / 125], [0, -10 / 125], [0, -10 / 125]]);
  const b = good(bow('s1', arch, [L('l', 'p0', 'p2')]), pad('p', 's1', 3)); near(b.sum, 200 / 3 * 2 / 2 * 3, 1e-9); assert.ok(b.state.body.names.includes('p:side:s'));
});
test('four points: the numbers of tools.sketch197, and a curve that runs on to the fourth derivative', () => {
  const p = [[0, 0], [9, 7], [20, 6], [26, -3]], { u, d, s } = jets(p), K = new Kernel(oc), g = K.spline(p, q => K.pnt([...q, 0]));
  // python3 -m tools.sketch197 spline 0,0 9,7 20,6 26,-3
  close(beziers(p), [[[0.0, 0.0], [1.26849600647, 2.190771843531], [2.814829199884, 3.987200078337], [4.63899958024, 5.389284704418], [6.74100714754, 6.397025721773], [9.0, 7.0]], [[9.0, 7.0], [11.188381808747, 7.584126656344], [13.524088269721, 7.788395295967], [15.897249615138, 7.603329966069], [18.091560591645, 7.010274958053], [20.0, 6.0]], [[20.0, 6.0], [21.868922925806, 5.010643973182], [23.463690331336, 3.621167174606], [24.683792312212, 1.822900912884], [25.529228868433, -0.384154811985], [26.0, -3.0]]], 1e-9);
  assert.equal(g.Degree(), 5); assert.equal(g.NbPoles(), p.length + 4); assert.equal(g.Multiplicity(2), 1);
  u.forEach((t, i) => { const q = g.EvalD2(t); close([q.Point.X(), q.Point.Y(), q.D1.X(), q.D1.Y(), q.D2.X(), q.D2.Y()], [...p[i], ...d[i], ...s[i]], 1e-9); });
  for (const t of [0.1, 0.37, 0.8]) { const q = g.EvalD0(t * u[3]), r = splineAt(p, t); close([q.X(), q.Y()], r); }
});
test('a long spline, two points and points on one another', () => {
  const many = Array.from({ length: 120 }, (_, i) => [3 * i, 20 * Math.sin(i / 4)]), b = good(bow('s1', many, [P('e', 357, -50), P('f', 0, -50), L('x', 'p119', 'e'), L('y', 'e', 'f'), L('z', 'f', 'p0')]), pad('p', 's1', 2)); assert.ok(b.sum > 2 * 357 * 40);
  close(splinePoints([[0, 0], [4, 2]], 2), [[0, 0], [2, 1], [4, 2]]); assert.deepEqual(splinePoints([[1, 1], [1, 1]]), [[1, 1]]); assert.throws(() => jets([[0, 0], [0, 0], [1, 1]]), /two points of the spline are one/);
  assert.match(build(bow('s1', [[0, 0], [10, 5], [10, 5], [20, 0]], [L('l', 'p0', 'p3')]), pad('p', 's1', 3)).errors.p, /are one/);
});
test('a spline that ends where it begins closes with a corner there', () => {
  const pts = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], { d } = jets(pts); assert.ok((d[0][0] * d[4][0] + d[0][1] * d[4][1]) / Math.hypot(...d[0]) / Math.hypot(...d[4]) < 0.95);
  const s = bow('s1', pts.slice(0, 4)); s.entities.at(-1).pts.push('p0'); const b = good(s, pad('p', 's1', 5)); let area = 0; const q = splinePoints(pts, 400); q.forEach(([x, y], i) => { const [u, v] = q[(i + 1) % q.length]; area += (x * v - u * y) / 2; }); near(b.sum, 5 * area, 1e-5); assert.equal(b.K.topology(b.state.body).faces.length, 3);
});
test('lines and circles meet a spline where it is', () => {
  // y = 3.2 on the parabola: (x - 10)^2 = 36. A circle of radius 5 about (10, 0) touches only the top.
  close(crossings(arch, q => q[1] - 3.2), [[4, 3.2], [16, 3.2]], 1e-7); close(crossings(arch, q => q[1]), [[0, 0], [20, 0]], 1e-7); close(crossings(arch, q => Math.hypot(q[0] - 10, q[1]) - 5), [[10, 5]], 1e-7);
});
test('a spline goes out and says what other programs make of it', async () => {
  const b = good(bow('s1', arch, [L('l', 'p0', 'p2')]), pad('p', 's1', 3)), r = await freecad(b, 'spline'); assert.match(r.notes.join(), /points a spline runs through/); near(r.back.sum, 200, 1e-9);
  const s = await sc.write(b.K, b.doc, n => b.K.build(b.doc, n)); assert.match(s.notes.join(), /another curve/); const back = await sc.read(new Kernel(oc), s.bytes); near(good(...back.features).sum, 200, 1e-9); assert.match(back.notes.join(), /as CATIA draws it/);
  const m = macroFor(b.K, b.doc, b); assert.match(m, /CreateSpline\(Poles\)/); assert.equal((m.match(/CreateControlPoint\(/g) || []).length, 3); assert.equal((m.match(/Draw\.CreatePoint\(/g) || []).length, 2); assert.match(m, /Hold2 Sketch1, 2, Poles\(0\), P0/);
  const step = new Kernel(oc), again = step.fromStep(new TextEncoder().encode(b.K.step(b.state.body.shape))); near(step.volume(again), 200, 1e-6);
});

// ------------------------------------------------------------ 3. frames
test('the frame of a sketch is square and changes over at a level of 1e-6', () => {
  const tilt = (t, a = 0) => [Math.sin(t) * Math.cos(a), Math.sin(t) * Math.sin(a), Math.cos(t)], square = f => { for (const [a, b, v] of [[f.h, f.v, 0], [f.h, f.n, 0], [f.v, f.n, 0], [f.h, f.h, 1], [f.v, f.v, 1]]) assert.ok(Math.abs(dot(a, b) - v) < 1e-14); close(cross(f.h, f.v), f.n, 1e-14); };
  for (const t of [0, 3e-7, 9.9e-7, 1.1e-6, 2.4e-4, 0.01, 0.014, 0.5, Math.PI / 2, 3, Math.PI]) for (const a of [0, 1, 4]) square(frameFor([1, 2, 3], tilt(t, a)));
  const low = frameFor([0, 0, 5], tilt(3e-7, 1)); near(low.h[0], 1); assert.ok(Math.abs(low.h[1]) < 1e-12);
  // Above it V looks up the slope and H is level: for a normal leaning to x that is H = y, V = -x.
  for (const t of [1.1e-6, 2.4e-4, 0.014]) { const f = frameFor([0, 0, 5], tilt(t)); close(f.h, [0, 1, 0], 1e-15); close(f.v, [-Math.cos(t), 0, Math.sin(t)], 1e-15); close(f.o, f.n.map(x => x * 5 * Math.cos(t)), 1e-12); }
  for (const p of Object.values(PLANES)) close(Object.values(frameFor(p.o, p.n)), [p.o, p.h, p.v, p.n]); close(frameFor([0, 0, 0], [0, 0, -1]).v, [0, -1, 0]);
});
test('a pad on a plane with a small tilt keeps its volume through plan, macro and FreeCAD', async () => {
  for (const t of [2e-6, 1e-5, 0.005]) { const b = good({ id: 'q', type: 'plane', name: 'q', mode: 'fixed', at: [0, 0, 7], normal: [Math.sin(t), 0, Math.cos(t)] }, rect('s1', 3, 1, 40, 30, 'q'), pad('p', 's1', 20)); near(b.sum, 24000); assert.ok(planFor(b.K, b.doc, b).proof.ok); macroFor(b.K, b.doc, b); near((await freecad(b, `tilt${t}`)).back.sum, 24000); }
});

// ------------------------------------------------------------ 4. constraints
const at = (s, id) => { const e = s.entities.find(q => q.id === id); return e.type === 'circle' ? e.r : [e.x, e.y]; };
test('two lines mirrored at a third, their ends stay free', () => {
  const s = { entities: [P('a', 10, 0), P('b', 20, 30), P('c', -14, 2), P('d', -17, 20), L('one', 'a', 'b'), L('two', 'c', 'd')], constraints: [C('fix', ['a']), C('fix', ['b']), C('symmetric', ['one', 'two', 'V'])] }, r = settle(s, Number); assert.ok(r.ok); assert.equal(r.free, 2); assert.equal(r.redundant.size, 0);
  // The mirror image of the first line is x = -10 - y / 3.
  for (const i of ['c', 'd']) { const [x, y] = at(s, i); near(x, -10 - y / 3); } assert.ok(at(s, 'd')[1] - at(s, 'c')[1] > 15);
  // Two upright lines: their direction is known already, the distance is new. So the constraint is not one too many.
  const u = { entities: [P('a', 10, 0), P('b', 10, 30), P('c', -14, 2), P('d', -14, 20), L('one', 'a', 'b'), L('two', 'c', 'd')], constraints: [C('fix', ['a']), C('fix', ['b']), C('vertical', ['two']), C('symmetric', ['one', 'two', 'V'])] }, q = settle(u, Number); assert.ok(q.ok); assert.equal(q.redundant.size, 0); near(at(u, 'c')[0], -10); near(at(u, 'd')[0], -10);
  // About a slanted line through the origin, y = x: the image of y = 5 is x = 5.
  const w = { entities: [P('o', 0, 0), P('e', 9, 9), L('m', 'o', 'e', { axis: true }), P('a', 1, 5), P('b', 8, 5), P('c', 6, 1), P('d', 7, 9), L('one', 'a', 'b'), L('two', 'c', 'd')], constraints: ['o', 'e', 'a', 'b'].map(i => C('fix', [i])).concat(C('symmetric', ['one', 'two', 'm'])) }; assert.ok(settle(w, Number).ok); near(at(w, 'c')[0], 5); near(at(w, 'd')[0], 5);
  assert.equal(settle({ ...w, constraints: [C('symmetric', ['one', 'a', 'm'])] }, Number).ok, false);
});
test('as far from a point: two lines, two points', () => {
  const s = { entities: [P('a', -25, 0), P('b', -25, 30), P('c', 14, 2), P('d', 14, 20), L('one', 'a', 'b'), L('two', 'd', 'c')], constraints: [C('fix', ['a']), C('fix', ['b']), C('vertical', ['two']), C('equidistant', ['one', 'two', 'O'])] }, r = settle(s, Number); assert.ok(r.ok); near(at(s, 'c')[0], 25); near(at(s, 'd')[0], 25); assert.equal(r.free, 2);
  // (30, 40) is 50 from the origin. The other point keeps its direction, 3 to 1 of sqrt 10.
  const t = { entities: [P('a', 30, 40), P('b', -3, 1), L('g', 'b', 'z'), P('z', -9, 3)], constraints: [C('fix', ['a']), C('fix', ['z']), C('coincident', ['O', 'g']), C('equidistant', ['a', 'b', 'O'])] }; assert.ok(settle(t, Number).ok); const [x, y] = at(t, 'b'); near(Math.hypot(x, y), 50); near(x, -3 * y);
  // A centered rectangle the way most designers hold one: four directions, two lengths, twice as far from the origin.
  const q = { entities: [P('a', 1, 2), P('b', 48, -1), P('c', 52, 33), P('d', -2, 29), L('ab', 'a', 'b'), L('bc', 'b', 'c'), L('cd', 'c', 'd'), L('da', 'd', 'a')], constraints: [C('horizontal', ['ab']), C('horizontal', ['cd']), C('vertical', ['bc']), C('vertical', ['da']), C('length', ['ab'], 60), C('length', ['bc'], 40), C('equidistant', ['ab', 'cd', 'O']), C('equidistant', ['bc', 'da', 'O'])] };
  // Drawn beside the origin both upright lines would have to lie on one side, so it starts around it.
  q.entities.forEach(e => { if (e.type === 'point') { e.x -= 25; e.y -= 15; } }); const f = settle(q, Number); assert.ok(f.ok); assert.equal(f.free, 0); close(at(q, 'c'), [30, 20], 1e-7);
  assert.match(settle({ ...q, constraints: [C('equidistant', ['ab', 'a', 'O'])] }, Number).why, /Equidistance does not fit/);
});
test('distances to the edge of a circle', () => {
  const held = (y, r, v, rim, refs = ['k', 'H']) => { const s = { entities: [P('m', 0, y), { id: 'k', type: 'circle', c: 'm', r }], constraints: [C('coincident', ['m', 'V']), C('radius', ['k'], r), C('distance', refs, v, { rim })] }, q = settle(s, Number); assert.ok(q.ok, q.why); assert.equal(q.free, 0); return at(s, 'm')[1]; };
  near(held(30, 10, 15, [-1, 0]), 25); near(held(-30, 10, 15, [0, -1], ['H', 'k']), -25); near(held(3, 10, 5, [-1, 0]), 5); near(held(30, 10, 45, [1, 0]), 35); near(held(30, 10, 15, [-1, 0], ['k', 'O']), 25); near(held(3, 10, 4, [-1, 0], ['k', 'O']), 6);
  const two = (x, ra, rb, v) => { const s = { entities: [P('m', 0, 0), P('n', x, 0), { id: 'k', type: 'circle', c: 'm', r: ra }, { id: 'l', type: 'circle', c: 'n', r: rb }], constraints: [] }, { d, radii } = spanOf(s.entities, ['k', 'l']), rim = rimOf(d, radii); s.constraints = [C('fix', ['m']), C('radius', ['k'], ra), C('radius', ['l'], rb), C('coincident', ['n', 'H']), C('distance', ['k', 'l'], v, { rim })]; assert.ok(settle(s, Number).ok); return [at(s, 'n')[0], rim]; };
  let [x, rim] = two(40, 10, 5, 20); near(x, 35); assert.deepEqual(rim, [-1, -1]); [x, rim] = two(3, 20, 5, 7); near(x, 8); assert.deepEqual(rim, [-1, 1]); [x, rim] = two(3, 5, 20, 7); near(x, 8); assert.deepEqual(rim, [1, -1]); near(Math.abs(reached(3, [1, -1], [5, 20])), 12);
  // An arc counts by its circle, and without `rim` the center is meant as before.
  const s = { entities: [P('m', 0, 30), P('a', 10, 30), P('b', -10, 30), { id: 'k', type: 'arc', c: 'm', p1: 'a', p2: 'b' }], constraints: [C('radius', ['k'], 10), C('distance', ['k', 'H'], 15, { rim: [-1, 0] })] }; assert.ok(settle(s, Number).ok); near(at(s, 'm')[1], 25); s.constraints[1] = C('distance', ['k', 'H'], 15); assert.ok(settle(s, Number).ok); near(at(s, 'm')[1], 15);
  for (const [refs, more, why] of [[['k', 'H'], { rim: [-1, 1] }, /does not fit/], [['m', 'H'], { rim: [-1, 0] }, /does not fit/]]) assert.match(settle({ ...s, constraints: [C('distance', refs, 5, more)] }, Number).why, why); assert.match(settle({ ...s, constraints: [C('distance', ['k', 'H'], -5, { rim: [-1, 0] })] }, Number).why, /positive/);
});
const held = () => { const s = disc('s1', 0, 25, 10); s.entities.push(P('a', -20, 0), P('b', -20, 50), P('c', 20, 0), P('d', 20, 50), L('ab', 'a', 'b', { construction: true }), L('cd', 'c', 'd', { construction: true }), P('o', 0, 0), P('t', 0, 50), L('ax', 'o', 't', { axis: true }));
  s.constraints = [C('radius', ['k'], 10), C('distance', ['k', 'ab'], 10, { rim: [-1, 0] }), C('symmetric', ['ab', 'cd', 'ax']), C('equidistant', ['ab', 'cd', 'm'])]; return good(s, pad('p', 's1', 4)); };
test('the new constraints in the exports', async () => {
  const b = held(), r = await freecad(b, 'constraints'); assert.match(r.notes.join(), /no counterpart for symmetry, equidistance/); assert.deepEqual(r.features.find(f => f.type === 'sketch').constraints.filter(c => c.rim).map(c => [c.value, c.rim]), [[10, [-1, 0]]]); near(r.back.sum, 400 * Math.PI);
  const s = await sc.write(b.K, b.doc, n => b.K.build(b.doc, n)); assert.match(s.notes.join(), /not written: equidistance/); const back = (await sc.read(new Kernel(oc), s.bytes)).features.find(f => f.type === 'sketch').constraints; assert.deepEqual(back.filter(c => c.rim).map(c => [c.value, c.rim]), [[10, [0, -1]]]); assert.equal(back.filter(c => c.type === 'symmetric').length, 1);
  const m = macroFor(b.K, b.doc, b); assert.match(m, /Hold3 Sketch1, 15, E\d+, E\d+, E\d+/); assert.match(m, /Hold3 Sketch1, 17, E\d+, E\d+, P0/); assert.match(m, /HoldAt Sketch1, E\d+, E\d+, 10\.0/);
  // The plan for the CATPart writer has no word for them. The geometry holds.
  const plan = good(...(() => { const d = rect('s1', 0, 0, 40, 30); d.constraints = [C('horizontal', ['ab']), C('equidistant', ['ab', 'cd', 'O'])]; return [d, pad('p', 's1', 5)]; })()); assert.deepEqual(planFor(plan.K, plan.doc, plan).plan.operations[0].profile.constraints, [['horizontal', 1]]); assert.deepEqual(planFor(plan.K, plan.doc, plan).plan.operations[0].profile.points.slice(1, 3).map(p => p[1]), [0, 0]);
});

// ------------------------------------------------------------ 5. bodies
const block = [rect('s1', 0, 0, 40, 30), pad('p1', 's1', 20)], body = { id: 'B', type: 'body', name: 'Body.2' }, pin = [body, disc('s2', 80, 15, 5), pad('p2', 's2', 30)], home = { id: 'h', type: 'body', name: 'Work in PartBody', body: 'main' }, V = 750 * Math.PI;
test('bodies that no operation took stand side by side', () => {
  const b = good(...block, ...pin), all = b.K.solids(b.state); assert.deepEqual(all.map(([id]) => id), ['main', 'B']); near(b.each.main, 24000); near(b.each.B, V); near(b.sum, 24000 + V); assert.equal(b.state.at, 'B');
  const p = b.K.props(b.K.together(all.map(([, q]) => q))); close(p.box, [[0, 0, 0], [85, 30, 30]], 1e-5); near(p.cog[0], (24000 * 20 + V * 80) / (24000 + V)); near(p.area, 2 * (1200 + 800 + 600) + 50 * Math.PI + 300 * Math.PI);
  const m = b.K.meshes(all); assert.equal(m.faces.length, 9); assert.deepEqual([...new Set(m.faces.map(f => f.b))], ['main', 'B']); assert.equal(m.indices.length, m.faces.reduce((s, f) => s + f.count, 0)); assert.ok(Math.max(...m.indices) < m.positions.length / 3); for (const f of m.faces) for (let i = f.start; i < f.start + f.count; i++) assert.equal(m.positions[3 * m.indices[i]] > 60, f.b === 'B'); for (const e of m.edges) assert.equal(m.points[3 * e.start] > 60, e.b === 'B');
  const back = b.K.fromStep(new TextEncoder().encode(b.K.step(b.K.together(all.map(([, q]) => q))))); assert.equal(b.K.explore(back, 'SOLID').length, 2); near(b.K.volume(back), 24000 + V, 1e-5);
});
test('the work goes back to the PartBody or on in another body', () => {
  const more = [rect('s3', 40, 0, 10, 30), pad('p3', 's3', 20)], b = good(...block, ...pin, home, ...more); near(b.each.main, 30000); near(b.each.B, V); assert.equal(b.state.at, 'main');
  const c = good(...block, ...pin, home, ...more, { ...home, id: 'i', body: 'B' }, disc('s4', 80, 15, 2), pocket('p4', 's4', 30, { reverse: true })); near(c.each.B, V - 120 * Math.PI); near(c.each.main, 30000);
  near(good(...block, ...pin, home, ...more, { id: 'o', type: 'booladd', name: 'o', body: 'B' }).each.main, 30000 + V); assert.match(build(...block, ...pin, { id: 'o', type: 'booladd', name: 'o', body: 'B' }, { ...home, id: 'i', body: 'B' }).errors.i, /no longer there/);
  const taken = new Set(), of = bodiesOf([...block, ...pin, home, ...more, { ...home, id: 'i', body: 'B' }, { id: 'z', type: 'pad' }, { id: 'o', type: 'booladd', body: 'B' }, { ...home, id: 'j', body: 'B' }, { id: 'y', type: 'pad' }], taken); assert.deepEqual(['p1', 'B', 'p2', 'h', 'p3', 'z', 'o', 'y'].map(i => of.get(i)), ['main', 'main', 'B', 'main', 'main', 'B', 'main', 'main']); assert.deepEqual([...taken], ['B']);
});
test('a sketch may stand on any body, a fillet works on its own', () => {
  const top = { k: 'face', f: 'p1:end', kind: 'plane', at: [20, 15, 20] }, b = good(...block, body, disc('s2', 20, 15, 5, top), pad('p2', 's2', 30)); near(b.each.B, V); near(b.K.box(b.state.body.shape)[0][2], 20); near(b.each.main, 24000);
  const round = { id: 'f', type: 'fillet', name: 'f', radius: 2, edges: [{ k: 'face', f: 'p1:end', at: [20, 15, 20] }] }; assert.match(build(...block, ...pin, round).errors.f, /belongs to another body/); assert.ok(good(...block, ...pin, home, round).each.main < 24000);
});
test('bodies side by side in the macro and in FreeCAD', async () => {
  const b = good(...block, ...pin, home, rect('s3', 40, 0, 10, 30), pad('p3', 's3', 20)), m = macroFor(b.K, b.doc, b).split('\r\n').map(l => l.trim());
  assert.deepEqual(m.filter(l => /^Set (Body|F\d+) = (Body|Part\.|F\d)|^Total = T/.test(l) && !/Solid/.test(l)), ['Set Body = Part.MainBody', 'Set Body = Part.Bodies.Add()', 'Set F3 = Body', 'Set Body = Part.MainBody', 'Set Body = Part.MainBody', 'Total = Total + Volume()', 'Set Body = F3', 'Total = Total + Volume()']); assert.ok(m.includes(`Finish ${Math.round((30000 + V) * 1e9) / 1e9}`)); assert.ok(m.includes('Many = True'));
  const r = await freecad(b, 'bodies'); assert.deepEqual(r.notes, []); assert.deepEqual(Object.values(r.back.each).map(v => Math.round(v * 1e6)), [30000, V].map(v => Math.round(v * 1e6))); assert.deepEqual(kinds(r.features), ['pad', 'pad', 'body', 'pad']); assert.equal(r.features.find(f => f.type === 'body').name, 'Body.2');
  // A body that an operation took comes as one solid in the PartBody, the one beside it with its features.
  const two = await freecad(good(...block, { ...body, id: 'T' }, disc('s5', 20, 15, 4), pad('p5', 's5', 50), { id: 'o', type: 'boolremove', name: 'o', body: 'T' }, ...pin), 'taken'); assert.deepEqual(kinds(two.features), ['solid', 'body', 'pad']); near(Object.values(two.back.each)[0], 24000 - 320 * Math.PI); near(Object.values(two.back.each)[1], V);
});
