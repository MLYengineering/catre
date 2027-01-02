// A drawing of the part: views with hidden edges, a section, centre lines, dimensions taken from the faces, a frame and a title block.
// `views` asks the modeller and gives plain numbers in millimetres of the part. `sheet` lays them out in millimetres of the paper, y upwards, as lines,
// arcs, texts and fills on named layers. `toSVG`, `toPDF` and `toDXF` write that sheet. Nothing here needs a library.
import { add, sub, mul, dot, cross, dist, unit, len } from './geom.js';

const TAU = 2 * Math.PI, EPS = 1e-5;
// To where the part is seen from, and what points to the right on the paper. Third angle has the view from the right, first angle the one from the left.
export const VIEWS = {
  front: { N: [0, -1, 0], X: [1, 0, 0] }, top: { N: [0, 0, 1], X: [1, 0, 0] }, left: { N: [-1, 0, 0], X: [0, -1, 0] }, right: { N: [1, 0, 0], X: [0, 1, 0] },
  iso: { N: unit([-0.62, -0.62, 0.48]), X: unit(cross([0, 0, 1], [-0.62, -0.62, 0.48])) },
};
const SECTIONS = { X: VIEWS.left, Y: VIEWS.front, Z: VIEWS.top };

// ------------------------------------------------------------ what the modeller sees
const flat = p => [p[0], p[1]], gap = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
// Points along a curve as a line, an arc or a row of lines.
function shaped(way) {
  const a = way[0], b = way.at(-1), m = way[way.length >> 1], w = gap(a, b), off = (p, q, r) => Math.abs((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])) / (gap(p, q) || 1);
  if (w > EPS && way.every(p => off(a, b, p) < 1e-4)) { let lo = 0, hi = 0; const d = [(b[0] - a[0]) / w, (b[1] - a[1]) / w]; for (const p of way) { const t = (p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]; lo = Math.min(lo, t); hi = Math.max(hi, t); } return { t: 'line', a: [a[0] + d[0] * lo, a[1] + d[1] * lo], b: [a[0] + d[0] * hi, a[1] + d[1] * hi] }; }
  const q = w > EPS ? b : way[Math.floor(way.length / 3)], D = 2 * (a[0] * (m[1] - q[1]) + m[0] * (q[1] - a[1]) + q[0] * (a[1] - m[1]));
  if (Math.abs(D) > 1e-9) {
    const s = p => p[0] ** 2 + p[1] ** 2, c = [(s(a) * (m[1] - q[1]) + s(m) * (q[1] - a[1]) + s(q) * (a[1] - m[1])) / D, (s(a) * (q[0] - m[0]) + s(m) * (a[0] - q[0]) + s(q) * (m[0] - a[0])) / D], r = gap(c, a);
    if (r < 1e5 && way.every(p => Math.abs(gap(c, p) - r) < 1e-4)) { const at = p => Math.atan2(p[1] - c[1], p[0] - c[0]), turn = way.slice(1).reduce((u, p, i) => { let d = at(p) - at(way[i]); d -= TAU * Math.round(d / TAU); return u + d; }, 0); return turn > 0 ? { t: 'arc', c, r, from: at(a), to: at(a) + turn } : { t: 'arc', c, r, from: at(a) + turn, to: at(a) }; }
  }
  return { t: 'poly', p: way };
}
const union = (list, e) => { const s = list.map(x => [...x]).sort((a, b) => a[0] - b[0]), o = []; for (const x of s) if (o.length && x[0] <= o.at(-1)[1] + e) o.at(-1)[1] = Math.max(o.at(-1)[1], x[1]); else o.push(x); return o; };
// Lines on one line and arcs on one circle are put together, and a hidden one goes where a visible one lies.
function joined(curves) {
  const key = c => { if (c.t === 'line') { let d = [(c.b[0] - c.a[0]), (c.b[1] - c.a[1])]; const l = Math.hypot(...d); d = d.map(x => x / l); if (d[0] < -1e-9 || Math.abs(d[0]) < 1e-9 && d[1] < 0) d = d.map(x => -x); const n = c.a[0] * -d[1] + c.a[1] * d[0]; return { d, n }; } return null; };
  const rows = [], out = [], near = (a, b, e) => Math.abs(a - b) < e;
  for (const c of curves) {
    if (c.t === 'poly') { out.push(c); continue; }
    if (c.t === 'line') { const { d, n } = key(c), row = rows.find(r => r.d && near(r.d[0], d[0], 1e-6) && near(r.d[1], d[1], 1e-6) && near(r.n, n, 1e-3)) || (rows.push({ d, n, w: {} }), rows.at(-1)), t = [c.a, c.b].map(p => p[0] * row.d[0] + p[1] * row.d[1]).sort((p, q) => p - q); (row.w[c.w] ||= []).push(t); }
    else { const row = rows.find(r => r.c && gap(r.c, c.c) < 1e-3 && near(r.r, c.r, 1e-3)) || (rows.push({ c: c.c, r: c.r, w: {} }), rows.at(-1)); let a = c.from % TAU; if (a < 0) a += TAU; const b = a + Math.min(c.to - c.from, TAU); (row.w[c.w] ||= []).push(...(b > TAU + 1e-9 ? [[a, TAU], [0, b - TAU]] : [[a, b]])); }
  }
  const less = (list, away, e) => away.reduce((l, [a, b]) => l.flatMap(([p, q]) => b <= p + e || a >= q - e ? [[p, q]] : [[p, a], [b, q]].filter(([x, y]) => y - x > e)), list);
  for (const r of rows) { const e = r.d ? 1e-3 : 1e-3 / r.r; let seen = []; for (const w of ['edge', 'smooth', 'hidden']) { const mine = less(union(r.w[w] || [], e), seen, e); seen = union([...seen, ...mine], e);
    for (const [a, b] of mine) if (r.d) { const at = t => [r.d[0] * t - r.d[1] * r.n, r.d[1] * t + r.d[0] * r.n]; out.push({ w, t: 'line', a: at(a), b: at(b) }); } else out.push({ w, t: 'arc', c: r.c, r: r.r, from: a, to: b }); } }
  // An arc over the start of the circle is one again.
  for (const c of out) if (c.t === 'arc' && c.from < 1e-9) { const k = out.findIndex(q => q !== c && q.t === 'arc' && q.w === c.w && q.to > TAU - 1e-9 && q.from > 1e-9 && gap(q.c, c.c) < 1e-3 && near(q.r, c.r, 1e-3)); if (k >= 0) { c.from = out[k].from - TAU; out.splice(k, 1); } }
  return out;
}
const boxOf = curves => { const b = [[Infinity, Infinity], [-Infinity, -Infinity]], put = p => { for (const i of [0, 1]) { b[0][i] = Math.min(b[0][i], p[i]); b[1][i] = Math.max(b[1][i], p[i]); } }; for (const c of curves) if (c.t === 'line') { put(c.a); put(c.b); } else if (c.t === 'poly') c.p.forEach(put); else for (const a of [c.from, c.to, ...[-2, -1, 0, 1, 2, 3, 4].map(k => k * Math.PI / 2).filter(a => a > c.from && a < c.to)]) put([c.c[0] + c.r * Math.cos(a), c.c[1] + c.r * Math.sin(a)]); return b; };
function project(K, shape, { N, X }, hidden) {
  const oc = K.oc, a = new oc.HLRBRep_Algo(), out = []; a.Add(shape, 0); a.Projector(new oc.HLRAlgo_Projector(new oc.gp_Ax2(K.pnt([0, 0, 0]), K.dir(N), K.dir(X)))); a.Update(); a.Hide();
  const h = new oc.HLRBRep_HLRToShape(a), take = (c, w) => { if (!c || c.IsNull()) return; oc.BRepLib.BuildCurves3d(c);
    for (const s of K.explore(c, 'EDGE')) { const q = new oc.BRepAdaptor_Curve(oc.TopoDS.Edge(s)), f = q.FirstParameter(), l = q.LastParameter(), n = q.GetType() === oc.GeomAbs_CurveType.GeomAbs_Line ? 2 : 48, way = Array.from({ length: n + 1 }, (_, i) => flat(K.xyz(q.Value(f + (l - f) * i / n)))); if (way.reduce((s, p, i) => i ? s + gap(p, way[i - 1]) : 0, 0) > EPS) out.push({ w, ...shaped(way) }); } };
  take(h.VCompound(), 'edge'); take(h.OutLineVCompound(), 'edge'); take(h.Rg1LineVCompound(), 'smooth'); if (hidden) { take(h.HCompound(), 'hidden'); take(h.OutLineHCompound(), 'hidden'); }
  return joined(out);
}
// The round faces about one axis with one radius, and how much of the circle they cover.
function rounds(K, body, threads) {
  const t = K.topology(body), out = [];
  t.faceInfo.forEach((f, i) => {
    if (f.kind !== 'cylinder') return; const h = t.sides.flatMap((s, k) => s.includes(i) ? [t.edgeInfo[k].p1, t.edgeInfo[k].p2, t.edgeInfo[k].at] : []).map(p => dot(sub(p, f.o), f.d)), lo = Math.min(...h), hi = Math.max(...h); let d = f.d, o = add(f.o, mul(f.d, lo)), l = hi - lo; if (!(l > EPS)) return;
    if (d.find(x => Math.abs(x) > 1e-9) < 0) { o = add(o, mul(d, l)); d = mul(d, -1); }
    const on = out.find(q => Math.abs(q.r - f.r) < 1e-5 && len(cross(q.d, d)) < 1e-7 && len(cross(sub(o, q.o), q.d)) < 1e-5), a = dot(o, d);
    if (on) { on.area += f.area; on.spans.push([a, a + l]); on.lo = Math.min(on.lo, a); on.hi = Math.max(on.hi, a + l); } else out.push({ hollow: f.hollow, on: f.on || f.at, o: sub(o, mul(d, a)), d, r: f.r, lo: a, hi: a + l, area: f.area, spans: [[a, a + l]] });
  });
  for (const q of out) { const share = q.area / (TAU * q.r * union(q.spans, 1e-6).reduce((s, [a, b]) => s + b - a, 0)); delete q.spans; q.full = share > .55; q.placed = q.full || q.hollow && share > .45; q.thread = (threads || []).find(k => len(cross(unit(k.d), q.d)) < 1e-7 && len(cross(sub(k.o, q.o), q.d)) < 1e-4); if (q.thread) q.thread = { nominal: q.thread.inner ? Math.round(4 * q.thread.r + 2 * q.thread.pitch) / 2 : 2 * q.thread.r, pitch: q.thread.pitch, designation: q.thread.designation }; }
  return out;
}
// Everything a sheet needs, in millimetres of the part.
export function views(K, body, { third = false, hidden = true, iso = true, section = null, threads = [] } = {}) {
  const at = name => ({ name, ...VIEWS[name], Y: cross(VIEWS[name].N, VIEWS[name].X) }), t = K.topology(body), box = K.box(body.shape), out = [];
  for (const name of ['front', third ? 'right' : 'left', 'top', ...(iso ? ['iso'] : [])]) { const v = at(name); out.push({ ...v, curves: project(K, body.shape, v, hidden && name !== 'iso') }); }
  if (section) {
    const i = 'XYZ'.indexOf(section.across), v = SECTIONS[section.across], where = section.at ?? (box[0][i] + box[1][i]) / 2, o = [0, 1, 2].map(k => k === i ? where : (box[0][k] + box[1][k]) / 2), far = { shape: K.beyond(o, v.N, K.reach(box)), names: [] }; far.names = K.faces(far.shape).map(() => 'section');
    const cut = K.boolean('Cut', body, [far], 'section'), faces = K.faces(cut.shape), Y = cross(v.N, v.X), areas = [];
    // The cut faces as the pieces of their edges. That is all a hatching needs.
    K.topology(cut).faceInfo.forEach((f, k) => { if (f.kind !== 'plane' || Math.abs(dot(f.n, v.N)) < 1 - 1e-7 || Math.abs(dot(sub(f.at, o), v.N)) > 1e-5) return;
      areas.push(K.edges(faces[k]).flatMap(e => { const q = new K.oc.BRepAdaptor_Curve(e), a = q.FirstParameter(), b = q.LastParameter(), n = q.GetType() === K.oc.GeomAbs_CurveType.GeomAbs_Line ? 1 : 64, way = Array.from({ length: n + 1 }, (_, j) => K.xyz(q.Value(a + (b - a) * j / n))).map(p => [dot(p, v.X), dot(p, Y)]); return way.slice(1).map((p, j) => [way[j], p]); })); });
    out.push({ name: 'section', across: section.across, at: where, ...v, Y, curves: project(K, cut.shape, v, false), areas });
  }
  for (const v of out) v.box = boxOf(v.curves);
  const levels = t.faceInfo.filter(f => f.kind === 'plane').map(f => ({ n: f.n, at: f.at })).filter(f => f.n.some(x => Math.abs(x) > 1 - 1e-7)).map(f => { const i = f.n.findIndex(x => Math.abs(x) > .5); return [i, f.at[i]]; });
  return { views: out, box, rounds: rounds(K, body, threads), levels: [0, 1, 2].map(i => [...new Set(levels.filter(l => l[0] === i).map(l => Math.round(l[1] * 1e5) / 1e5))].sort((a, b) => a - b)), third };
}

