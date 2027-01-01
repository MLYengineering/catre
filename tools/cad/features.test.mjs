// node --test tools/cad/features.test.mjs
// Bodies, limits and dress-ups against volumes worked out by hand.
import test from 'node:test';
import assert from 'node:assert/strict';
import { oc, Kernel } from './load.mjs';

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6 * Math.abs(b), `${a} against ${b}`);
const P = (id, x, y, more) => ({ id, type: 'point', x, y, ...more }), L = (id, p1, p2) => ({ id, type: 'line', p1, p2 });
const rect = (id, x, y, w, h, support = 'XY') => ({ id, type: 'sketch', name: id, support, constraints: [], entities: [P('a', x, y), P('b', x + w, y), P('c', x + w, y + h), P('d', x, y + h), L('ab', 'a', 'b'), L('bc', 'b', 'c'), L('cd', 'c', 'd'), L('da', 'd', 'a')] });
const disc = (id, x, y, r, support = 'XY') => ({ id, type: 'sketch', name: id, support, constraints: [], entities: [P('m', x, y), { id: 'k', type: 'circle', c: 'm', r }] });
const open = (id, points, support) => ({ id, type: 'sketch', name: id, support, constraints: [], entities: [...points.map(([x, y], i) => P(`p${i}`, x, y)), ...points.slice(1).map((_, i) => L(`l${i}`, `p${i}`, `p${i + 1}`))] });
const dim = value => ({ mode: 'dim', value }), pad = (id, sketch, h, more) => ({ id, type: 'pad', name: id, sketch, limit1: dim(h), limit2: dim(0), ...more }), pocket = (id, sketch, h, more) => ({ ...pad(id, sketch, h, more), type: 'pocket' });
const block = [rect('s1', 0, 0, 40, 30), pad('p1', 's1', 20)];
const build = (...features) => { const K = new Kernel(oc), b = K.build({ features, parameters: [] }); return { K, ...b, v: b.state.body ? K.volume(b.state.body.shape) : 0 }; };
const good = (...f) => { const b = build(...f); assert.deepEqual(b.errors, {}); return b; }, bad = (id, why, ...f) => assert.match(build(...f).errors[id] || '', why);
const face = (b, axis, at) => { const t = b.K.topology(b.state.body), i = t.faceInfo.findIndex(q => q.kind === 'plane' && Math.abs(Math.abs(q.n[axis]) - 1) < 1e-9 && Math.abs(q.at[axis] - at) < 1e-6); return { k: 'face', f: b.state.body.names[i], at: t.faceInfo[i].at, kind: 'plane' }; };

