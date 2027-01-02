// node --test tools/cad/outlines.test.mjs
// Ellipses, thin walls, outlines that touch and the axis as a side. Volumes are worked out by hand.
import test from 'node:test';
import assert from 'node:assert/strict';
import { oc, Kernel, lib, id, poly, rect, circle, sketch } from './load.mjs';

const { chains, curve, table, regions, walls } = await lib('profile'), { toFeatures, fromFeatures, planFor } = await lib('plan'), { settle } = await lib('settle'), { loose } = await lib('planes'), { Solver, settle: solve } = await lib('solver');
const { macroFor } = await lib('macro'), freecad = await lib('freecad'), solidcraft = await lib('solidcraft'), { trace } = await lib('sketcher').catch(() => ({}));
const PI = Math.PI, near = (a, b, e = 1e-7) => assert.ok(Math.abs(a - b) <= e * Math.max(1, Math.abs(b)), `${a} against ${b}`);
const build = features => { const K = new Kernel(oc), b = K.build({ features, parameters: [] }); return { K, b, v: b.state.body ? K.volume(b.state.body.shape) : 0 }; };
const good = features => { const r = build(features); assert.deepEqual(r.b.errors, {}); assert.ok(new oc.BRepCheck_Analyzer(r.b.state.body.shape, true, false, false).IsValid(), 'a valid solid'); return r; };
const pad = (entities, h, more = {}) => [sketch('S', entities), { id: 'P', type: 'pad', name: 'Pad.1', sketch: 'S', limit1: { value: h }, ...more }];
const oval = (x, y, r1, r2, turn = 0) => { const c = { id: id(), type: 'point', x, y }; return [c, { id: 'oval', type: 'ellipse', c: c.id, r1, r2, turn }]; };
const on = (x, y, r1, r2, turn, t) => [x + r1 * Math.cos(t) * Math.cos(turn) - r2 * Math.sin(t) * Math.sin(turn), y + r1 * Math.cos(t) * Math.sin(turn) + r2 * Math.sin(t) * Math.cos(turn)];
// Half an ellipse above its chord: from the angle `t` half a turn on.
const half = (x, y, r1, r2, turn, t) => { const P = q => ({ id: id(), type: 'point', x: q[0], y: q[1] }), c = P([x, y]), a = P(on(x, y, r1, r2, turn, t)), b = P(on(x, y, r1, r2, turn, t + PI)); return [c, a, b, { id: 'bow', type: 'ellipse', c: c.id, r1, r2, turn, p1: a.id, p2: b.id }, { id: 'chord', type: 'line', p1: b.id, p2: a.id }]; };
const open = pts => poly(pts).filter((e, i, all) => i < all.length - 1);          // without the side that closes it
const op = (kind, more) => ({ kind, name: 'N', plane: 'XY', from: 0, to: 10, ...more }), plan = (...operations) => ({ schema: 'catre.plan/1', name: 'T', operations });
const made = (...ops) => good(toFeatures(plan(...ops)));

