// Where a CATPart does not say to which side something goes, its stored solid does: every reading is built and the one
// that gives that solid is taken. What no reading gives stays open, and the plan says so.
import { toFeatures } from './plan.js';
import { judge } from './shown.js';
import { flats } from './planes.js';

const MOST = 64;                                   // readings that are built for one part

// Several plans from one, each with one reading of every operation that has `either`. `check` holds what a counted rule says
// first and what else could be: it is built only where that does not give the solid, and goes first where there are too many.
export function readings(plan, rules = true) {
  let all = [[]];
  for (const op of plan.operations) {
    const { either, check, ...plain } = op, ways = (either?.length ? either : [{}]).flatMap(w => (rules && check?.length ? check : [{}]).map(c => ({ ...w, ...c })));
    all = all.flatMap(list => ways.map(w => [...list, { ...plain, ...w }]));
    if (all.length > (rules ? MOST / 2 : MOST)) return rules ? readings(plan, false) : null;
  }
  return all.map(list => ({ ...plan, operations: list }));
}

// Two solids are the same: volume, area, middle and how the material lies around it, and the edges of each lie on the faces
// of the other. Volume and middle alone do not do: two corners cut off along one diagonal or along the other agree in both.
// Sums alone do not either: a small hole in a large plate moves none of them by as much as they may differ.
// What differs by the quick measure is measured finely before it counts.
// CATIA makes a loft or a tube to about 0.0001 mm only, so of a small part with much surface the volume may differ by more than its share:
// by a skin of 0.00003 mm (H-261, a part of 527 mm³ that is right in every step differs by 0.03).
const off = (v, volume, area) => Math.abs(v - volume) > Math.max(2e-5 * volume, 3e-5 * area);
export const same = (K, a, b) => alike(K, a, b) || alike(K, a, b, true);
function alike(K, a, b, fine) {
  const [p, q] = [a, b].map(s => K.props(s, fine)), size = Math.cbrt(q.volume) || 1, most = Math.max(...q.inertia.map(Math.abs));
  return !off(p.volume, q.volume, q.area) && Math.abs(p.area - q.area) < 1e-4 * q.area && Math.hypot(...p.cog.map((x, i) => x - q.cog[i])) < 1e-4 * size
    && [...p.inertia, ...p.leaning].every((x, i) => Math.abs(x - [...q.inertia, ...q.leaning][i]) < 1e-4 * most) && lies(K, a, b) && lies(K, b, a);
}
const NEAR = 0.01;                                 // mm. CATIA and the modeller cut the same faces into different edges
// The middle and the ends of every edge of one solid lie on the faces of the other.
function lies(K, a, b) {
  const [mine, other] = [a, b].map(s => K.edges(s).flatMap(e => { const q = K.edgeInfo(e); return [q.at, q.p1, q.p2]; })), cell = p => p.map(x => Math.round(x / NEAR)).join(), seen = new Set(other.map(cell)), left = [...new Map(mine.map(p => [cell(p), p])).entries()].filter(([c]) => !seen.has(c)), skin = left.length && K.together(K.faces(b).map(shape => ({ shape })));
  return left.every(([, p]) => K.gap(new K.oc.BRepBuilderAPI_MakeVertex(K.pnt(p)).Vertex(), skin) < NEAR);
}