test('a second body is added, taken away and intersected', () => {
  const tool = [{ id: 'b2', type: 'body', name: 'Body.2' }, rect('s2', 30, 10, 20, 10), pad('p2', 's2', 50)];
  const inside = good(...block, ...tool); near(inside.v, 10000); near(inside.K.volume(inside.state.bodies.main.shape), 24000);
  for (const [type, v] of [['booladd', 24000 + 10000 - 2000], ['boolremove', 22000], ['boolintersect', 2000]]) { const b = good(...block, ...tool, { id: 'o', type, name: 'o', body: 'b2' }); near(b.v, v); assert.equal(b.state.at, 'main'); }
  bad('o', /choose the body/, ...block, { id: 'o', type: 'booladd', name: 'o' });
});
test('up to next stops at the first face', () => {
  const two = [...block, rect('s2', 0, 0, 40, 30, 'q'), pad('p2', 's2', 10)], q = { id: 'q', type: 'plane', name: 'q', mode: 'offset', ref: 'XY', offset: 50 };
  const c = { id: 'c', type: 'plane', name: 'c', mode: 'offset', ref: 'XY', offset: 30 }, solid = [...block, q, rect('w', 0, 0, 5, 30), pad('pw', 'w', 60), rect('s2', 0, 0, 40, 30, 'q'), pad('p2', 's2', 10)]; void two; near(good(...solid).v, 24000 + 150 * 30 + 12000);
  const up = good(...solid, c, disc('s3', 20, 15, 4, 'c'), { ...pad('p3', 's3', 0), limit1: { mode: 'next' } }); near(up.v, 40500 + Math.PI * 16 * 20); assert.deepEqual(up.state.seen.p3.range, [0, 20]); assert.ok(!up.state.seen.p3.shaped);
  const cut = good(...solid, disc('s3', 20, 15, 4), { ...pocket('p3', 's3', 0, { reverse: true }), limit1: { mode: 'next' } }); near(cut.v, 40500 - Math.PI * 16 * 20);
  bad('p3', /no face in this direction/, ...block, disc('s3', 60, 15, 4), { ...pad('p3', 's3', 0), limit1: { mode: 'next' } });
});
test('a pad up to a plane at a slant', () => {
  const b = good(rect('s1', 0, 0, 40, 30), { id: 'q', type: 'plane', name: 'q', mode: 'fixed', at: [0, 0, 10], normal: [-1, 0, 2] }, { ...pad('p1', 's1', 0), limit1: { mode: 'plane', ref: 'q', value: 0 } }); near(b.v, 1200 * 20); assert.equal(b.state.seen.p1.shaped, true);
});
test('split keeps the chosen side', () => {
  const q = { id: 'q', type: 'plane', name: 'q', mode: 'offset', ref: 'YZ', offset: 10 }; near(good(...block, q, { id: 'x', type: 'split', name: 'x', plane: 'q' }).v, 18000); near(good(...block, q, { id: 'x', type: 'split', name: 'x', plane: 'q', reverse: true }).v, 6000);
  bad('x', /nothing of the part is left/, ...block, { id: 'q', type: 'plane', name: 'q', mode: 'offset', ref: 'YZ', offset: 90 }, { id: 'x', type: 'split', name: 'x', plane: 'q' });
});
test('two outlines combine to what both allow', () => { near(good(disc('a', 0, 0, 10), rect('b', -10, 0, 20, 30, 'YZ'), { id: 'c', type: 'combine', name: 'c', sketches: ['a', 'b'] }).v, Math.PI * 100 * 30); });
test('a stiffener fills the corner between two walls', () => {
  const walls = [...block, rect('s2', 0, 0, 5, 30), pad('p2', 's2', 50)], s = open('s3', [[15, 20], [5, 40]], 'f'), f = { id: 'f', type: 'plane', name: 'f', mode: 'fixed', at: [0, 15, 0], normal: [0, -1, 0] };
  const b = good(...walls, f, s, { id: 'r', type: 'stiffener', name: 'r', sketch: 's3', thickness: 4 }); near(b.v, 24000 + 150 * 30 + 100 * 4);
  const short = open('s3', [[12, 26], [8, 34]], 'f'); near(good(...walls, f, short, { id: 'r', type: 'stiffener', name: 'r', sketch: 's3', thickness: 4 }).v, 28500 + 400);
});
test('threads mark a face and travel with patterns and moves', () => {
  const rod = [disc('s', 0, 0, 5), pad('p', 's', 40)], b = good(...rod), t = b.K.topology(b.state.body), i = t.faceInfo.findIndex(f => f.kind === 'cylinder'), ref = { k: 'face', f: b.state.body.names[i], at: t.faceInfo[i].at };
  const th = { id: 't', type: 'thread', name: 't', faces: [ref], depth: 25, pitch: 1.5 }, c = good(...rod, th); near(c.v, b.v); const [q] = c.state.threads; assert.equal(q.inner, false); assert.equal(q.r, 5); near(q.o[2], 40); near(q.d[2], -1);
  const m = good(...rod, th, { id: 'm', type: 'translate', name: 'm', dx: 7 }, { id: 'z', type: 'scaling', name: 'z', ratio: 2 }); near(m.state.threads[0].o[0], 14); near(m.state.threads[0].depth, 50); near(m.v, 8 * b.v); bad('t', /only 40 mm long/, ...rod, { ...th, depth: 41 });
  const hole = { id: 'h', type: 'hole', name: 'h', sketch: 'hs', holeType: 'simple', diameter: 5, limit: dim(10), reverse: true, thread: { designation: 'M6', pitch: 1, depth: 8 } }, hs = { id: 'hs', type: 'sketch', name: 'hs', support: 'XY', constraints: [], entities: [P('o', 10, 10, { hole: true })] };
  const g = good(...block, hs, hole, { id: 'r', type: 'rectpattern', name: 'r', features: ['h'], dir1: 'X', count1: 3, step1: 8 }); assert.equal(g.state.threads.length, 3); assert.ok(g.state.threads.every(x => x.inner)); near(g.state.threads[2].o[0], 26);
});
test('a user pattern puts a hole at each point', () => {
  const pts = { id: 'u', type: 'sketch', name: 'u', support: 'XY', constraints: [], entities: [P('a', 20, 8, { hole: true }), P('b', 31, 22, { hole: true })] }; near(good(...block, disc('s2', 8, 8, 3), pocket('p2', 's2', 20, { reverse: true }), pts, { id: 'n', type: 'userpattern', name: 'n', features: ['p2'], sketch: 'u' }).v, 24000 - 3 * Math.PI * 9 * 20);
});
test('turning, mirroring and a fillet with two radii', () => {
  const b = good(...block, { id: 'r', type: 'rotate', name: 'r', axis: 'Z', angle: 90 }); near(b.v, 24000); near(b.K.box(b.state.body.shape)[0][0], -30); const m = good(...block, { id: 'y', type: 'symmetry', name: 'y', plane: 'YZ' }); near(m.v, 24000); near(m.K.box(m.state.body.shape)[0][0], -40);
  const top = good(...block), t = top.K.topology(top.state.body), k = t.edgeInfo.findIndex(e => Math.abs(e.at[0]) < 1e-9 && Math.abs(e.at[1]) < 1e-9), edge = { k: 'edge', f: top.K.edgeNames(top.state.body, k), at: t.edgeInfo[k].at }, v = good(...block, { id: 'f', type: 'fillet', name: 'f', edges: [edge], radius: 2, variable: true, radius2: 6 }).v;
  const c = 1 - Math.PI / 4; assert.ok(v < 24000 - 20 * 4 * c && v > 24000 - 20 * 36 * c); assert.ok(Math.abs(24000 - v - 20 * c * (4 + 12 + 36) / 3) < 2, String(24000 - v));
  void face;
});
