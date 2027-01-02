// node --test tools/cad/ties.test.mjs
// The constraints of an opened part find their elements again in sketches that were built from its outlines.
import test from 'node:test';
import assert from 'node:assert/strict';
import { oc, Kernel, lib } from './load.mjs';

const { toFeatures } = await lib('plan'), { tied, ties } = await lib('ties'), { Solver } = await lib('solver');
const P = (id, x, y, more) => ({ id, type: 'point', x, y, ...more }), L = (id, p1, p2, more) => ({ id, type: 'line', p1, p2, ...more }), C = (type, refs, value, more) => ({ id: type + refs.join(''), type, refs, ...(value === undefined ? {} : { value }), ...more });
const XY = { o: [0, 0, 0], h: [1, 0, 0], v: [0, 1, 0] }, lines = n => Array.from({ length: n }, () => ['line']);
const box = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: lines(4) });
const pad = (name, profile, more) => ({ kind: 'pad', name, plane: 'XY', from: 0, to: 10, profile, ...more });
// Each line has points of its own, tied at the corners, as CATIA often draws it.
const loose = (x, y, w, h) => { const q = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]; return { entities: [...q.flatMap((p, i) => [P(`a${i}`, ...p), P(`b${i}`, ...q[(i + 1) % 4])]), ...q.map((_, i) => L(`l${i}`, `a${i}`, `b${i}`))], constraints: q.map((_, i) => C('coincident', [`b${i}`, `a${(i + 1) % 4}`])) }; };
function open(operations, sketches, drawn) {
  const plan = { schema: 'catre.plan/1', name: 't', operations, sketches, drawn }, features = toFeatures(plan), K = new Kernel(oc), b = K.build({ features, parameters: [] }); assert.deepEqual(b.errors, {});
  const t = tied(features, Object.fromEntries(Object.entries(b.state.sketches).map(([id, s]) => [id, s.frame])), plan);
  return { ...t, sketches: t.features.filter(f => f.type === 'sketch'), before: features.filter(f => f.type === 'sketch') };
}
const kinds = s => s.constraints.map(c => c.type).sort().join(' '), at = s => id => { const e = s.entities.find(q => q.id === id); return [e.x, e.y]; };
const solved = s => { const S = new Solver(s, Number), r = S.solve(); assert.ok(r.ok, JSON.stringify([r.miss, S.bad])); return { ...s, entities: s.entities.map(e => e.type === 'point' ? { ...e, x: r.x[S.slot.get(e.id)], y: r.x[S.slot.get(e.id) + 1] } : e.type === 'circle' ? { ...e, r: r.x[S.slot.get(e.id)] } : e) }; };
const wide = s => { const q = s.entities.filter(e => e.type === 'point').map(e => e.x); return Math.max(...q) - Math.min(...q); };
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} against ${b}`);

test('a rectangle keeps its dimensions, and one of them drives it', () => {
  const s = loose(-30, -20, 60, 40); s.constraints.push(C('horizontal', ['l0']), C('vertical', ['l1']), C('horizontal', ['l2']), C('vertical', ['l3']), C('length', ['l0'], 60), C('length', ['l1'], 40), C('equidistant', ['l1', 'l3', 'O']), C('equidistant', ['l0', 'l2', 'O']));
  const r = open([pad('P', box(-30, -20, 60, 40))], { 5: { plane: XY, ...s } }, { P: '5' }), [k] = r.sketches;
  assert.equal(kinds(k), 'equidistant equidistant horizontal horizontal length length vertical vertical'); assert.deepEqual([r.taken, r.left], [8, 0]);      // the ties of the corners are one point here
  assert.deepEqual(k.entities, r.before[0].entities);
  k.constraints.find(c => c.type === 'length' && c.value === 60).value = 100; const q = solved(k); close(wide(q), 100); close(Math.max(...q.entities.filter(e => e.type === 'point').map(e => e.x)), 50);
});
test('what the drawing does not fulfil stays out and is counted', () => {
  const s = loose(0, 0, 60, 40); s.constraints.push(C('length', ['l0'], 61), C('parallel', ['l0', 'l1']), C('length', ['l1'], 40)); s.left = 2;
  const r = open([pad('P', box(0, 0, 60, 40))], { 5: { plane: XY, ...s } }, { P: '5' }); assert.equal(kinds(r.sketches[0]), 'length'); assert.deepEqual([r.taken, r.left], [1, 4]); assert.equal(r.sketches[0].entities.length, 8);
});
test('an element that only holds others comes in as construction geometry', () => {
  const s = loose(10, 0, 20, 10); s.entities.push(P('u', 0, -5), P('w', 0, 25), L('m', 'u', 'w', { construction: true })); s.constraints.push(C('distance', ['a0', 'm'], 10), C('coincident', ['u', 'V']), C('coincident', ['w', 'V']));
  const r = open([pad('P', box(10, 0, 20, 10))], { 5: { plane: XY, ...s } }, { P: '5' }), [k] = r.sketches; assert.equal(r.left, 0);
  assert.equal(k.entities.filter(e => e.construction).length, 1); k.constraints.find(c => c.type === 'distance').value = 15; assert.ok(solved(k).entities.some(e => e.type === 'point' && Math.abs(e.x - 15) < 1e-6));
});
test('two operations from one sketch share it, and a tie between them is not counted as missing', () => {
  const s = { entities: [P('m', 10, 10), P('n', 40, 10), { id: 'c', type: 'circle', c: 'm', r: 3 }, { id: 'd', type: 'circle', c: 'n', r: 4 }], constraints: [C('radius', ['c'], 3), C('radius', ['d'], 4), C('distance', ['m', 'n'], 30), C('distance', ['m', 'V'], 10)] };
  const r = open([pad('P', { circle: [10, 10, 3] }), pad('P_2', { circle: [40, 10, 4] })], { 5: { plane: XY, ...s } }, { P: '5', P_2: '5' });
  assert.deepEqual(r.sketches.map(kinds), ['distance radius', 'radius']); assert.equal(r.left, 0);
});
test('a plane this program lays another way turns horizontal and vertical, or brings the axes along', () => {
  const quarter = { o: [0, 0, 5], h: [0, 1, 0], v: [-1, 0, 0] }, tilt = { o: [3, 4, 5], h: [0.8, 0.6, 0], v: [-0.6, 0.8, 0] };
  for (const plane of [quarter, tilt]) {
    const s = loose(7, 2, 30, 10); s.constraints.push(C('horizontal', ['l0']), C('vertical', ['l1']), C('length', ['l0'], 30), C('length', ['l1'], 10), C('distance', ['a0', 'V'], 7), C('distance', ['a0', 'H'], 2));
    const r = open([pad('P', box(7, 2, 30, 10), { plane: 'frame', frame: [plane.o, plane.h, plane.v] })], { 5: { plane, ...s } }, { P: '5' }), [k] = r.sketches; assert.deepEqual([r.taken, r.left], [6, 0]);
    k.constraints.find(c => c.type === 'length' && c.value === 30).value = 50; const q = solved(k), l = q.entities.find(e => e.id === k.constraints.find(c => c.value === 50).refs[0]), [a, b] = [l.p1, l.p2].map(at(q)); close(Math.hypot(a[0] - b[0], a[1] - b[1]), 50);
    const [c, d] = [l.p1, l.p2].map(at(k)); close((a[0] - b[0]) * (c[1] - d[1]) - (a[1] - b[1]) * (c[0] - d[0]), 0);
  }
});
test('a sketch that lies elsewhere by now is left as it was', () => {
  const s = loose(0, 0, 60, 40); s.constraints.push(C('length', ['l0'], 60));
  const r = open([pad('P', box(5, 5, 60, 40))], { 5: { plane: XY, ...s } }, { P: '5' }); assert.deepEqual([kinds(r.sketches[0]), r.taken, r.left], ['', 0, 5]);
});

// ------------------------------------------------------------ back into a part
const ring = (x, y, w, h) => { const q = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]; return { entities: [...q.map((p, i) => P(`p${i}`, ...p)), ...q.map((_, i) => L(`l${i}`, `p${i}`, `p${(i + 1) % 4}`))], curves: q.map((a, i) => ({ id: `l${i}`, kind: 'line', a, b: q[(i + 1) % 4] })) }; };
const plain = q => q, V = Number;
test('a sketch without constraints says nothing, one that has some says all of them', () => {
  const r = ring(-20, -10, 60, 50); assert.deepEqual(ties({ ...r, constraints: [] }, [r.curves], plain, V), {});
  const s = { ...r, constraints: [C('horizontal', ['l0']), C('length', ['l0'], 60), C('distance', ['V', 'p0'], 20), C('fix', ['p2'], undefined, { reference: true })] };
  assert.deepEqual(ties(s, [r.curves], plain, V), { ties: [['horizontal', 'e0'], ['length', 'e0', 60], ['distance', 'p0', 'V', 20]] });
});
test('what follows from the others stays out, and the parallel a distance brings', () => {
  const r = ring(0, 0, 60, 50), s = { ...r, constraints: [C('horizontal', ['l0']), C('horizontal', ['l2']), C('parallel', ['l0', 'l2']), C('parallel', ['l1', 'l3']), C('distance', ['l1', 'l3'], 60)] };
  assert.deepEqual(ties(s, [r.curves], plain, V).ties.map(t => t[0]), ['horizontal', 'horizontal', 'distance']);
});
test('help lines come along once, with their ends, and only where something holds on to them', () => {
  const r = ring(-30, -20, 60, 40), s = { entities: [...r.entities, P('m', 0, 0), L('d', 'p0', 'p2', { construction: true }), P('u', 9, 9), P('w', 9, 99), L('x', 'u', 'w', { construction: true })], constraints: [C('midpoint', ['m', 'd']), C('coincident', ['m', 'O']), C('equal', ['x', 'l0'])] };
  assert.deepEqual(ties(s, [r.curves], plain, V), { ties: [['midpoint', 'a0', 'a1'], ['coincident', 'a0', 'O']], aids: [['point', 0, 0], ['line', -30, -20, 30, 20]] });
});
test('openings, centres and the edge of a circle have names of their own', () => {
  const r = ring(0, 0, 80, 40), hole = [{ id: 'k', kind: 'circle', c: [20, 20], r: 6 }], s = { entities: [...r.entities, P('m', 20, 20), { id: 'k', type: 'circle', c: 'm', r: 6 }], constraints: [C('distance', ['l3', 'k'], 20), C('distance', ['k', 'l0'], 14, { rim: [-1, 0] }), C('diameter', ['k'], 12), C('distanceY', ['p0', 'm'], 20)] };
  s.constraints.pop();                              // it follows from the one before
  assert.deepEqual(ties(s, [r.curves, hole], plain, V).ties, [['distance', '1c0', 'e3', 20], ['distance', '1e0', 'e0', 14], ['diameter', '1e0', 12]]);
});
test('a plane the writer lays another way', () => {
  const r = ring(7, 2, 30, 10), s = { ...r, constraints: [C('horizontal', ['l0']), C('distance', ['p0', 'V'], 7), C('distanceX', ['p0', 'p2'], 30), C('length', ['l1'], 10)] };
  assert.deepEqual(ties(s, [r.curves], ([x, y]) => [-y, x], V).ties, [['vertical', 'e0'], ['distance', 'p0', 'H', 7], ['distance', 'p0', 'p2', 'V', 30], ['length', 'e1', 10]]);
  assert.deepEqual(ties(s, [r.curves], ([x, y]) => [0.8 * x - 0.6 * y, 0.6 * x + 0.8 * y], V).ties, [['length', 'e1', 10]]);      // no axis of it there
});
