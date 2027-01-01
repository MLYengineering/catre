// Where a CATPart does not say to which side something goes, its stored solid does: every reading is built and the one
// that gives that solid is taken. What no reading gives stays open, and the plan says so.
import { toFeatures } from './plan.js';

const MOST = 64;                                   // readings that are built for one part

// Several plans from one, each with one reading of every operation that has `either`.
export function readings(plan) {
  let all = [[]];
  for (const op of plan.operations) {
    const { either, ...plain } = op, ways = either?.length ? either : [{}];
    all = all.flatMap(list => ways.map(w => [...list, { ...plain, ...w }]));
    if (all.length > MOST) return null;
  }
  return all.map(list => ({ ...plan, operations: list }));
}

// Two solids are the same as far as sums can tell: volume, area, middle and how the material lies around it. Volume and
// middle alone do not do: two corners cut off along one diagonal or along the other agree in both.
export function same(K, a, b) {
  const [p, q] = [a, b].map(s => K.props(s)), size = Math.cbrt(q.volume) || 1, most = Math.max(...q.inertia.map(Math.abs));
  return Math.abs(p.volume - q.volume) < 2e-5 * q.volume && Math.abs(p.area - q.area) < 1e-4 * q.area && Math.hypot(...p.cog.map((x, i) => x - q.cog[i])) < 1e-4 * size
    && [...p.inertia, ...p.leaning].every((x, i) => Math.abs(x - [...q.inertia, ...q.leaning][i]) < 1e-4 * most);
}

// The same plan with every solid that has no features built from its faces, once, for all readings. What does not close says why.
export function embodied(K, plan) {
  return { ...plan, operations: plan.operations.map(({ solid, ...op }) => {
    if (op.kind !== 'solid') return op;
    try { const { shape, tags } = K.fromStored(solid); return { ...op, brep: K.brep(shape), tags, box: K.inside(shape, solid.box) }; } catch (e) { return { ...op, why: `its faces do not give a solid: ${K.why(e)}` }; }
  }) };
}
// Solids alone, which are no features in CATIA either.
export const imported = plan => plan.operations.length > 0 && plan.operations.every(op => op.kind === 'solid' || op.kind === 'body');

// { plan, features, shape, errors, same, tried, doubts }. `solid` is the stored solid, or null where it does not read. `bodies` says of
// how many bodies it is. One is that of the PartBody, or of the only body there is. Several are compared together.
export function settle(K, plan, solid, loose = p => p, bodies = 1) {
  plan = embodied(K, plan);
  // A solid that reaches out of the box stored beside it was not read rightly.
  const doubts = plan.operations.filter(op => op.box === false).map(op => `${op.name}: its faces reach out of the box that CATIA stored beside them`);
  const ways = readings(plan) || [{ ...plan, operations: plan.operations.map(({ either, ...op }) => op) }];
  let first = null;
  const build = p => {
    const features = toFeatures(p), { state, errors } = K.build({ features, parameters: [] }), all = K.solids(state), one = all.find(([id]) => id === 'main') || (all.length === 1 ? all[0] : null), shape = bodies > 1 && all.length ? K.together(all.map(([, b]) => b)) : one?.[1].shape || null;
    return { plan: p, features, shape, errors, count: Object.keys(errors).length };
  };
  for (const p of solid ? ways : ways.slice(0, 1)) {
    let r = build(p);
    // A sketch whose face has another name here stands in its own place instead.
    if (r.count) { const q = build(loose(p)); if (q.count < r.count) r = q; }
    if (solid && r.shape && !r.count && same(K, r.shape, solid)) return { ...r, same: true, tried: ways.length, doubts };
    if (!first || r.count < first.count) first = r;
  }
  return { ...first, same: false, tried: ways.length, doubts };
}