// ------------------------------------------------------------ the sheet
export const SHEETS = { A4: [297, 210], A3: [420, 297], A2: [594, 420], A1: [841, 594], A0: [1189, 841] };
export const SCALES = [50, 20, 10, 5, 2, 1, .5, .2, .1, .05, .02, .01, .005, .002, .001];
export const ratio = s => s >= 1 ? `${s}:1` : `1:${Math.round(1 / s)}`;
const say = x => String(Math.round(x * 1000) / 1000 + 0), TEXT = 3.5, wide = (s, h = TEXT) => s.length * h * .6;
// The widths of pens in mm, and dashes.
export const LAYERS = { edge: { pen: .5 }, smooth: { pen: .18 }, hidden: { pen: .25, dash: [3, 1.2], color: 8 }, centre: { pen: .18, dash: [7, 1.2, .8, 1.2], color: 1 }, dimension: { pen: .18, color: 5 }, hatch: { pen: .13, color: 3 }, frame: { pen: .7 }, thin: { pen: .25 }, text: { pen: .18 } };

// `own`: dimensions set by hand, {id, view, kind, a, b, off}: two places of a view in millimetres of the part, or a circle {c, r}, and where the text stands in
// millimetres of the paper from the first place. `hide`: names of dimensions that are not wanted. `after`: what stands behind the number of one, such as ±0.1.
export function sheet(data, { format = 'auto', scale = 'auto', dimensions = true, title = {}, own = [], hide = [], after = {} } = {}) {
  const V = Object.fromEntries(data.views.map(v => [v.name, v])), side = V.left || V.right, size = v => v ? [v.box[1][0] - v.box[0][0], v.box[1][1] - v.box[0][1]] : [0, 0];
  // The view that shows the section as a line gets room for its two marks, and its dimensions stand outside of them.
  const cut = V.section, on = cut && [V.front, V.top, side].find(v => Math.abs(dot(v.N, cut.N)) < 1e-9), upright = on && Math.abs(dot(cut.N, on.X)) > .5;
  const notes = dimensions ? chosen(wanted(data), hide, after) : {}, room = v => { const n = v && notes[v.name]; return n ? { left: 12 + 8 * n.v.length + (v === on && !upright ? 12 : 0), bottom: 12 + 8 * n.h.length + (v === on && upright ? 12 : 0), right: n.labels.length ? 14 + Math.max(...n.labels.map(l => wide(l.text))) : v === on && !upright ? 20 : 10, top: v === on && upright ? 20 : 10 } : { left: v === on ? 20 : 10, bottom: v === on ? 20 : 12, right: v === on ? 20 : 10, top: v === on ? 20 : 10 }; };
  const R = Object.fromEntries(Object.entries(V).map(([k, v]) => [k, room(v)])), F = size(V.front), T = size(V.top), S = size(side), I = size(V.iso), C = size(V.section), rs = R[side.name], rf = R.front, rt = R.top, rc = R.section;
  // Three columns: front and top, the side and the picture, the section. Two rows. Third angle has the top view above.
  const need = s => { const c0 = Math.max(rf.left, rt.left) + Math.max(F[0], T[0]) * s + Math.max(rf.right, rt.right), c1 = Math.max(rs.left + S[0] * s + rs.right, V.iso ? Math.min(I[0] * s, 90) + 16 : 0), c2 = V.section ? rc.left + C[0] * s + rc.right : 0, r0 = Math.max(rf.top, rs.top) + Math.max(F[1], S[1], C[1]) * s + Math.max(rf.bottom, rs.bottom) + (V.section ? 8 : 0), r1 = rt.top + T[1] * s + rt.bottom; return { c0, c1, c2, r0, r1 }; };
  const fits = (s, [w, h]) => { const n = need(s); return n.c0 + n.c1 + n.c2 <= w - 30 && n.r0 + n.r1 <= h - 20 - 36; };
  const list = format === 'auto' ? Object.keys(SHEETS) : [format], best = f => scale === 'auto' ? SCALES.find(s => fits(s, SHEETS[f])) : scale; const most = Math.max(...F, ...T, ...S), good = SCALES.find(q => most * q <= 110) ?? SCALES.at(-1);
  // The smallest sheet on which the part comes out some 50 to 110 mm large, or as near to that as one of them takes it.
  let form = list.find(f => scale === 'auto' ? best(f) >= good : fits(scale, SHEETS[f])) || list.find(f => best(f) >= good / 2.5) || list.at(-1), s = best(form) ?? SCALES.at(-1);
  const [W, H] = SHEETS[form], n = need(s), out = [], put = (w, o) => out.push({ w, ...o }), x0 = 20, y0 = 10, y1 = H - 10, spare = Math.max(0, (W - 30 - n.c0 - n.c1 - n.c2) / (V.section ? 4 : 3)), high = Math.max(0, (H - 20 - 36 - n.r0 - n.r1) / 3);
  put('frame', { t: 'line', a: [x0, y0], b: [W - 10, y0] }); put('frame', { t: 'line', a: [W - 10, y0], b: [W - 10, y1] }); put('frame', { t: 'line', a: [W - 10, y1], b: [x0, y1] }); put('frame', { t: 'line', a: [x0, y1], b: [x0, y0] });
  // Where the lower left corner of each view stands on the paper.
  const left = x0 + spare + Math.max(rf.left, rt.left), upper = data.third ? y1 - high - n.r1 - high - n.r0 : y1 - high - n.r0, lower = data.third ? y1 - high - n.r1 : upper - high - n.r1, col1 = x0 + 2 * spare + n.c0, col2 = col1 + n.c1 + spare, base = upper + Math.max(rf.bottom, rs.bottom) + (V.section ? 8 : 0), place = {};
  place.front = [left, base]; place[side.name] = [col1 + rs.left, base]; place.top = [left, lower + rt.bottom]; if (V.section) place.section = [col2 + rc.left, base];
  const is = Math.min(s, 90 / (I[0] || 1), (n.r1 - 8) / (I[1] || 1)); if (V.iso) place.iso = [col1 + Math.max(8, (n.c1 - I[0] * is) / 2), lower + Math.max(6, (n.r1 - I[1] * is) / 2)];
  for (const v of data.views) {
    const k = v.name === 'iso' ? is : s, P = p => [place[v.name][0] + (p[0] - v.box[0][0]) * k, place[v.name][1] + (p[1] - v.box[0][1]) * k]; v.P = P;
    for (const edges of v.areas || []) for (const [a, b] of hatched(edges, 3 / k)) put('hatch', { t: 'line', a: P(a), b: P(b) });
    for (const c of v.curves) put(c.w, c.t === 'line' ? { t: 'line', a: P(c.a), b: P(c.b) } : c.t === 'arc' ? { t: 'arc', c: P(c.c), r: c.r * k, from: c.from, to: c.to } : { t: 'poly', p: c.p.map(P) });
    if (v.name !== 'iso') centred(data, v, k, put); if (notes[v.name]) dimensioned(v, notes[v.name], k, put, v === on ? upright ? [12, 0] : [0, 12] : [0, 0]);
  }
  // What was set by hand. A place that is no longer one of the drawing leaves its dimension out.
  const snaps = Object.fromEntries(data.views.filter(v => v.name !== 'iso').map(v => [v.name, places(v)])); let lost = 0;
  for (const o of own) { const v = V[o.view], q = v && snaps[o.view], there = p => q.points.some(x => gap(x, p) < 1e-3); if (!v || !(o.kind === 'round' ? q.circles.some(c => gap(c.c, o.c) < 1e-3 && Math.abs(c.r - o.r) < 1e-3) : there(o.a) && there(o.b))) { lost++; continue; } measured(v, o, s, put, after[o.id] || ''); }
  if (V.section) {
    // The line of the section stands in the view that shows it as a line.
    const q = V.section, d = [dot(q.N, on.X), dot(q.N, on.Y)], along = [-d[1], d[0]].map(Math.abs), i = along[0] > .5 ? 0 : 1, w = 'XYZ'.indexOf(q.across), e = [0, 1, 2].map(j => j === w ? 1 : 0), at = q.at * (i ? dot(e, on.X) : dot(e, on.Y));
    const ends = [0, 1].map(j => { const p = on.P(i ? [at, on.box[j][1]] : [on.box[j][0], at]); p[i] += j ? 7 : -7; return p; }); put('centre', { t: 'line', a: ends[0], b: ends[1] });
    for (const [j, p] of ends.entries()) { const tail = [p[0] + d[0] * 9, p[1] + d[1] * 9]; put('thin', { t: 'line', a: tail, b: p }); arrow(put, p, [-d[0], -d[1]], 'text'); put('text', { t: 'text', at: [tail[0] + (i ? 0 : j ? 2.5 : -2.5), tail[1] + (i ? j ? 2 : -5.5 : -1.5)], text: 'A', h: 5, align: 'middle' }); }
    const c = q.P([(q.box[0][0] + q.box[1][0]) / 2, q.box[0][1]]); put('text', { t: 'text', at: [c[0], c[1] - 9], text: `A-A  (${ratio(s)})`, h: 5, align: 'middle' });
  }
  titled(put, W, { scale: ratio(s), form, third: data.third, ...title });
  // `left`: how many steps, places and circles found no room for a dimension.
  return { w: W, h: H, form, scale: s, items: out, left: notes.more || 0, lost, snaps, P: Object.fromEntries(data.views.map(v => [v.name, v.P])) };
}
// The places of a view that a dimension can start from: ends and centres, and its circles.
function places(v) {
  const points = [], circles = [], put = p => { if (!points.some(q => gap(p, q) < 1e-4)) points.push(p); }; for (const c of v.curves) { if (c.w === 'smooth') continue; if (c.t === 'line') { put(c.a); put(c.b); } else if (c.t === 'arc') { put(c.c); if (!circles.some(q => gap(q.c, c.c) < 1e-4 && Math.abs(q.r - c.r) < 1e-4)) circles.push({ c: c.c, r: c.r, full: c.to - c.from > TAU - 1e-6 }); if (c.to - c.from < TAU - 1e-6) for (const a of [c.from, c.to]) put([c.c[0] + c.r * Math.cos(a), c.c[1] + c.r * Math.sin(a)]); } else { put(c.p[0]); put(c.p.at(-1)); } } return { points, circles };
}
// Which way a dimension between two places of the paper runs, by where its text is put: beside them upright, above or below level, between them along both.
export function runs(p, q, at) { const out = i => Math.max(Math.min(p[i], q[i]) - at[i], at[i] - Math.max(p[i], q[i]), 0), x = out(0), y = out(1); return Math.abs(p[0] - q[0]) < 1e-6 ? 'v' : Math.abs(p[1] - q[1]) < 1e-6 ? 'h' : x === 0 && y === 0 ? 'free' : x > y ? 'v' : 'h'; }
// One dimension set by hand.
export function measured(v, o, k, put, after = '') {
  const line = (a, b) => put('dimension', { t: 'line', a, b }), tell = (at, text, more) => put('text', { t: 'text', at, text: text + after, h: TEXT, id: o.id, ...more });
  if (o.kind === 'round') { const c = v.P(o.c), at = [c[0] + o.off[0], c[1] + o.off[1]], w = gap(c, at) || 1, d = [(at[0] - c[0]) / w, (at[1] - c[1]) / w], tip = [c[0] + d[0] * o.r * k, c[1] + d[1] * o.r * k], text = `${o.full ? 'Ø' : 'R'}${say(o.full ? 2 * o.r : o.r)}`, right = d[0] >= 0, l = wide(text + after) + 1, sense = w > o.r * k ? -1 : 1; line(tip, at); line(at, [at[0] + (right ? l : -l), at[1]]); arrow(put, tip, [d[0] * sense, d[1] * sense]); tell([at[0] + (right ? .5 : -l + .5), at[1] + 1], text); return; }
  const p = v.P(o.a), q = v.P(o.b), at = [p[0] + o.off[0], p[1] + o.off[1]], w = gap(p, q), d = o.kind === 'h' ? [1, 0] : o.kind === 'v' ? [0, 1] : (q[0] - p[0] < -1e-9 || Math.abs(q[0] - p[0]) < 1e-9 && q[1] < p[1] ? [(p[0] - q[0]) / w, (p[1] - q[1]) / w] : [(q[0] - p[0]) / w, (q[1] - p[1]) / w]), n = [-d[1], d[0]], on = x => { const h = (at[0] - x[0]) * n[0] + (at[1] - x[1]) * n[1]; return [[x[0] + n[0] * h, x[1] + n[1] * h], Math.sign(h)]; };
  let [[a, sa], [b, sb]] = [on(p), on(q)], far = (b[0] - a[0]) * d[0] + (b[1] - a[1]) * d[1]; for (const [x, e, h] of [[p, a, sa], [q, b, sb]]) if (gap(x, e) > 1) line([x[0] + n[0] * h, x[1] + n[1] * h], [e[0] + n[0] * h * 1.5, e[1] + n[1] * h * 1.5]); if (far < 0) { [a, b] = [b, a]; far = -far; }
  const text = say(far / k), long = wide(text + after), tight = far < long + 2, away = far < 8, shift = (x, l) => [x[0] + d[0] * l, x[1] + d[1] * l]; line(a, b); if (away) { line(shift(a, -7), a); line(b, shift(b, 7 + (tight ? long : 0))); arrow(put, a, d); arrow(put, b, [-d[0], -d[1]]); } else { arrow(put, a, [-d[0], -d[1]]); arrow(put, b, d); if (tight) line(b, shift(b, long + 3)); }
  const c = tight ? shift(b, (away ? 4 : 2) + long / 2) : shift(a, far / 2), turn = Math.round(Math.atan2(d[1], d[0]) * 180 / Math.PI * 1e4) / 1e4; tell([c[0] + n[0], c[1] + n[1]], text, { align: 'middle', ...(turn ? { turn } : {}) });
}
// The dimensions of `wanted` without those that were put away, and with what was added to them.
function chosen(all, hide, after) {
  for (const [view, n] of Object.entries(all)) { for (const i of ['h', 'v']) n[i] = n[i].map(q => ({ ...q, id: `${view}:${i}:${say(q.a)}:${say(q.b)}` })).filter(q => !hide.includes(q.id)).map(q => ({ ...q, text: q.text + (after[q.id] || '') })); const rings = n.labels.map(q => ({ ...q, id: `${view}:o:${q.text}` })); n.circles = n.circles.filter(c => !rings.some(q => q.on && hide.includes(q.id) && Math.abs(q.r - c.r) < 1e-6)); n.labels = rings.filter(q => !hide.includes(q.id)).map(q => ({ ...q, text: q.text + (after[q.id] || '') })); } return all;
}
// Lines at 45 degrees inside what the pieces of edges enclose, a hole in it counted as outside.
function hatched(edges, step) {
  const q = Math.SQRT1_2, R = p => [(p[0] + p[1]) * q, (p[1] - p[0]) * q], B = p => [(p[0] - p[1]) * q, (p[0] + p[1]) * q], all = edges.map(e => e.map(R)), ys = all.flat().map(p => p[1]), out = [];
  for (let y = Math.ceil(Math.min(...ys) / step) * step + step * 1e-4; y < Math.max(...ys); y += step) { const x = all.filter(([a, b]) => (a[1] > y) !== (b[1] > y)).map(([a, b]) => a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])).sort((a, b) => a - b); for (let i = 0; i + 1 < x.length; i += 2) if (x[i + 1] - x[i] > 1e-6) out.push([B([x[i], y]), B([x[i + 1], y])]); }
  return out;
}
const seenAs = (v, q) => { const c = dot(q.d, v.N), o = [dot(q.o, v.X), dot(q.o, v.Y)]; return Math.abs(c) > 1 - 1e-7 ? { c: o } : Math.abs(c) < 1e-7 ? { d: [dot(q.d, v.X), dot(q.d, v.Y)], o } : null; };
function centred(data, v, k, put) {
  const crosses = [], lines = [];
  for (const q of data.rounds.filter(q => q.full)) { const a = seenAs(v, q); if (!a) continue; if (v.name === 'section' && Math.abs(a.c ? 0 : dot(q.o, v.N) - dot(v.N, [0, 1, 2].map(i => 'XYZ'[i] === v.across ? v.at : q.o[i]))) > 1e-4) continue;
    // What was cut away in front of the section is gone.
    if (v.name === 'section' && a.c) { const z = [q.lo, q.hi].map(h => dot(add(q.o, mul(q.d, h)), v.N)), w = v.N.find(x => Math.abs(x) > .5) * v.at; if (Math.min(...z) > w - 1e-6) continue; }
    if (a.c) { const on = crosses.find(c => gap(c.c, a.c) < 1e-4); if (on) on.r = Math.max(on.r, q.r); else crosses.push({ c: a.c, r: q.r }); }
    else { const on = lines.find(l => Math.abs(a.d[0] * l.d[1] - a.d[1] * l.d[0]) < 1e-7 && Math.abs((a.o[0] - l.o[0]) * l.d[1] - (a.o[1] - l.o[1]) * l.d[0]) < 1e-4), b = [q.lo, q.hi]; if (on) { on.b = [Math.min(on.b[0], b[0]), Math.max(on.b[1], b[1])]; } else lines.push({ ...a, b }); } }
  const P = v.P, more = 3 / k; for (const { c, r } of crosses) for (const d of [[1, 0], [0, 1]]) put('centre', { t: 'line', a: P([c[0] - d[0] * (r + more), c[1] - d[1] * (r + more)]), b: P([c[0] + d[0] * (r + more), c[1] + d[1] * (r + more)]) });
  for (const l of lines) put('centre', { t: 'line', a: P([l.o[0] + l.d[0] * (l.b[0] - more), l.o[1] + l.d[1] * (l.b[0] - more)]), b: P([l.o[0] + l.d[0] * (l.b[1] + more), l.o[1] + l.d[1] * (l.b[1] + more)]) });
}
// Which dimensions which view gets. Each length stands once: overall sizes, steps and the places of holes from one edge, diameters, radii.
function wanted(data) {
  const V = data.views.filter(v => v.name !== 'iso' && v.name !== 'section'), out = {}, B = data.box, mid = [0, 1, 2].map(i => (B[0][i] + B[1][i]) / 2), done = [new Set(), new Set(), new Set()], key = x => Math.round(x * 1000), AXIS = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  for (const v of V) out[v.name] = { h: [], v: [], labels: [], circles: [] }; let more = 0;
  // A turned part has one round face about its middle that is as wide as the part. Its diameters stand beside it, and holes around its axis on a circle.
  const axis = [0, 1, 2].find(i => data.rounds.some(q => q.full && Math.abs(dot(q.d, AXIS[i])) > 1 - 1e-7 && [0, 1, 2].every(j => j === i || Math.abs(q.o[j] - mid[j]) < 1e-4 && Math.abs(2 * q.r - (B[1][j] - B[0][j])) < 1e-3))), about = q => axis !== undefined && Math.abs(q.d[axis]) > 1 - 1e-7 && [0, 1, 2].every(j => j === axis || Math.abs(q.o[j] - mid[j]) < 1e-4);
  const of = (v, i) => Math.abs(v.X[i]) > .5 ? 'h' : Math.abs(v.Y[i]) > .5 ? 'v' : null, best = i => V.find(v => of(v, i) === (i === 2 ? 'v' : i === 0 ? 'h' : v.name === 'top' ? 'v' : 'h')) || V.find(v => of(v, i));
  const line = (v, i, from, to, text) => { const w = of(v, i), sign = Math.sign((w === 'h' ? v.X : v.Y)[i]), a = [from * sign, to * sign].sort((p, q) => p - q); out[v.name][w].push({ a: a[0], b: a[1], text: text ?? say(Math.abs(to - from)) }); };
  const ends = (v, i) => { const w = of(v, i), sign = Math.sign((w === 'h' ? v.X : v.Y)[i]); return sign > 0 ? B[0][i] : B[1][i]; };
  if (axis !== undefined) { const v = V.find(v => of(v, axis)), i = [0, 1, 2].find(j => j !== axis && of(v, j)), seen = new Set(); for (const q of data.rounds.filter(q => q.full && about(q)).sort((a, b) => a.r - b.r)) if (!seen.has(key(q.r)) && seen.size < 7) { seen.add(key(q.r)); line(v, i, mid[i] - q.r, mid[i] + q.r, q.thread ? threaded(q.thread) : `Ø${say(2 * q.r)}`); } }
  for (const i of [0, 1, 2]) { if (axis !== undefined && i !== axis) continue; const v = best(i), zero = ends(v, i), steps = data.levels[i].filter(x => x > B[0][i] + 1e-4 && x < B[1][i] - 1e-4); steps.sort((a, b) => Math.abs(a - zero) - Math.abs(b - zero)); more += Math.max(0, steps.length - 5); for (const x of steps.slice(0, 5)) { done[i].add(key(x)); line(v, i, zero, x); } line(v, i, B[0][i], B[1][i]); }
  for (const v of V) {
    const n = out[v.name], round = data.rounds.map(q => ({ q, c: seenAs(v, q)?.c })).filter(x => x.c && !about(x.q)), full = round.filter(x => x.q.full), placed = round.filter(x => x.q.placed), groups = new Map();
    // Holes at the same place are one. The round end of a slot has a place too.
    for (const i of [0, 1, 2]) { const w = of(v, i); if (!w || axis !== undefined) continue; const zero = ends(v, i), at = [...new Map(placed.map(x => [key(x.q.o[i]), x.q.o[i]])).values()].filter(x => !done[i].has(key(x))).sort((a, b) => Math.abs(a - zero) - Math.abs(b - zero)), all = n[w], over = all.length && Math.abs(all.at(-1).b - all.at(-1).a - (B[1][i] - B[0][i])) < 1e-6 ? all.pop() : null; more += Math.max(0, at.length - 6); for (const x of at.slice(0, 6)) { done[i].add(key(x)); line(v, i, zero, x); } if (over) all.push(over); all.sort((a, b) => (a.b - a.a) - (b.b - b.a)); }
    if (axis !== undefined && Math.abs(v.N[axis]) > .5) { const c = [dot(mid, v.X), dot(mid, v.Y)]; for (const x of new Map(full.map(x => [key(gap(x.c, c)), x])).values()) { const r = gap(x.c, c); n.circles.push({ c, r }); n.labels.push({ c, r, text: `Ø${say(2 * r)}`, on: x.c }); } }
    for (const x of round) { const text = x.q.thread ? threaded(x.q.thread) : x.q.full ? `Ø${say(2 * x.q.r)}` : `R${say(x.q.r)}`, g = groups.get(text) || groups.set(text, []).get(text); if (!g.some(y => gap(y.c, x.c) < 1e-4)) g.push(x); }
    more += Math.max(0, groups.size - 9); for (const [text, g] of [...groups].slice(0, 9)) { if (out.said?.has(text)) continue; (out.said ||= new Set()).add(text); const far = x => { const p = x.q.full ? x.c : [dot(x.q.on, v.X), dot(x.q.on, v.Y)]; return p[0] + p[1] * .3; }, right = g.reduce((a, b) => far(b) > far(a) ? b : a); n.labels.push({ c: right.c, r: right.q.r, text: g.length > 1 ? `${g.length}x ${text}` : text, ...(right.q.full ? {} : { round: [dot(right.q.on, v.X), dot(right.q.on, v.Y)] }) }); }
  }
  delete out.said; Object.defineProperty(out, 'more', { value: more }); return out;
}
const threaded = t => t.designation ? `${t.designation}${t.pitch ? `x${say(t.pitch)}` : ''}` : `M${say(t.nominal)}${t.pitch ? `x${say(t.pitch)}` : ''}`;
// A filled arrow whose tip stands at `at` and that points along `d`.
function arrow(put, at, d, w = 'dimension') { const n = [-d[1], d[0]], b = [at[0] - d[0] * 3, at[1] - d[1] * 3]; put(w, { t: 'fill', p: [at, [b[0] + n[0] * .5, b[1] + n[1] * .5], [b[0] - n[0] * .5, b[1] - n[1] * .5]] }); }
function dimensioned(v, n, k, put, skip) {
  const [lo, hi] = [v.P(v.box[0]), v.P(v.box[1])], line = (a, b) => put('dimension', { t: 'line', a, b });
  const one = (i, { a, b, text, id }, row) => {
    // Along the paper i, and `row` lines away from the view.
    const from = v.P(i ? [v.box[0][0], a] : [a, v.box[0][1]]), to = v.P(i ? [v.box[0][0], b] : [b, v.box[0][1]]), at = (i ? lo[0] : lo[1]) - 9 - 8 * row - skip[i], p = i ? [at, from[1]] : [from[0], at], q = i ? [at, to[1]] : [to[0], at], j = 1 - i, d = i ? [0, 1] : [1, 0], far = Math.abs(to[i] - from[i]), tight = far < wide(text) + 2;
    for (const [s, t] of [[from, p], [to, q]]) { const g = [...s], e = [...t]; g[j] -= 1; e[j] -= 1.5; line(g, e); } const away = far < 8;
    if (away) { line([p[0] - d[0] * 7, p[1] - d[1] * 7], p); line(q, [q[0] + d[0] * (7 + (tight ? wide(text) : 0)), q[1] + d[1] * (7 + (tight ? wide(text) : 0))]); line(p, q); arrow(put, p, d); arrow(put, q, [-d[0], -d[1]]); } else { line(p, q); arrow(put, p, [-d[0], -d[1]]); arrow(put, q, d); if (tight) line(q, [q[0] + d[0] * (wide(text) + 3), q[1] + d[1] * (wide(text) + 3)]); }
    const c = tight ? (i ? q[1] : q[0]) + (away ? 7 : 2) + wide(text) / 2 - (away ? 3 : 0) : ((i ? p[1] + q[1] : p[0] + q[0])) / 2; put('text', { t: 'text', at: i ? [at - 1, c] : [c, at + 1], text, h: TEXT, id, align: 'middle', ...(i ? { turn: 90 } : {}) });
  };
  n.h.forEach((q, r) => one(0, q, r)); n.v.forEach((q, r) => one(1, q, r));
  for (const { c, r } of n.circles) put('centre', { t: 'arc', c: v.P(c), r: r * k, from: 0, to: TAU });
  // Diameters and radii stand to the right of the view, one below the other, each with a line to its circle.
  const rows = n.labels.map(l => ({ ...l, p: v.P(l.on || l.round || l.c) })).sort((a, b) => b.p[1] - a.p[1]); let y = Infinity; const x = hi[0] + 9 + (skip[1] ? 8 : 0), tall = rows.length * 6.5, top = Math.min(hi[1] + 3, Math.max(hi[1], (hi[1] + lo[1] + tall) / 2));
  rows.forEach((l, i) => { const want = Math.min(l.p[1] + 4, top), floor = lo[1] + (rows.length - 1 - i) * 6.5; y = Math.min(y - 6.5, Math.max(want, Math.min(floor, want + tall))); const c = v.P(l.c), to = [x, y], d = l.on ? [0, 0] : [to[0] - c[0], to[1] - c[1]], w = Math.hypot(...d) || 1; let tip = l.on ? null : [c[0] + d[0] / w * l.r * k, c[1] + d[1] / w * l.r * k];
    if (l.on) { const a = Math.atan2(to[1] - c[1], to[0] - c[0]) + .25; tip = [c[0] + Math.cos(a) * l.r * k, c[1] + Math.sin(a) * l.r * k]; }
    if (l.round) tip = v.P(l.round);          // the middle of the arc that is there
    const g = [to[0] - tip[0], to[1] - tip[1]], u = Math.hypot(...g) || 1; line(tip, to); line(to, [x + wide(l.text) + 1, y]); arrow(put, tip, [-g[0] / u, -g[1] / u]); put('text', { t: 'text', at: [x + .5, y + 1], text: l.text, h: TEXT, id: l.id }); });
}
function titled(put, W, t) {
  const x = W - 10 - 170, y = 10, line = (a, b, w = 'thin') => put(w, { t: 'line', a: [x + a[0], y + a[1]], b: [x + b[0], y + b[1]] }), cell = (a, b, label, text, h = 3.5) => { put('text', { t: 'text', at: [x + a + 1.5, y + b - 3.2], text: label, h: 2 }); if (text) put('text', { t: 'text', at: [x + a + 1.5, y + b - (h > 4 ? 9.8 : 9)], text: String(text).slice(0, h > 4 ? 26 : 38), h }); };
  line([0, 0], [0, 36], 'frame'); line([0, 36], [170, 36], 'frame'); for (const h of [12, 24]) line([0, h], [170, h]); line([85, 12], [85, 36]); for (const a of [34, 68, 102, 136]) line([a, 0], [a, 12]);
  cell(0, 36, 'Name', t.name, 5); cell(85, 36, 'Material', t.material); cell(0, 24, 'Drawn by', t.by); cell(85, 24, 'General tolerances', t.tolerance ?? 'ISO 2768-m'); cell(0, 12, 'Scale', t.scale, 5); cell(34, 12, 'Format', t.form); cell(68, 12, 'Mass', t.mass); cell(102, 12, 'Date', t.date);
  // The sign of the projection: a cone from the side and from the left, where its narrow end is. In first angle what is seen from the left stands on the right.
  put('text', { t: 'text', at: [x + 137.5, y + 8.8], text: t.third ? 'Third angle' : 'First angle', h: 2 }); const c = [x + (t.third ? 143 : 162), y + 4.3], a = x + (t.third ? 153 : 142);
  for (const r of [1.3, 2.6]) put('thin', { t: 'arc', c, r, from: 0, to: TAU }); const l = [1.3, 2.6], b = a + 8; put('thin', { t: 'line', a: [a, c[1] - l[0]], b: [a, c[1] + l[0]] }); put('thin', { t: 'line', a: [b, c[1] - l[1]], b: [b, c[1] + l[1]] }); for (const q of [-1, 1]) put('thin', { t: 'line', a: [a, c[1] + q * l[0]], b: [b, c[1] + q * l[1]] });
}

