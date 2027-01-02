// A solid of the modeller as plain data, the way tools/body232.py takes them for a stored solid of CATIA:
// { points: {id: xyz}, edges: {id: [start, end, null or {centre, axis, radius}]}, faces: [[surface, [[[edge, forward], ...], ...]]] }
// Edges are lines or arcs, faces lie on planes, cylinders, cones and tori. Loops run with the material on the left, seen from outside.
// CATIA has no wall that closes on itself and no edge that does. So a full circle becomes two halves and a full wall two walls.
import { add, sub, mul, dot, cross, dist, unit } from './geom.js';

const CLOSE = 1e-5, TAU = 2 * Math.PI;                 // mm, where two ends are one corner
const FIT = 3e-5;                                      // mm. The modeller keeps the arcs of a stored solid as curves that follow them to 1e-5
const no = why => { throw new Error(why); };
// The angle of a point about an axis, from a direction across it.
const angle = (p, c, z, x) => { const w = sub(p, c), a = Math.atan2(dot(w, cross(z, x)), dot(w, x)); return a < -1e-9 ? a + TAU : Math.max(a, 0); };
const turned = (p, c, z, a) => { const w = sub(p, c), k = mul(z, dot(w, z)), r = sub(w, k); return add(c, add(k, add(mul(r, Math.cos(a)), mul(cross(z, r), Math.sin(a))))); };
// What points along a curve follow: null for a line, an arc, or nothing of both.
function bent(way) {
  const a = way[0], b = way.at(-1), m = way[way.length >> 1], p = sub(b, a), q = sub(m, a), n = cross(p, q), nn = dot(n, n); if (way.every(x => { const w = cross(p, sub(x, a)); return dot(w, w) < FIT * FIT * dot(p, p); })) return null;
  if (!(nn > 1e-18)) no('an edge that is neither a line nor an arc'); const centre = add(a, mul(add(mul(cross(q, n), dot(p, p)), mul(cross(n, p), dot(q, q))), 1 / (2 * nn))), radius = dist(centre, a); let axis = unit(n);
  if (!way.every(x => Math.abs(dist(centre, x) - radius) < FIT && Math.abs(dot(sub(x, centre), axis)) < FIT)) no('an edge that is neither a line nor an arc');
  const x = unit(sub(a, centre)); if (angle(m, centre, axis, x) > angle(b, centre, axis, x)) axis = mul(axis, -1); return { centre, axis, radius };
}

