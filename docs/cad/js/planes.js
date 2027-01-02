// What a sketch of a CATPart plan stands on: a plane of the origin, a plane of the plan, a flat face of a pad or pocket, or
// a frame of its own. The same rules as tools/plane224.py, which writes the rows.
import { add, sub, mul, dot, dist, cross, unit, PLANES, to3, arc3 } from './geom.js';

const AXIS = { X: [1, 0, 0], Y: [0, 1, 0], Z: [0, 0, 1] };
export const RESERVED = new Set(['XY', 'YZ', 'ZX', 'frame', 'face']);
const flat = x => Math.abs(x) < 1e-15 ? 0 : x;
// The frame CATIA gives a new sketch. Level is level up to a tilt of 0.000001, where frameFor allows 0.81 degrees.
export function natural(p, normal) {
  const n = unit(normal), level = Math.hypot(n[0], n[1]) < 1e-6;
  const h0 = level && unit(sub([1, 0, 0], mul(n, n[0]))), v = level ? cross(n, h0) : unit(sub([0, 0, 1], mul(n, n[2])));
  return { o: mul(n, dot(p, n)).map(flat), h: (h0 || cross(v, n)).map(flat), v: v.map(flat), n: n.map(flat) };
}
const turn = (n, k, deg) => { const a = deg * Math.PI / 180, c = Math.cos(a); return add(add(mul(n, c), mul(cross(k, n), Math.sin(a))), mul(k, dot(k, n) * (1 - c))); };
// A point and the normal of a plane. `ops` leads from a name to its operation. An offset keeps the normal.
export function planeOf(name, ops) {
  if (PLANES[name]) return { o: [0, 0, 0], n: PLANES[name].n };
  const op = ops.get(name), of = planeOf(op.of, ops);
  return op.offset === undefined ? { o: [0, 0, 0], n: turn(of.n, AXIS[op.axis], op.angle) } : { o: add(of.o, mul(of.n, op.offset)), n: of.n };
}
export function frameOf(op, ops) {
  if (op.frame) return { o: op.frame[0], h: op.frame[1], v: op.frame[2], n: cross(op.frame[1], op.frame[2]) };
  const where = op.plane || 'XY';
  if (PLANES[where]) return PLANES[where];
  const p = where === 'face' ? meant(op.on, ops) : planeOf(where, ops);
  return natural(p.o, p.n);
}
// The flat faces of an imported solid by their number, with points that hold each. Its faces are those of neutral.js, or those a part was read with.
export function flats({ solid, flat }) {
  if (flat || !solid) return flat || [];
  if (solid.points) return solid.faces.flatMap(([s, loops], i) => s.kind !== 'plane' ? [] : [{ face: 'stored', tag: i + 1, o: s.at, n: unit(s.axis), corners: loops.flat().flatMap(([e]) => { const [a, b, w] = solid.edges[e]; return [solid.points[a], solid.points[b], ...(w?.poles || (w ? [-1, 1].map(k => w.centre.map((c, j) => c + k * w.radius * Math.sqrt(Math.max(0, 1 - unit(w.axis)[j] ** 2)))) : []))]; }) }]);
  return solid.shells.flat().filter(f => f.kind === 'plane').map(f => {
    const put = ([x, y]) => add(f.origin, add(mul(f.x, x), mul(f.y, y)));
    return { face: 'stored', tag: f.tag, o: f.origin, n: mul(f.z, f.sign * f.member), corners: f.loops.flat().flatMap(c => c.kind === 'circle' ? [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) => put([c.a[0] + i * c.radius, c.a[1] + j * c.radius])) : c.kind === 'spline' ? c.poles.map(put) : [c.from, c.to].map(t => put([c.a[0] + t * c.b[0], c.a[1] + t * c.b[1]]))) };
  });
}
// The flat faces a pad or pocket makes, with the normal out of the material and corners of a box around each.
function faces(op, ops) {
  if (op.kind === 'solid') return flats(op);
  const f = frameOf(op, ops), cut = op.kind === 'pad' ? 1 : -1, { points = [], edges = [], circle, ellipse } = op.profile, round = [], put = (q, z) => to3(f, q[0], q[1], z);
  points.forEach((a, i) => {
    round.push(a); if (!edges[i]) return;            // an open one has a point more than edges
    if (edges[i][0] === 'spline') round.push(...edges[i].slice(1)); if (edges[i][0] === 'ellipse') round.push(edges[i][1]); if (edges[i][0] !== 'arc') return;
    const q = arc3(a, edges[i].slice(1), points[(i + 1) % points.length]); for (let k = 1; k < 16; k++) round.push([q.c[0] + q.r * Math.cos(q.a0 + q.sweep * k / 16), q.c[1] + q.r * Math.sin(q.a0 + q.sweep * k / 16)]);
  });
  if (ellipse) { const [c, a, b] = ellipse, [w, h] = [0, 1].map(k => Math.hypot(a[k] - c[k], b[k] - c[k])), [x, y] = c; round.push([x - w, y - h], [x + w, y - h], [x + w, y + h], [x - w, y + h]); }
  if (circle) { const [x, y, r] = circle; round.push([x - r, y - r], [x + r, y - r], [x + r, y + r], [x - r, y + r]); }
  const way = round.reduce((s, a, i) => { const b = round[(i + 1) % round.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) > 0 ? cut : -cut;
  const xs = round.map(q => q[0]), ys = round.map(q => q[1]), box = [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)], [Math.min(...xs), Math.max(...ys)]];
  const out = [['end', op.to, cut], ['start', op.from, -cut]].map(([face, z, s]) => ({ face, o: put([0, 0], z), n: mul(f.n, s), corners: box.map(q => put(q, z)) }));
  if (!op.thin) points.forEach((a, i) => { const b = points[(i + 1) % points.length]; if (edges[i][0] === 'line') out.push({ face: 'side', at: [a, b], o: put(a, 0), n: mul(unit(sub(mul(f.h, b[1] - a[1]), mul(f.v, b[0] - a[0]))), way), corners: [a, b].flatMap(q => [put(q, op.from), put(q, op.to)]) }); });
  return out;
}
const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-5;
function meant(ref, ops) {
  const found = faces(ops.get(ref.feature), ops).filter(f => f.face === ref.face && (f.tag === undefined || f.tag === ref.tag) && (!f.at || ref.at && (near(f.at[0], ref.at[0]) && near(f.at[1], ref.at[1]) || near(f.at[0], ref.at[1]) && near(f.at[1], ref.at[0]))));
  if (found.length !== 1) throw new Error('a sketch stands on a flat face');
  return found[0];
}
// Refuses a face that may have become one with a face of another feature, because CATIA then gives both another name.
export function alone(ref, ops) {
  const f = meant(ref, ops), box = c => [0, 1, 2].map(k => [Math.min(...c.map(q => q[k])) - 1e-6, Math.max(...c.map(q => q[k])) + 1e-6]), mine = box(f.corners);
  for (const op of ops.values()) if (op.name !== ref.feature && (op.kind === 'pad' || op.kind === 'pocket' || op.kind === 'solid')) for (const g of faces(op, ops)) {
    const its = box(g.corners);
    if (dist(f.n, g.n) < 1e-6 && Math.abs(dot(sub(f.o, g.o), f.n)) < 1e-6 && mine.every((a, k) => a[0] <= its[k][1] && its[k][0] <= a[1])) throw new Error(`a face of ${op.name} lies in the same plane`);
  }
}
// A plane of the program in the words of the plan, or null where the writer has no row for it: a plane on a face, about an edge, or fixed.
export function planeOp(f, known, value) {
  const of = PLANES[f.ref] ? f.ref : typeof f.ref === 'string' ? known.get(f.ref) : null, tidy = x => Math.round(x * 1e9) / 1e9 + 0;
  if (!of) return null;
  if (f.mode === 'angle') return AXIS[f.axis] && Math.abs(value(f.angle)) <= 360 ? { kind: 'plane', name: f.name, of, axis: f.axis, angle: tidy(value(f.angle)) } : null;
  return !f.mode || f.mode === 'offset' ? { kind: 'plane', name: f.name, of, offset: tidy(value(f.offset ?? 0) * (f.reverse ? -1 : 1)) } : null;
}
export const lies = (op, ops) => op.axis === undefined || Math.abs(dot(planeOf(op.of, ops).n, AXIS[op.axis])) < 1e-9;
// The same plan with every sketch in a frame of its own and no planes.
export function loose(plan) {
  const ops = new Map(plan.operations.map(o => [o.name, o]));
  // A limit at a face goes to the plane that face lies in.
  const at = o => o.upto ? { ...o, upto: Object.fromEntries(Object.entries(o.upto).map(([k, { at }]) => [k, { at }])) } : o;
  return { ...plan, operations: plan.operations.filter(o => o.kind !== 'plane').map(at).map(o => {
    if (!o.on && !ops.get(o.plane)) return o;
    const f = frameOf(o, ops), { on, down, ...rest } = o, v = down ? mul(f.v, -1) : f.v;
    return { ...rest, plane: 'frame', frame: [f.o, f.h, v], ...(down ? { y: -o.y } : {}) };
  }) };
}