// A Pocket or Hole that runs to the last or next face, with a length or nothing on its other side.
const open = l => l?.mode === 'last' || l?.mode === 'next', runs = f => !f.suppressed && (f.type === 'pocket' ? !f.symmetric && open(f.limit1) !== open(f.limit2) : f.type === 'hole' && open(f.limit));
// Where such a cut meets nothing ahead of its sketch CATIA cuts the other way, in 14 and 11 public designs (H-199). Gives the
// features with those turned round, or null where each of them cuts something, or nothing either way.
// `closing`: what lies ahead counts only where it closes the whole outline. CATIA cut the other way past a slanted rib that
// stood in front of a part of the outline, in 4 public designs (H-199).
export function ahead(K, features, upto = features.length, closing = false) {
  let list = features, found = false; const size = k => { const s = K.cache[k]?.state.body?.shape; return s ? K.volume(s) : 0; };
  const nothing = k => { K.build({ features: list, parameters: [] }, k + 1); const c = K.cache[k], v = k ? size(k - 1) : 0; return /meets no material|leave no thickness|nothing of the part is left/.test(c?.error || '') || !c?.error && v > 0 && Math.abs(size(k) - v) < 1e-9 * v; };
  // The cut as far as it can go, without the material it meets: is there a way through from the sketch to its end?
  const through = k => {
    const f = list[k], last = l => open(l) ? { mode: 'last', value: 0 } : l, far = list.map((g, i) => i === k ? { ...g, ...(g.limit ? { limit: last(g.limit) } : { limit1: last(g.limit1), limit2: last(g.limit2) }) } : g);
    K.build({ features: far, parameters: [] }, k + 1); const c = K.cache[k], before = k && K.cache[k - 1]?.state.body, tools = !c?.error && c?.state.tools[f.id]?.tools, frame = c?.state.sketches[f.sketch]?.frame; if (!before || !tools || !frame) return false;
    return tools.some(t => { const [lo, hi] = K.along(t.shape, frame), up = hi > -lo, end = up ? hi : lo; let rest; try { rest = K.pieces(K.boolean('Cut', t, [before], `${f.id}:through`)); } catch { return false; /* all of it is material */ } return rest.some(q => { const [a, b] = K.along(q.shape, frame); return up ? a < 1e-4 && b > end - 1e-4 : b > -1e-4 && a < end + 1e-4; }); });
  };
  const idle = k => nothing(k) || closing && through(k);
  // Several outlines of one sketch are one feature in CATIA and several here, named B, B_2, B_3. CATIA decides for the whole profile:
  // where one of them turns they all do, also those with a wall ahead. So it was in a public design with four circles (H-199).
  const ends = f => JSON.stringify([f.type, f.reverse, f.limit, f.limit1, f.limit2]), base = k => { const m = /^(.*)_\d+$/.exec(list[k].name || ''); return m && list.slice(0, k).some(g => g.name === m[1] && ends(g) === ends(list[k])) ? m[1] : list[k].name; }, done = new Set();
  for (let k = 0; k < upto; k++) if (runs(list[k]) && !done.has(k) && idle(k)) {
    const kept = list, own = base(k), all = list.map((_, i) => i).filter(i => i === k || i < upto && runs(list[i]) && ends(list[i]) === ends(list[k]) && base(i) === own);
    list = list.map((f, i) => all.includes(i) ? { ...f, reverse: !f.reverse } : f); if (idle(k) || K.cache[k]?.error) list = kept; else { found = true; all.forEach(i => done.add(i)); }
  }
  return found ? list : null;
}

// The same plan with every solid that has no features built from its faces, once, for all readings. What does not close says why.
export function embodied(K, plan) {
  return { ...plan, operations: plan.operations.map(({ solid, skin, ...op }) => {
    // A surface a feature works on, as CATIA stored it (H-260).
    if (skin) try { const { shape, tags } = K.skin(skin); return { ...op, brep: K.brep(shape), tags }; } catch (e) { return { ...op, why: `the stored surface does not build: ${K.why(e)}` }; }
    if (op.kind !== 'solid') return op;
    try { const { shape, tags } = K.fromStored(solid); return { ...op, brep: K.brep(shape), tags, flat: flats({ solid }), box: K.inside(shape, solid.box) }; } catch (e) { return { ...op, why: `its faces do not give a solid: ${K.why(e)}` }; }
  }) };
}
// Solids alone, which are no features in CATIA either.
export const imported = plan => plan.operations.length > 0 && plan.operations.every(op => op.kind === 'solid' || op.kind === 'body');

