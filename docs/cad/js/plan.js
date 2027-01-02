// From a finished design, or from any solid, to a plan for the CATPart writer: pads, pockets and holes with closed
// outlines on the three origin planes. Every plan is built again here and compared with the solid it came from.
import { add, sub, mul, dot, dist, cross, unit, PLANES, to3, to2, frameFor, arc3 } from './geom.js';
import { regions, chains, curve, nested, reversed, ovalAt, table } from './profile.js';
import { ties } from './ties.js';
import { formulated } from './formulas.js';
import { RESERVED, alone, frameOf, lies, planeOp } from './planes.js';
import { same as likewise } from './settle.js';
import { neutral } from './neutral.js';

const AXES = [['XY', 2], ['ZX', 1], ['YZ', 0]];
const clean = x => { const r = Math.round(x * 1e7) / 1e7; return Object.is(r, -0) ? 0 : r; };

// An outline with each of its points taken elsewhere.
const led = (pr, map) => pr.circle ? { circle: [...map(pr.circle.slice(0, 2)), pr.circle[2]] } : pr.ellipse ? { ellipse: pr.ellipse.map(map) } : { ...pr, points: pr.points.map(map), edges: pr.edges.map(e => e[0] === 'line' ? e : e[0] === 'arc' ? ['arc', ...map(e.slice(1))] : [e[0], ...e.slice(1).map(map)]) };
// The openings of an outline.
const within = (part, map) => part.holes.length ? { inner: part.holes.map(h => outline(h, map, null)) } : {};
// A loop of curves as an outline of the plan.
function outline(loop, map, sketch) {
  if (loop.length === 1 && loop[0].kind === 'circle') return { circle: [...map(loop[0].c).map(clean), clean(loop[0].r)] };
  const oval = c => [c.c, ovalAt(c, 0), ovalAt(c, Math.PI / 2)].map(map);
  if (loop.length === 1 && loop[0].kind === 'ellipse' && !loop[0].a) return { ellipse: oval(loop[0]) };
  if (loop.length === 1) throw new Error('a closed spline alone cannot be written to a CATPart yet');
  // The ends of an arc of an ellipse have to lie on it more closely than rounded numbers would.
  const tidy = loop.some(c => c.kind === 'ellipse') ? x => x : clean;
  return {
    points: loop.map(c => map(c.a).map(tidy)),
    edges: loop.map(c => c.kind === 'line' ? ['line'] : c.kind === 'spline' ? ['spline', ...c.pts.slice(1, -1).map(q => map(q).map(tidy))]
      : c.kind === 'ellipse' ? ['ellipse', map(ovalAt(c, c.a0 + c.sweep / 2)), ...oval(c)] : ['arc', ...map([c.c[0] + c.r * Math.cos(c.a0 + c.sweep / 2), c.c[1] + c.r * Math.sin(c.a0 + c.sweep / 2)]).map(tidy)]),
    ...kept(loop, sketch),
  };
}
// An open run of curves as a path: a point more than edges.
function track(run, map) {
  const all = run.length > 1 ? run : [run[0]], { points, edges } = outline([...all, { kind: 'line', a: all.at(-1).b, b: all[0].a }], map, null);
  return { points, edges: edges.slice(0, -1), open: true };
}
// The constraints of a sketch that the writer can take along, by the number of an edge.
function kept(loop, sketch) {
  if (!sketch?.constraints?.length) return {};
  const at = new Map(loop.map((c, i) => [c.id, i])), ent = new Map(sketch.entities.map(e => [e.id, e])), out = [], seen = new Set();
  const put = c => { const k = JSON.stringify(c); if (!seen.has(k)) { seen.add(k); out.push(c); } };
  const P = id => { const e = ent.get(id); return e && [e.x, e.y]; }, near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-5;
  const spot = id => { const e = ent.get(id); if (!e) return null; if (e.type === 'arc' && at.has(id)) return `c${at.get(id)}`; if (e.type !== 'point') return null; const arc = loop.findIndex(c => c.kind === 'arc' && near(c.c, P(id))); if (arc >= 0) return `c${arc}`; const i = loop.findIndex(c => near(c.a, P(id))); return i < 0 ? null : `p${i}`; };
  for (const c of sketch.constraints) {
    if (c.rim) continue;
    const [a, b] = c.refs, i = at.get(a);
    if ((c.type === 'horizontal' || c.type === 'vertical') && c.refs.length === 1 && i !== undefined) put([c.type, i]);
    else if (c.type === 'length' && i !== undefined) put(['length', i]);
    else if ((c.type === 'radius' || c.type === 'diameter') && i !== undefined && loop[i].kind === 'arc') put(['radius', i]);
    else if (['distance', 'distanceX', 'distanceY'].includes(c.type)) {
      const fix = [a, b].find(r => ['O', 'H', 'V'].includes(r)), other = fix === a ? b : a, e = ent.get(other); if (!fix || !e) continue;
      const axis = c.type === 'distanceX' ? 'V' : c.type === 'distanceY' ? 'H' : fix; if (axis === 'O') continue;
      const q = e.type === 'line' ? spot(e.p1) : spot(other), p = e.type === 'line' ? P(e.p1) : e.type === 'arc' ? P(e.c) : P(other);
      if (q && Math.abs(p[axis === 'H' ? 1 : 0]) > 1e-6) put(['distance', q, axis]);
    }
  }
  return out.length ? { constraints: out } : {};
}

// The origin plane a sketch is parallel to, and how its coordinates and distances read there.
function onto(frame) {
  for (const [name, i] of AXES) {
    const p = PLANES[name];
    if (Math.abs(Math.abs(frame.n[i]) - 1) < 1e-9) return { name, p, map: q => to2(p, to3(frame, ...q)), at: dot(frame.o, p.n), way: Math.sign(dot(frame.n, p.n)) };
  }
  return { name: 'frame', p: { ...frame }, map: q => q, at: 0, way: 1, frame: framed(frame) };
}
const framed = f => [f.o, f.h, f.v].map(v => v.map(x => { const r = Math.round(x * 1e12) / 1e12; return Object.is(r, -0) ? 0 : r; }));

function prisms(kind, name, regionsOf, where, a, b, sketch) {
  const lo = where.at + where.way * (where.way > 0 ? a : b), hi = where.at + where.way * (where.way > 0 ? b : a), out = [];
  const op = (k, loop) => ({ kind: k, name: out.length ? `${name}_${out.length + 1}` : name, plane: where.name, ...(where.frame ? { frame: where.frame } : {}), ...where.on, from: clean(lo), to: clean(hi), profile: outline(loop, where.map, sketch) });
  // Outlines within another stand in the same sketch. In a pocket they are islands that stay.
  for (const r of regionsOf) out.push({ ...op(kind, r.outer), ...(r.holes.length ? { inner: r.holes.map(h => outline(h, where.map, null)) } : {}) });
  return out;
}

// A hole. It starts on xy where that gives the same cut, else its sketch stands in a frame of its own.
function bore(name, at, d, h, size, box) {
  const { r, depth, head, thread, bottom, sunk, drilled, taper } = size, more = { ...(sunk ? { countersink: sunk } : {}), ...(drilled ? { counterdrill: drilled } : {}), ...(taper ? { taper } : {}), ...(thread ? { thread } : {}), ...(head ? { counterbore: head } : {}), ...(bottom ? { bottom } : {}) };
  const up = d[2] > 1 - 1e-9, along = Math.abs(d[2]) > 1 - 1e-9, simple = !Object.keys(more).length;
  const base = { kind: 'hole', name, diameter: clean(2 * r), depth: depth === null ? null : clean(depth), ...more };
  if ((along && simple && depth === null && box[0][2] > -1e-6) || (up && Math.abs(at[2]) < 1e-9)) return [{ ...base, x: clean(at[0]), y: clean(at[1]) }];
  const o = mul(d, dot(at, d)), v = cross(d, h), f = { o, h, v, n: d }, [x, y] = to2(f, at).map(clean);
  return [{ ...base, x, y, plane: 'frame', frame: framed(f) }];
}

// ------------------------------------------------------------ patterns
const REPEATED = ['pad', 'pocket', 'hole', 'shaft', 'groove'];
// To which side CATIA turns a partial pattern is known from public parts (H-199, TURN in tools/pattern224.py).
export const SHOWN = { turn: true };
// How far a direction leaves an axis of the origin at a distance.
const off = (d, i, far) => Math.hypot(...d.filter((_, k) => k !== i)) * Math.abs(far);
// One straight row along X or Y, with its sense and a positive step, and a second one beside it along Y or Z.
// An edge that only nearly runs there gives no row.
export function lineOf({ dirs, inside }) {
  if (inside) return null;                          // behind its first place it is read, and written as copies
  const long = dirs.filter(d => d.n > 1); if (!long.length) return null;
  const rows = long.map(({ d, n, s }) => { const i = [0, 1, 2].find(i => off(d, i, 1) < 1e-4 && off(d, i, n * s) < 1e-7); return i === undefined || Math.abs(s) < 1e-3 ? null : { i, sense: Math.sign(d[i] * s), n, step: clean(Math.abs(s)) }; });
  if (rows.includes(null)) return null;
  const [a, b] = rows.sort((p, q) => p.i - q.i); if (a.i > 1 || b?.i === a.i) return null;       // the same places, whichever comes first
  return { axis: 'XY'[a.i], sense: a.sense, count: a.n, step: a.step, ...(b ? { dir2: [0, 1, 2].map(k => k === b.i ? b.sense : 0), count2: b.n, step2: b.step } : {}) };
}
// A ring about an axis of the origin. A partial one has a step, to the right about that axis.
export function ringOf({ axis, step, turns, inside }) {
  const count = turns.length + 1, i = [0, 1, 2].find(i => off(axis.d, i, 1) < 1e-10);
  if (i === undefined || Math.hypot(...cross(axis.o, axis.d)) > 1e-9) return null;
  if (Math.abs(Math.abs(step * count) - 360) < 1e-9) return { axis: 'XYZ'[i], count };
  return !inside && SHOWN.turn && Math.abs(step) >= 1e-3 && Math.abs(step * (count - 1)) < 360 - 1e-9 ? { axis: 'XYZ'[i], count, step: clean(step * Math.sign(axis.d[i])) } : null;
}
// The copies in the order of CATIA: all features of one place, then the next place (H-196).
export const placeByPlace = (lists, moves, copy) => moves.flatMap((T, i) => lists.flatMap(list => copy(list, T, i)));
// The solids of a document: that of the PartBody, and those of bodies nothing has taken, in their order.
export function solids({ at, body, bodies }, order) {
  const { main, ...rest } = { ...bodies, [at]: body }, ids = Object.keys(rest).filter(i => rest[i]);
  return { main, others: (order ? order.filter(f => ids.includes(f.id)).map(f => f.id) : ids).map(i => rest[i].shape) };
}
const TAKES = { booladd: 'add', boolremove: 'remove', boolintersect: 'intersect' };

