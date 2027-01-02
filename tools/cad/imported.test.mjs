// node --test tools/cad/imported.test.mjs     needs Python with SciPy, PYTHON names it
// A solid from a STEP file or an imported part, with features behind it, goes into a CATPart and comes back as the same solid. The volumes are worked out by hand.
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { Kernel, oc, lib, rect, circle, sketch } from './load.mjs';
const { planFor, toFeatures } = await lib('plan'), { settle, same } = await lib('settle'), { loose } = await lib('planes'), { neutral } = await lib('neutral');
const K = new Kernel(oc), line = [['line'], ['line'], ['line'], ['line']], box = (x, y, w, h, to, from = 0) => ({ kind: 'pad', name: 'A', plane: 'XY', from, to, profile: { points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: line } }), rod = (x, y, r, to) => ({ kind: 'pad', name: 'A', plane: 'XY', from: 0, to, profile: { circle: [x, y, r] } });
const made = (...ops) => K.build({ features: toFeatures({ operations: ops }), parameters: [] }).state.body.shape, brep = (...ops) => K.brep(made(...ops));
const WRITE = `import sys, json
from catre import studio
from tools import solid256
try:
    raw, report = studio.write(json.load(sys.stdin))
    plan, notes = studio.read(raw)
    print(json.dumps(dict(route=report['route'], plan=plan, notes=notes, found={k: v for k, v in solid256.check(raw).items() if v and k != 'leads'})))
except ValueError as exc:
    print(json.dumps(dict(refused=str(exc))))`;
const python = plan => { const r = spawnSync(process.env.PYTHON || 'python3', ['-c', WRITE], { cwd: new URL('../..', import.meta.url).pathname, input: JSON.stringify(plan), encoding: 'utf8', maxBuffer: 1 << 28 }); assert.equal(r.status, 0, r.stderr); return JSON.parse(r.stdout); };
const solid = (shape, more) => ({ id: 'i', type: 'solid', name: 'Import', brep: shape, ...more }), dim = value => ({ mode: 'dim', value });
const pad = (id, s, to, more) => ({ id, type: 'pad', name: id, sketch: s, limit1: dim(to), limit2: dim(0), ...more }), near = (a, b, why) => assert.ok(Math.abs(a - b) < 1e-5 * Math.max(1, Math.abs(b)), `${why ?? ''} ${a} against ${b}`);
// The face of the imported solid at a place, and the edge between two of them, as the page picks them.
const at = (shape, p) => `i:${K.faces(K.oc.BRepToolsWrapper.Read(shape)).findIndex(f => Math.hypot(...K.faceInfo(f).at.map((x, k) => x - p[k])) < 1e-6)}`, edge = (...f) => ({ k: 'edge', f: f.sort() });
// Written, read and built again: the kinds of the plan, and the volume of what came back.
function round(features, volume, kinds) {
  const doc = { name: 'T', features, parameters: [] }, built = K.build(doc); assert.deepEqual(built.errors, {});
  const { state } = built, all = [state.body, ...Object.values(state.bodies || {})].filter(Boolean), r = planFor(K, doc, built); assert.equal(r.how, 'features', r.because || r.tried?.[0]);
  assert.deepEqual(r.plan.operations.map(o => o.kind), kinds); const w = python(r.plan); assert.deepEqual([w.refused, w.notes, w.found], [undefined, [], {}]);
  const again = settle(new Kernel(oc), w.plan, null, loose); assert.deepEqual(again.errors, {});
  if (all.length === 1) { assert.ok(same(K, again.shape, all[0].shape)); near(K.volume(again.shape, true), volume); } return w.plan;
}
const BLOCK = brep(box(0, 0, 40, 30, 20)), ROD = brep(rod(50, 15, 12, 30)), top = at(BLOCK, [20, 15, 20]), front = at(BLOCK, [20, 0, 10]), right = at(BLOCK, [40, 15, 10]), V = 24000;
const on = (id, entities, f) => sketch(id, entities, { k: 'face', f });