// ------------------------------------------------------------ files
const f2 = x => String(Math.round(x * 1000) / 1000 + 0), xml = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
export function toSVG({ w, h, items }) {
  const P = p => `${f2(p[0])} ${f2(h - p[1])}`, out = [`<svg xmlns="http://www.w3.org/2000/svg" width="${w}mm" height="${h}mm" viewBox="0 0 ${w} ${h}" fill="none" stroke="#000" stroke-linecap="round" stroke-linejoin="round" font-family="Arial, Helvetica, sans-serif">`, `<rect width="${w}" height="${h}" fill="#fff" stroke="none"/>`];
  for (const [name, { pen, dash }] of Object.entries(LAYERS)) {
    const own = items.filter(i => i.w === name); if (!own.length) continue; let d = ''; const rest = [];
    for (const i of own) {
      if (i.t === 'line') d += `M${P(i.a)}L${P(i.b)}`; else if (i.t === 'poly') d += `M${i.p.map(P).join('L')}`;
      else if (i.t === 'arc') { const at = a => [i.c[0] + i.r * Math.cos(a), i.c[1] + i.r * Math.sin(a)], turn = i.to - i.from; if (turn > TAU - 1e-6) d += `M${P(at(0))}A${f2(i.r)} ${f2(i.r)} 0 1 0 ${P(at(Math.PI))}A${f2(i.r)} ${f2(i.r)} 0 1 0 ${P(at(0))}`; else d += `M${P(at(i.from))}A${f2(i.r)} ${f2(i.r)} 0 ${turn > Math.PI ? 1 : 0} 0 ${P(at(i.to))}`; }
      else if (i.t === 'fill') rest.push(`<path d="M${i.p.map(P).join('L')}Z" fill="#000" stroke="none"/>`);
      else rest.push(`<text x="${f2(i.at[0])}" y="${f2(h - i.at[1])}" font-size="${f2(i.h * 1.35)}" fill="#000" stroke="none"${i.align ? ' text-anchor="middle"' : ''}${i.turn ? ` transform="rotate(${-i.turn} ${f2(i.at[0])} ${f2(h - i.at[1])})"` : ''}>${xml(i.text)}</text>`);
    }
    out.push(`<g id="${name}" stroke-width="${pen}"${dash ? ` stroke-dasharray="${dash.join(' ')}"` : ''}>${d ? `<path d="${d}"/>` : ''}${rest.join('')}</g>`);
  }
  return [...out, '</svg>'].join('\n');
}
// The widths of Helvetica for the signs that occur, in thousandths of the height, for texts that stand on their middle.
const NARROW = { ' ': 278, '.': 278, ',': 278, ':': 278, '-': 333, '(': 333, ')': 333, '/': 278, i: 222, j: 222, l: 222, t: 278, f: 278, r: 333, I: 278, 1: 556, x: 500, 'Ø': 778, M: 833, W: 944, m: 833, w: 722 }, spread = s => [...s].reduce((a, c) => a + (NARROW[c] ?? (/[A-Z]/.test(c) ? 690 : 556)), 0) / 1000;
export function toPDF({ w, h, items }) {
  const k = 72 / 25.4, n = x => f2(x * k), P = p => `${n(p[0])} ${n(p[1])}`, out = ['1 J 1 j'];
  const word = s => [...s].map(c => { const u = c.charCodeAt(0); return '()\\'.includes(c) ? `\\${c}` : u < 127 ? c : u > 159 && u < 256 ? `\\${u.toString(8).padStart(3, '0')}` : '?'; }).join('');
  for (const [name, { pen, dash }] of Object.entries(LAYERS)) {
    const own = items.filter(i => i.w === name); if (!own.length) continue; out.push(`${n(pen)} w [${(dash || []).map(n).join(' ')}] 0 d`);
    for (const i of own) {
      if (i.t === 'line') out.push(`${P(i.a)} m ${P(i.b)} l S`); else if (i.t === 'poly') out.push(`${i.p.map((p, j) => `${P(p)} ${j ? 'l' : 'm'}`).join(' ')} S`); else if (i.t === 'fill') out.push(`${i.p.map((p, j) => `${P(p)} ${j ? 'l' : 'm'}`).join(' ')} h f`);
      else if (i.t === 'arc') { const m = Math.max(1, Math.ceil((i.to - i.from) / (Math.PI / 2) - 1e-9)), s = (i.to - i.from) / m, q = 4 / 3 * Math.tan(s / 4) * i.r, at = a => [i.c[0] + i.r * Math.cos(a), i.c[1] + i.r * Math.sin(a)]; let t = `${P(at(i.from))} m`; for (let j = 0; j < m; j++) { const a = i.from + j * s, b = a + s, A = at(a), C = at(b); t += ` ${P([A[0] - q * Math.sin(a), A[1] + q * Math.cos(a)])} ${P([C[0] + q * Math.sin(b), C[1] - q * Math.cos(b)])} ${P(C)} c`; } out.push(`${t} S`); }
      else { const size = i.h * 1.38, back = i.align ? spread(i.text) * size / 2 : 0, w = (i.turn || 0) * Math.PI / 180, [c, s] = [Math.cos(w), Math.sin(w)].map(x => Math.abs(x) < 1e-12 ? 0 : x), [x, y] = [i.at[0] - back * c, i.at[1] - back * s]; out.push(`BT /F1 ${n(size)} Tf ${[c, s, -s, c].map(x => String(Math.round(x * 1e5) / 1e5 + 0)).join(' ')} ${n(x)} ${n(y)} Tm (${word(i.text)}) Tj ET`); }
    }
  }
  const body = out.join('\n'), objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>', `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${n(w)} ${n(h)}] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>`, `<< /Length ${body.length} >>\nstream\n${body}\nendstream`, '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>'];
  let file = '%PDF-1.4\n'; const at = objects.map((o, i) => { const p = file.length; file += `${i + 1} 0 obj\n${o}\nendobj\n`; return p; }), start = file.length;
  return `${file}xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${at.map(p => `${String(p).padStart(10, '0')} 00000 n \n`).join('')}trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`;
}
// DXF as of AutoCAD R12, the one form that everything reads. Lengths are those on the paper.
export function toDXF({ w, h, items }) {
  const out = [], g = (c, v) => out.push(c, v), n = x => (Math.round(x * 1e6) / 1e6 + 0).toFixed(6).replace(/0+$/, '').replace(/\.$/, '.0'), at = (p, c = 10) => { g(c, n(p[0])); g(c + 10, n(p[1])); g(c + 20, '0.0'); }, deg = a => n(((a * 180 / Math.PI) % 360 + 360) % 360), word = s => [...s.replace(/Ø/g, '%%c').replace(/°/g, '%%d').replace(/±/g, '%%p')].map(c => c.charCodeAt(0) < 127 ? c : '?').join('');
  g(0, 'SECTION'); g(2, 'HEADER'); g(9, '$ACADVER'); g(1, 'AC1009'); g(9, '$EXTMIN'); at([0, 0]); g(9, '$EXTMAX'); at([w, h]); g(9, '$LTSCALE'); g(40, '1.0'); g(0, 'ENDSEC');
  g(0, 'SECTION'); g(2, 'TABLES'); g(0, 'TABLE'); g(2, 'LTYPE'); g(70, 3);
  for (const [name, dash] of [['CONTINUOUS', []], ['HIDDEN', LAYERS.hidden.dash], ['CENTER', LAYERS.centre.dash]]) { g(0, 'LTYPE'); g(2, name); g(70, 64); g(3, name); g(72, 65); g(73, dash.length); g(40, n(dash.reduce((a, b) => a + b, 0))); dash.forEach((d, i) => g(49, n(i % 2 ? -d : d))); }
  g(0, 'ENDTAB'); g(0, 'TABLE'); g(2, 'LAYER'); g(70, Object.keys(LAYERS).length); for (const [name, { color }] of Object.entries(LAYERS)) { g(0, 'LAYER'); g(2, name.toUpperCase()); g(70, 64); g(62, color ?? 7); g(6, name === 'hidden' ? 'HIDDEN' : name === 'centre' ? 'CENTER' : 'CONTINUOUS'); } g(0, 'ENDTAB');
  g(0, 'TABLE'); g(2, 'STYLE'); g(70, 1); g(0, 'STYLE'); g(2, 'STANDARD'); g(70, 64); g(40, '0.0'); g(41, '1.0'); g(50, '0.0'); g(71, 0); g(42, '3.5'); g(3, 'txt'); g(4, ''); g(0, 'ENDTAB'); g(0, 'ENDSEC'); g(0, 'SECTION'); g(2, 'ENTITIES');
  for (const i of items) {
    const layer = i.w.toUpperCase(); if (i.t === 'line') { g(0, 'LINE'); g(8, layer); at(i.a); at(i.b, 11); } else if (i.t === 'poly') { g(0, 'POLYLINE'); g(8, layer); g(66, 1); at([0, 0]); g(70, 0); for (const p of i.p) { g(0, 'VERTEX'); g(8, layer); at(p); } g(0, 'SEQEND'); g(8, layer); }
    else if (i.t === 'arc') { const full = i.to - i.from > TAU - 1e-6; g(0, full ? 'CIRCLE' : 'ARC'); g(8, layer); at(i.c); g(40, n(i.r)); if (!full) { g(50, deg(i.from)); g(51, deg(i.to)); } } else if (i.t === 'fill') { g(0, 'SOLID'); g(8, layer); [i.p[0], i.p[1], i.p[2], i.p[2]].forEach((p, j) => at(p, 10 + j)); }
    else { g(0, 'TEXT'); g(8, layer); at(i.at); g(40, n(i.h)); g(1, word(i.text)); if (i.turn) g(50, n(i.turn)); if (i.align) { g(72, 1); at(i.at, 11); } }
  }
  g(0, 'ENDSEC'); g(0, 'EOF'); return `${out.map(String).join('\n')}\n`;
}
