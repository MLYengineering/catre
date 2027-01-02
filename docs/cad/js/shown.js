// The displayed mesh as a judge of a rebuilt solid (H-234). CATIA takes the corners of its mesh from the faces of the
// body, so a solid is the one shown if
//   every corner lies on its skin                     (off)
//   the three corners of a triangle share a face, or   (torn: a hole that is missing leaves its wall behind)
//   its middle is as near to the skin as a chord is
//   every sharp edge has corners on it                (bare: what CATIA does not show)
// and, where the mesh is closed,
//   every face holds a triangle                       (blank)
//   the volumes differ by no more than chords explain (spare: the difference over what a hexagon would take away)
// A circle shown as an octagon passes, and so does a mesh that lacks faces. Volume and middle would fail on both.
//
//     judge(K, shape, { points, triangles }) -> { verdict: 'same' | 'other' | null, off, torn, bare, ... }
//
// It compares with what is shown. A cached display is no proof of the features.
const sub = (a, b) => a.map((x, i) => x - b[i]), dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0), len = a => Math.hypot(...a);
const along = (a, d, k) => a.map((x, i) => x - k * d[i]), unit = a => { const n = len(a) || 1; return a.map(x => x / n); };
const inside = (p, [lo, hi], t) => p.every((x, i) => x > lo[i] - t && x < hi[i] + t);

export const MOST = 300;                            // triangles that are looked at
const CHORD = .12;                                  // an octagon is .0995 of its side away from its circle

// The direction out of a plane or a cylinder at a point, without its sign. Of other faces nothing is said.
function normal(i, p) {
  if (i.kind === 'plane') return i.n;
  if (i.kind !== 'cylinder') return null;
  const w = sub(p, i.o); return unit(along(w, i.d, dot(w, i.d)));
}
// Two faces of the modeller on one plane or one cylinder are one face in CATIA.
function carrier(i) {
  if (i.kind === 'plane') return ['plane', i.n, i.at];
  return i.kind === 'cylinder' ? ['cylinder', i.d, i.o, i.r] : null;
}
function one(a, b, t) {
  if (!a || !b || a[0] !== b[0] || Math.abs(dot(a[1], b[1])) < 1 - 1e-9) return false;
  const w = sub(b[2], a[2]), h = dot(w, a[1]);
  return a[0] === 'plane' ? Math.abs(h) < t : Math.abs(a[3] - b[3]) < t && len(along(w, a[1], h)) < t;
}

// A quick no for a point and a plane or a cylinder, before the modeller measures.
function far(i, p, t) {
  if (i.kind === 'plane') return Math.abs(dot(sub(p, i.at), i.n)) > t;
  if (i.kind !== 'cylinder') return false;
  const w = sub(p, i.o); return Math.abs(len(along(w, i.d, dot(w, i.d))) - i.r) > t;
}

