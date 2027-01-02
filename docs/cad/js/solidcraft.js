// SolidCraft designs (.sc, .solidcraft) in both directions. The format is JSON, plain or in a ZIP with document.json.
// It was read from the open source of SolidCraft at 6ee5891 (crates/doc, crates/sketch). Features refer to edges by a point
// on them and to faces by a point in them. Reading stops at the first feature it does not know and says so.
import { add, sub, mul, dot, cross, unit, dist, PLANES, frameFor, to2, to3 } from './geom.js';
import { table, curve, regions } from './profile.js';
import { evaluate, scopeOf } from './expr.js';
import { wordOf, spanOf, rimOf } from './solver.js';
import { unzip, zip } from './zip.js';
import { THREADS } from './features.js';

let serial = 0;
const fresh = p => `${p}${Date.now().toString(36)}${(serial++).toString(36)}`, tidy = x => { const r = Math.round(x * 1e9) / 1e9; return Object.is(r, -0) ? 0 : r; };
const LETTER = [['X', [1, 0, 0]], ['Y', [0, 1, 0]], ['Z', [0, 0, 1]]];

export async function read(K, bytes) {
  const text = new TextDecoder(), file = bytes[0] === 0x50 && bytes[1] === 0x4b ? (await unzip(bytes, n => n === 'document.json')).get('document.json') : bytes;
  if (!file) throw new Error('this archive holds no SolidCraft design');
  let d; try { d = JSON.parse(text.decode(file)); } catch { throw new Error('this is not a SolidCraft design'); }
  const version = +(/^solidcraft\/(\d+)$/.exec(d.format || '')?.[1] || 0); if (!version || !Array.isArray(d.features)) throw new Error('this is not a SolidCraft design');
  if (d.units && d.units !== 'mm') throw new Error(`lengths in ${d.units} are not read yet`);
  const notes = [], parameters = (d.params || []).filter(p => !p.model && /^[A-Za-z_]\w*$/.test(p.name)).map(p => ({ name: p.name, value: clean(p.expr) })), { scope } = scopeOf(parameters), model = new Map((d.params || []).map(p => [p.name, p]));
  const V = e => { const t = clean(e); return evaluate(t, scope); }, E = e => { const t = clean(e); evaluate(t, scope); return t; }, minus = e => typeof e === 'number' ? -e : `-(${e})`;
  const out = [], of = new Map(), planes = new Map(), names = new Map(d.features.map(f => [f.name, f.id])); let bodies = 0;
  const unique = l => { const base = String(l || 'Feature').replace(/[^\w .-]/g, '_'); let n = base, i = 2; while (out.some(f => f.name === n)) n = `${base}_${i++}`; return n; };
  const no = why => { throw new Error(why); };

  // Any plane as { o, h, v, n }.
  const plane = r => {
    if (!r) no('a plane is missing');
    if (r.type === 'origin') { const n = String(r.name).toUpperCase(); if (n === 'XY') return PLANES.XY; if (n === 'YZ') return PLANES.YZ; if (n === 'XZ') return version >= 6 ? { o: [0, 0, 0], h: [1, 0, 0], v: [0, 0, -1], n: [0, 1, 0] } : { o: [0, 0, 0], h: [1, 0, 0], v: [0, 0, 1], n: [0, -1, 0] }; }
    if (r.type === 'custom' || r.type === 'placed') { const p = r.plane || r, o = p.origin.map(x => typeof x === 'number' ? x : V(x)), h = unit(p.x_dir), v = unit(sub(p.y_dir, mul(h, dot(p.y_dir, h)))); return { o, h, v, n: cross(h, v) }; }
    // A sketch on a face: where that face was when the design was saved.
    if (r.type === 'face') { const p = plane({ type: 'custom', plane: r.plane }), b = out.length && state().body; if (b && !K.topology(b).faceInfo.some(i => i.kind === 'plane' && Math.abs(dot(i.n, p.n)) > 1 - 1e-9 && Math.abs(dot(sub(i.at, p.o), p.n)) < 1e-5)) notes.push('A sketch lies on a face that has moved since. It was put at its saved place.'); return p; }
    if (r.type === 'offset') { const p = plane(r.base); return { ...p, o: add(p.o, mul(p.n, V(r.distance))) }; }
    if (r.type === 'flipped') { const p = plane(r.base); return r.about_y ? { o: p.o, h: mul(p.h, -1), v: p.v, n: mul(p.n, -1) } : { o: p.o, h: p.h, v: mul(p.v, -1), n: mul(p.n, -1) }; }
    if (r.type === 'construction' && !r.placement && planes.has(r.feature)) return planes.get(r.feature);
    return no(`a plane of the kind ${r.type} is not read yet`);
  };
  // The same plane for a sketch here, with the turn of its coordinates.
  const support = (fr, list) => {
    const k = Object.keys(PLANES).find(k => dist(PLANES[k].n, fr.n) < 1e-9), at = k && dot(fr.o, fr.n); let id = k;
    if (!k || Math.abs(at) > 1e-9) { const q = { id: fresh('q'), type: 'plane', name: unique(`Plane.${out.filter(f => f.type === 'plane').length + list.length + 1}`), ...(k ? { mode: 'offset', ref: k, offset: tidy(at) } : { mode: 'fixed', at: fr.o, normal: fr.n }) }; list.push(q); id = q.id; }
    const mine = frameFor(fr.o, fr.n); return { id, mine, map: p => to2(mine, to3(fr, ...p)).map(tidy), turn: Math.atan2(dot(fr.h, mine.v), dot(fr.h, mine.h)) };
  };
  const state = () => K.build({ features: out, parameters }).state;
  const nearest = (list, p, what) => { const v = new K.oc.BRepBuilderAPI_MakeVertex(K.pnt(p)).Vertex(); let best = -1, d0 = 0.02; list.forEach((s, i) => { const q = new K.oc.BRepExtrema_DistShapeShape(); q.LoadS1(v); q.LoadS2(s); q.Perform(new K.oc.Message_ProgressRange()); if (q.Value() < d0) { d0 = q.Value(); best = i; } }); if (best < 0) no(`${what} at ${p.map(x => x.toFixed(2)).join(', ')} is not found`); return best; };
  const edges = list => { const b = state().body, t = K.topology(b); return list.map(p => { const k = nearest(t.edges, place(p), 'an edge'); return { k: 'edge', f: K.edgeNames(b, k), at: t.edgeInfo[k].at }; }); };
  const faces = list => { const b = state().body, t = K.topology(b); return list.map(p => { const i = nearest(t.faces, place(p), 'a face'); return { k: 'face', f: b.names[i], at: t.faceInfo[i].at, kind: t.faceInfo[i].kind }; }); };
  const place = p => p.map(x => typeof x === 'number' ? x : V(x));
  const sign = o => o === 'cut' ? 'cut' : o === 'intersect' ? no('an intersection of bodies is not read yet') : o || 'new_body';
  const kind = (f, pad, cut) => { const o = sign(f.operation); if (o === 'new_body' && bodies++) notes.push(`${f.name}: a further body. Here it joins the part.`); return o === 'cut' ? cut : pad; };
  const wanted = v => Array.isArray(v) ? v.length : !!v;
  const only = (f, ...keys) => { for (const k of keys) if (wanted(f[k])) no(`its setting ${k.replace(/_/g, ' ')} is not read yet`); };

  for (const f of d.features) {
    if (f.suppressed) { notes.push(`${f.name}: switched off, left out`); continue; }
    const list = [], id = fresh('f'), base = { id, name: unique(f.name) }; let body = true;
    try {
      switch (f.type) {
        case 'sketch': { const s = sketch(f, plane(f.plane)); of.set(f.id, s); body = false; continue; }
        case 'construction_plane': { const fr = plane(f.plane); planes.set(f.id, fr); continue; }
        case 'extrude': {
          const x = f.extent, s = take(f, list), cut = kind(f, 'pad', 'pocket') === 'pocket'; only(f, 'thin'); only(x, 'taper', 'taper2', 'to', 'to2', 'from', 'to_ref', 'to2_ref', 'from_ref', 'profile_offset', 'symmetric_offset', 'through_all2');
          const way = x.direction || 'positive', far = { mode: 'last', value: 0 }, dim = value => ({ mode: 'dim', value }); let one, two = dim(0), sym = false, rev = way === 'negative';
          if (way === 'symmetric') { const e = E(x.distance); sym = true; one = x.through_all ? far : dim(x.convention === 'total_distance' ? (typeof e === 'number' ? e / 2 : `(${e})/2`) : e); }
          else { let e = E(x.distance); if (x.through_all) one = far; else { if (V(x.distance) < 0) { rev = !rev; e = minus(e); } one = dim(e); } if (x.distance2) two = dim(E(x.distance2)); }
          if (x.start_offset && V(x.start_offset)) { if (sym || x.through_all) no('a start offset of this kind is not read yet'); const o = V(x.start_offset) * (rev ? -1 : 1); one.value = typeof one.value === 'number' ? one.value + o : `${one.value} + ${o}`; two.value = typeof two.value === 'number' ? two.value - o : `${two.value} - ${o}`; }
          list.push({ ...base, type: cut ? 'pocket' : 'pad', sketch: s.id, limit1: one, limit2: two, reverse: cut ? !rev : rev, ...(sym ? { symmetric: true } : {}) }); break;
        }
        case 'revolve': {
          only(f, 'to', 'to_ref'); const s = take(f, list), a = axis(f.axis, s), all = Math.abs(V(f.angle)) >= 360 - 1e-9; let one = E(f.angle), two = f.angle2 ? E(f.angle2) : 0;
          if (!all && f.convention !== 'sketch_normal' && version >= 11) no('a partial turn in the older convention is not read yet'); if (f.symmetric && !all) { one = two = typeof one === 'number' ? one / 2 : `(${one})/2`; }
          // The turn starts on the sketch and goes to the side of its normal.
          if (!all && !f.symmetric && s.side(a) < 0) [one, two] = [two, one];
          list.push({ ...base, type: kind(f, 'shaft', 'groove'), sketch: s.id, axis: s.axis(a), angle1: one, angle2: two }); break;
        }
        case 'box': {
          const c = place(f.corner), [l, w, h] = [f.length, f.width, f.height].map(E), [L, W] = [l, w].map(V); if (f.turn) no('a turned box is not read yet'); const o = f.centred ? [c[0] - L / 2, c[1] - W / 2, c[2] - V(h) / 2] : c, r = V(h) < 0;
          const q = support({ ...PLANES.XY, o: [0, 0, o[2]] }, list), P = (i, x, y) => ({ id: i, type: 'point', x: tidy(x), y: tidy(y) }), s = fresh('s'), x = [o[0], o[0] + L], y = [o[1], o[1] + W];
          list.push({ id: s, type: 'sketch', name: unique(`${f.name} sketch`), support: q.id, entities: [P('a', x[0], y[0]), P('b', x[1], y[0]), P('c', x[1], y[1]), P('d', x[0], y[1]), ...['ab', 'bc', 'cd', 'da'].map(k => ({ id: k, type: 'line', p1: k[0], p2: k[1] }))], constraints: [{ id: 'k1', type: 'horizontal', refs: ['ab'] }, { id: 'k2', type: 'vertical', refs: ['bc'] }, { id: 'k3', type: 'horizontal', refs: ['cd'] }, { id: 'k4', type: 'vertical', refs: ['da'] }, { id: 'k5', type: 'length', refs: ['ab'], value: L < 0 ? minus(l) : l }, { id: 'k6', type: 'length', refs: ['bc'], value: W < 0 ? minus(w) : w }] });
          const cut = kind(f, 'pad', 'pocket') === 'pocket'; list.push({ ...base, type: cut ? 'pocket' : 'pad', sketch: s, limit1: { mode: 'dim', value: r ? minus(h) : h }, limit2: { mode: 'dim', value: 0 }, reverse: cut ? !r : r }); break;
        }
        case 'cylinder': {
          const o = place(f.base), n = unit(place(f.axis || [0, 0, 1])), fr = frameFor(o, n), q = support(fr, list), [x, y] = to2(q.mine, o).map(tidy), s = fresh('s'), h = E(f.height), cut = kind(f, 'pad', 'pocket') === 'pocket', r = V(h) < 0;
          list.push({ id: s, type: 'sketch', name: unique(`${f.name} sketch`), support: q.id, entities: [{ id: 'm', type: 'point', x, y }, { id: 'k', type: 'circle', c: 'm', r: V(f.radius) }], constraints: [{ id: 'k1', type: 'radius', refs: ['k'], value: E(f.radius) }] });
          list.push({ ...base, type: cut ? 'pocket' : 'pad', sketch: s, limit1: { mode: 'dim', value: r ? minus(h) : h }, limit2: { mode: 'dim', value: 0 }, reverse: cut ? !r : r }); break;
        }
        case 'hole': {
          only(f, 'to', 'to_ref', 'far', 'clearance', 'allowance', 'modeled', 'ease_out', 'hardware'); if (f.points) no('a hole at sketch points is not read yet'); if (f.measure_from && f.measure_from !== 'surface') no('this way of measuring the depth is not read yet');
          const o = place(f.at || f.position), dir = unit(place(f.direction)), q = support(frameFor(o, mul(dir, -1)), list), [x, y] = to2(q.mine, o).map(tidy), s = fresh('s'), h = f.hole || { type: 'simple' }, t = { simple: 'simple', drilled: 'simple', counterbore: 'counterbored', countersink: 'countersunk' }[h.type]; if (!t) no(`a hole of the kind ${h.type} is not read yet`); only(h, 'bridge', 'head_clearance');
          const D = V(f.diameter); list.push({ id: s, type: 'sketch', name: unique(`${f.name} sketch`), support: q.id, entities: [{ id: 'p', type: 'point', x, y, hole: true }], constraints: [] });
          list.push({ ...base, type: 'hole', sketch: s, holeType: t, diameter: E(f.diameter), limit: f.depth ? { mode: 'dim', value: E(f.depth) } : { mode: 'last' }, bottom: h.tip_angle ? 'v' : 'flat', bottomAngle: h.tip_angle ? E(h.tip_angle) : 118, headDiameter: h.cb_diameter ? E(h.cb_diameter) : 1.8 * D, headDepth: h.cb_depth ? E(h.cb_depth) : h.cs_diameter ? tidy((V(h.cs_diameter) - D) / 2 / Math.tan(V(h.cs_angle) * Math.PI / 360)) : D / 2, headAngle: h.cs_angle ? E(h.cs_angle) : 90 });
          if (f.thread) { const m = /^M(\d+(?:\.\d+)?)(?:x(\d+(?:\.\d+)?))?/.exec(f.thread); if (m && f.thread_depth) list[list.length - 1].thread = { designation: `M${m[1]}`, pitch: m[2] ? +m[2] : THREADS[`M${m[1]}`]?.[0] ?? 1, depth: E(f.thread_depth) }; else notes.push(`${f.name}: its thread ${f.thread} was left out`); } break;
        }
        case 'fillet': only(f, 'faces', 'edge_radii', 'setbacks'); if (f.style && f.style.type !== 'constant') no('a fillet with a changing radius is not read yet'); if (f.fit && f.fit !== 'exact') notes.push(`${f.name}: SolidCraft may reduce the radius where it does not fit. Here it stays the same everywhere.`); list.push({ ...base, type: 'fillet', radius: E(f.radius), edges: edges(f.edges) }); break;
        case 'chamfer': { const two = f.distance2; list.push({ ...base, type: 'chamfer', edges: edges(f.edges), mode: two ? 'lengths' : 'angle', length: E(f.distance), length2: two ? E(two) : 2, angle: f.angle ? E(f.angle) : 45, ...(f.flip ? { flip: true } : {}) }); break; }
        case 'shell': { const t = E(f.thickness), way = f.direction || 'inside', o = /^out/.test(way); if (!/^(in|out)/.test(way)) no(`a shell to ${way} is not read yet`); list.push({ ...base, type: 'shell', faces: faces(f.faces), thickness: o ? 0 : t, outside: o ? t : 0 }); break; }
        case 'mirror': { if (f.bodies?.length && f.features?.length) no('a mirror of bodies and features is not read yet'); const fr = plane(f.plane), q = support(fr, list); if (f.bodies?.length && !f.combine) notes.push(`${f.name}: the mirrored body joins the part here`); list.push({ ...base, type: 'mirror', plane: q.id, features: repeated(f.features) }); break; }
        case 'pattern': {
          const p = f.pattern; only(f, 'faces', 'components', 'occurrences'); only(p, 'skip', 'skip_members', 'spacing_list1', 'spacing_list2', 'reference1', 'reference2', 'copy_at_end1', 'copy_at_end2'); if (p.alignment && p.alignment !== 'identical' && p.alignment !== 'forward') no('a pattern to both sides is not read yet');
          if (p.type === 'rectangular') { if (p.extent1 || p.extent2) no('a pattern over an extent is not read yet'); const a = way(p.dir1), b = p.dir2 && p.count2 ? way(p.dir2) : null; list.push({ ...base, type: 'rectpattern', specs: true, features: repeated(f.features), dir1: a.letter, flip1: a.flip !== !!p.reversed, count1: E(p.count1), step1: E(p.spacing1), dir2: b?.letter || '', flip2: b ? b.flip !== !!p.reversed2 : false, count2: b ? E(p.count2) : 1, step2: b ? E(p.spacing2) : 20 }); }
          else if (p.type === 'circular') { const a = way(p.axis), o = place(p.origin); if (Math.hypot(...cross(o, LETTER.find(l => l[0] === a.letter)[1])) > 1e-9) no('a circular pattern about a shifted axis is not read yet'); const g = E(p.angle); list.push({ ...base, type: 'circpattern', specs: true, features: repeated(f.features), axis: a.letter, count: E(p.count), mode: 'full', angle: a.flip !== !!p.reversed ? minus(g) : g }); }
          else no(`a pattern of the kind ${p.type} is not read yet`); break;
        }
        default: no(`${String(f.type).replace(/_/g, ' ')} is not read yet`);
      }
      // SolidCraft repeats one feature at all places, then the next. Here all features of one place come first.
      const last = list[list.length - 1], rows = last?.features?.length > 1 && K.apart([...out, ...list], parameters, last); if (rows) { list.pop(); rows.forEach(q => { q.name = unique(q.name); list.push(q); }); notes.push(`${f.name}: one pattern for each of its features, because SolidCraft repeats them one after the other`); }
      const keep = out.length; out.push(...list); const r = K.build({ features: out, parameters }), bad = list.map(g => r.errors[g.id]).find(Boolean); if (bad) { out.length = keep; no(bad); }
      of.set(f.id, { done: id });
    } catch (e) {
      if (!body) { notes.push(`${f.name}: ${e.message}. Left out.`); continue; }
      const rest = d.features.length - d.features.indexOf(f) - 1; notes.push(`${f.name}: ${K.why(e)}. Reading stopped here${rest ? `, ${rest} later features are missing` : ''}.`); break;
    }
  }
  if (!out.some(f => f.type !== 'sketch' && f.type !== 'plane')) throw new Error(notes[0] || 'this design holds no solid');
  return { features: out, parameters, notes };

  function repeated(list) { return (list || []).map(q => { const g = of.get(typeof q === 'string' ? names.get(q) ?? +q : q); if (!g?.done) no('what it repeats was not read'); return g.done; }); }
  function way(v) { const p = unit(place(v)), l = LETTER.find(([, d]) => Math.abs(Math.abs(dot(p, d)) - 1) < 1e-9); if (!l) no('a direction off the axes is not read yet'); return { letter: l[0], flip: dot(p, l[1]) < 0 }; }
  function axis(a, s) {
    if (a.type === 'sketch_axis') { const x = /x|h/i.test(a.axis); return { o: s.own.o, d: x ? s.own.h : s.own.v }; }
    if (a.type === 'world') return { o: [0, 0, 0], d: LETTER.find(l => l[0] === String(a.axis).toUpperCase())[1] };
    if (a.type === 'line') return { o: place(a.origin), d: unit(place(a.dir)) };
    if (a.type === 'sketch_line' && !a.sketch) { const e = s.file.sketch.curves.find(c => c.id === a.curve), p = [e?.a, e?.b].map(i => to3(s.own, ...s.file.sketch.points[i].pos)); return { o: p[0], d: unit(sub(p[1], p[0])) }; }
    return no('its axis is not read yet');
  }
  function sketch(f, fr) { return { file: f, own: fr }; }
  // A copy of a sketch with the outlines that a feature takes from it.
  function take(f, list) {
    const s = of.get(f.sketch); if (!s?.file) no('its sketch was not read'); const q = s.file.sketch, { id: sup, map, turn, mine } = support(s.own, list), id = fresh('s'), P = q.points.map((p, i) => i === 0 && p.id === 'origin' && !map(p.pos).some(Math.abs) ? 'O' : `p${i}`);
    const pick = f.profiles || { type: 'drawn_material' }, chosen = pick.type === 'curves' ? new Set(pick.loops.flat()) : null; if (!['all', 'curves', 'drawn_material', 'drawn_material_filled'].includes(pick.type)) no(`profiles picked by ${pick.type} are not read yet`);
    const entities = [], C = q.curves.map((c, i) => `c${i}`), used = new Set(); if (q.curves.some(c => c.type === 'spline')) notes.push(`${s.file.name}: the spline runs through the same points, but as CATIA draws it. SolidCraft uses another curve.`);
    const at = i => { if (P[i] === 'O') return 'O'; used.add(i); return P[i]; }, pt = i => { if (P[i] !== 'O') { used.add(i); return P[i]; } P[i] = `p${i}`; used.add(i); ties.push(i); return P[i]; }, ties = [];
    q.curves.forEach((c, i) => {
      const more = c.construction || c.centerline || (chosen && !chosen.has(c.id)) ? { construction: true } : {}; if (c.infinite) return;
      if (c.type === 'line') entities.push({ id: C[i], type: 'line', p1: pt(c.a), p2: pt(c.b), ...more }); else if (c.type === 'circle') entities.push({ id: C[i], type: 'circle', c: pt(c.c), r: c.r, ...more }); else if (c.type === 'arc') entities.push({ id: C[i], type: 'arc', c: pt(c.c), p1: pt(c.a), p2: pt(c.b), ...more });
      else if (c.type === 'spline' && !c.control && !c.periodic && !(c.handles || []).length) entities.push({ id: C[i], type: 'spline', pts: c.pts.map(pt), ...more }); else if (!more.construction) no(`a sketch with ${c.type === 'ellipse' ? 'an ellipse' : `a ${c.type}`} is not read yet`);
    });
    if (chosen) { const flat = { entities: [...entities, ...[...used].map(i => ({ id: P[i], type: 'point', x: q.points[i].pos[0], y: q.points[i].pos[1] }))] }; if (pick.loops.length > 1 && regions(flat).length !== pick.loops.length) no('profiles inside each other are not read yet');
      // A picked outline keeps the openings drawn inside it.
      const drawn = { entities: flat.entities.map(e => { const { construction, ...r } = e; const c = q.curves[C.indexOf(e.id)]; return c && (c.construction || c.centerline) ? e : r; }) }; try { for (const r of regions(drawn)) if (r.outer.every(c => chosen.has(q.curves[C.indexOf(c.id)].id))) for (const h of r.holes) for (const c of h) delete entities.find(e => e.id === c.id).construction; } catch { /* crossing outlines: the picked curves alone */ } }
    if (pick.type === 'all') { const flat = { entities: [...entities, ...[...used].map(i => ({ id: P[i], type: 'point', x: q.points[i].pos[0], y: q.points[i].pos[1] }))] }; for (const r of regions(flat)) for (const h of r.holes) for (const c of h) entities.find(e => e.id === c.id).construction = true; }
    for (const i of used) { const [x, y] = map(q.points[i].pos); entities.push({ id: P[i], type: 'point', x, y }); }
    const constraints = ties.map(i => ({ id: fresh('k'), type: 'coincident', refs: [P[i], 'O'] })), quarter = Math.round(turn / (Math.PI / 2)), square = Math.abs(turn - quarter * Math.PI / 2) < 1e-9, odd = quarter % 2 !== 0, has = new Set(entities.map(e => e.id)).add('O'); let lost = 0;
    const put = (type, refs, value, c) => { if (!square && /horizontal|vertical|distance[XY]/.test(type)) return; if (refs.some(r => !has.has(r))) { lost++; return; } if (refs.length === 2 && refs[0] === 'O') refs = type === 'coincident' ? refs.reverse() : refs; const own = c?.param && model.get(c.param), e = own && clean(own.expr), v = value === undefined ? undefined : typeof e === 'string' && /[A-Za-z_]\w*/.test(e.replace(/\b(mm|cm|m|in|deg)\b/g, '')) && ok(e) ? e : tidy(value); constraints.push({ id: fresh('k'), type, refs, ...(v !== undefined ? { value: v } : {}) }); };
    const ok = e => { try { evaluate(e, scope); return true; } catch { return false; } }, hv = (h) => h !== odd ? 'horizontal' : 'vertical', xy = h => h !== odd ? 'distanceX' : 'distanceY', deg = 180 / Math.PI;
    for (const c of q.constraints || []) {
      if (c.driven) continue; const a = at2(c.a), b = at2(c.b), l = at2(c.l), k = at2(c.c), p = at1(c.p), r = at1(c.q);
      const T = { coincident: () => put('coincident', [p, r]), point_on_curve: () => put('coincident', [p, k]), horizontal: () => put(hv(true), [l]), vertical: () => put(hv(false), [l]), horizontal_points: () => put(hv(true), [p, r]), vertical_points: () => put(hv(false), [p, r]), parallel: () => put('parallel', [a, b]), perpendicular: () => put('perpendicular', [a, b]), tangent: () => put('tangent', [a, b]), equal: () => put('equal', [a, b]), concentric: () => put('concentric', [a, b]), midpoint: () => put('midpoint', [p, l]), symmetric: () => put('symmetric', [p, r, l]), symmetric_lines: () => put('symmetric', [a, b, l]), fix: () => p !== 'O' && put('fix', [p]),
        distance: () => put('distance', [p, r], c.value, c), distance_x: () => put(xy(true), [p, r], Math.abs(c.value), c), distance_y: () => put(xy(false), [p, r], Math.abs(c.value), c), point_line_distance: () => put('distance', [p, l], Math.abs(c.value), c), line_circle_distance: () => rim([l, k], [0, c.far ? 1 : -1], c), point_circle_distance: () => c.axis && c.axis !== 'aligned' ? lost++ : rim([p, k], [0, c.far ? 1 : -1], c),
        circle_circle_distance: () => { if (c.axis && c.axis !== 'aligned') { lost++; return; } const w = { overall: [1, 1], far_a: [1, -1], far_b: [-1, 1] }[c.circles]; rim([a, b], w || (c.circles === 'nested' && has.has(a) && has.has(b) ? rimOf(0, spanOf(entities, [a, b]).radii) : [-1, -1]), c); }, length: () => put('length', [l], c.value, c), radius: () => put('radius', [k], c.value, c), diameter: () => put('diameter', [k], c.value, c), angle: () => { const w = Math.abs(c.value * deg) % 360; put('angle', [a, b], w > 180 ? 360 - w : w); } }[c.type]; if (T) T(); else lost++;
    }
    function rim(refs, sides, c) { if (!(c.value > 0) || refs.some(r => !has.has(r))) { lost++; return; } put('distance', refs, c.value, c); const k = constraints[constraints.length - 1]; k.rim = k.refs[0] === refs[0] ? sides : [...sides].reverse(); }
    function at1(i) { return i === undefined || i === null ? undefined : P[i] === 'O' ? 'O' : used.has(i) ? P[i] : undefined; } function at2(i) { return i === undefined || i === null ? undefined : C[i]; } void at;
    if (lost) notes.push(`${s.file.name}: ${lost} sketch constraints were not taken over. The geometry is unchanged.`);
    list.push({ id, type: 'sketch', name: unique(s.file.name), support: sup, entities, constraints });
    return { id, own: s.own, file: s.file, axis: a => { const o = to2(mine, a.o), d = [dot(a.d, mine.h), dot(a.d, mine.v)]; if (Math.hypot(...d) < 1 - 1e-9 || Math.abs(dot(sub(a.o, mine.o), mine.n)) > 1e-6) no('its axis does not lie in the sketch'); if (!o.some(x => Math.abs(x) > 1e-9) || Math.abs(o[0] * d[1] - o[1] * d[0]) < 1e-9) { if (Math.abs(d[1]) < 1e-9) return 'H'; if (Math.abs(d[0]) < 1e-9) return 'V'; } const u = [fresh('p'), fresh('p')], g = fresh('l'); entities.push({ id: u[0], type: 'point', x: o[0], y: o[1] }, { id: u[1], type: 'point', x: o[0] + 20 * d[0], y: o[1] + 20 * d[1] }, { id: g, type: 'line', p1: u[0], p2: u[1], axis: true }); return ''; },
      // Which way a positive turn about the axis carries the outline: along the normal of the sketch or against it.
      side: a => { const p = entities.filter(e => e.type === 'point'), m = p.reduce((c, e) => [c[0] + e.x / p.length, c[1] + e.y / p.length], [0, 0]), x = to3(mine, ...m), w = sub(x, a.o), d = a.d, up = [dot(d, mine.h), dot(d, mine.v)], real = Math.abs(up[1]) < 1e-9 ? mine.h : Math.abs(up[0]) < 1e-9 ? mine.v : d; return Math.sign(dot(cross(real, w), mine.n)) || 1; } };
  }
}
// An expression in the language of this program: numbers stay numbers, units of length and angle are understood.
function clean(e) { if (typeof e === 'number') return e; const t = String(e).trim().replace(/°/g, ' deg'); return /^[-+]?\d+(\.\d+)?(\s*(mm|deg))?$/.test(t) ? parseFloat(t) : t.replace(/\b(\d+(?:\.\d+)?)\s*(mm|deg)\b/g, '$1'); }

