// From a finished design, or from any solid, to a plan for the CATPart writer: pads, pockets and holes with closed
// outlines on the three origin planes. Every plan is built again here and compared with the solid it came from.
import { add, sub, mul, dot, dist, PLANES, to3, to2, frameFor, arc3 } from './geom.js';
import { regions, chains, nested, reversed } from './profile.js';

const AXES = [['XY', 2], ['ZX', 1], ['YZ', 0]];
const clean = x => { const r = Math.round(x * 1e7) / 1e7; return Object.is(r, -0) ? 0 : r; };

// A loop of curves as an outline of the plan.
function outline(loop, map) {
  if (loop.length === 1 && loop[0].kind === 'circle') return { circle: [...map(loop[0].c).map(clean), clean(loop[0].r)] };
  if (loop.some(c => c.kind === 'spline')) throw new Error('a spline cannot be written to a CATPart yet');
  return {
    points: loop.map(c => map(c.a).map(clean)),
    edges: loop.map(c => c.kind === 'line' ? ['line'] : ['arc', ...map([c.c[0] + c.r * Math.cos(c.a0 + c.sweep / 2), c.c[1] + c.r * Math.sin(c.a0 + c.sweep / 2)]).map(clean)]),
  };
}

// The origin plane a sketch is parallel to, and how its coordinates and distances read there.
function onto(frame) {
  for (const [name, i] of AXES) {
    const p = PLANES[name];
    if (Math.abs(Math.abs(frame.n[i]) - 1) < 1e-9) return { name, p, map: q => to2(p, to3(frame, ...q)), at: dot(frame.o, p.n), way: Math.sign(dot(frame.n, p.n)) };
  }
  throw new Error('its sketch is not parallel to an origin plane');
}

function prisms(kind, name, regionsOf, where, a, b) {
  const lo = where.at + where.way * (where.way > 0 ? a : b), hi = where.at + where.way * (where.way > 0 ? b : a), out = [];
  const op = (k, loop) => ({ kind: k, name: out.length ? `${name}_${out.length + 1}` : name, plane: where.name, from: clean(lo), to: clean(hi), profile: outline(loop, where.map) });
  for (const r of regionsOf) {
    out.push(op(kind, r.outer));
    for (const h of r.holes) {
      if (kind === 'pocket') throw new Error('a pocket with an island inside');
      out.push(op('pocket', h));
    }
  }
  return out;
}

// A cylinder cut as a Hole where it starts on XY and runs up, else as a round pocket with two limits.
function bore(name, at, d, parts, box, thread) {
  const where = onto({ o: at, h: [1, 0, 0], v: [0, 1, 0], n: d }), c = to2(where.p, at).map(clean), z = where.at;
  const end = parts[parts.length - 1], up = where.way > 0, through = end.through;
  const range = (t0, t1) => up ? [clean(z + t0), clean(z + t1)] : [clean(z - t1), clean(z - t0)];
  const low = box[0][['YZ', 'ZX', 'XY'].indexOf(where.name)];
  // The thread is measured from xy. From the other side it fits only where it reaches all the way.
  const more = thread && (up || thread.depth >= box[1][2] - box[0][2] - 1e-6) ? { thread } : {};
  if (where.name === 'XY' && parts.length === 1 && through && low > -1e-6) return [{ kind: 'hole', name, x: c[0], y: c[1], diameter: clean(2 * end.r), depth: null, ...more }];
  if (where.name === 'XY' && up && Math.abs(z) < 1e-9 && !through) {
    if (parts.length === 1 && c[0] && c[1]) return [{ kind: 'hole', name, x: c[0], y: c[1], diameter: clean(2 * end.r), depth: clean(end.to), ...more }];
    if (parts.length === 2) return [{ kind: 'hole', name, x: c[0], y: c[1], diameter: clean(2 * end.r), depth: clean(end.to), counterbore: [clean(2 * parts[0].r), clean(parts[0].to)], ...more }];
  }
  return parts.map((q, i) => { const [a, b] = range(i && !through ? 0 : q.from, q.to); return { kind: 'pocket', name: i ? `${name}_${i + 1}` : name, plane: where.name, from: a, to: b, profile: { circle: [...c, clean(q.r)] } }; });
}