test('a hole, a pad and a pocket behind an imported block', () => {
  round([solid(BLOCK), sketch('s', [{ id: 'p', type: 'point', x: 12, y: 11, hole: true }]), { id: 'h', type: 'hole', name: 'H', sketch: 's', diameter: 6, limit: { mode: 'last' }, reverse: true }], V - Math.PI * 9 * 20, ['solid', 'hole']);
  const p = round([solid(BLOCK), on('s', rect(5, 5, 15, 15), top), pad('P', 's', 5)], V + 500, ['solid', 'pad']); assert.deepEqual([p.operations[1].plane, p.operations[1].on.face], ['face', 'stored']);
  round([solid(BLOCK), on('s', rect(5, 5, 15, 15), right), { ...pad('P', 's', 4), type: 'pocket' }], V - 400, ['solid', 'pocket']);
});
test('rounds and bevels on its edges', () => {
  round([solid(BLOCK), { id: 'f', type: 'fillet', name: 'F', radius: 2, edges: [edge(top, front)] }], V - (4 - Math.PI) * 40, ['solid', 'fillet']);
  round([solid(BLOCK), { id: 'f', type: 'chamfer', name: 'F', mode: 'length', length: 2, edges: [edge(top, front), edge(top, right)] }], V - 2 * 40 - 2 * 30 + 8 / 3, ['solid', 'chamfer']);
});
test('a wall that closes on itself is two, and so is its rim', () => {
  const end = at(ROD, [50, 15, 30]), wall = `i:${K.faces(K.oc.BRepToolsWrapper.Read(ROD)).findIndex(f => K.faceInfo(f).kind === 'cylinder')}`, R = 12, r = 2;
  // What a round of radius r takes from the rim of a rod, by the way of the middle of its section.
  const section = r * r * (1 - Math.PI / 4), middle = (r * r * (R - r / 2) - Math.PI / 4 * r * r * (R - r + 4 * r / (3 * Math.PI))) / section;
  const p = round([solid(ROD), { id: 'f', type: 'fillet', name: 'F', radius: r, edges: [edge(end, wall)] }], Math.PI * R * R * 30 - 2 * Math.PI * middle * section, ['solid', 'fillet']); assert.equal(p.operations[1].edges.length, 2);
});
test('solids in further bodies, taken or not', () => {
  const lens = 12 * 12 * Math.acos(10 / 12) - 10 * Math.sqrt(144 - 100), body = { id: 'b', type: 'body', name: 'Body.2' }, second = { ...solid(ROD), id: 'j', name: 'Second' };
  round([solid(BLOCK), body, second, { id: 'a', type: 'booladd', name: 'Add.1', body: 'b' }], V + Math.PI * 144 * 30 - lens * 20, ['solid', 'body', 'solid', 'add']);
  round([body, second, { id: 'f', type: 'boolremove', name: 'R', body: 'b' }].toSpliced(0, 0, solid(BLOCK)), V - lens * 20, ['solid', 'body', 'solid', 'remove']);
  // In the program a later solid can be added or taken away as it is. CATIA has it in a body of its own.
  round([solid(BLOCK), { ...second, operation: 'remove' }], V - lens * 20, ['solid', 'body', 'solid', 'remove']);
  round([solid(BLOCK), { ...second, operation: 'add' }, { id: 'f', type: 'fillet', name: 'F', radius: 2, edges: [edge(top, front)] }], V + Math.PI * 144 * 30 - lens * 20 - (4 - Math.PI) * 40, ['solid', 'body', 'solid', 'add', 'fillet']);
  round([solid(BLOCK), body, second], 0, ['solid', 'body', 'solid']);
});
test('a solid of two pieces is one', () => {
  const two = brep(box(0, 0, 40, 30, 20), { ...rod(80, 15, 12, 30), name: 'B' }); assert.equal(K.explore(K.oc.BRepToolsWrapper.Read(two), 'SOLID').length, 2);
  round([solid(two), sketch('s', circle(10, 10, 3)), { ...pad('P', 's', 20), type: 'pocket', reverse: true }], V + Math.PI * 144 * 30 - Math.PI * 9 * 20, ['solid', 'pocket']);
});
test('every face of the plain data says where it is from', () => {
  const shape = made(rod(0, 0, 12, 30)), d = neutral(K, K.explore(shape, 'SOLID')[0]), kinds = K.faces(shape).map(f => K.faceInfo(f).kind);
  assert.deepEqual(d.faces.map(([s], i) => [s.kind, kinds[d.from[i]]]), d.faces.map(([s]) => [s.kind, s.kind])); assert.equal(d.from.length, 4);
});
test('two faces that share two edges, and one piece of them', () => {
  // A notch in the middle of an edge parts it, and the top and the front stay one face each.
  const U = brep(box(0, 0, 40, 30, 20), { ...box(15, -1, 10, 6, 21, 12), kind: 'pocket', name: 'B' }), S = K.oc.BRepToolsWrapper.Read(U), names = K.faces(S).map((_, i) => `i:${i}`), t = K.topology({ shape: S, names });
  const k = t.edges.findIndex(e => Math.hypot(...K.edgeInfo(e).at.map((x, i) => x - [7.5, 0, 20][i])) < 1e-6), { p1, at, p2 } = K.edgeInfo(t.edges[k]);
  const p = round([solid(U), { id: 'f', type: 'fillet', name: 'F', radius: 2, edges: [{ k: 'edge', f: t.sides[k].map(i => names[i]).sort(), at, on: [[p1, at, p2]], one: true }] }], V - 10 * 5 * 8 - (4 - Math.PI) * 15, ['solid', 'fillet']);
  assert.ok(p.operations[1].edges.length === 1 && p.places.F[0].bounds.ends.some(q => q.length));
});
test('the same in a hollow edge, which runs the other way', () => {
  const U = brep(box(0, 0, 40, 30, 10), { ...box(0, 0, 20, 30, 20, 10), name: 'B' }, { ...box(20, 10, 5, 10, 15, 10), name: 'C' }), S = K.oc.BRepToolsWrapper.Read(U), names = K.faces(S).map((_, i) => `i:${i}`), t = K.topology({ shape: S, names });
  for (const y of [5, 25]) {
    const k = t.edges.findIndex(e => Math.hypot(...K.edgeInfo(e).at.map((x, i) => x - [20, y, 10][i])) < 1e-6), { p1, at, p2 } = K.edgeInfo(t.edges[k]);
    const p = round([solid(U), { id: 'f', type: 'fillet', name: 'F', radius: 2, edges: [{ k: 'edge', f: t.sides[k].map(i => names[i]).sort(), at, on: [[p1, at, p2]], one: true }] }], 12000 + 6000 + 250 + (4 - Math.PI) * 10, ['solid', 'fillet']);
    assert.ok(p.places.F[0].bounds.ends.some(q => q.length));
  }
});