// Where an opening stands in the way of the second line, the wall is cut somewhere else.
export function neutral(K, solid) {
  let last; for (const half of [180, 150, 210, 120, 240, 90, 270]) try { return taken(K, solid, half * Math.PI / 180); } catch (e) { if (!/opening/.test(e.message)) throw e; last = e; }
  throw last;
}
function taken(K, solid, half) {
  const oc = K.oc, O = oc.TopAbs_Orientation, points = {}, edges = {}, all = K.edges(solid), ix = K.index(all), cells = new Map(); let corners = 0;
  const corner = p => { const k = p.map(x => Math.round(x / CLOSE / 4)); for (const i of [0, -1, 1]) for (const j of [0, -1, 1]) for (const l of [0, -1, 1]) for (const id of cells.get([k[0] + i, k[1] + j, k[2] + l].join()) || []) if (dist(points[id], p) < CLOSE) return id; const id = ++corners; points[id] = p; const c = k.join(); cells.set(c, [...(cells.get(c) || []), id]); return id; };
  const raw = all.map(e => { const i = K.edgeInfo(e); let arc = null; if (i.kind === 'circle') arc = { centre: i.c, axis: i.d, radius: i.r }; else if (i.kind !== 'line') { const c = new oc.BRepAdaptor_Curve(e), a = c.FirstParameter(), b = c.LastParameter(); arc = bent(Array.from({ length: 9 }, (_, k) => K.xyz(c.Value(a + (b - a) * k / 8)))); } return { a: i.p1, b: i.p2, arc, full: !!i.full, fitted: !!arc && i.kind !== 'circle', cuts: [] }; });
  for (const e of raw) if (e.full) e.cuts.push(turned(e.a, e.arc.centre, e.arc.axis, Math.PI));
  // Every use of an edge in every wire. An edge that is used twice in one is the seam of a wall that closes.
  const walks = (s, kind) => { const out = []; for (const x = new oc.TopExp_Explorer(s, K.T[`TopAbs_${kind}`]); x.More(); x.Next()) out.push(x.Current()); return out; };
  const faces = K.faces(solid).map(f => {
    const loops = walks(f, 'WIRE').map(w => walks(w, 'EDGE').map(e => [ix.of(e), e.Orientation() === O.TopAbs_FORWARD]).filter(([i]) => i >= 0)).filter(l => l.length), count = {}; for (const l of loops) for (const [i] of l) count[i] = (count[i] || 0) + 1;
    const seams = Object.keys(count).filter(i => count[i] > 1).map(Number), made = surface(K, f); if (seams.length > 1 && made.kind === 'torus') no('a wall that closes both ways'); return { made, loops, seam: seams[0], seams };
  }); ix.free();
  // An arc that was found from points lies about the axis of the round wall it bounds, and has its radius.
  for (const { made, loops } of faces) if (made.kind !== 'plane') for (const [i] of loops.flat()) {
    const e = raw[i]; if (!e.fitted || Math.abs(dot(e.arc.axis, made.axis)) < 1 - 1e-6) continue; const on = add(made.at, mul(made.axis, dot(sub(e.arc.centre, made.at), made.axis))); if (dist(on, e.arc.centre) > 10 * FIT) continue;
    e.arc = { centre: on, axis: mul(made.axis, Math.sign(dot(e.arc.axis, made.axis))), radius: made.kind === 'cylinder' ? made.radius : dist(e.a, on) };
  }
  for (const f of faces) if (f.seam !== undefined) {
    // An opening on the line where the wall closes leaves several pieces of it. The first and the last point count.
    const { at, axis } = f.made, s = raw[f.seam], high = p => dot(sub(p, at), axis), on = f.seams.flatMap(i => [raw[i].a, raw[i].b]).sort((p, q) => high(p) - high(q)); f.line = f.seams.length > 1 ? [on[0], on.at(-1)] : [s.a, s.b]; f.ends = f.line.map(p => turned(p, at, axis, half));
    // The other wall ends where its line meets the rims. A rim that is more than a full circle is cut there as well.
    for (const p of f.ends) for (const [i] of f.loops.flat()) { const e = raw[i]; if (e.arc && !f.seams.includes(i) && Math.abs(dist(p, e.arc.centre) - e.arc.radius) < CLOSE && Math.abs(dot(sub(p, e.arc.centre), e.arc.axis)) < CLOSE) { const x = unit(sub(e.a, e.arc.centre)), t = angle(p, e.arc.centre, e.arc.axis, x), end = e.full ? TAU : angle(e.b, e.arc.centre, e.arc.axis, x); if (t > 1e-7 && t < end - 1e-7 && e.cuts.every(q => dist(p, q) > CLOSE) && dist(p, e.a) > CLOSE && dist(p, e.b) > CLOSE) e.cuts.push(p); } }
  }
  // The edges, each in as many pieces as it has cuts.
  let n = 0; const pieces = raw.map(e => {
    const x = e.arc && unit(sub(e.a, e.arc.centre)), way = [e.a, ...e.cuts.sort((p, q) => angle(p, e.arc.centre, e.arc.axis, x) - angle(q, e.arc.centre, e.arc.axis, x)), e.b].map(corner); if (way.length === 2 && way[0] === way[1]) no('an edge that closes on itself');
    return way.slice(1).map((b, i) => { edges[++n] = [way[i], b, e.arc]; return n; });
  });
  const whole = l => l.flatMap(([i, fwd]) => (fwd ? pieces[i] : [...pieces[i]].reverse()).map(id => [id, fwd])), from = ([i, fwd]) => edges[i][fwd ? 0 : 1], to = ([i, fwd]) => edges[i][fwd ? 1 : 0];
  // The uses of a wire one behind the other. Where two go on, the one that does not lead straight back is meant.
  const run = l => { const rest = [...l], out = [rest.shift()]; while (rest.length) { const end = to(out.at(-1)), go = rest.map((u, i) => i).filter(i => from(rest[i]) === end), k = go.find(i => rest[i][0] !== out.at(-1)[0]) ?? go[0]; if (k === undefined) no('a wire that does not run through'); out.push(...rest.splice(k, 1)); } if (to(out.at(-1)) !== from(out[0])) no('a wire that does not close'); return out; };
  const done = [];
  for (const f of faces) {
    const loops = f.loops.map(l => run(whole(l))); if (f.seam === undefined) { done.push([f.made, loops]); continue; }
    const { at, axis } = f.made, s = raw[f.seam], [p, q] = f.ends.map(corner), x = (w => unit(sub(w, mul(axis, dot(w, axis)))))(sub(dist(f.line[0], add(at, mul(axis, dot(sub(f.line[0], at), axis)))) > CLOSE ? f.line[0] : f.line[1], at)), mid = loops.find(l => l.some(([i]) => pieces[f.seam].includes(i))), lines = new Set(f.seams.flatMap(i => pieces[i]));
    edges[++n] = [p, q, s.arc && { centre: turned(s.arc.centre, at, axis, half), axis: sub(turned(add(s.arc.centre, s.arc.axis), at, axis, half), turned(s.arc.centre, at, axis, half)), radius: s.arc.radius }];
    const cut = n, i = mid.findIndex(u => from(u) === p), j = mid.findIndex(u => from(u) === q); if (i < 0 || j < 0) no('a wall whose rims do not go all the way round');
    const part = (a, b) => { const out = []; for (let k = a; k !== b; k = (k + 1) % mid.length) out.push(mid[k]); return out; }, halves = [[...part(i, j), [cut, false]], [...part(j, i), [cut, true]]];
    const side = id => { const [a, b, arc] = edges[id], m = arc ? middle(points[a], points[b], arc) : mul(add(points[a], points[b]), .5); return angle(m, at, axis, x) < half ? 0 : 1; }, which = halves.map(h => side(h.find(([id]) => edges[id][2] && id !== cut && !lines.has(id))?.[0] ?? no('a wall without a rim')));
    if (which[0] === which[1]) no('a wall whose halves are not told apart'); const sets = [[halves[which.indexOf(0)]], [halves[which.indexOf(1)]]];
    // An opening in the wall belongs to one half. One that reaches over the line between them would have to be cut.
    for (const l of loops) if (l !== mid) { const seen = new Set(l.map(([id]) => side(id))), all = l.map(u => angle(points[from(u)], at, axis, x)); if (seen.size > 1 || all.some(a => Math.abs(a - half) < 1e-7 || (a > half) !== !![...seen][0])) no('an opening that reaches over both halves of a wall'); sets[[...seen][0]].push(l); }
    for (const l of sets) done.push([f.made, l]);
  }
  return { points, edges, faces: done };
}
const middle = (a, b, { centre, axis }) => { const x = unit(sub(a, centre)); return turned(a, centre, axis, angle(b, centre, axis, x) / 2); };
function surface(K, face) {
  const s = new K.oc.BRepAdaptor_Surface(face, true), T = K.oc.GeomAbs_SurfaceType, kind = s.GetType(), back = face.Orientation() === K.oc.TopAbs_Orientation.TopAbs_REVERSED;
  const of = (q, more) => { const a = q.Axis(); return { at: K.xyz(a.Location()), axis: K.xyz(a.Direction()), radius: 0, minor: 0, angle: 0, outside: q.Position().Direct() !== back, ...more }; };
  if (kind === T.GeomAbs_Plane) { const q = s.Plane(), f = of(q); return { kind: 'plane', ...f, axis: mul(f.axis, f.outside ? 1 : -1), outside: true }; }
  if (kind === T.GeomAbs_Cylinder) { const q = s.Cylinder(); return { kind: 'cylinder', ...of(q, { radius: q.Radius() }) }; }
  // This build of the modeller does not hand out a cone or a torus. Points at known parameters tell them: P = at + r(v) (cos u X + sin u Y) + h(v) Z.
  const P = (u, v) => K.xyz(s.EvalD0(u, v)), mid = (v, w = Math.PI) => mul(add(P(0, v), P(w, v)), .5), direct = (v, z) => dot(cross(sub(P(0, v), mid(v)), sub(P(Math.PI / 2, v), mid(v))), z) > 0;
  if (kind === T.GeomAbs_Cone) {
    // The place is taken inside the face, so the radius there is a real one and the side of the tip is settled.
    const v = (s.FirstVParameter() + s.LastVParameter()) / 2, at = mid(v), axis = unit(sub(mid(v + 1), at)), x = unit(sub(P(0, v), at)), radius = dist(P(0, v), at);
    return { kind: 'cone', at, axis, radius, minor: 0, angle: Math.atan2(dot(sub(P(0, v + 1), mid(v + 1)), x) - radius, dist(mid(v + 1), at)), outside: direct(v, axis) !== back };
  }
  if (kind === T.GeomAbs_Torus) {
    const at = mid(0), far = dist(P(0, 0), at), near = dot(sub(P(0, Math.PI), at), unit(sub(P(0, 0), at))), axis = unit(sub(P(0, Math.PI / 2), P(0, -Math.PI / 2)));
    return { kind: 'torus', at, axis, radius: (far + near) / 2, minor: (far - near) / 2, angle: 0, outside: direct(0, axis) !== back };
  }
  return no('a surface that is no plane, cylinder, cone or torus');
}