// Does an edge of plain data go from its start to its end along the normal of face b times that of face a? Faces are counted from 1.
function runs({ points, edges, faces }, e, a, b) {
  const [i, j, w] = edges[e], p = points[i], q = points[j]; if (w?.poles) throw new Error('a piece of an edge that is no line and no arc cannot be written yet');
  let at = mul(add(p, q), .5), along = sub(q, p); if (w) { const x = sub(p, w.centre), y = cross(w.axis, x), r = sub(q, w.centre), a = (Math.atan2(dot(r, y), dot(r, x)) + 2 * Math.PI) % (2 * Math.PI) / 2; at = add(w.centre, add(mul(x, Math.cos(a)), mul(y, Math.sin(a)))); along = cross(w.axis, sub(at, w.centre)); }
  const out = k => {
    const [s] = faces[k - 1]; if (s.kind === 'patch') throw new Error('a piece of an edge beside a free surface cannot be written yet'); if (s.kind === 'plane') return unit(s.axis);
    const v = sub(at, s.at), flat = unit(sub(v, mul(s.axis, dot(v, s.axis)))), n = s.kind === 'sphere' ? unit(v) : s.kind === 'torus' ? unit(sub(v, mul(flat, s.radius))) : sub(mul(flat, Math.cos(s.angle)), mul(s.axis, Math.sin(s.angle))); return mul(n, s.outside ? 1 : -1);
  }, size = dot(cross(out(b), out(a)), unit(along)); if (Math.abs(size) < 1e-6) throw new Error('an edge where the faces of an imported solid meet smoothly is not told from another'); return size > 0;
}
// An imported solid as plain data, its pieces one behind the other. `from` says which face of the shape each of its faces is.
function plainly(K, shape) {
  const all = K.faces(shape), ix = K.index(all), out = { points: {}, edges: {}, faces: [], from: [] }; let p = 0, e = 0;
  for (const s of K.explore(shape, 'SOLID')) {
    const d = neutral(K, s), own = K.faces(s).map(f => ix.of(f)), [a, b] = [p, e]; p = a + Math.max(...Object.keys(d.points).map(Number)); e = b + Math.max(...Object.keys(d.edges).map(Number));
    for (const [k, v] of Object.entries(d.points)) out.points[a + +k] = v; for (const [k, [i, j, w]] of Object.entries(d.edges)) out.edges[b + +k] = [a + i, a + j, w];
    for (const [s, loops] of d.faces) out.faces.push([s, loops.map(l => l.map(([i, way]) => [b + i, way]))]); out.from.push(...d.from.map(i => own[i] ?? -1));
  }
  ix.free(); if (!out.faces.length) throw new Error('the imported solid does not read'); return out;
}
// The features of the design, one by one. Throws with the name of the first that has no counterpart.
// follow: sketches stay on the planes and flat faces they were drawn on. Without it each stands by its place alone.
// limits: a pad, pocket or hole that ends at geometry says so. Without it each has the length it has now.
export function fromFeatures(K, doc, built, follow = true, limits = follow) {
  doc = K.spelled(doc, built);
  const given = new Map();                           // the imported solids as they are written
  const { state, scope } = built, rows = {}, left = [], asleep = [], taken = new Set(), held = { main: [] }, lives = {}, how = {}, every = [];
  // With several bodies no hole counts on where the part begins: each gets a frame of its own.
  const box = doc.features.some(f => f.type === 'body' && !f.suppressed) ? [[0, 0, -Infinity]] : K.box(state.body.shape);
  // What was typed for a dimension of an operation, where that is more than a number. `is` is what the part will hold there: only
  // where both agree the text says the same there.
  const said = [], say = (op, dimension, text, kind, is) => { if (typeof text === 'string' && is !== undefined && is !== null && Math.abs(V(text) - is) < 1e-6) said.push({ op, dimension, text, kind }); };
  let home = 'main', sleeps = false;                  // behind a body that is switched off
  const planes = new Map(), stands = new Map(), by = () => new Map(every.map(o => [o.name, o])), final = Object.values({ ...state.bodies, [state.at]: state.body }).flatMap(b => b?.names || []);
  // Where a sketch stands, settled when it is first used: what follows may change a face.
  const stand = id => {
    if (stands.has(id)) return stands.get(id);
    const { frame } = state.sketches[id], s = doc.features.find(g => g.id === id).support, all = by(); let where = onto(frame);
    try {
      const to = !follow ? null : planes.has(s) ? { plane: planes.get(s) } : s?.k === 'face' ? { plane: 'face', on: face(s.f) } : null;
      if (to?.on) { alone(to.on, all); if (final.filter(n => n === s.f).length !== 1) throw new Error('the face was divided'); }
      const g = to && frameOf(to, all);
      if (g && dist(g.n, frame.n) < 1e-9 && Math.abs(dot(sub(frame.o, g.o), g.n)) < 1e-6) where = { name: to.plane, p: g, map: q => to2(g, to3(frame, ...q)), at: 0, way: 1, on: to.on ? { on: to.on } : {}, led: true, turned: dot(g.h, frame.h) < 1 - 1e-9 };
    } catch { /* it keeps its place without following */ }
    stands.set(id, where); return where;
  };
  const turns = new Map();                            // how the outline of a shaft was laid beside its axis
  // What a face without a name for the writer is, by the feature that made it.
  const unnamed = name => { const f = doc.features.find(g => g.id === /^[^:@]+/.exec(name || '')?.[0]); return !f ? 'nameless' : name.includes('@') ? `a copy of a face of a ${f.type}` : `made by a ${f.type}`; };
  // A face by its name here as the writer names it: the start, the end or a side of a pad or pocket, or a side of a shaft.
  // `edge`: it is asked for beside an edge. There faces of shafts, grooves and holes have names too. Nothing shows a sketch or a limit at one.
  const face = (name, edge) => {
    const m = /^([^:@]+):(start|end|side:(.+))$/.exec(name || ''), f = m && doc.features.find(g => g.id === m[1]), made = m && rows[m[1]];
    // The new face of a round or a chamfer goes by the two faces it lies between.
    const blend = edge && /^([^:@]+):\((.+)\)$/.exec(name || ''), by = blend && rows[blend[1]];
    if (by?.length === 1 && ['fillet', 'chamfer'].includes(by[0].kind)) {
      if (lives[blend[1]] !== home) throw new Error('one of its faces is made by a round or a chamfer of another body');
      let deep = 0; const cut = [...blend[2]].findIndex(c => { deep += (c === '(') - (c === ')'); return c === '|' && !deep; }); if (cut < 0) throw new Error('one of its faces is made by a round of a corner, and has no name that the writer knows');
      return { feature: by[0].name, between: [blend[2].slice(0, cut), blend[2].slice(cut + 1)].map(n => face(n, true)) };
    }
    const bore = edge && /^([^:@]+):(wall|head|sink|seat|bottom):(\d+)$/.exec(name || ''), at = bore && rows[bore[1]]?.[bore[3] - 1];
    if (at?.kind === 'hole') { if (lives[bore[1]] !== home && how[lives[bore[1]]] !== 'add') throw new Error('one of its faces comes from a body that was taken away'); return { feature: at.name, face: bore[2] }; }
    if (f?.thin) throw new Error('one of its faces belongs to a thin wall, and no record shows its name');
    if (f?.type === 'solid' || doc.features.find(g => g.id === /^([^:@]+):\d+$/.exec(name || '')?.[1])?.type === 'solid') return stored(name)[0];
    if (!made || f.type !== 'pad' && f.type !== 'pocket' && (!edge || f.type !== 'shaft' && f.type !== 'groove' || !m[3])) throw new Error(`one of its faces is ${unnamed(name)}, and has no name that the writer knows`);
    if (lives[m[1]] !== home && how[lives[m[1]]] !== 'add') throw new Error('one of its faces comes from a body that was taken away');
    const where = f.type === 'shaft' || f.type === 'groove' ? { map: turns.get(m[1]), way: 1 } : stand(f.sketch);
    if (!m[3]) { if (made.length !== 1) throw new Error('one of its faces belongs to several outlines'); return { feature: made[0].name, face: (m[2] === 'end') === (where.way > 0) ? 'end' : 'start' }; }
    const e = state.sketches[f.sketch].sketch.entities.find(q => q.id === m[3]), P = id => { const q = state.sketches[f.sketch].sketch.entities.find(q => q.id === id); return where.map([q.x, q.y]).map(clean); }, near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-5;
    if (!e) throw new Error('one of its faces is no side of an outline');
    for (const op of made.flatMap(o => [o, ...(o.inner || []).map(profile => ({ name: o.name, profile }))])) {
      if (e.type === 'circle' || e.type === 'ellipse' && !e.p1) { const c = op.profile.circle || op.profile.ellipse?.[0]; if (c && near(c, P(e.c)) && (!op.profile.circle || Math.abs(c[2] - e.r) < 1e-5)) return { feature: op.name, face: 'side', ...(op.profile.ellipse ? { ellipse: op.profile.ellipse[0] } : made.some(o => o.inner) ? { circle: op.profile.circle } : {}) }; continue; }
      const a = P(e.pts ? e.pts[0] : e.p1), b = P(e.pts ? e.pts.at(-1) : e.p2), pts = op.profile.points || [];
      if (pts.some((p, i) => { const q = pts[(i + 1) % pts.length]; return near(p, a) && near(q, b) || near(p, b) && near(q, a); })) return { feature: op.name, face: 'side', at: [a, b] };
    }
    throw new Error('one of its faces is no side of an outline');
  };
  // A face of an imported solid goes by its number in the plain data. A wall that closes on itself is two there, so it has two.
  const stored = name => {
    const [, id, own] = /^([^:@]+):(\d+)$/.exec(name), f = doc.features.find(g => g.id === id), op = given.get(id); if (!op) throw new Error('one of its faces belongs to a solid that is not written');
    if (lives[id] !== home && how[lives[id]] !== 'add') throw new Error('one of its faces comes from a body that was taken away');
    const i = f.faces ? f.faces.indexOf(Number(own)) : Number(own), tags = op.of.flatMap((k, n) => k === i ? [n + 1] : []); if (!tags.length) throw new Error('one of its faces has no number in the imported solid');
    return tags.map(tag => ({ feature: op.name, face: 'stored', tag }));
  };
  const halves = ref => { if (ref.face !== 'stored') return [ref]; const op = every.find(o => o.name === ref.feature), i = op.of[ref.tag - 1]; return op.of.flatMap((k, n) => k === i ? [{ ...ref, tag: n + 1 }] : []); };
  // An edge beside such a wall is two as well: each half of the wall with the other face, where they meet. Where two faces of the solid still share several
  // edges, the faces at the begin and the end say which one is meant. It runs along the
  // normal of the second face times that of the first (H-190). `at` says it by the faces here.
  const parted = ([a, b], at) => {
    const all = halves(a).flatMap(p => halves(b).map(q => [p, q])); if (a.face !== 'stored' || b.face !== 'stored' || a.feature !== b.feature) { if (all.length > 1) throw new Error('an edge between a wall that is two in the file and another feature'); return [[all[0], at]]; }
    const op = every.find(o => o.name === a.feature), { faces, edges: lines } = op.solid, same = t => t.face === 'stored' && t.feature === a.feature, around = (v, p, q) => faces.flatMap(([, loops], i) => i + 1 !== p.tag && i + 1 !== q.tag && loops.flat().some(([e]) => lines[e][0] === v || lines[e][1] === v) ? [i + 1] : []), out = [];
    for (const [p, q] of all) {
      const ring = new Set(faces[q.tag - 1][1].flat().map(([e]) => e)), both = faces[p.tag - 1][1].flat().filter(([e]) => ring.has(e)).map(([e]) => e), tell = !at && both.length === 1 ? null : both.map(e => [0, 1].map(k => around(lines[e][runs(op.solid, e, p.tag, q.tag) ? k : 1 - k], p, q)));
      if (!tell) { out.push([[p, q], null]); continue; }
      // Those that end at the faces `at` names, each of which can be two here.
      for (const ends of tell.filter(ends => !at || ends.every((n, k) => at[k].every(t => !same(t) || halves(t).some(h => n.includes(h.tag)))))) {
        if (both.length === 1) { out.push([[p, q], null]); continue; }
        const told = [...ends[0], null].flatMap(x => [...ends[1], null].map(y => [x, y])).filter(w => w.some(Boolean) && tell.filter(o => w.every((n, k) => !n || o[k].includes(n))).length === 1).sort((v, w) => w.filter(Boolean).length - v.filter(Boolean).length)[0];
        if (!told) throw new Error('an edge that the faces of an imported solid do not tell from another'); out.push([[p, q], told.map(n => n ? [{ feature: a.feature, face: 'stored', tag: n }] : [])]);
      }
    }
    if (!out.length || at && out.length > 1 && all.length === 1) throw new Error('an edge that the faces of an imported solid do not tell from another'); return out;
  };
  // Up to the next face is a limit of its own, whatever shape that face has.
  const open = f => limits && !f.symmetric && f.limit1?.mode === 'next' && (f.limit2?.mode || 'dim') === 'dim';
  // Where a pad or pocket ends. What the writer does not know stays the length it has.
  const ending = (op, f, seen, where) => {
    const sign = f.type === 'pad' ? 1 : -1, first = (f.reverse ? -sign : sign) * where.way > 0 ? 'to' : 'from', other = first === 'to' ? 'from' : 'to', kind = l => l?.mode || 'dim', far = k => { op[k] = k === 'to' ? 1e4 : -1e4; };
    if (f.symmetric || seen.shaped && !open(f)) return;
    for (const [k, l] of [[first, f.limit1], [other, f.limit2]]) {
      if (kind(l) === 'last' && f.type === 'pocket') { far(k); op.through = true; }
      else if (kind(l) === 'next' && k === first) { far(k); op.next = k; }
      else if (kind(l) === 'plane' && !V(l.value ?? 0)) {
        let to = null; try { to = l.ref?.k === 'face' ? { face: face(l.ref.f) } : f.type === 'pad' && k === 'to' ? planes.has(l.ref) ? { plane: planes.get(l.ref) } : PLANES[l.ref] ? { plane: l.ref } : null : null; } catch { /* it has no name here */ }
        if (to) op.upto = { ...op.upto, [k]: to };
      }
    }
  };
  // A face that was picked whole stays one, where its name is known. Else each edge around it is named.
  const rounded = seen => { const w = seen.wholes; if (w.faces.length) try { if (w.faces.every(Boolean)) { const all = [...new Set(w.faces)].map(n => { const t = whole(seen.shared)(n); if (halves(t).length > 1) throw 0; return [t]; }), { kept: _, ...rest } = edges(w.pairs, seen.shared, w.pieces); return { ...rest, edges: [...all, ...rest.edges], ...(rest.pieces ? { pieces: [...all.map(() => null), ...rest.pieces] } : {}) }; } } catch { /* edge by edge */ } const { kept: _, ...all } = edges(seen.pairs, seen.shared, seen.pieces); return all; };
  // A face that several features share has the names of all of them. One that no record shows is left out, as long as another one stands.
  const whole = shared => name => { const all = []; let why = null; for (const n of [name, ...(shared?.[name] || [])]) try { all.push(face(n, true)); } catch (e) { why ??= e; } if (!all.length) throw why; const [first, ...also] = all.filter((a, i) => all.findIndex(b => JSON.stringify(a) === JSON.stringify(b)) === i); return also.length ? { ...first, also } : first; };
  // The edges by their faces, which of those given they were (`kept`), and for one that its faces do not tell from another the faces at its ends (`pieces`).
  const edges = (pairs, shared, pieces) => {
    const seen = new Set(), out = { edges: [], kept: [] }, ends = []; let why = null;
    pairs.forEach((pair, i) => {
      const piece = pair ? null : pieces?.[i], p = pair || piece?.f; if (!p) throw new Error('an edge that its two faces do not tell from another');
      const at = piece && piece.ways.map(way => { try { return way.map(t => t ? [whole({ [t[0]]: t.slice(1) })(t[0])] : []); } catch (e) { why ??= e; return null; } }).find(Boolean); if (piece && !at) throw why;
      const k = p.join('|') + (at ? JSON.stringify(at) : ''); if (seen.has(k)) return; seen.add(k); for (const [e, end] of parted(p.map(whole(shared)), at || null)) { out.edges.push(e); out.kept.push(i); ends.push(end); }
    });
    return ends.some(Boolean) ? { ...out, pieces: ends } : out;
  };
  const origin = p => AXES.find(([q, i]) => Math.abs(Math.abs(p.n[i]) - 1) < 1e-9 && Math.abs(dot(p.o, PLANES[q].n)) < 1e-9)?.[0];
  const V = x => typeof x === 'number' ? x : K.value(x, scope);
  const shifted = (list, T, tag) => list.map(op => {
    if (!op.profile && op.kind !== 'hole') throw new Error('a pattern of a pattern cannot be written yet');
    // The frame moves along. A mirrored one is made right-handed again by turning its vertical direction.
    const p = frameOf(op, by());
    const o = T(p.o), turn = w => sub(T(add(p.o, w)), o), h = turn(p.h), n = turn(p.n), v = cross(n, h), there = { o, h, v, n };
    const pr = op.kind === 'hole' ? null : op.profile, at = q => T(to3(p, ...q)), name = `${op.name}_${tag}`, bare = ({ constraints, ...rest }) => rest;
    if (op.kind === 'hole') {
      const { thread, counterbore: head, bottom, countersink: sunk, counterdrill: drilled, taper } = op, [made] = bore(name, at([op.x, op.y]), op.down ? mul(n, -1) : n, h, { r: op.diameter / 2, depth: op.depth, head, thread, bottom, sunk, drilled, taper }, box);
      return made;
    }
    if (op.axis) {
      // A turned feature keeps its outline and its axis, in a frame of its own. Mirrored, a turn about H goes the other way round.
      const m = q => to2(there, at(q)).map(clean), flip = op.axis === 'H' && dot(v, turn(p.v)) < 0;
      const { ties: _t, aids: _a, ...kept } = op;
      return { ...kept, name, plane: 'frame', frame: framed(there), angles: flip ? [...op.angles].reverse() : op.angles,
        profile: bare(led(pr, m)) };
    }
    const where = onto(there), m = q => where.map(to2(there, at(q))).map(clean), ends = [op.from, op.to].map(z => where.at + where.way * z);
    const profile = pr.circle || pr.ellipse ? led(pr, m) : { ...bare(led(pr, m)), ...(pr.constraints && m([1, 0])[0] - m([0, 0])[0] > 1 - 1e-6 && m([0, 1])[1] - m([0, 0])[1] > 1 - 1e-6 ? { constraints: pr.constraints } : {}) };
    const { frame: _f, on: _o, inner, ties: _t, aids: _a, ...rest } = op;
    return { ...rest, name, plane: where.name, ...(where.frame ? { frame: where.frame } : {}), from: clean(Math.min(...ends)), to: clean(Math.max(...ends)), profile, ...(inner ? { inner: inner.map(q => led(q, m)) } : {}) };
  });
  // A pattern stays one where the writer knows its direction. Several features get one each, which is what most public parts of R21
  // hold: a list with copies stands in 7 designs of it, a pattern of one feature in 205 of all releases (H-196). Only where a pad and a
  // pocket meet does it matter that CATIA makes all of one place first. Then the copies are written.
  const lone = id => { const r = rows[id]; return r?.length === 1 && !r[0].off && held[home].includes(r[0]) && REPEATED.includes(r[0].kind); };
  const patterns = (f, seen) => {
    const p = !f.features.every(lone) ? null : f.type === 'rectpattern' ? lineOf(seen) : f.type === 'circpattern' ? ringOf(seen) : null; if (!p || f.features.length > 1 && K.apart(doc.features, doc.parameters, f)) return null;
    return f.features.map((id, i) => ({ kind: f.type, name: i ? `${f.name}_${i + 1}` : f.name, ...(!i && held[home].at(-1) === rows[id][0] ? {} : { features: [rows[id][0].name] }), ...p, ...(f.specs ? { anew: true } : {}) }));
  };
  for (const f of doc.features) {
    if (f.type in TAKES) home = held[f.into] ? f.into : 'main';
    if (f.type === 'sketch') continue;
    if (f.type === 'plane') {
      const op = follow && !built.errors[f.id] ? planeOp(f, planes, V) : null; if (!op || !lies(op, by())) continue;
      let n = op.name, k = 2; while (taken.has(n) || RESERVED.has(n)) n = `${op.name}_${k++}`;
      op.name = n; taken.add(n); planes.set(f.id, n); every.push(op); say(op, 'offset', f.offset, 'LENGTH', op.offset); continue;
    }
    let seen = state.seen[f.id]; const off = !!f.suppressed; if (f.type === 'body') sleeps = off;
    if (off) {
      // What is switched off was not built. It is built once by itself to see what it would be, and goes along as it is.
      const k = doc.features.indexOf(f), alone = !sleeps && held[home].length && !(f.type in TAKES) && f.type !== 'body' ? new K.constructor(K.oc).build({ features: [...doc.features.slice(0, k), { ...f, suppressed: undefined }], parameters: doc.parameters || [] }) : null;
      seen = alone && !alone.errors[f.id] ? alone.state.seen[f.id] : null; if (!seen) { asleep.push(f.name); continue; }
    }
    try {
      if (built.errors[f.id]) throw new Error('it was not built');
      if (f.thin && f.type !== 'pad' && f.type !== 'pocket') throw new Error('a thin wall along a turn or a path cannot be written to a CATPart yet');
      let made;
      // The work goes on in a body that is there already.
      if (f.type === 'body' && f.body) { home = f.body; continue; }
      if (f.type === 'body') { held[home = f.id] = []; made = [{ kind: 'body', name: f.name }]; }
      else if (f.type in TAKES) {
        if (f.into && !held[f.into]?.length) throw new Error(`${f.name}: a further body that starts with a body cannot be written yet`);
        how[f.body] = TAKES[f.type]; made = [{ kind: how[f.body], name: f.name, body: rows[f.body][0].name, ...(f.into && rows[f.into] ? { into: rows[f.into][0].name } : {}) }];
      } else if (f.type === 'pad' || f.type === 'pocket') {
        const sk = state.sketches[f.sketch];
        let [a, b] = seen.range; if (seen.shaped && !open(f)) throw new Error('a limit that is not flat cannot be written yet');
        made = prisms(f.type, f.name, regions(sk.sketch, sk.name), stand(f.sketch), a, b, stand(f.sketch).turned ? null : sk.sketch);
        regions(sk.sketch, sk.name).forEach((r, i) => Object.assign(made[i], ties(sk.sketch, [r.outer, ...r.holes], stand(f.sketch).map, V, (n, ...t) => say(made[i], `tie${n}`, ...t))));
        // As long to both sides of its sketch: one length, and the other follows it.
        if (limits) for (const op of made) ending(op, f, seen, stand(f.sketch));
        if (f.outside) { if (made.length !== 1) throw new Error('what lies outside several outlines cannot be written as one pocket'); made[0].outside = true; }
        if (f.thin) { if (made.length !== 1 || made[0].inner || f.outside) throw new Error('a thin wall is written along one outline'); if (made[0].next || made[0].upto || seen.shaped) throw new Error('a thin wall is written between two lengths'); made[0].thin = [clean(V(f.thin1 ?? 1)), clean(V(f.thin2 ?? 0))]; }
        if (f.symmetric) for (const op of made) if (Math.abs(op.from + op.to) < 1e-9) op.mirrored = true;
        const sense = f.type === 'pad' ? 1 : -1, ahead = (f.reverse ? -sense : sense) * stand(f.sketch).way > 0, typed = l => (l?.mode || 'dim') === 'dim' ? l?.value : null;
        for (const op of made) {
          const at = { to: op.to, from: -op.from }; if (f.symmetric) say(op, 'to', typed(f.limit1), 'LENGTH', op.to); else for (const [k, l] of [[ahead ? 'to' : 'from', f.limit1], [ahead ? 'from' : 'to', f.limit2]]) say(op, k, typed(l), 'LENGTH', at[k]);
          if (op.thin) [f.thin1, f.thin2].forEach((t, i) => say(op, `thin${i}`, t, 'LENGTH', op.thin[i]));
        }
      } else if (f.type === 'hole') {
        const type = f.holeType || 'simple', last = f.limit?.mode === 'last' || !!seen.alone, next = f.limit?.mode === 'next';
        if (seen.shaped) throw new Error('a hole up to next that ends on no flat face cannot be written yet');
        if (type === 'tapered' && last) throw new Error('a tapered hole has its diameter at the bottom, so it is written with a depth');
        const size = { r: V(f.diameter) / 2, depth: last ? null : seen.depth, head: type === 'counterbored' ? [clean(V(f.headDiameter)), clean(V(f.headDepth))] : null, bottom: f.bottom === 'v' && !last && !next ? clean(V(f.bottomAngle ?? 120)) : null,
          sunk: type === 'countersunk' ? [clean(V(f.headDepth)), clean(V(f.headAngle))] : null,
          drilled: type === 'counterdrilled' ? [f.headDiameter, f.headDepth, f.headAngle].map(x => clean(V(x))) : null, taper: type === 'tapered' ? clean(V(f.headAngle)) : null,
          thread: f.thread ? { diameter: Number(String(f.thread.designation).replace(/^M/, '')), pitch: V(f.thread.pitch), depth: V(f.thread.depth), ...(f.thread.left ? { left: true } : {}) } : null };
        made = seen.at.flatMap((p, i) => bore(i ? `${f.name}_${i + 1}` : f.name, p, seen.d, sk2(state, f).h, size, box)).map((op, i) => {
          // A plain through hole from a face is the same seen from xy, and stays there.
          const w = stand(f.sketch), down = w.led && dot(seen.d, w.p.n) < 0; if (!w.led || w.on.on && (!op.plane || !down)) return op;
          const { frame: _f, ...rest } = op, [x, y] = to2(w.p, seen.at[i]).map(clean); return { ...rest, x, y, plane: w.name, ...w.on, ...(down ? { down } : {}) };
        });
        // A point that no dimension holds stays free in the file as well.
        const on = doc.features.find(g => g.id === f.sketch)?.constraints || []; for (const op of made) if (!on.some(c => /^distance|^coincident|^fix|^midpoint|^symmetric|^concentric/.test(c.type))) op.free = true;
        if (next && limits) for (const op of made) Object.assign(op, { depth: null, next: true });
      } else if (f.type === 'shaft' || f.type === 'groove') {
        // The writer turns about an axis of the sketch, so the sketch gets a frame with its V axis on the axis.
        const sk = state.sketches[f.sketch], x = seen.axis, o = add(x.o, mul(x.d, dot(sub(sk.frame.o, x.o), x.d))), own = { o, h: cross(x.d, sk.frame.n), v: x.d, n: sk.frame.n }, parts = regions(sk.sketch, sk.name);
        if (parts.length !== 1) throw new Error('only one outline can be turned');
        let where = onto(own), axis = 'V';
        if (where.name !== 'frame') { const m = where.map([0, 0]), q = where.map([0, 1]); if (where.at || Math.hypot(...m) > 1e-9) where = { name: 'frame', map: p => p, frame: framed(own) }; else axis = Math.abs(q[1]) > 0.5 ? 'V' : 'H'; }
        const turnedTies = []; let turn = q => where.map(to2(own, to3(sk.frame, ...q))), angles = seen.angles;
        const w = stand(f.sketch), p = w.led && to2(w.p, x.o), e = w.led && [dot(x.d, w.p.h), dot(x.d, w.p.v)];
        if (w.led && Math.abs(p[0] * e[1] - p[1] * e[0]) < 1e-9 && e.some(c => Math.abs(Math.abs(c) - 1) < 1e-12)) { where = w; turn = w.map; axis = Math.abs(e[1]) > 0.5 ? 'V' : 'H'; if (e[0] + e[1] < 0) angles = [...angles].reverse(); }
        made = [{ kind: f.type, name: f.name, plane: where.name, ...(where.frame ? { frame: where.frame } : {}), ...where.on, profile: outline(parts[0].outer, turn, null), ...within(parts[0], turn), axis, angles: angles.map(clean), ...ties(sk.sketch, [parts[0].outer], turn, V, (n, ...t) => turnedTies.push([`tie${n}`, ...t])) }];
        turns.set(f.id, turn); for (const t of turnedTies) say(made[0], ...t); [f.angle1, f.angle2].forEach((t, i) => say(made[0], `angle${i}`, t, 'ANGLE', made[0].angles[i]));
      } else if (f.type === 'rib' || f.type === 'slot') {
        // An outline and the one curve of a second sketch, each in its own plane.
        if (!f.path) throw new Error('a path that is no sketch cannot be written to a CATPart yet');
        const sk = state.sketches[f.sketch], way = state.sketches[f.path], parts = regions(sk.sketch, sk.name), { loops, open } = chains(way.sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, table(way.sketch))).filter(Boolean)), run = loops[0] || open[0];
        if (loops.length + open.length !== 1) throw new Error('the path is not one connected curve');
        if (parts.length !== 1) throw new Error('only one outline can be carried along a path');
        // A level sketch above its plane keeps its height in a frame of its own.
        const home = stand(f.sketch), lie = (w, frame) => w.at ? { at: { plane: 'frame', frame: framed(frame) }, map: q => q } : { at: { plane: w.name, ...(w.frame ? { frame: w.frame } : {}), ...w.on }, map: w.map };
        const a = lie(home, sk.frame), b = lie(onto(way.frame), way.frame), { constraints: _c, ...path } = loops.length ? outline(run, b.map, null) : track(run, b.map);
        made = [{ kind: f.type, name: f.name, ...a.at, profile: outline(parts[0].outer, a.map, null), ...within(parts[0], a.map), path: { ...b.at, ...path } }];
      } else if (f.type === 'chamfer' && (seen.skew || Math.abs(seen.lengths[0] - seen.lengths[1]) >= 1e-9)) {
        // Each edge says on which of its two faces the first length lies. An edge that is named twice says it once.
        const [one, two] = seen.laid, { kept, ...list } = edges(seen.pairs, seen.shared, seen.pieces), first = kept.map(i => seen.firsts[i]);
        made = [{ kind: 'chamfer', name: f.name, length: clean(one), ...(f.mode === 'lengths' ? { length2: clean(two) } : { angle: clean(Math.atan2(two, one) * 180 / Math.PI) }), ...list, first }];
      } else if (f.type === 'fillet' || f.type === 'chamfer') {
        if (f.variable) throw new Error('a fillet with two radii cannot be written yet');
        made = [{ kind: f.type, name: f.name, ...(f.type === 'fillet' ? { radius: clean(V(f.radius)) } : { length: clean(seen.lengths[0]) }), ...rounded(seen) }];
      } else if ((f.type === 'mirror') && !f.features?.length && (origin(seen.plane) || planes.has(f.plane))) {
        made = [{ kind: 'mirror', name: f.name, plane: origin(seen.plane) || planes.get(f.plane) }];
      } else if (f.type === 'thread') {
        try { const t = seen.thread; if (t.left) throw new Error('left-hand'); const [wall, cap] = seen.names.map(face); made = [{ kind: 'thread', name: f.name, face: wall, limit: cap, diameter: t.nominal, pitch: clean(t.pitch), depth: clean(t.depth) }]; }
        catch { left.push(f.name); continue; }
      } else if (f.type === 'shell') {
        made = [{ kind: 'shell', name: f.name, inside: clean(V(f.thickness)), outside: clean(V(f.outside ?? 0)), faces: seen.names.flatMap(n => halves(face(n))) }];
      } else if (f.type === 'rectpattern' || f.type === 'circpattern' || f.type === 'userpattern' || (f.type === 'mirror' && f.features?.length)) {
        if (!f.features?.length) {
          const p = f.type === 'rectpattern' ? lineOf(seen) : f.type === 'circpattern' ? ringOf(seen) : null; if (!p) throw new Error('a pattern of the whole body cannot be written in this direction yet');
          made = [{ kind: f.type, name: f.name, features: [], ...p }];
        } else {
        const moves = f.type === 'rectpattern' || f.type === 'userpattern' ? seen.shifts.map(s => p => add(p, s))
          : f.type === 'circpattern' ? seen.turns.map(a => turn(seen.axis, a)) : [p => sub(p, mul(seen.plane.n, 2 * dot(sub(p, seen.plane.o), seen.plane.n)))];
        // A later feature can repeat the copies, so they are kept too where the file gets a pattern.
        rows[f.id] = placeByPlace(K.spread(f.features, state).map(id => rows[id] || []), moves, (list, T, i) => shifted(list, T, i + 2));
        made = patterns(f, seen) || rows[f.id]; }
        for (const op of made) if (op.kind === 'rectpattern' && !op.dir2) { say(op, 'step', f.step1, 'LENGTH', op.step); say(op, 'count', f.count1, 'Integer', op.count); }
          else if (op.kind === 'circpattern') { say(op, 'count', f.count, 'Integer', op.count); if (op.step !== undefined) say(op, 'step', f.angle, 'ANGLE', op.step); else if (typeof f.count === 'string') say(op, 'step', `360/(${f.count})`, 'ANGLE', 360 / op.count); }
      } else if (f.type === 'solid') {
        const shape = K.oc.BRepToolsWrapper.Read(f.brep), to = f.operation || 'add', { from, ...data } = plainly(K, shape), { volume, area, cog } = K.props(shape, true), op = { kind: 'solid', name: f.name, solid: { ...data, volume, area, centre: cog } };
        // What builds it here again, and which face here each of its faces is. Both stay here.
        Object.defineProperties(op, { brep: { value: f.brep }, of: { value: from } }); given.set(f.id, op); made = [op];
        // In CATIA it stands first in its body. Behind other features it gets a body of its own, which is then taken.
        if (held[home].length) {
          const inner = `${f.id}:body`, name = o => { let n = o.name, k = 2; while (taken.has(n)) n = `${o.name}_${k++}`; o.name = n; taken.add(n); return o; }, own = name({ kind: 'body', name: `Body of ${f.name}` });
          made = [{ kind: { intersect: 'intersect', remove: 'remove' }[to] || 'add', name: `${f.name} in place`, body: own.name, ...(home === 'main' ? {} : { into: rows[home][0].name }) }];
          held[inner] = [name(op)]; rows[inner] = [own]; how[inner] = made[0].kind; lives[f.id] = inner; every.push(op);
        } else if (to !== 'add') throw new Error('there is nothing in its body yet to work on');
      } else throw new Error(`${f.type} has no counterpart in the CATPart writer yet`);
      for (const op of made) {
        if (f.type === 'hole') { say(op, 'diameter', f.diameter, 'LENGTH', op.diameter); if ((f.limit?.mode || 'dim') === 'dim') say(op, 'depth', f.limit?.value, 'LENGTH', op.depth); if (op.counterbore) [f.headDiameter, f.headDepth].forEach((t, i) => say(op, `head${i}`, t, 'LENGTH', op.counterbore[i])); }
        if (op.kind === 'fillet') say(op, 'radius', f.radius, 'LENGTH', op.radius); if (op.kind === 'chamfer') say(op, 'length', f.length, 'LENGTH', op.length);
      }
      if (!rows[f.id]) rows[f.id] = made;
      // Names are settled here, because later features refer to them.
      for (const op of made) { if (off) op.off = true; let n = op.name, k = 2; while (taken.has(n)) n = `${op.name}_${k++}`; op.name = n; taken.add(n); }
      lives[f.id] ??= home; if (f.type !== 'body') held[home].push(...made); every.push(...made);
    } catch (e) { if (off) { asleep.push(f.name); continue; } const x = new Error(`${f.name}: ${e.message}`); x.feature = f.id; throw x; }
  }
  // A body stands right before what takes it, one that nothing takes stands at the end.
  const several = Object.keys(held).length > 1, ops = several ? every.filter(o => o.kind === 'plane') : [], ids = Object.keys(held).slice(1),
    lay = list => { for (const op of list) { const id = op.body && ids.find(i => rows[i][0].name === op.body); if (id) put(id); ops.push(op); } }, put = id => { if (!held[id].length) throw new Error(`${rows[id][0].name}: the body is empty`); ops.push(rows[id][0]); lay(held[id]); };
  lay(several ? held.main : every);
  for (const f of doc.features) if (f.type === 'body' && held[f.id] && !how[f.id]) put(f.id);
  // The PartBody can be empty or begin with a body. What it begins with is taken over as it is: CATIA calls that an Assemble.
  if (several && held.main[0]?.body && held.main[0].kind !== 'add') throw new Error(`${held.main[0].name}: there is nothing in the PartBody yet to work on`);
  const wanted = said.filter(s => ops.includes(s.op)).map(s => ({ ...s, put: f => { s.op.formulas = { ...s.op.formulas, [s.dimension]: f }; } })), parameters = doc.parameters?.length ? formulated(doc.parameters, scope, wanted) : [];
  return { schema: 'catre.plan/1', name: doc.name || 'Part', ...(parameters.length ? { parameters } : {}), operations: ops, ...(left.length ? { left } : {}), ...(asleep.length ? { asleep } : {}) };
}
const sk2 = (state, f) => state.sketches[f.sketch].frame;
function turn(axis, deg) {
  const a = deg * Math.PI / 180, k = axis.d, c = Math.cos(a), s = Math.sin(a);
  return p => { const w = sub(p, axis.o), x = [k[1] * w[2] - k[2] * w[1], k[2] * w[0] - k[0] * w[2], k[0] * w[1] - k[1] * w[0]]; return add(axis.o, add(add(mul(w, c), mul(x, s)), mul(k, dot(k, w) * (1 - c)))); };
}
function unique(ops) {
  const used = new Set();
  return ops.map(op => { let n = op.name, i = 2; while (used.has(n)) n = `${op.name}_${i++}`; used.add(n); return { ...op, name: n }; });
}

