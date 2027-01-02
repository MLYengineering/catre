// node --test tools/cad/neutral.test.mjs     needs Python for the other side, PYTHON names it
// Solids of the modeller go to tools/body232.py as plain data, are written as a stored solid, read by tools/brep206.py and asked by tools/judge232.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { Kernel, oc, lib } from './load.mjs';
const { neutral } = await lib('neutral'), { toFeatures } = await lib('plan');
const rect = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] }), pad = (profile, to, from = 0, more) => ({ kind: 'pad', name: 'A', plane: 'XY', from, to, profile, ...more });
const cut = (profile, to, from, plane = 'XY') => ({ ...pad(profile, to, from), kind: 'pocket', name: 'B', plane }), turn = (points, angles = [360, 0], edges = points.map(() => ['line'])) => [{ kind: 'shaft', name: 'S', plane: 'YZ', profile: { points, edges }, axis: 'V', angles }];
const BLOCK = pad(rect(-30, -20, 60, 40), 20), ROD = pad({ circle: [0, 0, 20] }, 30), hole = more => ({ kind: 'hole', name: 'H', x: 5, y: 3, diameter: 8, depth: null, ...more }), top = { feature: 'A', face: 'end' }, side = (a, b) => ({ feature: 'A', face: 'side', at: [a, b] });
const C = [[-30, -20], [30, -20], [30, 20], [-30, 20]], wall = i => side(C[i % 4], C[(i + 1) % 4]), corners = C.map((_, i) => [wall(i), wall(i + 1)]), on = (kind, size, edges, name = 'F') => ({ kind, name, ...(kind === 'fillet' ? { radius: size } : { length: size }), edges });
const TAKEN = {
  'a block': [BLOCK], 'a rod': [ROD], 'a bore': [BLOCK, hole()], 'a blind bore': [BLOCK, hole({ depth: 12 })], 'a bore with a tip': [BLOCK, hole({ depth: 12, bottom: 120 })], 'a counterbore': [BLOCK, hole({ counterbore: [14, 5] })],
  'a countersink': [BLOCK, hole({ countersink: [4, 90] })], 'a ring': [{ ...ROD, inner: [{ circle: [0, 0, 12] }] }], 'a rod with a round end': [ROD, on('fillet', 2, [[top]])], 'a rod with a bevelled end': [ROD, on('chamfer', 2, [[top]])],
  'a boss on a block': [BLOCK, { ...pad({ circle: [0, 0, 9] }, 35, 20), name: 'C' }], 'a shell': [BLOCK, { kind: 'shell', name: 'W', inside: 2, outside: 0, faces: [top] }], 'round corners and a bevel': [BLOCK, on('fillet', 5, corners), on('chamfer', 1, [[top]], 'K')],
  'a turned part': turn([[5, 0], [20, 0], [20, 40], [5, 40]]), 'a cone to its tip': turn([[0, 0], [10, 0], [0, 20]]), 'half a cone': turn([[0, 0], [10, 0], [4, 20], [0, 20]], [180, 0]), 'a bulge that is turned': turn([[5, 0], [15, 0], [15, 10], [5, 10]], [360, 0], [['line'], ['arc', 18, 5], ['line'], ['line']]),
  'a slot in the end of a rod': [ROD, cut(rect(-3, -30, 6, 60), 30, 20)], 'a window in a wall': [ROD, cut(rect(4, 8, 10, 9), 30, 0, 'YZ')], 'a window where the wall closes': [ROD, cut(rect(-5, 8, 10, 9), 30, 0, 'YZ')], 'a window across from there': [ROD, cut(rect(-5, 8, 10, 9), 0, -30, 'YZ')],
};
const solid = ops => { const K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); assert.deepEqual(b.errors, {}); return [K, K.explore(b.state.body.shape, 'SOLID')[0], K.props(b.state.body.shape)]; };
const ASK = `
import json, sys
from catre.cgm_pad import doubles
from tools import body232 as b, brep206, judge232, ring232
out = {}
for name, d in json.load(sys.stdin).items():
    edges = {int(k): b.Edge(p, q, a and b.Arc(tuple(a['centre']), b.unit(a['axis'], 'axis'), a['radius'])) for k, (p, q, a) in d['edges'].items()}
    faces = [(b.Surface(s['kind'], tuple(s['at']), b.unit(s['axis'], 'axis'), s['radius'], s['minor'], s['angle'], s['outside']), [[tuple(u) for u in l] for l in loops]) for s, loops in d['faces']]
    made = b.write(b.Body({int(k): tuple(v) for k, v in d['points'].items()}, edges, faces))
    book, shape = b.read(made)
    first = b.Journal()
    first.add('plane', brep206.PLANE, (), doubles(0, 0, 0)+b'\\xee'+doubles(1, 1), False)
    asked = judge232.judge(ring232.envelope(first.encode()+made.records, made.count+1, made.count+1, [made.group+1], 0, bytes(16)))
    got = shape.integrate()
    out[name] = [got['volume'], got['area'], list(got['centroid']), list(asked.bad)+list(asked.leads)+list(b.findings(shape, book))]
print(json.dumps(out))`;
test('a solid of the modeller is written as a stored solid and is the same one', () => {
  const sent = {}, want = {}; for (const [name, ops] of Object.entries(TAKEN)) { const [K, s, props] = solid(ops); sent[name] = neutral(K, s); want[name] = props; }
  const r = spawnSync(process.env.PYTHON || 'python3', ['-c', ASK], { cwd: new URL('../..', import.meta.url).pathname, input: JSON.stringify(sent), encoding: 'utf8', maxBuffer: 1 << 26 }); assert.equal(r.status, 0, r.stderr);
  for (const [name, [volume, area, centre, found]] of Object.entries(JSON.parse(r.stdout))) {
    assert.ok(Math.abs(volume / want[name].volume - 1) < 1e-7, `${name}: volume ${volume} against ${want[name].volume}`); assert.ok(Math.abs(area / want[name].area - 1) < 1e-7, `${name}: area`);
    assert.ok(Math.hypot(...centre.map((x, i) => x - want[name].cog[i])) < 1e-5, `${name}: centre`); assert.deepEqual(found, [], name);
  }
});
test('no wall and no edge closes on itself', () => { const [K, s] = solid(TAKEN['a rod']), d = neutral(K, s); assert.equal(d.faces.length, 4); assert.deepEqual([Object.keys(d.edges).length, Object.keys(d.points).length], [6, 4]); assert.ok(Object.values(d.edges).every(([a, b]) => a !== b)); });
test('what the writer has no record for is refused with its name', () => {
  // neutral.js gives balls, free surfaces and free edges. Until the writer takes them it says so.
  const code = 'import json, sys\nfrom catre import studio\nfor d in json.load(sys.stdin):\n    try: studio.one_solid(d)\n    except studio.Refused as exc: print(exc)', given = ops => { const [K, s, p] = solid(ops); return { ...neutral(K, s), volume: p.volume, area: p.area, centre: p.cog }; };
  const r = spawnSync(process.env.PYTHON || 'python3', ['-c', code], { cwd: new URL('../..', import.meta.url).pathname, input: JSON.stringify([[BLOCK, on('fillet', 3, [[top, wall(0)], [top, wall(1)]])], [BLOCK, on('fillet', 3, [[top, wall(0)], [top, wall(1)], corners[0]])]].map(given)), encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr); const said = r.stdout.trim().split('\n'); assert.equal(said.length, 2); assert.match(said[0], /an edge that is neither a line nor an arc/); assert.match(said[1], /a sphere/);
});
test('a solid read from a CATPart goes into one again', () => {
  // The modeller keeps arcs of a stored solid as curves near them. The walls beside them say where they lie.
  const run = (code, input) => { const r = spawnSync(process.env.PYTHON || 'python3', ['-c', code], { cwd: new URL('../..', import.meta.url).pathname, input: JSON.stringify(input), encoding: 'utf8', maxBuffer: 1 << 28 }); assert.equal(r.status, 0, r.stderr); return JSON.parse(r.stdout); };
  const both = 'import json, sys\nfrom catre import studio\nprint(json.dumps([studio.solid(studio.one_solid(d, "T")[0]) for d in json.load(sys.stdin)]))', given = (K, s) => { const p = K.props(s); return { ...neutral(K, s), volume: p.volume, area: p.area, centre: p.cog }; };
  const names = ['a bore with a tip', 'a rod with a round end', 'a window where the wall closes', 'round corners and a bevel', 'a cone to its tip'], first = names.map(n => { const [K, s] = solid(TAKEN[n]); return given(K, s); });
  const once = run(both, first), again = once.map(d => { const K = new Kernel(oc); return given(K, K.explore(K.fromFaces(d), 'SOLID')[0]); }), twice = run(both, again);
  names.forEach((n, i) => { assert.ok(Math.abs(twice[i].volume / first[i].volume - 1) < 1e-7, n); assert.equal(twice[i].faces, once[i].faces, n); });
});
test('gaps between the faces of a stored solid do not open its edges', () => {
  // Three of 14 public solids stopped here. Their faces are sewn over gaps, and the ends of two edges lie up to some thousandths apart.
  const sent = {}, want = {}; for (const name of ['a block', 'a bore', 'a counterbore', 'round corners and a bevel']) {
    const [K, s, props] = solid(TAKEN[name]), op = new oc.BRepBuilderAPI_Sewing(1e-3, true, true, true, false);
    K.faces(s).forEach((f, i) => { const t = new oc.gp_Trsf(); t.SetTranslation(new oc.gp_Vec(3e-4 * Math.cos(2 * i), 3e-4 * Math.sin(3 * i), 3e-4 * Math.cos(5 * i))); op.Add(new oc.BRepBuilderAPI_Transform(f, t, true, false).Shape()); }); op.Perform(new oc.Message_ProgressRange());
    const d = neutral(K, new oc.BRepBuilderAPI_MakeSolid(oc.TopoDS.Shell(K.explore(op.SewedShape(), 'SHELL')[0])).Solid()), plain = neutral(K, s); want[name] = props;
    assert.deepEqual([Object.keys(d.points).length, Object.keys(d.edges).length, d.faces.length], [Object.keys(plain.points).length, Object.keys(plain.edges).length, plain.faces.length], name);
    const uses = {}; for (const [, loops] of d.faces) for (const [i, way] of loops.flat()) (uses[i] ??= []).push(way); assert.ok(Object.values(uses).every(u => u.length === 2 && u[0] !== u[1]), name);
  }
});