const plainly = ({ other, ...r }) => r;
// { plan, features, shape, errors, same, tried, doubts, upto }. `solid` is the stored solid, or null where it does not read. `bodies` says of
// how many bodies it is. One is that of the PartBody, or of the only body there is. Several are compared together.
// Where the work object stands before later features, a part stores the solid up to there. `upto` counts the features of
// the document that stand before it.
// Where the stored solid does not read, `mesh` is what the part displays (H-234), all its bodies together. It can tell as well.
export function settle(K, plan, solid, loose = p => p, bodies = 1, mesh = null) {
  const by = solid ? 'solid' : mesh?.triangles?.length ? 'mesh' : null; let judged = !!solid;
  const right = shape => { if (solid) return same(K, shape, solid); const { verdict } = judge(K, shape, mesh); if (verdict) judged = true; return verdict === 'same'; };
  plan = embodied(K, plan);
  // A solid that reaches out of the box stored beside it was not read rightly.
  const doubts = plan.operations.filter(op => op.box === false).map(op => `${op.name}: its faces reach out of the box that CATIA stored beside them`);
  const ways = readings(plan) || [{ ...plan, operations: plan.operations.map(({ either, check, ...op }) => ({ ...op, ...either?.[0], ...check?.[0] })) }];
  let first = null;
  const build = (p, whole = true) => {
    const plain = toFeatures(p), last = whole ? -1 : p.operations.findIndex(o => o.name === plan.current), upto = last < 0 ? plain.length : toFeatures({ ...p, operations: p.operations.slice(0, last + 1) }).length, shown = features => { const { state, errors } = K.build({ features, parameters: [] }, upto), all = K.solids(state), one = all.find(([id]) => id === 'main') || (all.length === 1 ? all[0] : null), shape = (bodies > 1 || by === 'mesh' && all.length > 1) && all.length ? K.together(all.map(([, b]) => b)) : one?.[1].shape || null;
    // A body that holds an imported solid alone can stand unseen beside the body that is shown. Its own faces built it, so there is
    // nothing about it that the shown solid could decide. The PartBody can be such a one, or be empty beside several others.
    const own = { main: [] }; let at = 'main'; for (const o of p.operations) if (o.kind === 'body') own[at = o.name] ||= []; else own[at].push(o);
    const named = id => id === 'main' ? id : features.find(f => f.id === id)?.name, alone = id => own[named(id)]?.length && own[named(id)].every(o => o.kind === 'solid');
    // One with features has to give the result that CATIA stored of it, by volume, area and centroid (H-260).
    const given = ([id, b]) => { const w = plan.results?.[id === 'main' ? 'PartBody' : named(id)]; if (!w) return false; const q = K.props(b.shape, true); return !off(q.volume, w[0], w[1]) && Math.abs(q.area - w[1]) < 1e-4 * w[1] && Math.hypot(...q.cog.map((x, i) => x - w[2 + i])) < 1e-4 * Math.cbrt(w[0]); };
    const apart = by === 'solid' && bodies === 1 && all.length > 1 && !p.operations.some(o => o.body && !o.into), other = apart ? all.filter(([id]) => one ? id !== one[0] : true).map(([id, b]) => ({ shape: b.shape, rest: () => all.every(q => q[0] === id || alone(q[0]) || given(q)) })) : [];
    return { plan: p, features, shape, other, errors, mixed: features.filter(f => state.seen[f.id]?.mixed).map(f => f.name), ...(upto < features.length ? { upto } : {}), count: Object.keys(errors).length }; };
    const { other, ...r } = shown(plain); if (by && !r.count) { if (r.shape && right(r.shape)) return { ...r, right: true }; const hit = other.find(o => right(o.shape) && o.rest()); if (hit) return { ...r, shape: hit.shape, right: true }; }
    if (!plain.some(runs)) return r;
    let q = r; const turned = ahead(K, plain, upto); if (turned) { q = plainly(shown(turned)); if (by && q.shape && !q.count && right(q.shape)) return { ...q, right: true }; }
    const closed = by && ahead(K, plain, upto, true); if (closed) { const c = plainly(shown(closed)); if (c.shape && !c.count && right(c.shape)) return { ...c, right: true }; }
    return q;
  };
  // Names first. Where they lead to no such solid, the places where faces and edges lay when they were picked.
  const placed = by && plan.places ? ways.slice(0, 16).map(p => ({ ...p, placed: true })) : [];
  for (const p of by ? [...ways, ...placed] : ways.slice(0, 1)) for (const whole of plan.current ? [false, true] : [true]) {
    let r = build(p, whole);
    // A sketch whose face has another name here stands in its own place instead.
    if (r.count) { const q = build(loose(p), whole); if (q.count < r.count) r = q; }
    const { right: fits, ...rest } = r; r = rest; if (fits) return { ...r, same: true, by, judged, tried: ways.length, doubts };
    if (!first || r.count < first.count) first = r;
  }
  // Without a name only the place was left to find a face by, and the solid does not bear it out.
  const blind = by ? plan.operations.filter(op => !op.off && [...(op.edges || []), ...(op.faces ? op.faces.map(t => [t]) : [])].some(e => !e.length || e.some(t => !t.feature))).map(op => `${op.name}: a face or edge it works on has no name that is known here`) : [];
  const corners = by ? (first.mixed || []).map(n => `${n}: hollow and outer edges meet in its corners, and no record shows how CATIA rounds them`) : [];
  return { ...first, same: false, by, judged, tried: ways.length, doubts: [...doubts, ...blind, ...corners] };
}