// ------------------------------------------------------------ any solid of layers
// A solid is a stack of layers along an axis if every face is a flat cap across it or a wall along it.
export function recognise(K, shape, name = 'Part') {
  const info = K.faces(shape).map(f => K.faceInfo(f)), reasons = [];
  let best = null;
  for (const [plane, i] of AXES) {
    const n = PLANES[plane].n, odd = info.find(f => f.kind === 'plane' ? Math.abs(Math.abs(dot(f.n, n)) - 1) > 1e-7 && Math.abs(dot(f.n, n)) > 1e-7
      : f.kind === 'cylinder' ? Math.abs(Math.abs(dot(f.d, n)) - 1) > 1e-7 : true);
    if (odd) { reasons.push(`along ${'XYZ'[i]}: a ${odd.kind === 'plane' ? 'slanted face' : odd.kind === 'cylinder' ? 'cross cylinder' : odd.kind + ' face'}`); continue; }
    const ops = layers(K, shape, info, plane, i);
    if (!best || ops.length < best.length) best = ops;
  }
  if (!best) { const e = new Error(`not a stack of layers (${reasons.join('; ')})`); e.reasons = reasons; throw e; }
  return { schema: 'catre.plan/1', name, operations: unique(best) };
}

function layers(K, shape, info, plane, i) {
  const oc = K.oc, P = PLANES[plane], levels = [];
  for (const f of info) if (f.kind === 'plane' && Math.abs(dot(f.n, P.n)) > 0.5) { const z = dot(f.at, P.n); if (!levels.some(q => Math.abs(q - z) < 1e-5)) levels.push(z); }
  levels.sort((a, b) => a - b);
  const [lo, hi] = K.box(shape), pad = 10 + dist(lo, hi), mid = add(lo, hi).map(x => x / 2);
  const all = [];
  for (let k = 0; k + 1 < levels.length; k++) {
    const z = (levels[k] + levels[k + 1]) / 2, o = add(sub(mid, mul(P.n, dot(mid, P.n))), mul(P.n, z));
    const sheet = new oc.BRepBuilderAPI_MakeFace(new oc.gp_Pln(K.pnt(o), K.dir(P.n)), -pad, pad, -pad, pad).Face();
    const cut = new oc.BRepAlgoAPI_Section();
    cut.SetArguments(K.list([shape])); cut.SetTools(K.list([sheet])); cut.Build();
    const curves = K.edges(cut.Shape()).map(e => {
      const g = K.edgeInfo(e), a = to2(P, g.p1), b = to2(P, g.p2);
      if (g.kind === 'line') return { kind: 'line', a, b };
      if (g.kind !== 'circle') throw new Error('a wall that is neither flat nor round');
      if (g.full) return { kind: 'circle', c: to2(P, g.c), r: g.r };
      const q = arc3(a, to2(P, g.at), b);
      return { kind: 'arc', a, b, c: q.c, r: q.r, a0: q.a0, sweep: q.sweep };
    });
    const { loops, open } = chains(curves);
    if (open.length) throw new Error('a section of the solid does not close');
    for (const r of nested(loops.map(merged))) {
      all.push({ loop: r.outer, depth: r.depth, a: levels[k], b: levels[k + 1], size: r.size });
      for (const h of r.holes) all.push({ loop: h, depth: r.depth + 1, a: levels[k], b: levels[k + 1] });
    }
  }
  // The same outline in neighbouring layers is one feature.
  const shapes = all.map(l => ({ ...l, out: outline(l.loop, q => q) })), joined = [];
  for (const l of shapes) {
    const before = joined.find(j => j.depth === l.depth && Math.abs(j.b - l.a) < 1e-6 && same(j.out, l.out));
    if (before) before.b = l.b; else joined.push({ ...l });
  }
  joined.sort((x, y) => x.depth - y.depth || x.a - y.a || (y.size || 0) - (x.size || 0));
  const count = { pad: 0, pocket: 0, hole: 0 }, top = levels[levels.length - 1], low = levels[0];
  return joined.map(j => {
    const kind = j.depth % 2 ? 'pocket' : 'pad';
    if (kind === 'pocket' && plane === 'XY' && j.out.circle && low > -1e-6 && low < 1e-6 && Math.abs(j.a - low) < 1e-6) {
      const [x, y, r] = j.out.circle, through = Math.abs(j.b - top) < 1e-6;
      if (through || (x && y)) return { kind: 'hole', name: `Hole.${++count.hole}`, x, y, diameter: clean(2 * r), depth: through ? null : clean(j.b) };
    }
    return { kind, name: `${kind === 'pad' ? 'Pad' : 'Pocket'}.${++count[kind]}`, plane, from: clean(j.a), to: clean(j.b), profile: j.out };
  });
}
// One line for two in a row, one arc for two on one circle, a circle for arcs all the way round.
function merged(loop) {
  let l = [...loop];
  const cross2 = (a, b) => a[0] * b[1] - a[1] * b[0], dir = c => { const d = [c.b[0] - c.a[0], c.b[1] - c.a[1]], n = Math.hypot(...d); return [d[0] / n, d[1] / n]; };
  for (let again = true; again && l.length > 1;) {
    again = false;
    for (let i = 0; i < l.length; i++) {
      const a = l[i], b = l[(i + 1) % l.length];
      let one = null;
      if (a.kind === 'line' && b.kind === 'line' && l.length > 2 && Math.abs(cross2(dir(a), dir(b))) < 1e-7) one = { kind: 'line', a: a.a, b: b.b };
      if (a.kind === 'arc' && b.kind === 'arc' && Math.hypot(a.c[0] - b.c[0], a.c[1] - b.c[1]) < 1e-6 && Math.abs(a.r - b.r) < 1e-6 && a.sweep * b.sweep > 0) {
        const s = a.sweep + b.sweep;
        one = Math.abs(s) > 2 * Math.PI - 1e-6 ? { kind: 'circle', c: a.c, r: a.r } : { ...a, b: b.b, sweep: s };
      }
      if (!one) continue;
      if (i + 1 < l.length) l.splice(i, 2, one); else { l.pop(); l[0] = one; }
      again = true; break;
    }
  }
  return l;
}
function same(a, b) {
  const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-5;
  if (a.circle || b.circle) return !!(a.circle && b.circle) && near(a.circle, b.circle) && Math.abs(a.circle[2] - b.circle[2]) < 1e-5;
  const n = a.points.length;
  if (n !== b.points.length) return false;
  for (let k = 0; k < n; k++) if (a.points.every((p, i) => near(p, b.points[(i + k) % n]) && a.edges[i][0] === b.edges[(i + k) % n][0] && (a.edges[i][0] === 'line' || near(a.edges[i].slice(1), b.edges[(i + k) % n].slice(1))))) return true;
  return false;
}

