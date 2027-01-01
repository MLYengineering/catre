// The constraints of an opened CATPart. `plan.sketches` holds each sketch the way tools.sketch197 reads it, `plan.drawn` names the
// sketch of each operation. An outline is built from the solid side of the plan, so its elements have other names here. Each one
// is found again by where it lies in the part. What is found takes its constraints along, and only those the drawing fulfils.
import { Solver, FIXED } from './solver.js';
import { to2, to3, dot } from './geom.js';

const NEAR = 1e-4, HOLDS = 1e-3;                   // mm
const TURNED = { horizontal: 'vertical', vertical: 'horizontal', distanceX: 'distanceY', distanceY: 'distanceX' };
let serial = 0; const fresh = p => `${p}t${Date.now().toString(36)}${(serial++).toString(36)}`;

// { features, taken, left, places }. `places` leads from `sketch constraint` of the part to what was made from it. `frames` are the planes of the sketches as they were built. Nothing that is drawn moves.
export function tied(features, frames, plan) {
  const count = {}; for (const k of Object.values(plan.drawn || {})) count[k] = (count[k] || 0) + 1;
  let taken = 0, left = 0; const places = {}, of = new Map(features.filter(f => f.sketch).map(f => [f.sketch, f.name])), done = new Set(), lost = new Map();
  const out = features.map(f => {
    const key = f.type === 'sketch' && plan.drawn?.[of.get(f.id)], from = key && plan.sketches?.[key]; if (!from || !frames[f.id]) return f;
    const made = one(f, frames[f.id], from, count[key] > 1); if (!made) return f;
    done.add(key); taken += made.told; lost.set(key, Math.min(made.left, lost.get(key) ?? Infinity));
    for (const [a, b] of made.from) (places[`${key} ${a}`] ||= []).push([f.id, b]);
    return { ...f, entities: made.entities, constraints: made.constraints };
  });
  for (const [k, s] of Object.entries(plan.sketches || {})) left += done.has(k) ? lost.get(k) + (s.left || 0) : s.constraints.length + (s.left || 0);
  return { features: out, taken, left, places };
}