export function judge(K, shape, { points = [], triangles = [], closed = false } = {}, { tol = null, most = MOST } = {}) {
  if (!shape || triangles.length < 4) return { verdict: null, why: 'no mesh to compare with' };
  const used = [...new Set(triangles.flat())].map(i => points[i]);
  const ends = f => [0, 1, 2].map(i => used.reduce((m, p) => f(m, p[i]), used[0][i])), size = len(sub(ends(Math.max), ends(Math.min)));
  const t = tol ?? Math.max(2e-3, 2e-5 * size), vertex = p => new K.oc.BRepBuilderAPI_MakeVertex(K.pnt(p)).Vertex();
  const faces = K.faces(shape).map(f => { const i = K.faceInfo(f); return { f, i, box: K.box(f), on: carrier(i), t: i.kind === 'plane' || i.kind === 'cylinder' ? t : Math.max(t, 2e-2) }; }).filter(x => x.box);
  faces.forEach((x, k) => { x.id = faces.findIndex((y, j) => j === k || one(x.on, y.on, t)); });
  // 1. and 2. The faces each corner lies on.
  const step = Math.max(1, Math.ceil(triangles.length / most)), some = triangles.filter((_, i) => i % step === 0), held = new Map();
  const on = i => {
    if (!held.has(i)) {
      const v = vertex(points[i]), ids = new Set();
      for (const { f, i: about, box, id, t: s } of faces) if (!ids.has(id) && inside(points[i], box, s) && !far(about, points[i], s) && K.gap(v, f) < s) ids.add(id);
      held.set(i, ids);
    }
    return held.get(i);
  };
  const skin = (p, d) => { const v = vertex(p); return faces.some(x => inside(p, x.box, d) && !far(x.i, p, d) && K.gap(v, x.f) < d); };
  let torn = 0;
  for (const tri of some) {
    const [a, b, c] = tri.map(on); if (!a.size || !b.size || !c.size || [...a].some(x => b.has(x) && c.has(x))) continue;
    const [p, q, r] = tri.map(i => points[i]), side = Math.min(len(sub(p, q)), len(sub(q, r)), len(sub(r, p)));     // the shortest: a long profile has long triangles
    if (!skin(p.map((x, i) => (x + q[i] + r[i]) / 3), Math.max(t, CHORD * side))) torn++;
  }
  const off = [...held.values()].filter(s => !s.size).length;
  // 3. Sharp edges between planes and cylinders. Where two faces run into one another CATIA may set no corner.
  const seen = [];
  for (const x of faces) for (const e of K.edges(x.f)) { const s = seen.find(y => y.e.IsSame(e)); if (s) s.at.push(x); else seen.push({ e, at: [x] }); }
  let edges = 0, bare = 0;
  for (const { e, at } of seen) {
    const [a, b] = [at[0], at.find(x => x !== at[0])]; if (!b) continue;
    const c = K.edgeInfo(e), box = K.box(e), [m, n] = [normal(a.i, c.at), normal(b.i, c.at)];
    if (!box || !m || !n || Math.abs(dot(m, n)) > .9998 || c.length < 10 * t) continue;
    edges++;
    const near = c.kind === 'line' ? p => { const w = sub(p, c.p1), h = dot(w, c.d); return h > -t && h < c.length + t && len(along(w, c.d, h)) < t; }
      : c.kind === 'circle' ? p => { const w = sub(p, c.c), h = dot(w, c.d); return Math.abs(h) < t && Math.abs(len(along(w, c.d, h)) - c.r) < t; }
        : p => K.gap(vertex(p), e) < Math.max(t, 2e-2);
    // A union may leave a seam between two faces of one plane. The edge runs on past it, and CATIA sets no corner there.
    const ids = y => [...new Set(y.at.map(x => x.id))].sort().join(), mine = ids({ at }), on2 = p => seen.some(y => y.e !== e && ids(y) === mine && (q => q.kind === 'line' && Math.abs(dot(q.d, c.d)) > 1 - 1e-9 && [q.p1, q.p2].some(r => len(sub(r, p)) < t))(K.edgeInfo(y.e)));
    const need = c.full ? 3 : c.kind === 'line' ? 2 - [c.p1, c.p2].filter(on2).length : 2; let k = 0;
    for (const p of used) if (inside(p, box, Math.max(t, 2e-2)) && near(p) && ++k >= need) break;
    if (k < need) bare++;
  }
  // 4. and 5. A mesh without a gap shows every face, and holds the volume but for its chords.
  let blank = 0, spare = null;
  if (closed) {
    const shown = new Set(some.flatMap(tri => { const [a, b, c] = tri.map(on); return [...a].filter(x => b.has(x) && c.has(x)); }));
    const large = new Map(); for (const x of faces) large.set(x.id, (large.get(x.id) || 0) + x.i.area);
    for (const [id, area] of large) {
      if (shown.has(id) || area < 100 * t * size) continue;
      const own = faces.filter(x => x.id === id), lies = i => own.some(x => inside(points[i], x.box, x.t) && !far(x.i, points[i], x.t) && on(i).has(id));
      if (!triangles.some(tri => tri.every(lies))) blank++;
    }
    let held6 = 0; for (const tri of triangles) { const [a, b, c] = tri.map(i => points[i]); held6 += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0]); }
    // A hexagon lies on average .09 of the radius inside its circle, an octagon .05. Of a face without a radius its narrow side is taken.
    const chords = faces.reduce((s, { i, box }) => s + (i.kind === 'plane' ? 0 : i.area * .09 * (i.r ?? [0, 1, 2].map(k => box[1][k] - box[0][k]).sort((a, b) => a - b)[1])), 0);
    spare = Math.abs(K.volume(shape) - Math.abs(held6) / 6) / (chords + t * faces.reduce((s, x) => s + x.i.area, 0));
  }
  return { verdict: off || torn || bare || blank || spare > 1 ? 'other' : 'same', off, corners: held.size, torn, triangles: some.length, bare, edges, blank, spare, tolerance: t };
}