// ------------------------------------------------------------ a plan as features of a document
let serial = 0;
// Where an operation that moves the whole solid takes a point, and the component of a direction that says whether it looks up.
const MOVES = {
  translate: o => p => add(p, o.by), scaling: o => p => add(o.about, mul(sub(p, o.about), o.ratio)),
  symmetry: ({ at: [q, d] }) => p => { const n = unit(d); return sub(p, mul(n, 2 * dot(sub(p, q), n))); },
  rotate: ({ line: [q, d], angle }) => p => { const k = unit(d), w = sub(p, q), a = angle * Math.PI / 180, c = Math.cos(a); return add(q, add(add(mul(w, c), mul(cross(k, w), Math.sin(a))), mul(k, dot(k, w) * (1 - c)))); },
};
const lead = n => n.reduce((m, x) => Math.abs(x) > Math.abs(m) + 1e-9 ? x : m, 0);
const fresh = p => `${p}${Date.now().toString(36)}${(serial++).toString(36)}`;
export function sketchOf(profile) {
  const entities = [], point = (x, y) => { const e = { id: fresh('p'), type: 'point', x, y }; entities.push(e); return e.id; };
  if (profile.circle) { const [x, y, r] = profile.circle; entities.push({ id: fresh('c'), type: 'circle', c: point(x, y), r }); return entities; }
  // The half axes of an ellipse, as three points: its middle and an end of each.
  const oval = ([c, a, b]) => { const u = [a[0] - c[0], a[1] - c[1]], v = [b[0] - c[0], b[1] - c[1]]; return { c: point(...c), r1: Math.hypot(...u), r2: Math.hypot(...v), turn: Math.atan2(u[1], u[0]) }; };
  if (profile.ellipse) { entities.push({ id: fresh('e'), type: 'ellipse', ...oval(profile.ellipse) }); return entities; }
  // An open one has a point more than edges.
  const ids = profile.points.map(p => point(...p)), n = ids.length;
  profile.edges.forEach((e, i) => {
    const j = (i + 1) % n;
    if (e[0] === 'line') { entities.push({ id: fresh('l'), type: 'line', p1: ids[i], p2: ids[j] }); return; }
    if (e[0] === 'spline') { entities.push({ id: fresh('s'), type: 'spline', pts: [ids[i], ...e.slice(1).map(p => point(...p)), ids[j]] }); return; }
    if (e[0] === 'ellipse') {
      // It runs against the clock from p1 to p2, and the point on the way says which of the two is first.
      const [via, c, a, b] = e.slice(1), u = [a[0] - c[0], a[1] - c[1]], v = [b[0] - c[0], b[1] - c[1]], side = Math.sign(u[0] * v[1] - u[1] * v[0]), off = (p, w) => ((p[0] - c[0]) * w[0] + (p[1] - c[1]) * w[1]) / (w[0] ** 2 + w[1] ** 2), at = p => Math.atan2(side * off(p, v), off(p, u)), T = 2 * Math.PI, far = (p, q) => ((at(q) - at(p)) % T + T) % T;
      const on = far(profile.points[i], via) < far(profile.points[i], profile.points[j]); entities.push({ id: fresh('e'), type: 'ellipse', ...oval([c, a, b]), p1: on ? ids[i] : ids[j], p2: on ? ids[j] : ids[i] }); return;
    }
    const q = arc3(profile.points[i], e.slice(1), profile.points[j]), c = point(...q.c.map(clean));
    entities.push({ id: fresh('a'), type: 'arc', c, p1: q.sweep > 0 ? ids[i] : ids[j], p2: q.sweep > 0 ? ids[j] : ids[i] });
  });
  return entities;
}
export function toFeatures(plan) {
  const out = [], made = new Map(), by = new Map(plan.operations.map(o => [o.name, o]));
  let planes = 0;
  const free = () => { let s; do s = `Plane.${++planes}`; while (by.has(s)); return s; };
  // The name of a face of an earlier pad or pocket as the modeller gives it.
  const named = t => {
    const m = made.get(t.feature);
    if (t.face === 'cut') return `${m.id}:cut`;             // the flat face that a split by a plane leaves
    if (t.face === 'stored') return `${m.id}:${m.of?.[t.tag - 1] ?? t.tag}`;
    // The same face of a copy in a row, a ring or a mirror. Which place comes next in two directions is not known.
    if (t.copy) { const { copy: [p, i, ...rest], ...own } = t, q = made.get(p); if (rest.length) own.copy = rest; if (q.grid) throw new Error('a place in two directions'); return `${named(own)}@${q.id}${q.whole ? '' : `.${i}`}`; }
    if (!t.face) throw new Error('a face without a name');
    if (t.face !== 'side') return ['wall', 'head', 'sink', 'seat', 'bottom'].includes(t.face) ? `${m.id}:${t.face}:1` : `${m.id}:${(m.both ? ['first', 'last'] : ['start', 'end'])[(t.face === 'end') === !m.swapped ? 1 : 0]}`;
    const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-5, E = m.entities, P = id => { const e = E.find(q => q.id === id); return [e.x, e.y]; }, ends = t.at?.map(m.map), ring = t.circle || t.ellipse, tip = q => q.pts ? [q.pts[0], q.pts[q.pts.length - 1]] : [q.p1, q.p2];
    // Two curves between the same ends are told apart by their middle. Both round ones run against the clock from p1 to p2.
    const middle = q => {
      const a = P(q.p1), b = P(q.p2); if (q.type === 'line') return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; if (q.type === 'spline') return [Infinity, 0];
      const c = P(q.c), R = Math.hypot(a[0] - c[0], a[1] - c[1]), [r1, r2, turn] = q.type === 'ellipse' ? [q.r1, q.r2, q.turn] : [R, R, 0], C = Math.cos(turn), S = Math.sin(turn), g = ([x, y]) => Math.atan2((C * (y - c[1]) - S * (x - c[0])) / r2, (C * (x - c[0]) + S * (y - c[1])) / r1), s = g(a), w = s + ((g(b) - s + 4 * Math.PI) % (2 * Math.PI)) / 2;
      return [c[0] + r1 * Math.cos(w) * C - r2 * Math.sin(w) * S, c[1] + r1 * Math.cos(w) * S + r2 * Math.sin(w) * C];
    };
    const e = E.find(q => q.type !== 'point' && !q.axis && (!ends ? (q.type === 'circle' || q.type === 'ellipse' && !q.p1) && (!ring || near(P(q.c), m.map(ring)) && (!t.circle || q.type === 'circle' && Math.abs(q.r - t.circle[2]) < 1e-5))
      : q.type !== 'circle' && (q.type !== 'ellipse' || q.p1) && (([a, b]) => near(a, ends[0]) && near(b, ends[1]) || near(a, ends[1]) && near(b, ends[0]))(tip(q).map(P)) && (!t.via || near(middle(q), m.map(t.via))))); return `${m.id}:side:${e.id}`;
  };
  // How points went that lay in the solid behind the operation `after`, up to the n-th one: what moved that solid takes them along.
  // Null where that solid is not in the body the n-th works in, or is a later one that was moved first.
  const since = (after, n) => {
    const ops = plan.operations, from = ops.findIndex(o => o.name === after), way = []; if (from < 0) return null;
    let at = '', its = null, mine = null;
    for (let i = 0; i <= Math.max(from, n); i++) {
      const o = ops[i], moves = !o.off && MOVES[o.kind]; if (o.kind === 'body') at = o.name; else if (o.body) { at = o.into || ''; if (o.body === its && !o.off) its = at; }
      if (i === from) its = at; if (i === n) mine = at;
      if (moves && at === (from < n ? its : mine)) { if (from > n) return null; if (i > from) way.push(moves(o)); }
    }
    return its === mine ? p => way.reduce((q, f) => f(q), p) : null;
  };
  // The same for what a feature made, or for a copy of it, which a mirror or ring turned.
  const went = ({ feature, copy }, n) => {
    if (!copy) return since(feature, n);
    const [name, i] = copy, o = by.get(name); if (copy.length > 2) return null; if (!['rectpattern', 'circpattern', 'mirror'].includes(o?.kind)) return null;
    const to = since(feature, plan.operations.indexOf(o)), on = since(name, n), axis = a => ['X', 'Y', 'Z'].map(x => +(x === a));
    const place = o.kind === 'rectpattern' ? q => q : o.kind === 'mirror' ? MOVES.symmetry({ at: o.frame ? [o.frame[0], cross(o.frame[1], o.frame[2])] : PLANES[o.plane] ? [[0, 0, 0], PLANES[o.plane].n] : (w => [w.o, w.n])(frameOf({ plane: o.plane }, by)) }) : MOVES.rotate({ line: o.line || [[0, 0, 0], axis(o.axis)], angle: i * (o.step ?? 360 / o.count) });
    return to && on && (q => on(place(to(q))));
  };
  const one = (op, n) => {
    const id = fresh('f'), refer = p => PLANES[p] ? p : made.get(p).id, every = t => [t, ...(t.also || [])].flatMap(q => {
      // The new face between two others, of a fillet or chamfer, goes by any of their names.
      if (q.between) { const [a, b] = q.between.map(every), m = made.get(q.feature); return m ? a.flatMap(x => b.map(y => `${m.id}:(${[x, y].sort().join('|')})`)) : []; }
      try { return [named(q)]; } catch { return []; }
    });
    // One face stands for all edges around it. A face that several features share can have any of their names here. `places` says
    // where the face or edge lay when it was picked, for one without a name here, and `one` that a single piece is meant.
    // `placed` goes by the places alone.
    const edge = (list, spot, first) => { const [a, b] = (plan.placed && spot?.on ? list.map(() => []) : list.map(every)), more = { all: true, ...(list.some(t => t.more) ? { more: list.map(t => !!t.more) } : {}), ...(spot?.one ? { one: true, ...bounded(spot.bounds) } : {}), ...(spot?.on ? { on: spot.on } : {}), ...(first !== undefined && [a, b][first]?.length ? { first: [a, b][first] } : {}) }; return !spot?.on?.[0]?.points && (b || !list.length) ? { k: 'edge', ...(a?.length && b.length ? { f: [a[0], b[0]].sort(), of: [a, b] } : {}), ...more } : { k: 'face', ...(a?.length ? { f: a[0] } : {}), ...(a?.length > 1 ? { or: a.slice(1) } : {}), ...more }; };
    // The faces one piece ends at, each by any of its names.
    const bounded = b => { const names = Object.fromEntries(Object.entries(b || {}).filter(([k]) => k !== 'left').map(([k, v]) => [k, v.map(side => side.map(every).filter(t => t.length))]).filter(([, v]) => v.some(t => t.length))); return Object.keys(names).length ? { bounds: { ...names, ...(names.ends && b.left !== undefined ? { left: b.left } : {}) } } : {}; };
    const carried = spot => { if (!spot?.on || !spot.after) return spot; const f = since(spot.after, n); return { ...spot, on: f ? spot.on.map(q => q.points ? { ...q, points: q.points.map(f) } : q.map(f)) : [] }; };
    const spots = (plan.places?.[op.name] || []).map(carried), edges = () => op.edges.map((e, i) => edge(e, op.pieces?.[i] ? { one: true, bounds: { ends: op.pieces[i], left: 0 } } : spots[i], op.first?.[i])), faces = () => op.faces.map((t, i) => edge([t], spots[i]));
    if (op.kind === 'body') { made.set(`body ${op.name}`, id); out.push({ id, type: 'body', name: op.name }); return; }
    if (op.body) { out.push({ id, type: Object.keys(TAKES).find(t => TAKES[t] === op.kind), name: op.name, body: made.get(`body ${op.body}`), ...(op.into ? { into: made.get(`body ${op.into}`) } : {}) }); return; }
    // A solid without features. settle.js built its faces and left them as `brep`, or why it could not.
    if (op.kind === 'solid') { made.set(op.name, { id, of: op.of }); out.push({ id, type: 'solid', name: op.name, operation: 'add', brep: op.brep || '', ...(op.tags ? { faces: op.tags } : {}), ...(op.why ? { why: op.why } : {}) }); return; }
    if (op.kind === 'plane') { made.set(op.name, { id }); out.push({ id, type: 'plane', name: op.name, ref: refer(op.of), ...(op.axis ? { mode: 'angle', axis: op.axis, angle: op.angle } : { mode: 'offset', offset: Math.abs(op.offset), ...(op.offset < 0 ? { reverse: true } : {}) }) }); return; }
    if (op.kind === 'fillet' || op.kind === 'chamfer') made.set(op.name, { id });
    if (op.kind === 'fillet') { out.push({ id, type: 'fillet', name: op.name, radius: op.radius, radius2: op.radius, edges: edges() }); return; }
    if (op.kind === 'chamfer') { out.push({ id, type: 'chamfer', name: op.name, mode: op.length2 ? 'lengths' : 'angle', length: op.length, length2: op.length2 || op.length, angle: op.angle || 45, ...(op.flip ? { flip: true } : {}), edges: edges() }); return; }
    if (op.kind === 'shell') { out.push({ id, type: 'shell', name: op.name, thickness: op.inside, outside: op.outside, faces: faces() }); return; }
    // A plane or an axis that lies anywhere becomes a plane that is fixed where it is.
    const fixed = (o, n) => { const own = AXES.find(([q]) => dist(n, PLANES[q].n) < 1e-9 && Math.hypot(...o) < 1e-9)?.[0]; if (own) return own; const q = fresh('f'); out.push({ id: q, type: 'plane', name: free(), mode: 'fixed', at: o, normal: n }); return q; };
    if (op.kind === 'mirror') { made.set(op.name, { id, whole: !op.features?.length }); out.push({ id, type: 'mirror', name: op.name, plane: op.frame ? fixed(op.frame[0], cross(op.frame[1], op.frame[2])) : refer(op.plane), features: (op.features || []).map(q => made.get(q).id) }); return; }
    // What moves the whole solid. About another point, a scaling is one about the origin and a shift.
    if (op.kind === 'translate') { const [dx, dy, dz] = op.by; out.push({ id, type: 'translate', name: op.name, dx, dy, dz }); return; }
    if (op.kind === 'rotate') { out.push({ id, type: 'rotate', name: op.name, axis: fixed(...op.line), angle: op.angle }); return; }
    if (op.kind === 'symmetry') { out.push({ id, type: 'symmetry', name: op.name, plane: fixed(...op.at) }); return; }
    if (op.kind === 'scaling') {
      const [dx, dy, dz] = op.about.map(x => clean(x * (1 - op.ratio))); out.push({ id, type: 'scaling', name: op.name, ratio: op.ratio });
      if (dx || dy || dz) out.push({ id: fresh('f'), type: 'translate', name: `${op.name} about its point`, dx, dy, dz }); return;
    }
    // A loft between two outlines. Each lies in a sketch of its own. CATIA joins them by straight lines (H-261).
    if (op.kind === 'loft' || op.kind === 'removedloft') {
      made.set(op.name, { id }); out.push({ id, type: op.kind, name: op.name, ruled: true, sketches: op.sections.map(t => {
        const w = frameOf(t, by), own = frameFor(w.o, w.n), on = PLANES[t.plane] ? t.plane : fixed(w.o, w.n), to = PLANES[t.plane] ? q => q : q => to2(own, to3(w, ...q)).map(clean), id = fresh('s');
        out.push({ id, type: 'sketch', name: `Sketch.${out.filter(f => f.type === 'sketch').length + 1}`, support: on, entities: sketchOf(led(t.profile, to)), constraints: [] }); return id;
      }) }); return;
    }
    // What works on a stored surface. settle.js sewed it and left it as `brep`.
    if (op.kind === 'close' || op.kind === 'thick' || op.kind === 'split' && !op.at) { made.set(op.name, { id }); out.push({ id, type: op.kind, name: op.name, brep: op.brep || '', ...(op.tags ? { faces: op.tags } : {}), ...(op.why ? { why: op.why } : {}), ...(op.sides ? { sides: op.sides } : {}), ...(op.remove ? { remove: true } : {}), ...(op.reverse ? { reverse: true } : {}) }); return; }
    if (op.kind === 'split') { made.set(op.name, { id }); out.push({ id, type: 'split', name: op.name, plane: fixed(...op.at), ...(op.reverse ? { reverse: true } : {}) }); return; }
    if (op.kind === 'draft') { out.push({ id, type: 'draft', name: op.name, faces: faces(), neutral: fixed(...op.neutral), angle: op.angle, ...(op.reverse ? { reverse: true } : {}) }); return; }
    // The two faces first, then the one between them.
    if (op.kind === 'tritangent') { const all = faces(); made.set(op.name, { id }); out.push({ id, type: 'tritangent', name: op.name, faces: all.slice(0, 2), middle: all.slice(2) }); return; }
    if (op.kind === 'thickness') { out.push({ id, type: 'thickness', name: op.name, faces: faces(), thickness: op.thickness }); return; }
    if (op.kind === 'rectpattern' || op.kind === 'circpattern') {
      const features = op.features ? op.features.map(q => made.get(q).id) : [made.get(plan.operations.slice(0, n).findLast(o => o.kind !== 'plane').name).id]; made.set(op.name, { id, grid: op.count2 > 1 });
      // A direction that is no axis of the origin is the normal of a plane.
      const way = (d, one) => { const k = one ? null : ['X', 'Y', 'Z'].find((_, i) => Math.abs(Math.abs(d[i]) - 1) < 1e-9); return k ? [k, d['XYZ'.indexOf(k)] < 0] : [fixed([0, 0, 0], d), false]; };
      const [dir1, flip1] = op.dir ? way(op.dir) : [op.axis, op.sense < 0], [dir2, flip2] = op.dir2 ? way(op.dir2) : ['', false];
      out.push(op.kind === 'rectpattern' ? { id, type: op.kind, name: op.name, features, dir1, flip1, count1: op.count, step1: op.step, dir2, ...(flip2 ? { flip2 } : {}), count2: op.count2 || 1, step2: op.step2 || 20, ...(op.at ? { at1: op.at[0], at2: op.at[1] } : {}), ...(op.anew ? { specs: true } : {}) }
        : { id, type: op.kind, name: op.name, features, axis: op.line ? fixed(...op.line) : op.axis, count: op.count, ...(op.step === undefined ? { mode: 'full', angle: 360 } : { mode: 'step', angle: op.step }), ...(op.at ? { at1: op.at } : {}), ...(op.anew ? { specs: true } : {}) }); return;
    }
    // A thread starts at the face that limits it.
    if (op.kind === 'thread') {
      const { all, ...wall } = edge([op.face], spots[0]), { all: _, ...limit } = edge([op.limit], spots[1]), cap = op.limit.face, way = op.limit.feature === op.face.feature && `${op.limit.copy}` === `${op.face.copy}` && ['start', 'end'].includes(cap) ? made.get(op.limit.feature)?.way : undefined, f = way && went(op.limit, n);
      out.push({ id, type: 'thread', name: op.name, faces: [wall], limit: f ? { ...limit, top: (cap === 'end') === lead(sub(f(add(way.o, way.n)), f(way.o))) > 0 } : limit, depth: op.depth, pitch: op.pitch, ...(op.left ? { left: true } : {}) }); return;
    }
    const s = fresh('s'), put = (support, entities) => out.push({ id: s, type: 'sketch', name: `Sketch.${out.filter(f => f.type === 'sketch').length + 1}`, support, entities, constraints: [] });
    // The ends of an arc of an ellipse have to lie on it more closely than rounded numbers would.
    const tidy = JSON.stringify(op).includes('"ellipse"') ? x => x : clean;
    let support = op.plane || 'XY', map = q => q; const place = frameOf(op, by);
    if (op.on || by.get(support)) {
      const own = frameFor(place.o, place.n); support = op.on ? { k: 'face', f: named(op.on) } : refer(support); map = q => to2(own, to3(place, ...q)).map(tidy);
    } else if (support === 'frame') {
      // A plane of its own. The sketch takes the directions this program gives such a plane.
      const [o, h, v] = op.frame, n = unit(cross(h, v)), own = frameFor(o, n), name = free(), base = AXES.find(([q]) => dot(n, PLANES[q].n) > 1 - 1e-12);
      support = fresh('q');
      out.push(base ? { id: support, type: 'plane', name, mode: 'offset', ref: base[0], offset: clean(dot(o, PLANES[base[0]].n)) } : { id: support, type: 'plane', name, mode: 'fixed', at: own.o, normal: n });
      map = q => to2(own, add3(o, h, v, q)).map(tidy);
    }
    if (op.kind === 'hole') {
      const [x, y] = map([op.x, op.y]), q = fresh('p');
      put(support, [{ id: q, type: 'point', x, y, hole: true }]);
      // Where its distances to both axes hold its place in the file, they do so here.
      if (op.held) out.at(-1).constraints = [['V', x], ['H', y]].filter(([, v]) => Math.abs(v) > 1e-9).map(([axis, v]) => ({ id: fresh('c'), type: 'distance', refs: [q, axis], value: Math.abs(v) }));
      made.set(op.name, { id });
      out.push({ id, type: 'hole', name: op.name, sketch: s, reverse: !op.down, holeType: 'simple', headDiameter: 18, headDepth: 5, headAngle: 90, diameter: op.diameter, limit: op.next ? { mode: 'next' } : op.depth === null ? { mode: 'last' } : { mode: 'dim', value: op.depth }, bottom: op.bottom ? 'v' : 'flat', bottomAngle: op.bottom || 120,
        ...(op.counterbore ? { holeType: 'counterbored', headDiameter: op.counterbore[0], headDepth: op.counterbore[1] } : {}), ...(op.counterdrill ? { holeType: 'counterdrilled', headDiameter: op.counterdrill[0], headDepth: op.counterdrill[1], headAngle: op.counterdrill[2] } : {}), ...(op.taper ? { holeType: 'tapered', headAngle: op.taper } : {}), ...(op.countersink ? { holeType: 'countersunk', headDepth: op.countersink[0], headAngle: op.countersink[1] } : {}), ...(op.thread ? { thread: { designation: `M${op.thread.diameter}`, depth: op.thread.depth, pitch: op.thread.pitch, ...(op.thread.left ? { left: true } : {}) } } : {}) });
      return;
    }
    const thin = op.thin ? { thin: true, thin1: op.thin[0], thin2: op.thin[1] } : {};
    if (op.kind === 'userpattern') {
      put(support, op.points.map(map).map(([x, y]) => ({ id: fresh('p'), type: 'point', x, y, hole: true })));
      out.push({ id, type: 'userpattern', name: op.name, features: op.features.map(q => made.get(q).id), sketch: s, ...(op.anew ? { specs: true } : {}) }); return;
    }
    const entities = [op.profile, ...(op.inner || [])].flatMap(pr => sketchOf(led(pr, map)));
    put(support, entities); made.set(op.name, { id, entities, map, swapped: op.swapped, both: !!op.angles?.[1], way: op.angles ? undefined : place });
    if (op.kind === 'shaft' || op.kind === 'groove') {
      // The axis of the writer is an axis of its sketch. Drawn here as a line, because a plane of its own may turn the directions.
      const a = map([0, 0]), b = map(op.axis === 'H' ? [10, 0] : [0, 10]), p = [fresh('p'), fresh('p')];
      entities.push({ id: p[0], type: 'point', x: a[0], y: a[1] }, { id: p[1], type: 'point', x: b[0], y: b[1] }, { id: fresh('l'), type: 'line', p1: p[0], p2: p[1], axis: true });
      out.push({ id, type: op.kind, name: op.name, sketch: s, axis: '', angle1: op.angles[0], angle2: op.angles[1], ...thin }); return;
    }
    if (op.kind === 'rib' || op.kind === 'slot') {
      // The path lies in a sketch of its own, drawn like any other. One that lies in no plane stands in the feature itself.
      if (op.path.space) { out.push({ id, type: op.kind, name: op.name, sketch: s, along: op.path.space, ...(op.path.twist ? { twist: true } : {}), ...(op.path.steps ? { steps: true } : {}), ...thin }); return; }
      const t = op.path, w = frameOf(t, by), own = frameFor(w.o, w.n), on = PLANES[t.plane] ? t.plane : fixed(w.o, w.n), to = PLANES[t.plane] ? q => q : q => to2(own, to3(w, ...q)).map(tidy), path = fresh('s');
      out.push({ id: path, type: 'sketch', name: `Sketch.${out.filter(f => f.type === 'sketch').length + 1}`, support: on, entities: sketchOf(led(t, to)), constraints: [] }, { id, type: op.kind, name: op.name, sketch: s, path, ...thin }); return;
    }
    const side = op.outside ? { outside: true } : {}, pad = op.kind === 'pad', two = clean(-op.from), one = clean(op.to);
    // Up to next on one side of the sketch, a length on the other.
    if (op.next) { const up = op.next === 'to'; out.push({ id, type: op.kind, name: op.name, sketch: s, ...side, ...thin, reverse: up !== pad, limit1: { mode: 'next', value: 0 }, limit2: { mode: 'dim', value: up ? two : one } }); return; }
    // Up to a face that has a name here, or to a plane that is fixed where that face lay.
    if (op.upto) {
      const end = (k, z) => { const u = op.upto[k]; if (!u) return { mode: op.through && z > 5000 ? 'last' : 'dim', value: z > 5000 ? 0 : z }; const names = u.face ? every(u.face) : []; return { mode: 'plane', ref: names.length ? { k: 'face', f: names[0], ...(names.length > 1 ? { or: names.slice(1) } : {}) } : u.plane ? refer(u.plane) : fixed(...u.at), value: 0 }; };
      const limit1 = end('to', one), limit2 = end('from', two); out.push({ id, type: op.kind, name: op.name, sketch: s, ...side, ...thin, reverse: !pad, limit1, limit2 }); return;
    }
    if (op.mirrored) { out.push({ id, type: op.kind, name: op.name, sketch: s, ...side, ...thin, reverse: !pad, symmetric: true, limit1: { mode: 'dim', value: one } }); return; }
    out.push({ id, type: op.kind, name: op.name, sketch: s, ...side, ...thin, reverse: !pad, limit1: { mode: op.through && one > 5000 ? 'last' : 'dim', value: one > 5000 ? 0 : one },
      limit2: { mode: op.through && two > 5000 ? 'last' : 'dim', value: two > 5000 ? 0 : two } });
  };
  // What is switched off in the part is so here. Its sketches and planes stay.
  plan.operations.forEach((op, n) => { const from = out.length; one(op, n); if (op.off) for (const f of out.slice(from)) if (f.type !== 'sketch' && f.type !== 'plane') f.suppressed = true; });
  return out;
}
const add3 = (o, h, v, q) => add(add(o, mul(h, q[0])), mul(v, q[1]));