// One sketch. `shared`: other operations were made from other outlines of it, so their elements are not missing here.
function one(f, frame, from, shared) {
  const own = { o: from.plane.o, h: from.plane.h, v: from.plane.v, n: frame.n }, put = (x, y) => to2(frame, to3(own, x, y)), far = Math.abs(dot(own.h, frame.n)) + Math.abs(dot(own.v, frame.n));
  if (far > 1e-9) return null;
  const entities = structuredClone(f.entities), near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < NEAR, theirs = new Map(from.entities.map(e => [e.id, e]));
  const spot = id => { const e = theirs.get(id); return e && put(e.x, e.y); }, mine = id => { const e = entities.find(q => q.id === id); return [e.x, e.y]; };
  const to = new Map(), elsewhere = new Set(), drawn = entities.filter(e => !e.axis && e.type !== 'point'), points = entities.filter(e => e.type === 'point' && !entities.some(l => l.axis && [l.p1, l.p2].includes(e.id)));
  const ends = (e, P) => [P(e.p1), P(e.p2)], meet = ([a, b], [c, d]) => near(a, c) && near(b, d) || near(a, d) && near(b, c);
  const middle = (e, P) => { const c = P(e.c), [a, b] = ends(e, P).map(p => Math.atan2(p[1] - c[1], p[0] - c[0])), r = Math.hypot(P(e.p1)[0] - c[0], P(e.p1)[1] - c[1]), w = a + ((b - a + 4 * Math.PI) % (2 * Math.PI)) / 2; return [c[0] + r * Math.cos(w), c[1] + r * Math.sin(w)]; };
  const turned = dot(from.plane.h, frame.h) * dot(from.plane.v, frame.v) - dot(from.plane.h, frame.v) * dot(from.plane.v, frame.h) < 0;       // a plane seen from behind
  let found = 0;
  for (const e of from.entities) {
    let hit = null;
    if (e.type === 'point') continue;
    if (e.type === 'line') hit = drawn.find(q => q.type === 'line' && meet(ends(e, spot), ends(q, mine)));
    if (e.type === 'circle') hit = drawn.find(q => q.type === 'circle' && near(mine(q.c), spot(e.c)) && Math.abs(q.r - e.r) < NEAR);
    if (e.type === 'arc') { const m = { ...e, ...(turned ? { p1: e.p2, p2: e.p1 } : {}) }; hit = drawn.find(q => q.type === 'arc' && meet(ends(m, spot), ends(q, mine)) && near(mine(q.c), spot(e.c)) && near(middle(q, mine), middle(m, spot))); }
    if (hit) { to.set(e.id, hit.id); found++; if (e.c) to.set(e.c, hit.c); if (e.p1) for (const p of [e.p1, e.p2]) to.set(p, near(spot(p), mine(hit.p1)) ? hit.p1 : hit.p2); }
    else if (!e.construction && !e.axis) for (const id of [e.id, e.c, e.p1, e.p2]) if (id) elsewhere.add(id);
  }
  for (const e of from.entities) if (e.type === 'point' && !to.has(e.id)) { const hit = points.find(q => near([q.x, q.y], spot(e.id))); if (hit) { to.set(e.id, hit.id); if (hit.hole) found++; } }
  if (!found) return null;
  // An element only the constraints need is drawn as construction geometry, with its points first.
  const axis = entities.find(e => e.axis), line = e => { const [a, b] = ends(e, mine), l = Math.hypot(b[0] - a[0], b[1] - a[1]); return p => ((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / l; };
  const bring = id => {
    if (to.has(id)) return to.get(id); const e = theirs.get(id); if (!e || shared && elsewhere.has(id)) return null;
    if (e.type === 'point') { const [x, y] = spot(id), n = { id: fresh('p'), type: 'point', x, y }; entities.push(n); to.set(id, n.id); return n.id; }
    // The axis of a shaft is there already, with ends of its own.
    if (e.type === 'line' && axis && ends(e, spot).every(p => Math.abs(line(axis)(p)) < NEAR) && Math.hypot(spot(e.p1)[0] - spot(e.p2)[0], spot(e.p1)[1] - spot(e.p2)[1]) > NEAR && ![e.p1, e.p2].some(p => to.has(p))) {
      for (const [p, q] of [[e.p1, axis.p1], [e.p2, axis.p2]]) { const at = entities.find(k => k.id === q); [at.x, at.y] = spot(p); to.set(p, q); } to.set(id, axis.id); return axis.id;
    }
    if (!['line', 'circle', 'arc'].includes(e.type)) return null;
    const c = e.c && bring(e.c), [p1, p2] = e.p1 ? [e.p1, e.p2].map(bring) : []; if (e.c && !c || e.p1 && !(p1 && p2) || p1 && p1 === p2) return null;
    const n = { id: fresh(e.type[0]), type: e.type, ...(c ? { c } : {}), ...(p1 ? turned && c ? { p1: p2, p2: p1 } : { p1, p2 } : {}), ...(e.r ? { r: e.r } : {}), construction: true }; entities.push(n); to.set(id, n.id); return n.id;
  };
  // The origin and the axes of their sketch in this one: the same, another one, or elements that stand still.
  const o = put(0, 0), dirs = [put(1, 0), put(0, 1)].map(p => [p[0] - o[0], p[1] - o[1]]), along = dirs.map(d => Math.abs(d[1]) < 1e-9 ? 'H' : Math.abs(d[0]) < 1e-9 ? 'V' : null), constraints = [];
  const still = {}, fixed = k => {
    if (still[k]) return still[k];
    const at = (p, tie = true) => { const n = { id: fresh('p'), type: 'point', x: p[0], y: p[1] }; entities.push(n); if (tie) constraints.push({ id: fresh('c'), type: 'fix', refs: [n.id] }); return n.id; };
    if (k === 'O') return still[k] = Math.hypot(...o) < 1e-9 ? 'O' : at(o);
    const i = k === 'H' ? 0 : 1, name = along[i]; if (name && Math.abs(o[name === 'H' ? 1 : 0]) < 1e-9) return still[k] = name;
    const p1 = fixed('O') === 'O' ? at(o) : still.O, p2 = at([o[0] + 20 * dirs[i][0], o[1] + 20 * dirs[i][1]]), n = { id: fresh('l'), type: 'line', p1, p2, construction: true }; entities.push(n); return still[k] = n.id;
  };
  // `minted` ties are no rows of the part: the middle of a circle is the origin itself, or an element stands still because 3D holds it.
  const swapped = along[0] === 'V', level = !!along[0] && !!along[1], ofLine = id => entities.find(e => e.id === id), seen = new Set(), pairs = []; let left = 0, told = 0;
  // Each is taken if it says something here, and if the drawing fulfils it.
  const holds = c => { const s = new Solver({ entities, constraints: [c] }, Number); if (Object.keys(s.bad).length) return false; const row = s.rows.find(r => r.id === c.id); return !row || row.f(s.x).every(v => Math.abs(v) < HOLDS); };
  for (const c of from.constraints) {
    const mark = [entities.length, constraints.length, new Map(to)], refs = c.refs.map(r => FIXED[r] ? fixed(r) : bring(r)); let type = c.type;
    const back = lose => { if (lose && !c.minted) left++; entities.length = mark[0]; constraints.length = mark[1]; to.clear(); for (const [a, b] of mark[2]) to.set(a, b); for (const k of Object.keys(still)) if (!FIXED[still[k]] && !ofLine(still[k])) delete still[k]; };
    if (refs.some(r => !r)) { back(!shared); continue; }
    if (TURNED[type] && !level) { if (type.startsWith('distance')) { back(true); continue; } refs.push(fixed(type === 'horizontal' ? 'H' : 'V')); type = 'parallel'; }
    else if (TURNED[type] && swapped) type = TURNED[type];
    // Two corners that are one here, or an end on its own line, say nothing.
    if (new Set(refs).size < refs.length) { back(false); continue; }
    if (type === 'coincident' || type === 'concentric') { const [a, b] = refs.map(ofLine), has = (l, p) => l && p && [l.p1, l.p2, ...(type === 'concentric' ? [l.c] : [])].includes(p.id); if (has(a, b) || has(b, a)) { back(false); continue; } }
    const n = { id: fresh('c'), type, refs, ...(c.value === undefined ? {} : { value: Math.round(c.value * 1e9) / 1e9 }), ...(c.rim ? { rim: c.rim } : {}), ...(c.reference ? { reference: true } : {}) }, key = JSON.stringify([type, [...refs].sort(), n.value]);
    if (seen.has(key)) { back(false); continue; } if (!holds({ ...n, reference: undefined })) { back(true); continue; } seen.add(key); constraints.push(n); pairs.push([c.id, n.id]); if (!c.minted) told++;
  }
  // A distance of two lines came with `parallel`, because the solver keeps the two apart. Where both are level anyway it says nothing.
  const idle = new Solver({ entities, constraints }, Number).analyse().redundant, apart = new Set(constraints.filter(c => c.type === 'distance').map(c => [...c.refs].sort().join()));
  return { entities, constraints: constraints.filter(c => !(c.type === 'parallel' && idle.has(c.id) && apart.has([...c.refs].sort().join()))), left, told, from: pairs };
}

// ------------------------------------------------------------ and back into a part
// The constraints of a sketch for one operation of a plan, as tools.held224 takes them. `rings` are its outlines, the outer one
// first, `map` leads from the sketch to the plan. A sketch without any gives nothing, and the writer places it as it always did.
// What follows from others is left out, because CATIA calls a sketch that says something twice wrong.
const TAKES = { coincident: 'PP PL PC', concentric: 'PC CC', tangent: 'CL LC CC', parallel: 'LL', perpendicular: 'LL', horizontal: 'L', vertical: 'L', midpoint: 'PL', symmetric: 'PPL LLL', equidistant: 'LLP PPP', fix: 'P L C', length: 'L', distance: 'PP PL LL CC CL LC CP PC', distanceX: 'PP', distanceY: 'PP', radius: 'C', diameter: 'C', angle: 'LL' };
export function ties(sketch, rings, map, V, told = () => {}) {
  if (!sketch.constraints?.length) return {};
  const ent = new Map(sketch.entities.map(e => [e.id, e])), P = id => map([ent.get(id).x, ent.get(id).y]), near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-5, aids = [], out = [], round = v => Math.round(v * 1e9) / 1e9;
  // H and V of this sketch in the plan: the same, each other, or no axis there.
  const o = map([0, 0]), axis = [[1, 0], [0, 1]].map(d => { const p = map(d), w = [p[0] - o[0], p[1] - o[1]], i = Math.abs(w[1]) < 1e-9 ? 0 : Math.abs(w[0]) < 1e-9 ? 1 : -1; return i < 0 ? null : 'HV'[i]; }), way = { H: axis[0], V: axis[1] };
  const fixed = k => k === 'O' ? (near(o, [0, 0]) ? 'O' : null) : way[k] && Math.abs(o[way[k] === 'H' ? 1 : 0]) < 1e-9 ? way[k] : null;
  const names = rings.map((_, k) => k || ''), edge = id => { for (const [k, ring] of rings.entries()) { const i = ring.findIndex(c => c.id === id); if (i >= 0) return `${names[k]}e${i}`; } return null; };
  const centre = id => { const e = ent.get(id); return edge(id) ? edge(id).replace('e', 'c') : e.type === 'circle' && name(id) ? `${name(id)}c` : null; };
  const aid = (...a) => { const k = aids.findIndex(b => JSON.stringify(b) === JSON.stringify(a)); return `a${k < 0 ? aids.push(a) - 1 : k}`; };
  function name(id) {
    if (FIXED[id]) return fixed(id); const e = ent.get(id); if (!e) return null;
    if (e.type !== 'point') return edge(id) || (!e.construction && !e.axis ? null : e.type === 'line' ? aid('line', ...P(e.p1), ...P(e.p2)) : e.type === 'circle' ? aid('circle', ...P(e.c), e.r) : null);
    for (const [k, ring] of rings.entries()) for (const [i, c] of ring.entries()) {
      if (c.a && ring.length > 1 && near(map(c.a), P(id))) return `${names[k]}p${i}`;
      if ((c.kind === 'arc' || c.kind === 'circle') && near(map(c.c), P(id))) return `${names[k]}c${i}`;
    }
    return aid('point', ...P(id));
  }
  const sort = r => r === 'O' || /[pqc]\d*$/.test(r) && !/^a\d+$/.test(r) ? 'P' : r === 'H' || r === 'V' ? 'L' : r[0] === 'a' ? { line: 'L', point: 'P', circle: 'C' }[aids[+r.slice(1)][0]] : (([, k, i]) => rings[+k || 0][+i].kind === 'line' ? 'L' : ['arc', 'circle'].includes(rings[+k || 0][+i].kind) ? 'C' : '?')(r.match(/^(\d*)e(\d+)$/));
  const solver = new Solver(sketch, V), idle = solver.analyse().redundant, pair = refs => [...refs].sort().join(), apart = new Set(sketch.constraints.filter(c => c.type === 'distance' && !c.reference).map(c => pair(c.refs))), seen = new Set();
  for (const c of sketch.constraints) {
    // A distance of two lines keeps them parallel in CATIA.
    if (c.reference || idle.has(c.id) || solver.bad[c.id] || c.type === 'parallel' && apart.has(pair(c.refs))) continue;
    const before = aids.length, drop = () => { aids.length = before; }; let type = c.type, refs = c.refs.map(r => type === 'distance' && !c.rim && !FIXED[r] && ['circle', 'arc'].includes(ent.get(r)?.type) ? centre(r) : name(r));
    if (refs.some(r => !r) || new Set(refs).size < refs.length) { drop(); continue; }
    if (type === 'horizontal' || type === 'vertical') { const a = way[type === 'horizontal' ? 'H' : 'V']; if (!a || refs.length > 1) { drop(); continue; } type = a === 'H' ? 'horizontal' : 'vertical'; }
    let kinds = refs.map(sort).join(''); const good = TAKES[type]?.split(' ') || [];
    if (!good.includes(kinds)) { refs = [...refs].reverse(); kinds = refs.map(sort).join(''); } if (!good.includes(kinds)) { drop(); continue; }
    if (type === 'distanceX' || type === 'distanceY') { const a = way[type === 'distanceX' ? 'H' : 'V']; if (!a) { drop(); continue; } type = 'distance'; refs.push(a); }
    const t = [type, ...refs, ...(c.value === undefined ? [] : [round(V(c.value))])], key = JSON.stringify(t); if (seen.has(key)) { drop(); continue; } seen.add(key); out.push(t);
    // For a formula: a diameter is stored as a radius.
    if (typeof c.value === 'string') told(out.length - 1, type === 'diameter' ? `(${c.value})/2` : c.value, type === 'angle' ? 'ANGLE' : 'LENGTH', type === 'diameter' ? V(c.value) / 2 : V(c.value));
  }
  return { ties: out, ...(aids.length ? { aids: aids.map(([k, ...v]) => [k, ...v.map(round)]) } : {}) };
}
