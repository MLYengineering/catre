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
  // One that was read from a part may state more than its wall is long. It is drawn as far as the wall goes, and keeps its number.
  const long = good(...rod, { ...th, depth: 41.5, limit: { k: 'face', f: 'p:end' } }); near(long.v, b.v); assert.equal(long.state.threads[0].depth, 40); assert.equal(long.state.seen.t.thread.depth, 41.5);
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
// ------------------------------------------------------------ cases found in a review
const fixed = (id, at, normal) => ({ id, type: 'plane', name: id, mode: 'fixed', at, normal }), upto = (id, sketch, ref, more) => ({ ...pad(id, sketch, 0), limit1: { mode: 'plane', ref, value: 0 }, ...more });
const middle = rect('s1', -10, -10, 20, 20), slope = fixed('q', [0, 0, 30], [-1, 0, 1]);
test('a slanted limit reaches past an arc and keeps the name of the end', () => {
  const half = { id: 's1', type: 'sketch', name: 's1', support: 'XY', constraints: [], entities: [P('a', 0, -20), P('b', 0, 20), P('o', 0, 0), { id: 'k', type: 'arc', c: 'o', p1: 'a', p2: 'b' }, L('l', 'b', 'a')] };
  near(good(half, slope, upto('p1', 's1', 'q')).v, 30 * Math.PI * 200 + 2 / 3 * 20 ** 3); bad('p1', /mirrored extent/, middle, slope, upto('p1', 's1', 'q', { symmetric: true }));
  const round = { id: 'f', type: 'fillet', name: 'f', radius: 1, edges: [{ k: 'face', f: 'p1:end' }] }; good(middle, pad('p1', 's1', 30), round); good(middle, slope, upto('p1', 's1', 'q'), round);
});
test('up to next takes every piece of a divided profile', () => {
  const q = { id: 'q', type: 'plane', name: 'q', mode: 'offset', ref: 'XY', offset: 30 }, tee = [rect('a', 0, 0, 40, 100, 'q'), pad('pa', 'a', 10), rect('w', 0, 45, 40, 10), pad('pw', 'w', 30)];
  near(good(q, ...tee, rect('s3', 0, 0, 40, 100), { ...pad('p3', 's3', 0), limit1: { mode: 'next' } }).v, 160000);
  near(good(rect('a', 0, 0, 20, 40), pad('pa', 'a', 20), rect('b', 60, 0, 20, 40), pad('pb', 'b', 20), rect('s3', 10, 10, 60, 20), { ...pocket('p3', 's3', 0, { reverse: true }), limit1: { mode: 'next' } }).v, 24000);
});
test('a body of cuts alone grows with each of them, also in a row, and is taken away whole', () => {
  // Two public designs store the tool with one Hole and again with its copy. Here only the first Hole was taken away.
  const hs = { id: 'hs', type: 'sketch', name: 'hs', support: 'XY', constraints: [], entities: [P('o', 5, 15, { hole: true })] }, hole = { id: 'h', type: 'hole', name: 'h', sketch: 'hs', holeType: 'simple', diameter: 4, limit: dim(10), reverse: true };
  const tool = [{ id: 'B', type: 'body', name: 'B' }, hs, hole], row = { id: 'r', type: 'rectpattern', name: 'r', features: ['h'], dir1: 'X', count1: 3, step1: 10 }, more = [rect('s2', 2, 2, 3, 3), pocket('p2', 's2', 10, { reverse: true })], out = { id: 'o', type: 'boolremove', name: 'o', body: 'B' }, one = Math.PI * 4 * 10;
  near(good(...block, ...tool, row).v, 3 * one); near(good(...block, ...tool, row, out).v, 24000 - 3 * one); near(good(...block, ...tool, row, ...more, out).v, 24000 - 3 * one - 90);
  // With material of its own the body cuts as any other does, and so does the PartBody.
  near(good(...block, { id: 'B', type: 'body', name: 'B' }, rect('s3', 0, 0, 40, 30), pad('p3', 's3', 12), hs, hole, row).v, 14400 - 3 * one); near(good(...block, hs, hole, row).v, 24000 - 3 * one);
});
test('a body operation that is switched off or fails leads back to the PartBody', () => {
  const two = [...block, { id: 'B', type: 'body', name: 'B' }, rect('s2', 10, 10, 20, 10), pad('p2', 's2', 50)], after = [rect('s3', 40, 0, 10, 30), pad('p3', 's3', 20)];
  near(good(...two, { id: 'o', type: 'boolremove', name: 'o', body: 'B' }, ...after).v, 20000 + 6000);
  const off = good(...two, { id: 'o', type: 'boolremove', name: 'o', body: 'B', suppressed: true }, ...after); near(off.v, 30000); assert.equal(off.state.at, 'main'); assert.ok(off.state.bodies.B);
  const broken = build(...two, { id: 'o', type: 'boolremove', name: 'o', body: 'nobody' }, ...after); near(broken.v, 30000); assert.match(broken.errors.o, /choose the body/);
});
test('a transformation takes along what later features repeat, in its own body only', () => {
  const plate = [rect('s1', -60, -40, 120, 80), pad('p1', 's1', 20)], spot = { id: 's2', type: 'sketch', name: 's2', support: { k: 'face', f: 'p1:end' }, constraints: [], entities: [P('m', -40, 0, { hole: true })] };
  const hole = { id: 'h', type: 'hole', name: 'h', sketch: 's2', diameter: 6, limit: dim(10), thread: { designation: 'M8', pitch: 1.25, depth: 8 } }, row = { id: 'r', type: 'rectpattern', name: 'r', features: ['h'], dir1: 'X', count1: 2, step1: 30 };
  for (const [move, v] of [[{ type: 'translate', dy: 20 }, 1], [{ type: 'scaling', ref: 'XY', ratio: 2, at: [0, 0, 0] }, 8]]) { const b = good(...plate, spot, hole, { id: 't', name: 't', ...move }, row); near(b.v, v * (192000 - 2 * Math.PI * 9 * 10)); }
  const b = good(...plate, spot, hole, { id: 'B', type: 'body', name: 'B' }, rect('s3', 0, 0, 10, 10), pad('p3', 's3', 50), { id: 't', type: 'translate', name: 't', dz: 15 }, { id: 'o', type: 'booladd', name: 'o', body: 'B' }); assert.equal(b.state.threads[0].o[2], 20);
});
test('a fixed plane without a place says so', () => { bad('x', /fixed plane keeps/, { id: 'x', type: 'plane', name: 'x', mode: 'fixed' }); });
test('what has no counterpart is refused or noted, never changed in silence', async () => {
  const { lib } = await import('./load.mjs'), { planFor } = await lib('plan'), { macroFor } = await lib('macro'), fc = await lib('freecad'), sc = await lib('solidcraft'), { bodiesOf } = await lib('features');
  const of = features => { const b = good(...features), doc = { name: 't', features, parameters: [] }; return [b.K, doc, b]; }, again = async (bytes, from) => { const K = new Kernel(oc), r = await from.read(K, bytes, 't'); return { ...r, v: new Kernel(oc).volume(new Kernel(oc).build({ features: r.features, parameters: [] }).state.body.shape) }; };
  const spot = { id: 's2', type: 'sketch', name: 's2', support: 'XY', constraints: [], entities: [P('m', -4, 3, { hole: true })] }, hole = { id: 'h', type: 'hole', name: 'H', sketch: 's2', diameter: 2, limit: { mode: 'last' }, reverse: true }, body = [middle, pad('p1', 's1', 20), spot, hole];
  const slant = of([middle, slope, upto('p1', 's1', 'q')]), two = of([middle, pad('p1', 's1', 20), { id: 'f', type: 'fillet', name: 'F', radius: 2, radius2: 4, variable: true, edges: [{ k: 'edge', at: [10, 10, 10] }] }]);
  for (const [K, doc, b] of [slant, two]) { const made = await fc.write(K, doc, n => K.build(doc, n)), back = await again(made.bytes, fc); assert.ok(made.notes.length); near(back.v, b.v); await assert.rejects(async () => sc.write(K, doc, n => K.build(doc, n)), /not written to SolidCraft yet/); }
  const row = { id: 'r', type: 'rectpattern', name: 'R', features: ['h'], dir1: 'X', count1: 2, step1: 6 }, late = of([...body, { id: 'x', type: 'split', name: 'X', plane: 'XY' }, row]), want = late[2].v, file = await fc.write(late[0], late[1], n => late[0].build(late[1], n)); near((await again(file.bytes, fc)).v, want); assert.match(file.notes.join(), /R has no counterpart/);
  const ring = { id: 'c', type: 'circpattern', name: 'C', features: ['h'], axis: 'Z', count: 4, angle: 360 }; assert.equal(planFor(...of([...body.slice(0, 2), { ...spot, entities: [P('m', -6, 0, { hole: true })] }, hole, { ...ring, count: 2 }, { ...row, features: ['c'], step1: -3 }])).how, 'features');
  assert.throws(() => macroFor(...of([...body, ring, { ...row, features: ['c'] }])), /pattern of a pattern/); assert.throws(() => macroFor(...of([...body, { id: 't', type: 'translate', name: 'T', dx: 5 }, row])), /stands before a transformation/);
  const order = [{ id: 'a', type: 'pad' }, { id: 'B', type: 'body' }, { id: 'b', type: 'pad' }, { id: 'o', type: 'booladd', body: 'B' }, { id: 'c', type: 'pad' }]; assert.deepEqual([...bodiesOf(order).values()], ['main', 'main', 'B', 'main', 'main']);
});
test('mirrored holes, lost threads, turned constraints and plain thread names', async () => {
  const { lib } = await import('./load.mjs'), { planFor, SHOWN } = await lib('plan'), { macroFor } = await lib('macro'), { read } = await lib('solidcraft');
  const of = features => { const b = good(...features), doc = { name: 't', features, parameters: [] }; return [b.K, doc, b]; };
  const cube = [rect('s1', -40, -40, 80, 80), pad('p1', 's1', 20)];
  // A hole along X, mirrored at a plane that swaps X and Y, has to run along Y.
  const b0 = good(...cube), wall = face(b0, 0, 40), spot = { id: 's2', type: 'sketch', name: 's2', support: wall, constraints: [], entities: [P('m', 20, 0, { hole: true })] }, hole = { id: 'h', type: 'hole', name: 'H', sketch: 's2', diameter: 4, limit: dim(10) };
  const text = macroFor(...of([...cube, spot, hole, fixed('q', [0, 0, 0], [Math.SQRT1_2, -Math.SQRT1_2, 0]), { id: 'm', type: 'mirror', name: 'M', features: ['h'], plane: 'q' }])), calls = text.split('\n').filter(l => /NewHole\(/.test(l) && !/^(Function|Sub)/.test(l)), planes = calls.map(l => text.split('\n').find(q => q.includes(`${/Plane\w+/.exec(l)[0]} = `)) || l);
  assert.equal(calls.length, 2); assert.match(planes[0], /PlaneYZ/); assert.match(planes[1], /PlaneZX/);
  const bolt = [disc('s1', 0, 0, 5), pad('p1', 's1', 20), { id: 't', type: 'thread', name: 'Thread.1', faces: [{ k: 'face', f: 'p1:side:k', at: [5, 0, 10], kind: 'cylinder' }], limitFace: { k: 'face', f: 'p1:end' }, designation: 'M10', pitch: 1.5, depth: 10 }, { id: 'x', type: 'translate', name: 'X', dx: 5 }];
  const r = planFor(...of(bolt)); assert.equal(r.how, 'solid'); assert.deepEqual(r.plan.left, ['Thread.1']);
  const held = rect('s2', 20, -5, 10, 10); held.constraints = [{ id: 'c1', type: 'horizontal', refs: ['ab'] }, { id: 'c2', type: 'vertical', refs: ['bc'] }];
  SHOWN.turn = false;                                 // copies written one by one, each with its sketch turned
  const ops = planFor(...of([...cube, held, pocket('k', 's2', 5, { reverse: true }), { id: 'c', type: 'circpattern', name: 'C', features: ['k'], axis: 'Z', count: 3, angle: 180 }])).plan.operations.filter(o => o.kind === 'pocket'); SHOWN.turn = true; assert.ok(ops.length > 1 && ops[0].profile.constraints?.length); assert.ok(ops.slice(1).every(o => !o.profile.constraints));
  const bytes = new TextEncoder().encode(JSON.stringify({ format: 'solidcraft/40', name: 't', units: 'mm', params: [], features: [{ id: 1, name: 'B', type: 'box', suppressed: false, operation: 'new_body', corner: [0, 0, 0], length: '40', width: '30', height: '20' }, { id: 2, name: 'H', type: 'hole', suppressed: false, position: [20, 15, 20], direction: [0, 0, -1], diameter: '6.8', depth: '10', thread: 'M8', thread_depth: '8', hole: { type: 'simple' } }] }));
  assert.equal((await read(new Kernel(oc), bytes)).features.find(f => f.type === 'hole').thread.pitch, 1.25);
});