// ------------------------------------------------------------ writing
export async function write(K, doc, build) {
  const full = build(doc.features.length); doc = K.spelled(doc, full); const all = doc.features.filter(f => !f.suppressed), bad = all.find(f => full.errors[f.id]); if (bad) throw new Error(`${bad.name} is not built. Correct it first.`);
  const out = [], ids = new Map(), made = new Map(), notes = [], { scope } = full, S = x => typeof x === 'number' ? String(tidy(x)) : String(x), V = x => typeof x === 'number' ? x : K.value(x, scope), deg = x => `${typeof x === 'number' ? tidy(x) : `(${x})`} deg`, before = f => build(doc.features.indexOf(f)).state, seenOf = f => build(doc.features.indexOf(f) + 1).state.seen[f.id];
  const put = o => { const e = { id: out.length + 1, suppressed: false, ...o }; out.push(e); return e.id; }, custom = f => ({ type: 'custom', plane: { origin: f.o.map(tidy), x_dir: f.h.map(tidy), y_dir: f.v.map(tidy) } });
  const sketch = id => {
    if (made.has(id)) return made.get(id); const sk = full.state.sketches[id], E = sk.sketch.entities, points = [{ id: 'origin', pos: [0, 0], fixed: true }], at = new Map([['O', 0]]), curves = [], row = new Map(), constraints = []; let n = 0; if (E.some(e => e.type === 'ellipse')) throw new Error(`${sk.name}: an ellipse is not written to SolidCraft yet. STEP and FreeCAD files open there as well.`);
    for (const e of E) if (e.type === 'point') { at.set(e.id, points.length); points.push({ id: e.id, pos: [e.x, e.y], fixed: false }); }
    for (const e of E) { if (e.type === 'point') continue; row.set(e.id, curves.length); const g = { id: e.id, construction: !!(e.construction || e.axis), ...(e.axis ? { centerline: true } : {}) }, a = at.get(e.p1), b = at.get(e.p2), c = at.get(e.c); curves.push(e.type === 'line' ? { ...g, type: 'line', a, b } : e.type === 'circle' ? { ...g, type: 'circle', c, r: e.r } : e.type === 'arc' ? { ...g, type: 'arc', c, a, b } : { ...g, type: 'spline', pts: e.pts.map(p => at.get(p)) }); }
    const con = (type, o) => constraints.push({ id: `k${++n}`, type, ...o }), loosened = new Set(); if (E.some(e => e.type === 'spline')) notes.push(`${sk.name}: SolidCraft draws another curve through the points of a spline. The shape changes a little there.`);
    for (const c of sk.sketch.constraints || []) {
      const [x, y, z] = c.refs, p = at.get(x), q = at.get(y), a = row.get(x), b = row.get(y), is = v => v !== undefined, v = c.value === undefined ? 0 : V(c.value), axis = (r, o) => r === 'H' ? { ...o, y: 1 } : { ...o, x: 1 }, held = constraints.length; void axis;
      if (c.type === 'coincident') { if (is(p) && is(q)) con('coincident', { p, q }); else if (is(p) && is(b)) con('point_on_curve', { p, c: b }); else if (is(p) && y === 'H') con('horizontal_points', { p: 0, q: p }); else if (is(p) && y === 'V') con('vertical_points', { p: 0, q: p }); }
      if (c.type === 'horizontal' || c.type === 'vertical') { if (is(a)) con(c.type, { l: a }); else if (is(p) && is(q)) con(`${c.type}_points`, { p, q }); }
      if (['parallel', 'perpendicular', 'tangent', 'equal', 'concentric'].includes(c.type) && is(a) && is(b)) con(c.type, { a, b });
      if (c.type === 'midpoint' && is(p) && is(b)) con('midpoint', { p, l: b }); if (c.type === 'symmetric' && is(row.get(z))) { if (is(p) && is(q)) con('symmetric', { p, q, l: row.get(z) }); else if (is(a) && is(b)) con('symmetric_lines', { a, b, l: row.get(z) }); } if (c.type === 'fix' && is(p)) con('fix', { p });
      if (c.type === 'length' && is(a)) con('length', { l: a, value: v }); if ((c.type === 'radius' || c.type === 'diameter') && is(a)) con(c.type, { c: a, value: v });
      if (c.type === 'distance' && c.rim) {
        const { d, radii: [ra, rb] } = spanOf(E, c.refs), [i, j] = c.rim, l = [x, y].findIndex(r => E.find(e => e.id === r)?.type === 'line');
        if (ra && rb) con('circle_circle_distance', { a, b, value: v, circles: i > 0 && j > 0 ? 'overall' : i < 0 && j < 0 ? (d >= ra + rb ? 'apart' : 'crossing') : (i > 0) === (ra < rb) && d < Math.abs(ra - rb) ? 'nested' : i > 0 ? 'far_a' : 'far_b' });
        else { const o = ra ? 0 : 1, r = ra || rb, more = { c: [a, b][o], value: v, ...((ra ? i : j) > 0 ? { far: true } : d < r ? { inside: true } : {}) }; if (l >= 0) con('line_circle_distance', { l: [a, b][1 - o], ...more }); else if (is([p, q][1 - o])) con('point_circle_distance', { p: [p, q][1 - o], ...more }); }
      }
      else if (c.type === 'distance') {
        // A circle counts by its center.
        const pts = [[x, p], [y, q]].map(([r, i]) => i ?? at.get(E.find(e => e.id === r)?.c)), o = is(pts[0]) ? 0 : 1, g = pts[o], other = c.refs[1 - o], h = other === 'H' ? 1 : 0;
        if (is(pts[0]) && is(pts[1])) con('distance', { p: pts[0], q: pts[1], value: v }); else if (is(g) && is([a, b][1 - o])) con('point_line_distance', { p: g, l: [a, b][1 - o], value: v }); else if (is(g) && (other === 'H' || other === 'V')) con(h ? 'distance_y' : 'distance_x', { p: 0, q: g, value: points[g].pos[h] < 0 ? -v : v });
      }
      if ((c.type === 'distanceX' || c.type === 'distanceY') && is(p) && is(q)) { const i = c.type === 'distanceX' ? 0 : 1; con(i ? 'distance_y' : 'distance_x', { p, q, value: points[q].pos[i] - points[p].pos[i] < 0 ? -v : v }); }
      if (constraints.length === held) loosened.add(wordOf(c).label.toLowerCase());
    }
    if (loosened.size) notes.push(`${sk.name}: these constraints are not written: ${[...loosened].join(', ')}. The geometry is the same.`);
    const k = put({ name: sk.name, type: 'sketch', plane: custom(sk.frame), sketch: { points, curves, constraints, next_id: points.length + curves.length + n + 1 } }); made.set(id, k); return k;
  };
  const loops = id => ({ type: 'curves', loops: regions(full.state.sketches[id].sketch).map(r => r.outer.map(c => c.id)) });
  const inFace = (b, i) => { const m = K.mesh(b), t = K.topology(b), f = m.faces.find(f => f.name === b.names[i] && dist(f.at, t.faceInfo[i].at) < 1e-9); let best = null, big = -1; for (let j = f.start; j < f.start + f.count; j += 3) { const [p, q, r] = [0, 1, 2].map(k => [0, 1, 2].map(c => m.positions[3 * m.indices[j + k] + c])), s = Math.hypot(...cross(sub(q, p), sub(r, p))); if (s > big) { big = s; best = mul(add(add(p, q), r), 1 / 3); } } return best.map(tidy); };
  const op = (f, cut) => cut ? 'cut' : out.some(o => o.operation) ? 'join' : 'new_body', named = f => ({ name: f.name });
  for (const f of all) {
    if (f.type === 'sketch' || f.type === 'plane' || f.type === 'body') continue; const seen = seenOf(f); let k; if (f.features?.length > 1 && K.apart(doc.features, doc.parameters, f)) throw new Error(`${f.name}: SolidCraft repeats its features one after the other, which comes to another solid here. Make one pattern for each feature first.`); if (seen?.shaped) throw new Error(`${f.name}: a limit that is not flat is not written to SolidCraft yet`); if (f.variable) throw new Error(`${f.name}: a fillet with two radii is not written to SolidCraft yet`); if (f.thin) throw new Error(`${f.name}: a thin wall is not written to SolidCraft yet. STEP and FreeCAD files open there as well.`);
    if (f.outside) throw new Error(`${f.name}: a pocket that takes away what lies outside is not written to SolidCraft yet`);
    if (f.type === 'pad' || f.type === 'pocket') {
      const cut = f.type === 'pocket', s = sketch(f.sketch), [a, b] = seen.range, plain = typeof f.limit1?.value === 'string' && (f.limit1.mode || 'dim') === 'dim' && !a && !f.symmetric, extent = a >= 0 && !(a > 0) ? { distance: plain ? f.limit1.value : S(b), direction: 'positive' } : b <= 0 && b === 0 ? { distance: S(-a), direction: 'negative' } : { distance: S(b - a), direction: 'positive', start_offset: S(a) };
      k = put({ ...named(f), type: 'extrude', sketch: s, profiles: loops(f.sketch), extent, operation: op(f, cut) });
    } else if (f.type === 'shaft' || f.type === 'groove') {
      const s = sketch(f.sketch), [one, two] = seen.angles, x = seen.axis; if (one + two < 360 - 1e-9) throw new Error(`${f.name}: a partial turn is not written to SolidCraft yet`);
      k = put({ ...named(f), type: 'revolve', sketch: s, profiles: loops(f.sketch), axis: { type: 'line', origin: x.o.map(tidy), dir: x.d.map(tidy) }, angle: '360 deg', convention: 'sketch_normal', operation: op(f, f.type === 'groove') });
    } else if (f.type === 'hole') {
      const t = f.holeType || 'simple', v = f.bottom === 'v' && !['last', 'next'].includes(f.limit?.mode) ? { tip_angle: deg(f.bottomAngle ?? 120) } : {}, last = f.limit?.mode === 'last' || seen.alone, d = V(f.diameter); if (t === 'tapered' || t === 'counterdrilled') throw new Error(`${f.name}: a ${t} hole is not written to SolidCraft yet`);
      const hole = t === 'counterbored' ? { type: 'counterbore', cb_diameter: S(f.headDiameter), cb_depth: S(f.headDepth), ...v } : t === 'countersunk' ? { type: 'countersink', cs_diameter: S(tidy(d + 2 * V(f.headDepth) * Math.tan(V(f.headAngle) * Math.PI / 360))), cs_angle: deg(f.headAngle), ...v } : v.tip_angle ? { type: 'drilled', ...v } : { type: 'simple' };
      k = seen.at.map((p, i) => put({ name: i ? `${f.name} ${i + 1}` : f.name, type: 'hole', position: p.map(tidy), direction: seen.d.map(tidy), diameter: S(f.diameter), ...(last ? {} : { depth: S(f.limit.value) }), hole }));
      if (f.thread) notes.push(`${f.name}: the thread is not written. The hole has the tapping size.`);
    } else if (f.type === 'fillet') k = put({ ...named(f), type: 'fillet', edges: seen.edges.map(e => e.at.map(tidy)), radius: S(f.radius) });
    else if (f.type === 'chamfer') { const two = f.mode === 'lengths'; k = put({ ...named(f), type: 'chamfer', edges: seen.edges.map(e => e.at.map(tidy)), distance: S(f.length), ...(two ? { distance2: S(f.length2) } : V(f.angle ?? 45) !== 45 ? { angle: deg(f.angle) } : {}), ...(f.flip ? { flip: true } : {}) }); if (two || V(f.angle ?? 45) !== 45) notes.push(`${f.name}: check which side of the edges has the first length`); }
    else if (f.type === 'shell') { const b = before(f).body; if (V(f.outside ?? 0) && V(f.thickness)) throw new Error(`${f.name}: a shell to both sides is not written to SolidCraft yet`); k = put({ ...named(f), type: 'shell', faces: K.picked(b, f.faces).map(i => inFace(b, i)), thickness: S(V(f.thickness) ? f.thickness : f.outside), ...(V(f.thickness) ? {} : { direction: 'outside' }) }); }
    else if (f.type === 'mirror' && f.features?.length) k = put({ ...named(f), type: 'mirror', features: f.features.flatMap(i => ids.get(i)), plane: custom(seen.plane) });
    else if (seen.inside) throw new Error(`${f.name}: a pattern that begins behind its first place is not written to SolidCraft yet`);
    else if (f.type === 'rectpattern' && f.features?.length) { const [a, b] = seen.dirs; k = put({ ...named(f), type: 'pattern', features: f.features.flatMap(i => ids.get(i)), pattern: { type: 'rectangular', dir1: a.d.map(tidy), count1: S(f.count1), spacing1: S(f.step1), ...(b ? { dir2: b.d.map(tidy), count2: S(f.count2), spacing2: S(f.step2) } : {}) } }); }
    else if (f.type === 'circpattern' && f.features?.length && f.mode !== 'step') { const back = V(f.angle ?? 360) < 0; k = put({ ...named(f), type: 'pattern', features: f.features.flatMap(i => ids.get(i)), pattern: { type: 'circular', origin: seen.axis.o.map(tidy), axis: mul(seen.axis.d, back ? -1 : 1).map(tidy), count: S(f.count), angle: deg(Math.abs(V(f.angle ?? 360))) } }); }
    else throw new Error(`${f.name}: this feature is not written to SolidCraft yet. STEP and FreeCAD files open there as well.`);
    ids.set(f.id, [].concat(k));
  }
  const file = { format: 'solidcraft/40', name: doc.name || 'Part', units: 'mm', params: doc.parameters.map(p => ({ name: p.name, expr: S(p.value), unit: 'mm', model: false })), next_id: out.length + 1, features: out };
  return { bytes: await zip([['container.json', JSON.stringify({ format: 'solidcraft-container/1', generator: { name: 'catre CAD' } })], ['document.json', JSON.stringify(file)]]), notes };
}