// ------------------------------------------------------------ the proof
// Builds the plan and measures what it has too much and too little against the solid, and against each body beside it.
export function verify(K, plan, shape, others = []) {
  const r = new K.constructor(K.oc).build({ features: toFeatures(plan), parameters: [] });
  const bad = Object.values(r.errors)[0], got = solids(r.state);
  if (bad || !got.main && !got.others.length) return { ok: false, why: bad || 'nothing was built' };
  if (!got.main !== !shape) return { ok: false, why: shape ? 'the PartBody came out empty' : 'the PartBody is empty and came out with a solid' };
  if (got.others.length !== others.length) return { ok: false, why: `${got.others.length} further bodies were built, not ${others.length}` };
  const mine = [...(shape ? [got.main.shape] : []), ...got.others], all = [...(shape ? [shape] : []), ...others], v = all.reduce((n, s) => n + K.volume(s, true), 0), w = mine.reduce((n, s) => n + K.volume(s, true), 0);
  // Two solids with the same faces and edges at the same places are one. This comes first: to cut a rounded solid
  // from itself can keep the kernel busy for ever. Another volume says enough too.
  if (mine.every((s, i) => alike(K, s, all[i]))) return { ok: true, volume: v, planned: w, more: 0, less: 0 };
  if (Math.abs(v - w) > 2e-6 * v + 2e-4) return { ok: false, volume: v, planned: w, why: `the rebuilt solid differs by ${Math.abs(v - w).toFixed(3)} mm³` };
  const left = (a, b) => { const op = new K.oc.BRepAlgoAPI_Cut(a, b); return Math.abs(K.volume(op.Shape())); };
  const more = mine.reduce((n, s, i) => n + left(s, all[i]), 0), less = all.reduce((n, s, i) => n + left(s, mine[i]), 0), ok = more < 1e-6 * v + 1e-4 && less < 1e-6 * v + 1e-4;
  // What one has more than the other is the difference of their volumes. Where it is not, the modeller lost its way in cutting two solids that lie on each other
  // (design 183: 27,574 mm³ between equal ones). Then their measures decide, and whether the edges of each lie on the other.
  if (!ok && Math.abs(more - less - (w - v)) > 1e-5 * v + 1e-3 && mine.every((s, i) => likewise(K, s, all[i]))) return { ok: true, volume: v, planned: w, more: 0, less: 0 };
  return { ok, volume: v, planned: w, more, less, ...(ok ? {} : { why: `the rebuilt solid differs by ${(more + less).toFixed(3)} mm³` }) };
}

