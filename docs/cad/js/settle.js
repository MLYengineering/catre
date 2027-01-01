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

// { plan, features, shape, errors, same, tried, upto }. `solid` is the stored solid, or null where it does not read.
// Where the work object stands before later features, a part stores the solid up to there. `upto` counts the features of
// the document that stand before it.
export function settle(K, plan, solid, loose = p => p) {
  const ways = readings(plan) || [{ ...plan, operations: plan.operations.map(({ either, ...op }) => ({ ...op, ...either?.[0] })) }];
  let first = null;
  const build = (p, whole = true) => {
    const features = toFeatures(p), last = whole ? -1 : p.operations.findIndex(o => o.name === plan.current), upto = last < 0 ? features.length : toFeatures({ ...p, operations: p.operations.slice(0, last + 1) }).length, { state, errors } = K.build({ features, parameters: [] }, upto), shape = K.solids(state).find(([id]) => id === 'main')?.[1].shape || null;
    return { plan: p, features, shape, errors, ...(upto < features.length ? { upto } : {}), count: Object.keys(errors).length };
  };
  for (const p of solid ? ways : ways.slice(0, 1)) for (const whole of plan.current ? [false, true] : [true]) {
    let r = build(p, whole);
    // A sketch whose face has another name here stands in its own place instead.
    if (r.count) { const q = build(loose(p), whole); if (q.count < r.count) r = q; }
    if (solid && r.shape && !r.count && same(K, r.shape, solid)) return { ...r, same: true, tried: ways.length };
    if (!first || r.count < first.count) first = r;
  }
  return { ...first, same: false, tried: ways.length };
}
