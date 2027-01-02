// A solid of the modeller as plain data, the way tools/body232.py takes them for a stored solid of CATIA:
// { points: {id: xyz}, edges: {id: [start, end, null or {centre, axis, radius} or a spline]}, faces: [[surface, [[[edge, forward], ...], ...]]] }
// Edges are lines, arcs or splines {degree, knots, many, poles}. Faces lie on planes, cylinders, cones, tori, spheres and on free surfaces
// {kind: 'patch', degree, knots, many, poles, weights}, where each of the first three holds u and v, the poles are rows along u and `weights` is there
// only if one of them is not 1. `outside` says whether dS/du x dS/dv points out of the material. Loops run with the material on the left, seen from outside.
// CATIA has no wall that closes on itself and no edge that does. So a full circle becomes two halves and a full wall two walls. `from` says for each
// face here which one of the modeller it is, or a part of.
import { add, sub, mul, dot, cross, dist, unit, len } from './geom.js';

const CLOSE = 1e-5, TAU = 2 * Math.PI;                 // mm, where two ends are one corner
const FIT = 3e-5;                                      // mm. The modeller keeps the arcs of a stored solid as curves that follow them to 1e-5
const no = why => { throw new Error(why); };
// The angle of a point about an axis, from a direction across it.
const angle = (p, c, z, x) => { const w = sub(p, c), a = Math.atan2(dot(w, cross(z, x)), dot(w, x)); return a < -1e-9 ? a + TAU : Math.max(a, 0); };
const turned = (p, c, z, a) => { const w = sub(p, c), k = mul(z, dot(w, z)), r = sub(w, k); return add(c, add(k, add(mul(r, Math.cos(a)), mul(cross(z, r), Math.sin(a))))); };
// What points along a curve follow: null for a line, an arc, or undefined for nothing of both.
function bent(way) {
  const a = way[0], b = way.at(-1), m = way[way.length >> 1], p = sub(b, a), q = sub(m, a), n = cross(p, q), nn = dot(n, n); if (way.every(x => { const w = cross(p, sub(x, a)); return dot(w, w) < FIT * FIT * dot(p, p); })) return null;
  if (!(nn > 1e-18)) return undefined; const centre = add(a, mul(add(mul(cross(q, n), dot(p, p)), mul(cross(n, p), dot(q, q))), 1 / (2 * nn))), radius = dist(centre, a); let axis = unit(n);
  if (!way.every(x => Math.abs(dist(centre, x) - radius) < FIT && Math.abs(dot(sub(x, centre), axis)) < FIT)) return undefined;
  const x = unit(sub(a, centre)); if (angle(m, centre, axis, x) > angle(b, centre, axis, x)) axis = mul(axis, -1); return { centre, axis, radius };
}