// The features of the design, one by one. Throws with the name of the first that has no counterpart.
export function fromFeatures(K, doc, built) {
  const { state, scope } = built, ops = [], rows = {}, box = K.box(state.body.shape);
  const V = x => typeof x === 'number' ? x : K.value(x, scope);
  const shifted = (list, T, tag) => list.map(op => {
    const p = PLANES[op.kind === 'hole' ? 'XY' : op.plane];
    const q2 = q => to2(p, T(to3(p, ...q))).map(clean);
    if (op.kind === 'hole') {
      if (Math.abs(T([0, 0, 0])[2]) > 1e-9 || Math.abs(T([1, 0, 0])[2]) > 1e-9 || Math.abs(T([0, 1, 0])[2]) > 1e-9) throw new Error('a hole leaves its plane');
      const [x, y] = q2([op.x, op.y]);
      return { ...op, name: `${op.name}_${tag}`, x, y };
    }
    const n = sub(T(add(p.o, p.n)), T(p.o)), s = dot(n, p.n);
    if (Math.abs(Math.abs(s) - 1) > 1e-9) throw new Error('an instance leaves the direction of its plane');
    const z = dot(T(p.o), p.n), a = z + s * op.from, b = z + s * op.to;
    const pr = op.profile.circle ? { circle: [...q2(op.profile.circle.slice(0, 2)), op.profile.circle[2]] }
      : { points: op.profile.points.map(q2), edges: op.profile.edges.map(e => e[0] === 'line' ? e : ['arc', ...q2(e.slice(1))]) };
    return { ...op, name: `${op.name}_${tag}`, from: clean(Math.min(a, b)), to: clean(Math.max(a, b)), profile: pr };
  });
  for (const f of doc.features) {
    if (f.suppressed || f.type === 'sketch' || f.type === 'plane') continue;
    const seen = state.seen[f.id];
    try {
      if (built.errors[f.id]) throw new Error('it was not built');
      let made;
      if (f.type === 'pad' || f.type === 'pocket') {
        const sk = state.sketches[f.sketch];
        let [a, b] = seen.range;
        made = prisms(f.type, f.name, regions(sk.sketch, sk.name), onto(sk.frame), a, b);
      } else if (f.type === 'hole') {
        const type = f.holeType || 'simple', last = f.limit?.mode === 'last', r = V(f.diameter) / 2;
        if (type !== 'simple' && type !== 'counterbored') throw new Error(`a ${type} hole cannot be written yet`);
        if (f.bottom === 'v' && !last) throw new Error('a pointed bottom cannot be written yet');
        made = seen.at.flatMap((p, i) => {
          const parts = type === 'counterbored' ? [{ r: V(f.headDiameter) / 2, from: 0, to: V(f.headDepth) }] : [];
          parts.push({ r, from: parts.length ? parts[0].to : 0, to: seen.depth, through: last });
          const t = f.thread && { diameter: Number(String(f.thread.designation).replace(/^M/, '')), pitch: V(f.thread.pitch), depth: V(f.thread.depth) };
          return bore(i ? `${f.name}_${i + 1}` : f.name, p, seen.d, parts, box, t);
        });
      } else if (f.type === 'rectpattern' || f.type === 'circpattern' || (f.type === 'mirror' && f.features?.length)) {
        if (!f.features?.length) throw new Error('a pattern of the whole body cannot be written yet');
        const moves = f.type === 'rectpattern' ? seen.shifts.map(s => p => add(p, s))
          : f.type === 'circpattern' ? seen.turns.map(a => turn(seen.axis, a)) : [p => sub(p, mul(seen.plane.n, 2 * dot(sub(p, seen.plane.o), seen.plane.n)))];
        made = f.features.flatMap(id => moves.flatMap((T, i) => shifted(rows[id] || [], T, i + 2)));
        rows[f.id] = made;
      } else throw new Error(`${f.type} has no counterpart in the CATPart writer yet`);
      if (!rows[f.id]) rows[f.id] = made;
      ops.push(...made);
    } catch (e) { const x = new Error(`${f.name}: ${e.message}`); x.feature = f.id; throw x; }
  }
  return { schema: 'catre.plan/1', name: doc.name || 'Part', operations: unique(ops) };
}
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
const fresh = p => `${p}${Date.now().toString(36)}${(serial++).toString(36)}`;
export function sketchOf(profile) {
  const entities = [], point = (x, y) => { const e = { id: fresh('p'), type: 'point', x, y }; entities.push(e); return e.id; };
  if (profile.circle) { const [x, y, r] = profile.circle; entities.push({ id: fresh('c'), type: 'circle', c: point(x, y), r }); return entities; }
  const ids = profile.points.map(p => point(...p)), n = ids.length;
  profile.edges.forEach((e, i) => {
    const j = (i + 1) % n;
    if (e[0] === 'line') { entities.push({ id: fresh('l'), type: 'line', p1: ids[i], p2: ids[j] }); return; }
    const q = arc3(profile.points[i], e.slice(1), profile.points[j]), c = point(...q.c.map(clean));
    entities.push({ id: fresh('a'), type: 'arc', c, p1: q.sweep > 0 ? ids[i] : ids[j], p2: q.sweep > 0 ? ids[j] : ids[i] });
  });
  return entities;
}
export function toFeatures(plan) {
  const out = [];
  let planes = 0;
  plan.operations.forEach(op => {
    const s = fresh('s'), add = (support, entities) => out.push({ id: s, type: 'sketch', name: `Sketch.${out.filter(f => f.type === 'sketch').length + 1}`, support, entities, constraints: [] });
    let support = op.plane;
    if (op.plane === 'frame') {
      const [o, h, v] = op.frame, n = [h[1] * v[2] - h[2] * v[1], h[2] * v[0] - h[0] * v[2], h[0] * v[1] - h[1] * v[0]], own = frameFor(o, n);
      const base = AXES.find(([q]) => Math.abs(Math.abs(dot(n, PLANES[q].n)) - 1) < 1e-9);
      if (!base) throw new Error(`${op.name}: its sketch lies on a slanted plane`);
      const p = PLANES[base[0]], id = fresh('q'), way = dot(n, p.n), map = q => to2(p, add3(o, h, v, q)).map(clean);
      void own;
      out.push({ id, type: 'plane', name: `Plane.${++planes}`, mode: 'offset', ref: base[0], offset: clean(dot(o, p.n)) });
      support = id;
      const pr = op.profile.circle ? { circle: [...map(op.profile.circle), op.profile.circle[2]] } : { points: op.profile.points.map(map), edges: op.profile.edges.map(e => e[0] === 'line' ? e : ['arc', ...map(e.slice(1))]) };
      op = { ...op, profile: pr, from: way > 0 ? op.from : -op.to, to: way > 0 ? op.to : -op.from };
    }
    if (op.kind === 'hole') {
      add('XY', [{ id: fresh('p'), type: 'point', x: op.x, y: op.y, hole: true }]);
      if (op.placed) throw new Error(`${op.name}: a hole from another side is not taken over yet`);
      out.push({ id: fresh('f'), type: 'hole', name: op.name, sketch: s, reverse: true, diameter: op.diameter, limit: op.depth === null ? { mode: 'last' } : { mode: 'dim', value: op.depth },
        ...(op.counterbore ? { holeType: 'counterbored', headDiameter: op.counterbore[0], headDepth: op.counterbore[1] } : {}), ...(op.thread ? { thread: { designation: `M${op.thread.diameter}`, depth: op.thread.depth, pitch: op.thread.pitch } } : {}) });
      return;
    }
    add(support, sketchOf(op.profile));
    const pad = op.kind === 'pad', two = clean(-op.from), one = clean(op.to);
    out.push({ id: fresh('f'), type: op.kind, name: op.name, sketch: s, reverse: !pad, limit1: { mode: op.through && one > 5000 ? 'last' : 'dim', value: one > 5000 ? 0 : one },
      limit2: { mode: op.through && two > 5000 ? 'last' : 'dim', value: two > 5000 ? 0 : two } });
  });
  return out;
}
const add3 = (o, h, v, q) => add(add(o, mul(h, q[0])), mul(v, q[1]));