test('a pad over an ellipse, with either radius the larger and turned', () => {
  for (const [r1, r2, turn] of [[9, 5, 0], [5, 9, 0.4], [7, 7, 1], [12, 3, -2.5]]) {
    const { K, b, v } = good(pad(oval(4, -3, r1, r2, turn), 10)); near(v, PI * r1 * r2 * 10);
    assert.deepEqual([...b.state.body.names].sort(), ['P:end', 'P:side:oval', 'P:start']); const [lo, hi] = K.box(b.state.body.shape), w = Math.hypot(r1 * Math.cos(turn), r2 * Math.sin(turn)); near(hi[0] - lo[0], 2 * w, 1e-5);
  }
  near(good(pad([...rect(-20, -20, 20, 20), ...oval(0, 0, 9, 5, 0.3)], 10)).v, (1600 - PI * 45) * 10);
});
test('a pad over half an ellipse, whichever way it is cut and drawn', () => {
  for (const [r1, r2, turn, t] of [[9, 5, 0, 0], [9, 5, 0.7, 1.1], [4, 11, -2, 3], [9, 5, 3, -2]]) {
    const { b, v } = good(pad(half(3, 2, r1, r2, turn, t), 8)); near(v, PI * r1 * r2 / 2 * 8);      // any chord through the middle halves it
    assert.ok(b.state.body.names.includes('P:side:bow') && b.state.body.names.includes('P:side:chord'));
  }
});
test('an ellipse of a plan on any frame, mirrored ones too', () => {
  const r1 = 9, r2 = 5, turn = 0.6, P = t => on(3, 2, r1, r2, turn, t), held = [[3, 2], P(0), P(PI / 2)], s = Math.SQRT1_2;
  for (const where of [{ plane: 'XY' }, { plane: 'YZ' }, { plane: 'ZX' }, { plane: 'frame', frame: [[1, 2, 3], [s, s, 0], [0, 0, 1]] }, { plane: 'frame', frame: [[1, 2, 3], [0, 1, 0], [-s, 0, s]] }]) {
    near(made(op('pad', { ...where, profile: { ellipse: held } })).v, PI * 45 * 10);
    for (const [a, sweep] of [[0.3, 2], [0.3, -2], [1, 4.5], [-2, -5]]) {
      const part = { points: [P(a), P(a + sweep)], edges: [['ellipse', P(a + sweep / 2), ...held], ['line']] }, area = 45 / 2 * Math.abs(sweep - Math.sin(sweep)), { K, b, v } = made(op('pad', { ...where, profile: part })); near(v, area * 10);
      // The middle lies where the same points say it, so no frame turned the curve over.
      const n = 400, ring = Array.from({ length: n + 1 }, (_, i) => P(a + sweep * i / n)); let A = 0, X = 0, Y = 0; ring.forEach(([x, y], i) => { const [u, w] = ring[(i + 1) % ring.length], c = x * w - u * y; A += c / 2; X += (x + u) * c / 6; Y += (y + w) * c / 6; });
      const [h, w] = where.frame ? where.frame.slice(1) : { XY: [[1, 0, 0], [0, 1, 0]], YZ: [[0, 1, 0], [0, 0, 1]], ZX: [[-1, 0, 0], [0, 0, 1]] }[where.plane], o = where.frame?.[0] || [0, 0, 0], up = [h[1] * w[2] - h[2] * w[1], h[2] * w[0] - h[0] * w[2], h[0] * w[1] - h[1] * w[0]];
      K.props(b.state.body.shape).cog.forEach((c, i) => near(c, o[i] + h[i] * X / A + w[i] * Y / A + up[i] * 5, 1e-3));
    }
  }
});
test('an ellipse turned about an axis and carried along a path', () => {
  const turned = { ...op('shaft', { plane: 'YZ', axis: 'V', angles: [360, 0], profile: { ellipse: [[20, 0], [24, 0], [20, 3]] } }) }; near(made(turned).v, 2 * PI * 20 * PI * 12);
  // Half of it, closed by the axis: an ellipsoid of revolution.
  const bow = { points: [[0, -4], [0, 4]], edges: [['ellipse', [3, 0], [0, 0], [3, 0], [0, 4]], ['line']] }; near(made({ ...turned, profile: bow }).v, 4 / 3 * PI * 9 * 4);
  near(made({ ...op('rib', { plane: 'YZ', profile: { ellipse: [[0, 0], [4, 0], [0, 3]] }, path: { plane: 'XY', open: true, points: [[0, 0], [30, 0]], edges: [['line']] } }) }).v, PI * 12 * 30);
});
test('the ends of an arc of an ellipse stay on it', () => {
  const e = half(0, 0, 9, 5, 0.3, 0.2), s = { entities: e, constraints: [] }, a = e[1], r = solve(s, x => x, { id: a.id, x: 2, y: 9 }); assert.equal(r.ok, true);
  const k = Math.cos(0.3), q = Math.sin(0.3), [u, v] = [a.x - e[0].x, a.y - e[0].y]; near(Math.hypot((u * k + v * q) / 9, (v * k - u * q) / 5), 1, 1e-6); good(pad(e, 5));
  assert.equal(new Solver(s, x => x).rows.length, 1);
});
test('an ellipse in files of other programs', async () => {
  const K = new Kernel(oc);
  for (const [entities, v] of [[oval(4, -3, 5, 9, 0.4), PI * 45 * 10], [half(3, 2, 4, 11, -2, 3), PI * 22 * 10]]) {
    const doc = { name: 'E', parameters: [], features: pad(entities, 10) }, build = n => K.build(doc, n), all = build();
    const { bytes } = await freecad.write(K, doc, build), back = await freecad.read(new Kernel(oc), bytes, 'x'), again = good(back.features); near(again.v, v, 1e-6); assert.ok(back.features.some(f => f.entities?.some(e => e.type === 'ellipse')));
    assert.throws(() => macroFor(K, doc, all), /an ellipse is not written to a macro/); await assert.rejects(solidcraft.write(K, doc, build), /an ellipse is not written to SolidCraft/);
    const p = planFor(K, doc, all); assert.equal(p.how, 'features'); near(good(toFeatures(p.plan)).v, v, 1e-6);
  }
});
test('a sketch of FreeCAD that ties something to an ellipse can still be solved', async () => {
  const P = (i, x, y) => ({ id: i, type: 'point', x, y }), s = sketch('S', [P('c', 0, 0), { id: 'E', type: 'ellipse', c: 'c', r1: 9, r2: 5, turn: 0 }, P('q', 0, 5), P('r', 20, 5), { id: 'L', type: 'line', p1: 'q', p2: 'r', construction: true }]); s.constraints = [{ id: 'a', type: 'tangent', refs: ['L', 'E'] }, { id: 'b', type: 'coincident', refs: ['q', 'E'] }, { id: 'd', type: 'horizontal', refs: ['L'] }];
  const K = new Kernel(oc), doc = { name: 'E', parameters: [], features: [s, { id: 'P', type: 'pad', name: 'Pad.1', sketch: 'S', limit1: { value: 10 } }] }, { bytes } = await freecad.write(K, doc, n => K.build(doc, n)), back = await freecad.read(new Kernel(oc), bytes, 'x'), t = back.features[0];
  assert.deepEqual(t.constraints.map(c => c.type), ['horizontal']); assert.match(back.notes[0], /2 sketch constraints were not taken over/); assert.equal(solve(t, x => x).ok, true); near(good(back.features).v, PI * 450);
});