// Every face of one solid has its like in the other: its kind, its area and the place of its middle. So has every edge.
export function alike(K, a, b) {
  const [p, q] = [a, b].map(s => K.props(s)), size = dist(...p.box), close = (x, y, e) => Math.abs(x - y) < e;
  if (!close(p.volume, q.volume, 1e-8 * size ** 3) || !close(p.area, q.area, 1e-7 * size ** 2) || dist(p.cog, q.cog) > 1e-6 * size || [...p.inertia, ...p.leaning].some((x, i) => !close(x, [...q.inertia, ...q.leaning][i], 1e-7 * size ** 5))) return false;
  const paired = (one, two, same) => { if (one.length !== two.length) return false; const rest = [...two]; return one.every(x => { const k = rest.findIndex(y => same(x, y)); if (k < 0) return false; rest.splice(k, 1); return true; }); };
  const face = (x, y) => x.kind === y.kind && close(x.area, y.area, 1e-6 * size ** 2) && dist(x.at, y.at) < 1e-5 * size;
  const edge = (x, y) => x.kind === y.kind && close(x.length, y.length, 1e-6 * size) && (Math.max(dist(x.p1, y.p1), dist(x.p2, y.p2)) < 1e-5 * size || Math.max(dist(x.p1, y.p2), dist(x.p2, y.p1)) < 1e-5 * size);
  return paired(K.faces(a).map(f => K.faceInfo(f)), K.faces(b).map(f => K.faceInfo(f)), face) && paired(K.edges(a).map(e => K.edgeInfo(e)), K.edges(b).map(e => K.edgeInfo(e)), edge);
}