// ------------------------------------------------------------ the proof
// Builds the plan and measures what it has too much and too little against the solid.
export function verify(K, plan, shape) {
  const r = new K.constructor(K.oc).build({ features: toFeatures(plan), parameters: [] });
  const bad = Object.values(r.errors)[0];
  if (bad || !r.state.body) return { ok: false, why: bad || 'nothing was built' };
  const mine = r.state.body.shape, v = K.volume(shape), w = K.volume(mine);
  const left = (a, b) => { const op = new K.oc.BRepAlgoAPI_Cut(a, b); return Math.abs(K.volume(op.Shape())); };
  const more = left(mine, shape), less = left(shape, mine), ok = more < 1e-6 * v + 1e-4 && less < 1e-6 * v + 1e-4;
  return { ok, volume: v, planned: w, more, less, ...(ok ? {} : { why: `the rebuilt solid differs by ${(more + less).toFixed(3)} mm³` }) };
}

// The strongest plan there is: the features themselves, else layers read from the solid.
export function planFor(K, doc, built) {
  if (!built.state.body) throw new Error('there is no solid yet');
  const shape = built.state.body.shape, tried = [];
  try {
    const plan = fromFeatures(K, doc, built), proof = verify(K, plan, shape);
    if (proof.ok) return { plan, proof, how: 'features' };
    tried.push(proof.why);
  } catch (e) { tried.push(e.message); }
  try {
    const plan = recognise(K, shape, doc.name), proof = verify(K, plan, shape);
    if (proof.ok) return { plan, proof, how: 'solid', because: tried[0] };
    tried.push(proof.why);
  } catch (e) { tried.push(K.why(e)); }
  return { plan: null, tried };
}