test('a thin wall along a closed outline, inside and outside', () => {
  const box = rect(0, 0, 40, 20), v = (one, two) => ((40 + 2 * two) * (20 + 2 * two) - (40 - 2 * one) * (20 - 2 * one)) * 10;
  for (const [one, two] of [[2, 0], [0, 2], [2, 3], [1.5, 1.5]]) near(good(pad(box, 10, { thin: true, thin1: one, thin2: two })).v, v(one, two));
  near(good(pad(circle(3, 3, 10), 10, { thin: true, thin1: 2, thin2: 1 })).v, PI * (121 - 64) * 10);
  // Drawn the other way round, the inside stays the inside.
  near(good(pad(poly([[0, 0], [0, 20], [40, 20], [40, 0]]), 10, { thin: true, thin1: 2, thin2: 0 })).v, v(2, 0));
});
test('a thin wall with arcs, and along an open outline', () => {
  const slot = { points: [[0, -5], [30, -5], [30, 5], [0, 5]], edges: [['line'], ['arc', 35, 0], ['line'], ['arc', -5, 0]] }, area = r => 30 * 2 * r + PI * r * r; near(made(op('pad', { profile: slot, thin: [1, 2] })).v, (area(7) - area(4)) * 10);
  // An L of 30 and 20 with its corner at the origin, run from the top: the left side is the inner one.
  const ell = [[0, 20], [0, 0], [30, 0]]; near(good(pad(open(ell), 10, { thin: true, thin1: 2, thin2: 0 })).v, (30 * 2 + 18 * 2) * 10); near(good(pad(open(ell), 10, { thin: true, thin1: 0, thin2: 2 })).v, (32 * 2 + 20 * 2) * 10); near(good(pad(open(ell), 10, { thin: true, thin1: 1, thin2: 1 })).v, (21 * 2 + 29 * 2) * 10);
  // A line that meets an arc at a corner: half a circle of 10 with its chord.
  const bow = { points: [[10, 0], [-10, 0]], edges: [['arc', 0, 10], ['line']] }, cap = (R, d) => { const t = Math.acos(d / R); return R * R * (t - Math.sin(2 * t) / 2); }; near(made(op('pad', { profile: bow, thin: [1, 0] })).v, (PI * 50 - cap(9, 1)) * 10);
  const arc = { points: [[10, 0], [-10, 0]], edges: [['arc', 0, 10]], open: true }; near(made(op('pad', { profile: arc, thin: [1, 2] })).v, PI / 2 * (144 - 81) * 10);
});
test('a thin wall that cuts, turns and is carried', () => {
  const block = op('pad', { name: 'B', profile: { points: [[-30, -30], [30, -30], [30, 30], [-30, 30]], edges: Array(4).fill(['line']) } });
  near(made(block, op('pocket', { from: 4, profile: { circle: [0, 0, 10] }, thin: [0, 2] })).v, 36000 - PI * 44 * 6);
  near(made(op('shaft', { plane: 'YZ', axis: 'V', angles: [360, 0], thin: [0, 2], profile: { points: [[10, 0], [10, 30]], edges: [['line']], open: true } })).v, PI * (144 - 100) * 30);
  const path = { plane: 'XY', open: true, points: [[0, 0], [30, 0]], edges: [['line']] }; near(made(op('rib', { plane: 'YZ', profile: { circle: [0, 0, 5] }, thin: [1, 0], path })).v, PI * 9 * 30);
  near(made(op('rib', { plane: 'YZ', profile: { circle: [0, 0, 5] }, inner: [{ circle: [0, 0, 4] }], path })).v, PI * 9 * 30);
});
test('a wall that is too thick, or along a curve without one, is refused', () => {
  const why = (entities, more) => Object.values(build(pad(entities, 10, { thin: true, thin1: 1, thin2: 0, ...more })).b.errors)[0];
  assert.match(why(rect(0, 0, 40, 20), { thin1: 10 }), /too thick/); assert.match(why(rect(0, 0, 40, 20), { thin1: 15 }), /too thick/); assert.match(why(circle(0, 0, 5), { thin1: 5 }), /too thick/); assert.match(why(oval(0, 0, 9, 5), {}), /along an ellipse/); assert.match(why(rect(0, 0, 40, 20), { thin1: 0 }), /needs a thickness/);
  // A narrow neck: each side is long enough, but the two walls run through each other.
  assert.match(why(poly([[0, 0], [20, 0], [20, 9], [40, 9], [40, 0], [60, 0], [60, 20], [40, 20], [40, 11], [20, 11], [20, 20], [0, 20]]), { thin1: 2 }), /too thick/);
});
test('a wall that runs through itself far from the middle of its sides is refused', () => {
  const why = (entities, one, two) => Object.values(build(pad(entities, 10, { thin: true, thin1: one, thin2: two })).b.errors)[0];
  assert.match(why(open([[22, 1], [33, 14], [0, 2], [32, 20], [38, 13]]), 2.9, 1.4), /too thick/); assert.match(why(poly([[16, 4], [23, 5], [6, 6], [31, 20], [40, 1]]), 1.5, 0.5), /too thick/);
  good(pad(open([[22, 1], [33, 14], [0, 2], [32, 20], [38, 13]]), 10, { thin: true, thin1: 0.3, thin2: 0.3 }));
});
test('a sketch on the end of a wall along an open outline', () => {
  const ell = op('pad', { name: 'L', thin: [2, 0], profile: { points: [[0, 20], [0, 0], [30, 0]], edges: [['line'], ['line']], open: true } }), pin = op('pad', { plane: 'face', on: { feature: 'L', face: 'end' }, to: 5, profile: { circle: [1, 1, 0.5] } });
  near(made(ell, pin).v, 960 + PI * 1.25); const r = settle(new Kernel(oc), plan(ell, pin), null, loose); assert.deepEqual(r.errors, {}); assert.deepEqual(loose(plan(ell, pin)).operations[1].frame[0], [0, 0, 10]);
});
test('a thin wall goes to no file that cannot hold it, and as one into a CATPart', async () => {
  const K = new Kernel(oc), doc = { name: 'W', parameters: [], features: pad(rect(0, 0, 40, 20), 10, { thin: true, thin1: 2, thin2: 0 }) }, build = n => K.build(doc, n), all = build();
  assert.throws(() => macroFor(K, doc, all), /thin wall is not written to a macro/); await assert.rejects(solidcraft.write(K, doc, build), /thin wall/); assert.deepEqual(fromFeatures(K, doc, all).operations[0].thin, [2, 0]);
  // Along an open line the shape alone can be written.
  const line = { ...doc, features: pad([{ id: 'a', type: 'point', x: 0, y: 0 }, { id: 'b', type: 'point', x: 40, y: 0 }, { id: 'l', type: 'line', p1: 'a', p2: 'b' }], 10, { thin: true, thin1: 2, thin2: 0 }) }, L = new Kernel(oc), p = planFor(L, line, L.build(line)); assert.equal(p.how, 'solid'); assert.deepEqual(p.plan.operations.map(o => o.kind), ['pad']);
  const { bytes, notes } = await freecad.write(K, doc, build), r = await freecad.read(new Kernel(oc), bytes, 'x'); near(good(r.features).v, all.state ? K.volume(all.state.body.shape) : 0, 1e-6); assert.match(notes[0], /no counterpart/);
});
test('the stored solid says which thickness lies inside', () => {
  const K = new Kernel(oc), one = op('pad', { profile: { circle: [0, 0, 10] }, thin: [1, 2] }), want = good(pad(circle(0, 0, 10), 10, { thin: true, thin1: 2, thin2: 1 })), other = good(pad(circle(0, 0, 10), 10, { thin: true, thin1: 3, thin2: 0 }));
  const q = { ...one, either: [{ thin: [1, 2] }, { thin: [2, 1] }] }, r = settle(K, plan(q), want.b.state.body.shape); assert.equal(r.same, true); assert.deepEqual(r.plan.operations[0].thin, [2, 1]); assert.equal(settle(K, plan(q), other.b.state.body.shape).same, false);
});