// The strongest plan there is: the features themselves, else layers read from the solid.
export function planFor(K, doc, built, simple = false) {
  const { main, others } = solids(built.state, doc.features), tried = [];
  if (!main && !others.length) throw new Error('there is no solid yet');
  const shape = main?.shape;
  if (simple) tried.push('only pads, pockets and holes were asked for');
  // First with sketches that follow their planes and faces, then with each in its own place.
  else for (const [follow, limits] of [[true, true], [true, false], [false, false]]) try {
    const plan = fromFeatures(K, doc, built, follow, limits), proof = verify(K, plan, shape, others);
    if (proof.ok) return { plan, proof, how: 'features' };
    if (!tried.includes(proof.why)) tried.push(proof.why);
  } catch (e) { if (!tried.includes(e.message)) tried.push(e.message); }
  // The solid of the PartBody alone would leave the other bodies out.
  if (others.length) return { plan: null, tried: [...tried, 'a part with bodies side by side is written from its features only'] };
  const left = doc.features.filter(f => f.type === 'thread' && !f.suppressed).map(f => f.name);
  try {
    const plan = { ...recognise(K, shape, doc.name), ...(left.length ? { left } : {}) }, proof = verify(K, plan, shape);
    if (proof.ok) return { plan, proof, how: 'solid', because: tried[0] };
    tried.push(proof.why);
  } catch (e) { tried.push(K.why(e)); }
  return { plan: null, tried };
}