// Where an opening stands in the way of the second line, the wall is cut somewhere else.
export function neutral(K, solid) {
  const first = divided(K, solid); for (const half of [180, 150, 210, 120, 240, 90, 270]) try { return taken(K, first, half * Math.PI / 180); } catch (e) { if (!/opening/.test(e.message)) throw e; }
  return taken(K, divided(K, first.solid, true, first.from), Math.PI);
}
function taken(K, { solid, from: source }, half) {
  const oc = K.oc, O = oc.TopAbs_Orientation, points = {}, edges = {}, all = K.edges(solid), ix = K.index(all), cells = new Map(); let corners = 0;
  // A stored solid can have gaps of a few thousandths between its faces, so the ends of two edges do not lie on each other. Which corner an edge ends at the
  // solid says itself. Where its edges do not agree, the corner lies where the solid has it.
  const tips = K.explore(solid, 'VERTEX'), tix = K.index(tips), spots = tips.map(v => K.xyz(oc.BRep_Tool.Pnt(oc.TopoDS.Vertex(v)))), known = new Map(), ends = (e, a, b) => { const own = K.explore(e, 'VERTEX').map(v => tix.of(v)).filter(i => i >= 0), next = p => own.reduce((m, i) => m === undefined || dist(spots[i], p) < dist(spots[m], p) ? i : m, undefined); return [next(a), next(b)]; };
  const corner = p => { const k = p.map(x => Math.round(x / CLOSE / 4)); for (const i of [0, -1, 1]) for (const j of [0, -1, 1]) for (const l of [0, -1, 1]) for (const id of cells.get([k[0] + i, k[1] + j, k[2] + l].join()) || []) if (dist(points[id], p) < CLOSE) return id; const id = ++corners; points[id] = p; const c = k.join(); cells.set(c, [...(cells.get(c) || []), id]); return id; };
  const raw = all.map(e => { const i = K.edgeInfo(e); let arc = null; if (i.kind === 'circle') arc = { centre: i.c, axis: i.d, radius: i.r }; else if (i.kind !== 'line') { const c = new oc.BRepAdaptor_Curve(e), a = c.FirstParameter(), b = c.LastParameter(); arc = bent(Array.from({ length: 9 }, (_, k) => K.xyz(c.Value(a + (b - a) * k / 8)))); } return { a: i.p1, b: i.p2, at: ends(e, i.p1, i.p2), arc: arc ?? null, curve: arc === undefined ? bspline(K, e) : null, full: !!i.full, fitted: !!arc && i.kind !== 'circle', cuts: [] }; });
  const gap = raw.reduce((m, e) => Math.max(m, ...[[e.at[0], e.a], [e.at[1], e.b]].map(([v, p]) => v === undefined ? 0 : dist(spots[v], p))), 0), wide = Math.max(CLOSE, 4 * gap);
  const tip = (p, v) => { if (v === undefined) return corner(p); if (!known.has(v)) known.set(v, corner(raw.every(e => [[e.at[0], e.a], [e.at[1], e.b]].every(([i, q]) => i !== v || dist(q, p) < CLOSE)) ? p : spots[v])); return known.get(v); };
  for (const e of raw) if (e.full) e.cuts.push(turned(e.a, e.arc.centre, e.arc.axis, Math.PI));
  // Every use of an edge in every wire. An edge that is used twice in one is the seam of a wall that closes.
  const walks = (s, kind) => { const out = []; for (const x = new oc.TopExp_Explorer(s, K.T[`TopAbs_${kind}`]); x.More(); x.Next()) out.push(x.Current()); return out; };
  const faces = K.faces(solid).map((f, own) => {
    const loops = walks(f, 'WIRE').map(w => walks(w, 'EDGE').map(e => [ix.of(e), e.Orientation() === O.TopAbs_FORWARD]).filter(([i]) => i >= 0)).filter(l => l.length), count = {}; for (const l of loops) for (const [i] of l) count[i] = (count[i] || 0) + 1;
    const seams = Object.keys(count).filter(i => count[i] > 1).map(Number), made = surface(K, f); if (seams.length > 1 && made.kind === 'torus') no('a wall that closes both ways'); return { made, loops, seam: seams[0], seams, own: source[own] };
  }); ix.free();
  // An arc that was found from points lies about the axis of the round wall it bounds, and has its radius.
  for (const { made, loops } of faces) if (made.axis && made.kind !== 'plane') for (const [i] of loops.flat()) {
    const e = raw[i]; if (!e.fitted || Math.abs(dot(e.arc.axis, made.axis)) < 1 - 1e-6) continue; const on = add(made.at, mul(made.axis, dot(sub(e.arc.centre, made.at), made.axis))); if (dist(on, e.arc.centre) > 10 * FIT) continue;
    e.arc = { centre: on, axis: mul(made.axis, Math.sign(dot(e.arc.axis, made.axis))), radius: made.kind === 'cylinder' ? made.radius : dist(e.a, on) };
  }
  for (const f of faces) if (f.seam !== undefined) {
    // An opening on the line where the wall closes leaves several pieces of it. The first and the last point count.
    const { at, axis } = f.made, s = raw[f.seam], high = p => dot(sub(p, at), axis), on = f.seams.flatMap(i => [raw[i].a, raw[i].b]).sort((p, q) => high(p) - high(q)); f.line = f.seams.length > 1 ? [on[0], on.at(-1)] : [s.a, s.b]; f.ends = f.line.map(p => turned(p, at, axis, half));
    // The other wall ends where its line meets the rims. A rim that is more than a full circle is cut there as well.
    f.ends.forEach((p, k) => { for (const [i] of f.loops.flat()) {
      const e = raw[i]; if (!e.arc || f.seams.includes(i) || Math.abs(dist(p, e.arc.centre) - e.arc.radius) >= wide || Math.abs(dot(sub(p, e.arc.centre), e.arc.axis)) >= wide) continue;
      // A place that is there already is the same one, also across a gap.
      const there = [...e.cuts, ...[e.a, e.b].map((q, n) => e.at[n] === undefined ? q : points[tip(q, e.at[n])])].find(q => dist(p, q) < wide); if (there) { f.ends[k] = there; continue; }
      const x = unit(sub(e.a, e.arc.centre)), t = angle(p, e.arc.centre, e.arc.axis, x), end = e.full ? TAU : angle(e.b, e.arc.centre, e.arc.axis, x); if (t > 1e-7 && t < end - 1e-7) e.cuts.push(p);
    } });
  }
  // The edges, each in as many pieces as it has cuts.
  let n = 0; const pieces = raw.map(e => {
    const x = e.arc && unit(sub(e.a, e.arc.centre)), way = [e.a, ...e.cuts.sort((p, q) => angle(p, e.arc.centre, e.arc.axis, x) - angle(q, e.arc.centre, e.arc.axis, x)), e.b].map((p, k, all) => tip(p, k ? k === all.length - 1 ? e.at[1] : undefined : e.at[0])); if (way.length === 2 && way[0] === way[1]) no('an edge that closes on itself');
    return way.slice(1).map((b, i) => { edges[++n] = [way[i], b, e.arc ?? e.curve]; return n; });
  });
  const whole = l => l.flatMap(([i, fwd]) => (fwd ? pieces[i] : [...pieces[i]].reverse()).map(id => [id, fwd])), from = ([i, fwd]) => edges[i][fwd ? 0 : 1], to = ([i, fwd]) => edges[i][fwd ? 1 : 0];
  // The uses of a wire one behind the other. Where two go on, the one that does not lead straight back is meant.
  const run = l => { const rest = [...l], out = [rest.shift()]; while (rest.length) { const end = to(out.at(-1)), go = rest.map((u, i) => i).filter(i => from(rest[i]) === end), k = go.find(i => rest[i][0] !== out.at(-1)[0]) ?? go[0]; if (k === undefined) { const gap = Math.min(...rest.map(u => dist(points[end], points[from(u)]))); no(gap < .05 ? `corners that are stated ${gap.toFixed(4)} mm apart, too far for one corner` : 'a wire that does not run through'); } out.push(...rest.splice(k, 1)); } if (to(out.at(-1)) !== from(out[0])) no('a wire that does not close'); return out; };
  const done = [], origin = [];
  for (const f of faces) {
    const loops = f.loops.map(l => run(whole(l))); if (f.seam === undefined) { done.push([f.made, loops]); origin.push(f.own); continue; }
    const { at, axis } = f.made, s = raw[f.seam], [p, q] = f.ends.map(corner), x = (w => unit(sub(w, mul(axis, dot(w, axis)))))(sub(dist(f.line[0], add(at, mul(axis, dot(sub(f.line[0], at), axis)))) > CLOSE ? f.line[0] : f.line[1], at)), mid = loops.find(l => l.some(([i]) => pieces[f.seam].includes(i))), lines = new Set(f.seams.flatMap(i => pieces[i]));
    edges[++n] = [p, q, s.arc && { centre: turned(s.arc.centre, at, axis, half), axis: sub(turned(add(s.arc.centre, s.arc.axis), at, axis, half), turned(s.arc.centre, at, axis, half)), radius: s.arc.radius }];
    const cut = n, i = mid.findIndex(u => from(u) === p), j = mid.findIndex(u => from(u) === q); if (i < 0 || j < 0) no('a wall whose rims do not go all the way round');
    const part = (a, b) => { const out = []; for (let k = a; k !== b; k = (k + 1) % mid.length) out.push(mid[k]); return out; }, halves = [[...part(i, j), [cut, false]], [...part(j, i), [cut, true]]];
    const side = id => { const [a, b, arc] = edges[id], m = arc ? middle(points[a], points[b], arc) : mul(add(points[a], points[b]), .5); return angle(m, at, axis, x) < half ? 0 : 1; }, // A whole ball has no rim. There the line where it closes tells: what runs down along it has the first half on its left.
      down = h => { const u = h.find(([id]) => id !== cut), up = dot(sub(points[to(u)], points[from(u)]), axis) > 0; return up === f.made.outside ? 1 : 0; }, bare = f.made.kind === 'sphere' && mid.every(([id]) => lines.has(id)),
      which = halves.map(h => bare ? down(h) : side(h.find(([id]) => edges[id][2] && id !== cut && !lines.has(id))?.[0] ?? no('a wall without a rim')));
    if (which[0] === which[1]) no('a wall whose halves are not told apart'); const sets = [[halves[which.indexOf(0)]], [halves[which.indexOf(1)]]];
    // An opening in the wall belongs to one half. One that reaches over the line between them would have to be cut.
    for (const l of loops) if (l !== mid) { const seen = new Set(l.map(([id]) => side(id))), all = l.map(u => angle(points[from(u)], at, axis, x)); if (seen.size > 1 || all.some(a => Math.abs(a - half) < 1e-7 || (a > half) !== !![...seen][0])) no('an opening that reaches over both halves of a wall'); sets[[...seen][0]].push(l); }
    for (const l of sets) { done.push([f.made, l]); origin.push(f.own); }
  }
  return { points, edges, faces: done, from: origin };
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
  if (kind === T.GeomAbs_Sphere) { const at = mid(0), up = sub(P(0, Math.PI / 2), at), axis = unit(up); return { kind: 'sphere', at, axis, radius: len(up), minor: 0, angle: 0, outside: direct(0, axis) !== back }; }
  return { kind: 'patch', ...patch(K, s, kind), outside: !back };
}
// A spline of degree 5 through places, slopes and bends of a curve at some parameters, twice smooth everywhere. So CATIA keeps such curves too. More places
// are taken until it follows the curve. `at` gives the place and its first two derivatives.
function spline(at, a, b, breaks, tol = 2e-6) {
  let knots = [...new Set([a, ...breaks.filter(x => x > a + 1e-9 * (b - a) && x < b - 1e-9 * (b - a)), b])].sort((p, q) => p - q); const memo = new Map(), get = t => { if (!memo.has(t)) memo.set(t, at(t)); return memo.get(t); };
  // The six poles of a piece as a curve of Bezier, and a place on it.
  const piece = (u, v) => { const h = v - u, [p, d, e] = get(u), [q, f, g] = get(v); return [p, add(p, mul(d, h / 5)), add(add(p, mul(d, 2 * h / 5)), mul(e, h * h / 20)), add(sub(q, mul(f, 2 * h / 5)), mul(g, h * h / 20)), sub(q, mul(f, h / 5)), q]; };
  const place = (c, x) => { let w = c; while (w.length > 1) w = w.slice(1).map((q, i) => add(mul(w[i], 1 - x), mul(q, x))); return w[0]; };
  for (let round = 0; ; round++) {
    const next = [a]; for (let i = 1; i < knots.length; i++) { const u = knots[i - 1], v = knots[i], c = piece(u, v); if ([.2, .4, .5, .6, .8].some(x => dist(place(c, x), at(u + (v - u) * x)[0]) > tol)) next.push((u + v) / 2); next.push(v); }
    if (next.length === knots.length) break; if (next.length > 600 || round > 12) no('a curve that no spline follows'); knots = next;
  }
  const n = knots.length, c = knots.slice(1).map((v, i) => piece(knots[i], v)), poles = [...c[0].slice(0, 3)];
  // Between two pieces three poles of each fall away for one: the third one of the old piece and of the new one stand, and the one between both follows from the knots.
  for (let i = 1; i < n - 1; i++) { const r = (knots[i - 1] - knots[i]) / (knots[i + 1] - knots[i]); poles.push(c[i - 1][3], add(mul(c[i][1], 1 - r), mul(c[i][2], r)), c[i][2]); }
  return { degree: 5, knots, many: knots.map((_, i) => i && i < n - 1 ? 3 : 6), poles: [...poles, ...c.at(-1).slice(3)] };
}
const vector = (K, v) => [v.X(), v.Y(), v.Z()], level = (K, curve, a, b) => { const c = K.oc.GeomAbs_Shape.GeomAbs_C2, n = curve.NbIntervals(c), out = new K.oc.NCollection_Array1_double(1, n + 1); curve.Intervals(out, c); return Array.from({ length: n + 1 }, (_, i) => out.Value(i + 1)); };
const along = (K, c) => t => { const p = new K.oc.gp_Pnt(), d = new K.oc.gp_Vec(), e = new K.oc.gp_Vec(); c.D2(t, p, d, e); return [K.xyz(p), vector(K, d), vector(K, e)]; };
export function bspline(K, edge) { const c = new K.oc.BRepAdaptor_Curve(edge); return spline(along(K, c), c.FirstParameter(), c.LastParameter(), level(K, c)); }
// The free surface under a face. A wall pulled or turned from a curve becomes one of its own.
function patch(K, s, kind) {
  const T = K.oc.GeomAbs_SurfaceType, u = [s.FirstUParameter(), s.LastUParameter()], v = [s.FirstVParameter(), s.LastVParameter()], P = (a, b) => K.xyz(s.EvalD0(a, b));
  if (kind === T.GeomAbs_BSplineSurface) {
    const b = s.BSpline().Copy(); if (b.IsUPeriodic()) b.SetUNotPeriodic(); if (b.IsVPeriodic()) b.SetVNotPeriodic(); const list = (n, get) => Array.from({ length: n }, (_, i) => get(i + 1)), nu = b.NbUPoles(), nv = b.NbVPoles();
    return { degree: [b.UDegree(), b.VDegree()], knots: [list(b.NbUKnots(), i => b.UKnot(i)), list(b.NbVKnots(), i => b.VKnot(i))], many: [list(b.NbUKnots(), i => b.UMultiplicity(i)), list(b.NbVKnots(), i => b.VMultiplicity(i))],
      poles: list(nu, i => list(nv, j => K.xyz(b.Pole(i, j)))), ...(b.IsURational() || b.IsVRational() ? { weights: list(nu, i => list(nv, j => b.Weight(i, j))) } : {}) };
  }
  const row = (way, a, b, all) => spline(t => way(t), a, b, all), step = (x, [a, b]) => Math.min(Math.max((b - a) * 1e-4, 1e-6), 1e-2);
  if (kind === T.GeomAbs_SurfaceOfExtrusion) {
    const c = s.BasisCurve(), g = row(along(K, c), u[0], u[1], level(K, c)), d = sub(P(u[0], v[0] + 1), P(u[0], v[0])), o = sub(P(u[0], v[0]), g.poles[0]); return { degree: [5, 1], knots: [g.knots, v], many: [g.many, [2, 2]], poles: g.poles.map(p => [add(p, o), add(p, add(o, mul(d, v[1] - v[0])))]) };
  }
  if (kind === T.GeomAbs_SurfaceOfRevolution) {
    // Turned by parts of less than a right angle, each an arc of degree 2 with a weight in its middle.
    const c = s.BasisCurve(), g = row(along(K, c), v[0], v[1], level(K, c)), w = P(u[0], v[0]), turn = s.AxeOfRevolution(), at = K.xyz(turn.Location()), z = K.xyz(turn.Direction()), n = Math.ceil((u[1] - u[0]) / (Math.PI / 2) - 1e-9), h = (u[1] - u[0]) / n, k = Math.cos(h / 2), poles = [], weights = [];
    if (dist(turned(g.poles[0], at, z, u[0]), w) > 1e-6) no('a turned surface that does not stand where its curve says');
    for (let i = 0; i <= 2 * n; i++) { const a = u[0] + i * h / 2, mid = i % 2; poles.push(g.poles.map(p => { const on = add(at, mul(z, dot(sub(p, at), z))), q = turned(p, at, z, a); return mid ? add(on, mul(sub(q, on), 1 / k)) : q; })); weights.push(g.poles.map(() => mid ? k : 1)); }
    return { degree: [2, 5], knots: [Array.from({ length: n + 1 }, (_, i) => u[0] + i * h), g.knots], many: [Array.from({ length: n + 1 }, (_, i) => i && i < n ? 2 : 3), g.many], poles, weights };
  }
  return no('a surface that is no plane, cylinder, cone, torus, sphere or spline');
}
// A free wall or a ball that closes on itself is cut by a plane beside its seam, and so is what lies around it. Both parts are joined again with the cut in the faces.
function divided(K, solid, every, from = K.faces(solid).map((_, i) => i)) {
  const oc = K.oc, T = oc.GeomAbs_SurfaceType, plain = [T.GeomAbs_Plane, T.GeomAbs_Cylinder, T.GeomAbs_Cone, T.GeomAbs_Torus, T.GeomAbs_Sphere];
  for (let round = 0; round < 12; round++) {
    const hit = K.faces(solid).map(f => { const s = new oc.BRepAdaptor_Surface(f, true), es = K.edges(f), free = e => { const c = new oc.BRepAdaptor_Curve(e), t = c.GetType(), L = oc.GeomAbs_CurveType; if (t === L.GeomAbs_Line || t === L.GeomAbs_Circle) return false; const a = c.FirstParameter(), b = c.LastParameter(); return bent(Array.from({ length: 9 }, (_, k) => K.xyz(c.Value(a + (b - a) * k / 8)))) === undefined; }; if (!every && plain.includes(s.GetType()) && !es.some(free)) return null; const ix = K.index(es), count = es.map(() => 0); for (const x = new oc.TopExp_Explorer(f, K.T.TopAbs_EDGE); x.More(); x.Next()) { const i = ix.of(x.Current()); if (i >= 0) count[i]++; } ix.free(); const i = count.findIndex(n => n > 1); return i < 0 ? null : [f, K.edgeInfo(es[i])]; }).find(Boolean);
    if (!hit) return { solid, from };
    const [f, e] = hit, [lo, hi] = K.box(f), c = mul(add(lo, hi), .5), way = unit(sub(e.p2, e.p1)), side = cross(way, sub(e.at, c)), n = unit(add(sub(e.at, sub(c, mul(way, dot(sub(c, e.at), way)))), mul(side, .03 * round))), far = K.reach(K.box(solid)), body = { shape: solid, names: K.faces(solid).map((_, i) => `${i}`) }, back = { shape: K.beyond(c, n, far), names: [] }; back.names = K.faces(back.shape).map(() => 'x');
    const u = K.combined('Fuse', K.combined('Cut', body, [back], 'x', { bare: true }), [K.combined('Common', body, [back], 'x', { bare: true })], 'x', { bare: true }), all = K.explore(u.shape, 'SOLID'); if (all.length !== 1) no('a wall that cannot be divided'); solid = all[0]; from = u.names.map(n => from[n] ?? -1);
  }
  return no('a wall that closes on itself in many places');
}