test('outlines that touch in a point are two', () => {
  const shared = (a, b) => { const p = poly(a), q = poly(b), old = q[0].id; q.shift(); for (const e of q) for (const k of ['p1', 'p2']) if (e[k] === old) e[k] = p[0].id; return [...p, ...q]; };
  // Two triangles side by side, and a triangle inside a square that touches its corner.
  near(good(pad(shared([[0, 0], [10, 0], [10, 10]], [[0, 0], [-10, 0], [-10, -10]]), 10)).v, 1000);
  near(build(pad(shared([[0, 0], [20, 0], [20, 20], [0, 20]], [[0, 0], [10, 4], [4, 10]]), 10)).v, (400 - 42) * 10);
  const t = s => ({ entities: s }), c = s => { const T = table(t(s)); return chains(s.filter(e => e.type !== 'point').map(e => curve(e, T))); };
  assert.deepEqual([c(shared([[0, 0], [10, 0], [10, 10]], [[0, 0], [-10, 0], [-10, -10]]))].map(r => [r.loops.length, r.open.length, r.branch.length]), [[2, 0, 0]]);
  // A loose line at a corner, and two outlines that share a side, are still no outline.
  const box = rect(0, 0, 10, 10); assert.ok(c([...box, { id: 'far', type: 'point', x: 20, y: 20 }, { id: 'x', type: 'line', p1: box[2].id, p2: 'far' }]).branch.length); assert.ok(c([...box, { id: 'x', type: 'line', p1: box[0].id, p2: box[2].id }]).branch.length);
  assert.throws(() => regions(t([...box, { id: 'x', type: 'line', p1: box[0].id, p2: box[2].id }])), /more than two curves/);
});
test('an outline with a side on the axis', () => {
  const s = op('shaft', { plane: 'YZ', axis: 'V', angles: [360, 0], profile: { points: [[0, 0], [10, 0], [4, 30], [0, 30]], edges: Array(4).fill(['line']) } }), cone = PI * 30 / 3 * (100 + 40 + 16);
  near(made(s).v, cone); near(made({ ...s, angles: [90, 0] }).v, cone / 4); near(made({ ...s, axis: 'H', profile: { points: s.profile.points.map(([x, y]) => [y, x]), edges: s.profile.edges } }).v, cone);
  near(made({ ...s, profile: { points: [[0, -6], [0, 6]], edges: [['arc', 6, 0], ['line']] } }).v, 4 / 3 * PI * 216);
  // Two lines on the axis, one behind the other, and a tip on it.
  near(made({ ...s, profile: { points: [[0, 0], [10, 0], [0, 20], [0, 8]], edges: Array(4).fill(['line']) } }).v, PI * 100 * 20 / 3);
});
test('a drawing of an ellipse', { skip: !trace }, () => {
  const e = oval(1, 2, 9, 5, 0.5), p = trace(curve(e[1], table({ entities: e }))); assert.equal(p.length, 49); p.forEach(q => { const u = q[0] - 1, v = q[1] - 2, k = Math.cos(0.5), s = Math.sin(0.5); near(Math.hypot((u * k + v * s) / 9, (v * k - u * s) / 5), 1); });
  assert.equal(walls({ entities: circle(0, 0, 5) }, 'S', 1, 0).length, 1);
});
