// FreeCAD files in both directions. An .FCStd file is a ZIP with Document.xml and one shape per feature.
// Reading compares every feature with the shape FreeCAD stored for it. Where they differ, or a kind is not known, the
// stored shape is taken over as a solid and the features behind it go on from there.
import { add, sub, mul, dot, cross, unit, dist, PLANES, frameFor, to2, to3 } from './geom.js';
import { table, curve, ovalAt } from './profile.js';
import { wordOf, spanOf, rimOf } from './solver.js';
import { bodiesOf } from './features.js';
import { unzip, zip } from './zip.js';

// ------------------------------------------------------------ XML
export function parse(text) {
  const root = { tag: '', at: {}, kids: [] }, stack = [root], plain = s => s.replace(/&(#x?[0-9a-f]+|\w+);/gi, (_, e) => e[0] === '#' ? String.fromCodePoint(e[1] === 'x' ? parseInt(e.slice(2), 16) : +e.slice(1)) : { lt: '<', gt: '>', amp: '&', quot: '"', apos: "'" }[e] || '');
  for (const m of text.replace(/<!--[\s\S]*?-->|<\?[\s\S]*?\?>/g, '').matchAll(/<(\/?)([\w:.-]+)((?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)>/g)) {
    if (m[1]) { if (stack.length > 1) stack.pop(); continue; }
    const e = { tag: m[2], at: {}, kids: [] }; for (const a of m[3].matchAll(/([\w:.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) e.at[a[1]] = plain(a[2] ?? a[3]);
    stack[stack.length - 1].kids.push(e); if (!m[4]) stack.push(e);
  }
  return root;
}
const first = (e, tag) => { for (const k of e?.kids || []) { if (k.tag === tag) return k; const d = first(k, tag); if (d) return d; } return null; };
const every = (e, tag) => (e?.kids || []).flatMap(k => [...(k.tag === tag ? [k] : []), ...every(k, tag)]);

// ------------------------------------------------------------ reading
let serial = 0;
const fresh = p => `${p}${Date.now().toString(36)}${(serial++).toString(36)}`;
const turned = (q, v) => { const [x, y, z, w] = q, t = mul(cross([x, y, z], v), 2); return add(add(v, mul(t, w)), cross([x, y, z], t)); };

export async function read(K, bytes, name = 'Part') {
  const files = await unzip(bytes, n => n === 'Document.xml' || /\.(brp|bin)$/i.test(n)), xml = files.get('Document.xml');
  if (!xml) throw new Error('this archive holds no FreeCAD document');
  const doc = parse(new TextDecoder().decode(xml)), objects = new Map(), notes = [];
  for (const o of every(first(doc, 'Objects'), 'Object')) objects.set(o.at.name, { name: o.at.name, type: o.at.type, props: new Map() });
  for (const o of first(doc, 'ObjectData')?.kids || []) for (const p of every(o, 'Property')) objects.get(o.at.name)?.props.set(p.at.name, p);
  const obj = o => ({
    num: (k, d = 0) => { const p = o.props.get(k), v = p && (first(p, 'Float') || first(p, 'Integer')); return v ? +v.at.value : d; }, bool: k => first(o.props.get(k), 'Bool')?.at.value === 'true',
    link: k => { const p = o.props.get(k), v = p && (first(p, 'Link') || first(p, 'LinkSub')); return v?.at.value || v?.at.obj || null; }, links: k => every(o.props.get(k), 'Link').map(l => l.at.value || l.at.obj).filter(Boolean),
    subs: k => [...every(o.props.get(k), 'Sub').map(s => s.at.value), ...every(o.props.get(k), 'Link').map(s => s.at.sub).filter(Boolean)], label: first(o.props.get('Label'), 'String')?.at.value || o.name,
    place: k => { const p = first(o.props.get(k), 'PropertyPlacement')?.at; return p ? { o: [+p.Px, +p.Py, +p.Pz], q: [+p.Q0, +p.Q1, +p.Q2, +p.Q3] } : { o: [0, 0, 0], q: [0, 0, 0, 1] }; },
    vector: k => { const v = first(o.props.get(k), 'PropertyVector')?.at; return v ? [+v.valueX, +v.valueY, +v.valueZ] : null; },
  });
  const shapes = new Map(), shapeOf = n => {
    if (shapes.has(n)) return shapes.get(n);
    const file = first(objects.get(n)?.props.get('Shape'), 'Part')?.at.file, data = file && files.get(file); let s = null;
    if (data?.length && /\.brp$/i.test(file)) { s = K.fromBrep(new TextDecoder().decode(data)); if (s.IsNull()) s = null; }
    shapes.set(n, s); return s;
  };
  const bodies = [...objects.values()].filter(o => o.type === 'PartDesign::Body'), out = [], parameters = [];

  const solid = (n, label, operation = 'add') => { const s = shapeOf(n); if (!s || !K.explore(s, 'SOLID').length) throw new Error(`${label} has no stored solid`); return { id: fresh('f'), type: 'solid', name: unique(label), operation, brep: K.brep(s) }; };
  const unique = l => { const base = l.replace(/[^\w .-]/g, '_') || 'Feature'; let n = base, i = 2; while (out.some(f => f.name === n)) n = `${base}_${i++}`; return n; };

  if (!bodies.length) {
    // No Part Design body: take the solids that nothing else uses.
    const used = new Set([...objects.values()].flatMap(o => [...o.props.entries()].filter(([k]) => /^(Base|Tool|Shapes|Source|Links|Objects|Profile)$/.test(k)).flatMap(([, p]) => [...every(p, 'Link'), ...every(p, 'LinkSub')].map(l => l.at.value || l.at.obj))));
    for (const o of objects.values()) if (!used.has(o.name) && o.props.has('Shape') && !/^(Sketcher|App)::/.test(o.type)) { try { const s = solid(o.name, obj(o).label); if (out.length) out.push({ id: fresh('f'), type: 'body', name: unique(`${obj(o).label} body`) }); out.push(s); notes.push(`${obj(o).label}: taken over as a solid`); } catch { /* no solid in it */ } }
    if (!out.length) throw new Error('this document holds no solid');
    return { features: out, parameters, notes };
  }
  for (const [b, body] of bodies.entries()) {
    const B = obj(body), tip = B.link('Tip'), group = B.links('Group').filter(n => objects.has(n)), stop = group.indexOf(tip);
    // Every body but the first begins with a step of its own, so that they stay apart.
    if (b) out.push({ id: fresh('f'), type: 'body', name: unique(B.label) }); const begin = out.length;
    const ids = new Map(); let base = B.link('BaseFeature');
    if (base && objects.has(base)) { out.push(solid(base, obj(objects.get(base)).label)); notes.push(`${obj(objects.get(base)).label}: taken over as a solid`); }
    for (const n of stop < 0 ? group : group.slice(0, stop + 1)) {
      const o = objects.get(n), F = obj(o), from = out.length;
      if (/^App::|^PartDesign::(Line|Point|CoordinateSystem|ShapeBinder|SubShapeBinder|FeatureBase)$/.test(o.type) || F.bool('Suppressed')) continue;
      const want = shapeOf(n), came = list => { out.length = from; out.push(...list); const r = K.build({ features: out, parameters: [] }), bad = list.map(g => r.errors[g.id]).find(Boolean); return bad ? { bad } : { got: K.volume(r.state.body.shape) }; }, fits = r => Math.abs(r.got - want3) <= 1e-6 * want3 + 1e-4, want3 = want && K.explore(want, 'SOLID').length ? K.volume(want) : null;
      try {
        const made = take(K, { o, F, n, out, ids, objects, obj, shapeOf, unique, notes });
        if (!made) continue;
        out.push(...made); ids.set(n, made[made.length - 1].id);
        if (want3 === null || made[made.length - 1].type === 'sketch' || made[made.length - 1].type === 'plane') continue;
        const r = came(made), own = made[made.length - 1], rows = !fits(r) && own.features?.length > 1 ? own.features.map((g, i) => ({ ...own, ...(i ? { id: fresh('f'), name: `${own.name}_${i + 1}` } : {}), features: [g] })) : null;
        // FreeCAD repeats one feature at all places, then the next. Here all features of one place come first.
        if (rows && fits(came(rows))) { ids.set(n, rows[rows.length - 1].id); notes.push(`${F.label}: one pattern for each of its features, because FreeCAD repeats them one after the other`); continue; }
        if (r.bad) throw new Error(r.bad);
        if (!fits(r)) throw new Error(`it came to ${r.got.toFixed(2)} mm³ instead of ${want3.toFixed(2)}`);
      } catch (e) {
        out.length = from;
        if (want3 === null) { notes.push(`${F.label}: ${e.message}. Left out.`); continue; }
        // The stored shape holds everything up to here, so the steps before it go.
        const s = solid(n, F.label); out.length = begin; out.push(s); ids.set(n, s.id);
        notes.push(`${F.label}: ${e.message}. The part up to here came in as a solid.`);
      }
    }
  }
  if (!out.some(f => f.type !== 'sketch' && f.type !== 'plane')) throw new Error(notes[0] || 'this document holds no solid');
  return { features: out, parameters, notes };
}

// One FreeCAD object as features, or null for one without meaning here.
function take(K, { o, F, n, out, ids, objects, obj, shapeOf, unique, notes }) {
  const no = why => { throw new Error(why); }, name = unique(F.label), id = fresh('f'), type = o.type.replace('PartDesign::', '');
  // A face or edge of another feature by its number there, as a place in space.
  const picked = (key, kinds = ['Edge', 'Face']) => {
    const host = F.link(key), s = host && shapeOf(host); if (!s) no('the shape it refers to is not stored');
    return F.subs(key).map(q => { const m = /(Edge|Face)(\d+)$/.exec(q); if (!m || !kinds.includes(m[1])) no(`its reference ${q} is not read`);
      const list = K.explore(s, m[1].toUpperCase()), x = list[+m[2] - 1]; if (!x) no(`its reference ${q} is not there`);
      if (m[1] === 'Edge') return { k: 'edge', at: K.edgeInfo(K.oc.TopoDS.Edge(x)).at }; const i = K.faceInfo(K.oc.TopoDS.Face(x)); return { k: 'face', at: i.at, kind: i.kind }; });
  };
  const profile = key => { const p = F.link(key); if (!p || !ids.has(p)) no('its sketch was not read'); const s = out.find(f => f.id === ids.get(p)); if (s?.type !== 'sketch') no('its profile is not a sketch'); return s; };
  const straight = () => { if (F.num('TaperAngle') || F.num('TaperAngle2')) no('a pad with a draft angle is not read yet'); if (F.bool('UseCustomVector')) no('a pad along its own direction is not read yet'); if (F.num('StartType')) no('a pad that starts elsewhere is not read yet'); };

  if (o.type === 'Sketcher::SketchObject') return sketch(K, { o, F, out, shapeOf, objects, obj, name, notes });
  if (type === 'Plane') { const p = F.place('Placement'); return [{ id, type: 'plane', name, mode: 'fixed', at: p.o, normal: turned(p.q, [0, 0, 1]) }]; }
  if (type === 'Pad' || type === 'Pocket') {
    straight(); const s = profile('Profile'), rev = F.bool('Reversed'), side = F.num('SideType'), t1 = F.num('Type'), both = side === 1 || (!o.props.has('SideType') && t1 === 4), sym = side === 2 || F.bool('Midplane');
    const limit = (t, len, off) => t === 0 || (t === 4 && !o.props.has('SideType')) ? { mode: 'dim', value: F.num(len) } : t === 1 ? { mode: 'last' } : no('a length up to a face is not read yet');
    const one = limit(t1, 'Length'); if (sym && one.mode === 'dim') one.value /= 2;
    const two = both ? limit(o.props.has('SideType') ? F.num('Type2') : 0, 'Length2') : { mode: 'dim', value: 0 };
    return [{ id, type: type.toLowerCase(), name, sketch: s.id, reverse: rev !== !!s.flip, limit1: one, limit2: two, ...(sym ? { symmetric: true } : {}) }];
  }
  if (type === 'Hole') {
    const s = profile('Profile'), cut = F.num('HoleCutType'), all = F.num('DepthType') === 1, d = F.num('Diameter');
    if (F.num('DepthType') > 1) no('a hole up to a face is not read yet'); if (F.bool('ModelThread')) no('a modelled thread is not read yet'); if (F.bool('Tapered')) no('a tapered hole is not read yet'); if (cut > 2) no('this head form is not read yet');
    const f = { id, type: 'hole', name, sketch: s.id, reverse: F.bool('Reversed') !== !!s.flip, holeType: ['simple', 'counterbored', 'countersunk'][cut], diameter: d, limit: all ? { mode: 'last' } : { mode: 'dim', value: F.num('Depth') }, bottom: F.num('DrillPoint') ? 'v' : 'flat', bottomAngle: F.num('DrillPointAngle', 118), headDiameter: F.num('HoleCutDiameter'), headDepth: F.num('HoleCutDepth'), headAngle: F.num('HoleCutCountersinkAngle', 90) };
    if (cut === 2) f.headDepth = (f.headDiameter - d) / 2 / Math.tan(f.headAngle * Math.PI / 360); if (!cut) Object.assign(f, { headDiameter: 1.8 * d, headDepth: d / 2 });
    if (f.bottom === 'v' && F.bool('DrillForDepth')) f.limit.value -= d / 2 / Math.tan(f.bottomAngle * Math.PI / 360);
    return [f];
  }
  if (type === 'Revolution' || type === 'Groove') {
    const s = profile('Profile'), ax = F.subs('ReferenceAxis')[0], host = F.link('ReferenceAxis'), f = { id, type: type === 'Groove' ? 'groove' : 'shaft', name, sketch: s.id, angle1: F.num('Angle', 360), angle2: 0 };
    if (ids.get(host) === s.id && (ax === 'H_Axis' || ax === 'V_Axis') && s.same) f.axis = ax[0]; else no('its axis is not one of the sketch');
    if (F.num('Type') > 0 && F.num('Type') !== 4) no('a turn up to a face is not read yet');
    if (f.angle1 < 360 - 1e-9) { if (F.bool('Midplane')) f.angle2 = f.angle1 /= 2; else if (F.num('Type') === 4) f.angle2 = F.num('Angle2'); if (F.bool('Reversed') !== (type === 'Groove' ? false : false)) [f.angle1, f.angle2] = [f.angle2, f.angle1]; }
    return [f];
  }
  if (type === 'Fillet') { if (F.bool('UseAllEdges')) no('a fillet on all edges is not read yet'); return [{ id, type: 'fillet', name, radius: F.num('Radius'), edges: picked('Base') }]; }
  if (type === 'Chamfer') { const t = F.num('ChamferType'), f = { id, type: 'chamfer', name, edges: picked('Base'), length: F.num('Size'), mode: t === 2 ? 'angle' : 'lengths', length2: t === 1 ? F.num('Size2', F.num('Size')) : F.num('Size'), angle: t === 2 ? F.num('Angle', 45) : 45, ...(F.bool('FlipDirection') ? { flip: true } : {}) }; return [f]; }
  if (type === 'Thickness') { const v = F.num('Value'), into = F.bool('Reversed'); return [{ id, type: 'shell', name, faces: picked('Base', ['Face']), thickness: into ? v : 0, outside: into ? 0 : v }]; }
  if (type === 'LinearPattern' || type === 'PolarPattern' || type === 'Mirrored') {
    if (F.num('TransformMode')) no('a repetition of the whole body is not read yet');
    const originals = F.links('Originals').map(q => ids.get(q)); if (!originals.length || originals.some(q => !q)) no('what it repeats was not read');
    const axis = key => { const host = F.link(key), sub = F.subs(key)[0] || '', h = objects.get(host), role = h && first(h.props.get('Role'), 'String')?.at.value, s = out.find(f => f.id === ids.get(host));
      if (role) { const m = { X_Axis: 'X', Y_Axis: 'Y', Z_Axis: 'Z', XY_Plane: 'XY', XZ_Plane: 'ZX', YZ_Plane: 'YZ' }[role]; if (m) return m; }
      if (s?.type === 'sketch' && /^(H|V|N)_Axis$/.test(sub)) { const fr = s.frame, d = { H: fr.h, V: fr.v, N: fr.n }[sub[0]], k = [0, 1, 2].find(i => Math.abs(d[i]) > 1 - 1e-9); if (k !== undefined && (type !== 'PolarPattern' || Math.hypot(...fr.o.filter((_, i) => i !== k)) < 1e-9)) return { letter: 'XYZ'[k], flip: d[k] < 0 }; }
      const e = shapeOf(host) && sub ? picked(key)[0] : null; if (e) return e; no('its direction is not read'); };
    if (type === 'Mirrored') { const p = axis('MirrorPlane'); const pl = p.letter ? { V: 'YZ', H: 'ZX' }[F.subs('MirrorPlane')[0]?.[0]] : p; if (p.letter && !(objects.get(F.link('MirrorPlane')) && out.find(f => f.id === ids.get(F.link('MirrorPlane')))?.support === 'XY')) no('its plane is not read'); return [{ id, type: 'mirror', name, plane: pl, features: originals }]; }
    if (F.num('Mode')) no('this kind of spacing is not read yet');
    if (type === 'PolarPattern') { const a = axis('Axis'); return [{ id, type: 'circpattern', specs: true, name, features: originals, axis: a.letter || a, count: F.num('Occurrences'), mode: 'full', angle: F.num('Angle', 360) * (F.bool('Reversed') !== !!a.flip ? -1 : 1) }]; }
    const a = axis('Direction'), c = F.num('Occurrences'), f = { id, type: 'rectpattern', specs: true, name, features: originals, dir1: a.letter || a, count1: c, step1: F.num('Length') / Math.max(1, c - 1), flip1: F.bool('Reversed') !== !!a.flip, dir2: '', count2: 1, step2: 20 };
    if (F.num('Occurrences2', 1) > 1) { const e = axis('Direction2'), m = F.num('Occurrences2'); Object.assign(f, { dir2: e.letter || e, count2: m, step2: F.num('Length2') / (m - 1), flip2: F.bool('Reversed2') !== !!e.flip }); }
    return [f];
  }
  return no(`${type.replace(/::/g, ' ')} is not read yet`);
}

const POS = { 1: 'p1', 2: 'p2', 3: 'c' };
function sketch(K, { o, F, out, shapeOf, objects, obj, name, notes }) {
  const p = F.place('Placement'), own = { o: p.o, h: turned(p.q, [1, 0, 0]), v: turned(p.q, [0, 1, 0]), n: turned(p.q, [0, 0, 1]) }, list = [], id = fresh('s');
  // Where it stands: an origin plane, a flat face of the part so far, or a plane of its own.
  let support = Object.keys(PLANES).find(k => dist(PLANES[k].n, own.n) < 1e-9 && Math.abs(dot(own.o, own.n)) < 1e-9);
  const host = F.link('AttachmentSupport') || F.link('Support'), sub = (F.subs('AttachmentSupport')[0] || F.subs('Support')[0] || '').match(/Face(\d+)$/);
  if (!support && host && sub && shapeOf(host)) { const f = K.explore(shapeOf(host), 'FACE')[+sub[1] - 1], i = f && K.faceInfo(K.oc.TopoDS.Face(f)); if (i?.kind === 'plane' && Math.abs(Math.abs(dot(i.n, own.n)) - 1) < 1e-9 && Math.abs(dot(sub3(i.at, own.o), own.n)) < 1e-6) support = { k: 'face', at: i.at, kind: 'plane' }; if (support && dot(i.n, own.n) < 0) support = null; }
  if (!support) { const k = Object.keys(PLANES).find(k => dist(PLANES[k].n, own.n) < 1e-9), q = { id: fresh('q'), type: 'plane', name: `Plane.${out.filter(f => f.type === 'plane').length + 1}`, ...(k ? { mode: 'offset', ref: k, offset: tidy(dot(own.o, own.n)) } : { mode: 'fixed', at: own.o, normal: own.n }) }; list.push(q); support = q.id; }
  const frame = frameFor(own.o, own.n), at = (x, y) => to2(frame, to3(own, x, y)).map(tidy), turn = Math.atan2(dot(own.h, frame.v), dot(own.h, frame.h)), same = Math.abs(turn) < 1e-9 && dist(frame.o, own.o) < 1e-9;
  const E = [], geo = every(F && o.props.get('Geometry'), 'Geometry').map((g, i) => {
    const c = g.kids.find(k => k.at.StartX !== undefined || k.at.CenterX !== undefined || k.at.X !== undefined || /Spline|Ellipse|Curve|Point/.test(k.tag)), a = c?.at || {}, help = first(g, 'Construction')?.at.value === '1', P = (x, y) => { const [u, v] = at(+x, +y), e = { id: fresh('p'), type: 'point', x: u, y: v }; E.push(e); return e.id; }, more = help ? { construction: true } : {};
    const add = e => { E.push({ id: fresh('e'), ...e, ...more }); return E[E.length - 1]; }, t = g.at.type || '';
    if (/LineSegment/.test(t)) return add({ type: 'line', p1: P(a.StartX, a.StartY), p2: P(a.EndX, a.EndY) });
    if (/GeomCircle/.test(t)) return add({ type: 'circle', c: P(a.CenterX, a.CenterY), r: +a.Radius });
    if (/GeomArcOfCircle/.test(t)) { const r = +a.Radius, w = +(a.AngleXU || 0), back = +a.NormalZ < 0, q = s => { const k = (back ? -1 : 1) * (+s) + w; return P(+a.CenterX + r * Math.cos(k), +a.CenterY + r * Math.sin(k)); }, one = q(a.StartAngle), two = q(a.EndAngle); return { ...add({ type: 'arc', c: P(a.CenterX, a.CenterY), p1: back ? two : one, p2: back ? one : two }), swap: back }; }
    if (/GeomEllipse|GeomArcOfEllipse/.test(t)) {
      const o = at(+a.CenterX, +a.CenterY), w = +(a.AngleXU || 0), q = at(+a.CenterX + Math.cos(w), +a.CenterY + Math.sin(w)), e = { c: o, r1: +a.MajorRadius, r2: +a.MinorRadius, turn: Math.atan2(q[1] - o[1], q[0] - o[0]) }, back = +a.NormalZ < 0, held = { ...e, type: 'ellipse', c: P(a.CenterX, a.CenterY) }; if (/GeomEllipse/.test(t)) return add(held);
      const end = s => { const [x, y] = ovalAt(e, (back ? -1 : 1) * +s), k = { id: fresh('p'), type: 'point', x, y }; E.push(k); return k.id; }, one = end(a.StartAngle), two = end(a.EndAngle); return { ...add({ ...held, p1: back ? two : one, p2: back ? one : two }), swap: back };
    }
    if (/GeomPoint/.test(t)) { const e = E.find(e => e.id === P(a.X, a.Y)); if (!help) e.hole = true; return e; }
    if (/BSpline/.test(t) && !help) throw new Error('a sketch with a B-spline is not read yet'); if (!help) throw new Error(`a sketch with ${t.replace(/^.*Geom/, '')} is not read yet`);
    return null;
  });
  // Points that FreeCAD holds together are one point here.
  const up = new Map(), root = x => { while (up.has(x)) x = up.get(x); return x; }, cs = every(o.props.get('Constraints'), 'Constrain').map(c => c.at).filter(c => c.IsActive !== '0');
  const pt = (g, pos) => { const e = geo[+g]; if (+g === -1 && +pos === 1) return 'O'; if (!e) return null; if (e.type === 'point') return root(e.id); const k = e.swap && +pos < 3 ? POS[3 - pos] : POS[+pos]; return e[k] ? root(e[k]) : null; };
  const cur = g => +g === -1 ? 'H' : +g === -2 ? 'V' : geo[+g]?.id || null, ties = [], join = (a, b) => { if (!a || !b || a === b) return; if (a === 'O' || b === 'O') { ties.push(a === 'O' ? b : a); return; } up.set(b, a); };
  for (const c of cs) { const t = +c.Type; if ((t === 1 || ((t === 5 || t === 10) && +c.FirstPos && +c.SecondPos))) join(pt(c.First, c.FirstPos), pt(c.Second, c.SecondPos)); }
  for (const e of E) for (const k of ['p1', 'p2', 'c']) if (e[k]) e[k] = root(e[k]);
  const entities = E.filter(e => !up.has(e.id)).map(({ swap, ...e }) => e), constraints = [], lost = new Map();
  // What FreeCAD ties to an ellipse itself has no counterpart here. Its ends stay on it all the same.
  const oval = new Set(E.filter(e => e.type === 'ellipse').map(e => e.id));
  const put = (type, refs, value) => { if (refs.some(r => !r || oval.has(r))) { lost.set(type, (lost.get(type) || 0) + 1); return; } constraints.push({ id: fresh('k'), type, refs, ...(value !== undefined ? { value: tidy(value) } : {}) }); };
  for (const e of new Set(ties.map(root))) put('coincident', [e, 'O']);
  const quarter = Math.round(turn / (Math.PI / 2)), square = Math.abs(turn - quarter * Math.PI / 2) < 1e-9, odd = square && quarter % 2;
  const N = { 2: 'horizontal', 3: 'vertical', 4: 'parallel', 10: 'perpendicular', 12: 'equal' };
  for (const c of cs) {
    const t = +c.Type, v = +c.Value, A = +c.FirstPos, B = +c.SecondPos, two = +c.Second > -2000, one = A ? pt(c.First, A) : cur(c.First), other = two ? (B ? pt(c.Second, B) : cur(c.Second)) : null, drive = c.IsDriving !== '0';
    if (t === 1 || t === 15 || t === 17 || (!drive && t > 5 && t !== 10 && t !== 12)) continue;
    if (t === 2 || t === 3) { const k = (t === 2) !== !!odd ? 'horizontal' : 'vertical'; if (square) put(k, two ? [one, other] : [one]); continue; }
    if (t === 5) { put('tangent', [cur(c.First), cur(c.Second)]); continue; }
    if (t === 4 || t === 10 || t === 12) { if (t === 10 && A) { lost.set('perpendicular', 1); continue; } put(N[t], [one, other]); continue; }
    if (t === 6) { if (!two && !A) put('length', [one], v); else { put('distance', [one, other], Math.abs(v)); const k = constraints[constraints.length - 1], round = i => i && /circle|arc/.test(entities.find(e => e.id === i)?.type); if (k?.type === 'distance' && (round(one) || round(other))) { const { d, radii } = spanOf(entities, k.refs); k.rim = rimOf(d, radii); } } continue; }
    if (t === 7 || t === 8) { const k = (t === 7) !== !!odd ? 'distanceX' : 'distanceY'; if (!square) continue; if (!two && A) put(k, ['O', one], Math.abs(v)); else if (!two) put(k, [pt(c.First, 1), pt(c.First, 2)], Math.abs(v)); else put(k, [one, other], Math.abs(v)); continue; }
    if (t === 9) { const a = Math.abs(v) * 180 / Math.PI % 360, w = a > 180 ? 360 - a : a; put('angle', two ? [cur(c.First), cur(c.Second)] : [odd ? 'V' : 'H', one], w); continue; }
    if (t === 11) { put('radius', [one], v); continue; } if (t === 18) { put('diameter', [one], v); continue; }
    if (t === 13) { put('coincident', [one, other]); continue; }
    if (t === 14) { const third = +c.ThirdPos ? pt(c.Third, c.ThirdPos) : cur(c.Third); if (third === 'H' || third === 'V') { if (square) put('symmetric', [one, other, odd ? (third === 'H' ? 'V' : 'H') : third]); } else put('symmetric', [one, other, third]); continue; }
    lost.set(`kind ${t}`, 1);
  }
  const s = { id, type: 'sketch', name, support, entities, constraints };
  Object.defineProperties(s, { same: { value: same }, frame: { value: frame } });
  if (lost.size) notes.push(`${F.label}: ${[...lost.values()].reduce((a, b) => a + b, 0)} sketch constraints were not taken over. The geometry is unchanged.`);
  return [...list, s];
}
const tidy = x => { const r = Math.round(x * 1e9) / 1e9; return Object.is(r, -0) ? 0 : r; }, sub3 = sub;

// ------------------------------------------------------------ writing
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]), f16 = x => (Math.abs(x) < 1e-15 ? 0 : x).toFixed(16);
function quaternion(h, v, n) {
  // The rotation that takes X to h, Y to v and Z to n.
  const m = [[h[0], v[0], n[0]], [h[1], v[1], n[1]], [h[2], v[2], n[2]]], t = m[0][0] + m[1][1] + m[2][2]; let q;
  if (t > 0) { const s = Math.sqrt(t + 1) * 2; q = [(m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, s / 4]; }
  else if (m[0][0] > m[1][1] && m[0][0] > m[2][2]) { const s = Math.sqrt(1 + m[0][0] - m[1][1] - m[2][2]) * 2; q = [s / 4, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s, (m[2][1] - m[1][2]) / s]; }
  else if (m[1][1] > m[2][2]) { const s = Math.sqrt(1 + m[1][1] - m[0][0] - m[2][2]) * 2; q = [(m[0][1] + m[1][0]) / s, s / 4, (m[1][2] + m[2][1]) / s, (m[0][2] - m[2][0]) / s]; }
  else { const s = Math.sqrt(1 + m[2][2] - m[0][0] - m[1][1]) * 2; q = [(m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, s / 4, (m[1][0] - m[0][1]) / s]; }
  return q;
}
// The same rotation as an angle and an axis, which FreeCAD reads first.
const turnOf = q => { const s = Math.hypot(q[0], q[1], q[2]), a = s < 1e-15 ? [0, 0, 1] : q.slice(0, 3).map(x => x / s); return `A="${f16(2 * Math.atan2(s, q[3]))}" Ox="${f16(a[0])}" Oy="${f16(a[1])}" Oz="${f16(a[2])}"`; };
const P = {
  prop: (name, type, body) => `<Property name="${name}" type="${type}">${body}</Property>`,
  text: (k, v) => P.prop(k, 'App::PropertyString', `<String value="${esc(v)}"/>`), bool: (k, v) => P.prop(k, 'App::PropertyBool', `<Bool value="${!!v}"/>`), pick: (k, v) => P.prop(k, 'App::PropertyEnumeration', `<Integer value="${v}"/>`),
  len: (k, v) => P.prop(k, 'App::PropertyLength', `<Float value="${f16(v)}"/>`), ang: (k, v) => P.prop(k, 'App::PropertyAngle', `<Float value="${f16(v)}"/>`), con: (k, v) => P.prop(k, 'App::PropertyQuantityConstraint', `<Float value="${f16(v)}"/>`),
  link: (k, v) => P.prop(k, 'App::PropertyLink', `<Link value="${v || ''}"/>`), links: (k, v) => P.prop(k, 'App::PropertyLinkList', `<LinkList count="${v.length}">${v.map(x => `<Link value="${x}"/>`).join('')}</LinkList>`),
  sub: (k, v, s = []) => P.prop(k, 'App::PropertyLinkSub', `<LinkSub value="${v || ''}" count="${s.length}">${s.map(x => `<Sub value="${x}"/>`).join('')}</LinkSub>`), count: (k, v) => P.prop(k, 'App::PropertyIntegerConstraint', `<Integer value="${v}"/>`),
  place: (k, o = [0, 0, 0], q = [0, 0, 0, 1]) => P.prop(k, 'App::PropertyPlacement', `<PropertyPlacement Px="${f16(o[0])}" Py="${f16(o[1])}" Pz="${f16(o[2])}" Q0="${f16(q[0])}" Q1="${f16(q[1])}" Q2="${f16(q[2])}" Q3="${f16(q[3])}" ${turnOf(q)}/>`),
  shape: (k, file) => P.prop(k, 'Part::PropertyPartShape', `<Part file="${file}"/>`),
};

// An element of a sketch. FreeCAD since 0.19 stops reading at one without its extension.
const shaped = (id, kind, body, help) => `<Geometry type="Part::Geom${kind}" id="${id}" migrated="1"><GeoExtensions count="1"><GeoExtension type="Sketcher::SketchGeometryExtension" id="${id}" internalGeometryType="0" geometryModeFlags="${help ? '00000000000000000000000000000010' : '0'.repeat(32)}" geometryLayer="0"/></GeoExtensions>${body}<Construction value="${help}"/></Geometry>`;

export async function write(K, doc, build) {
  const objects = [], files = [], notes = []; let count = 0;
  const object = (type, label, props, ext) => { const name = `${type.split('::')[1].replace('Object', '')}${objects.length ? String(++count).padStart(3, '0') : ''}`; objects.push({ type, name, props: [P.text('Label', label), ...props], ext }); return name; };
  const keep = (name, shape) => { const file = `${name}.Shape.brp`; files.push([file, K.brep(shape)]); return P.shape('Shape', file); };
  const full = build(doc.features.length); doc = K.spelled(doc, full); const live = doc.features.filter(f => !f.suppressed), bad = live.find(f => full.errors[f.id]); if (bad) throw new Error(`${bad.name} is not built. Correct it first.`);
  const V = x => typeof x === 'number' ? x : K.value(x, full.scope), after = f => build(doc.features.indexOf(f) + 1).state;
  // What FreeCAD cannot express is taken in as one solid with everything before it.
  const plainHole = f => ['simple', 'counterbored', 'countersunk', undefined].includes(f.holeType);
  // Where the order of a pattern matters, its copies are written one by one, if they are pads and pockets.
  const late = new Set(live.filter(f => f.features?.length > 1 && K.apart(doc.features, doc.parameters, f)).map(f => f.id)), taken = new Set(), home = bodiesOf(doc.features, taken), one = K.solids(full.state).length === 1;
  // A body that was taken counts to the one that took it.
  const host = h => { while (taken.has(h)) h = live.find(f => f.type.startsWith('bool') && f.body === h).into || 'main'; return h; };
  for (const [own, solid] of K.solids(full.state)) {
  const group = [], names = new Map(), all = live.filter(f => f.type !== 'body' && host(home.get(f.id)) === own); let base = null;
  const can = f => f && !(late.has(f.id) && !(f.type !== 'mirror' && f.features.every(i => ['pad', 'pocket'].includes(all.find(g => g.id === i)?.type)))) && !(full.state.seen[f.id]?.shaped || f.variable || f.thin || f.outside) && (['sketch', 'plane', 'pad', 'pocket', 'fillet', 'chamfer'].includes(f.type) || (f.type === 'hole' && plainHole(f)) || ((f.type === 'shaft' || f.type === 'groove') && (f.axis === 'H' || f.axis === 'V')) || f.type === 'shell' && !V(f.outside ?? 0) || (['rectpattern', 'circpattern'].includes(f.type) && f.features?.length && f.features.every(i => can(all.find(g => g.id === i)) && ['pad', 'pocket', 'hole', 'shaft', 'groove'].includes(all.find(g => g.id === i).type))) || (f.type === 'mirror' && f.features?.length && typeof f.plane === 'string' && PLANES[f.plane]));
  let lastOdd = all.reduce((k, f, i) => can(f) ? k : i, -1);
  // A pattern can only repeat what is a feature in the file.
  for (let again = true; again;) { again = false; all.forEach((f, i) => { if (i > lastOdd && (f.features || []).some(id => all.findIndex(g => g.id === id) <= lastOdd)) { lastOdd = i; again = true; } }); }
  let start = 0, body0 = null;
  const body = object('PartDesign::Body', own === 'main' || one ? doc.name || 'Body' : doc.features.find(f => f.id === own).name, []), origin = object('App::Origin', 'Origin', []), roles = {};
  for (const [r, q] of [['X_Axis', undefined], ['Y_Axis', [0.5, 0.5, 0.5, 0.5]], ['Z_Axis', [0.5, -0.5, 0.5, 0.5]]]) roles[r] = object('App::Line', r.replace('_', '-'), [P.text('Role', r), P.place('Placement', undefined, q)]);
  const XZ = [Math.SQRT1_2, 0, 0, Math.SQRT1_2], YZ = [0.5, 0.5, 0.5, 0.5]; for (const [r, q] of [['XY_Plane', undefined], ['XZ_Plane', XZ], ['YZ_Plane', YZ]]) roles[r] = object('App::Plane', r.replace('_', '-'), [P.text('Role', r), P.place('Placement', undefined, q)]);
  objects.find(o => o.name === origin).props.push(P.links('OriginFeatures', Object.values(roles)));
  if (lastOdd >= 0) {
    const f = all[lastOdd], s = after(f).body, n = object('Part::Feature', `${doc.name || 'Part'} up to ${f.name}`, [P.bool('Visibility', false)]); objects.find(o => o.name === n).props.push(keep(n, s.shape)); body0 = s; start = lastOdd + 1;
    base = object('PartDesign::FeatureBase', 'BaseFeature', [P.link('BaseFeature', n), P.bool('Visibility', false)]); objects.find(o => o.name === base).props.push(keep(base, s.shape)); objects.find(o => o.name === body).props.push(P.link('BaseFeature', n)); group.push(base);
    notes.push(`${f.name} has no counterpart in FreeCAD. Everything up to there is one solid in the file.`);
  }
  let here = body0, prev = base;
  const sketch = (sk, label, { shift = 0, move = null, rings } = {}) => {
    let fr = { ...sk.frame, o: add(sk.frame.o, mul(sk.frame.n, shift)) }; if (move) { const o = move(fr.o), h = sub(move(add(fr.o, fr.h)), o), v = sub(move(add(fr.o, fr.v)), o); fr = { o, h, v, n: cross(h, v) }; }
    const t = table(sk.sketch), geo = [], pos = new Map(), line = [], C = [], con = (type, a, b, c, v = 0) => C.push(`<Constrain Name="" Type="${type}" Value="${f16(v)}" First="${a?.[0] ?? -2000}" FirstPos="${a?.[1] ?? 0}" Second="${b?.[0] ?? -2000}" SecondPos="${b?.[1] ?? 0}" Third="${c?.[0] ?? -2000}" ThirdPos="${c?.[1] ?? 0}" LabelDistance="10" LabelPosition="0" IsDriving="1" IsInVirtualSpace="0" IsActive="1"/>`);
    // Where two curves meet tangentially, FreeCAD wants one constraint on both ends in place of two.
    const smooth = new Set((sk.sketch.constraints || []).filter(c => c.type === 'tangent').map(c => [...c.refs].sort().join()));
    const spot = (id, at, me) => { if (!pos.has(id)) { pos.set(id, at); return; } const other = line[pos.get(id)[0]], key = [other, me].sort().join(); if (at[1] < 3 && pos.get(id)[1] < 3 && smooth.has(key) && other !== me) { con(5, pos.get(id), at); done.add(key); } else con(1, at, pos.get(id)); }, done = new Set(), loosened = new Set(), z = 'NormalX="0" NormalY="0" NormalZ="1" AngleXU="0"';
    for (const e of sk.sketch.entities) {
      if (e.type === 'point') continue; const c = curve(e, t), i = geo.length, help = e.construction || e.axis ? 1 : 0;
      const body = c.kind === 'line' ? ['LineSegment', `<LineSegment StartX="${f16(c.a[0])}" StartY="${f16(c.a[1])}" StartZ="0" EndX="${f16(c.b[0])}" EndY="${f16(c.b[1])}" EndZ="0"/>`]
        : c.kind === 'spline' ? ['BSplineCurve', bspline(K.spline(c.pts, q => K.pnt([...q, 0])))]
        : c.kind === 'ellipse' ? ellipse(c, z.replace(/ AngleXU.*/, ''))
        : c.kind === 'circle' ? ['Circle', `<Circle CenterX="${f16(c.c[0])}" CenterY="${f16(c.c[1])}" CenterZ="0" ${z} Radius="${f16(c.r)}"/>`] : ['ArcOfCircle', `<ArcOfCircle CenterX="${f16(c.c[0])}" CenterY="${f16(c.c[1])}" CenterZ="0" ${z} Radius="${f16(c.r)}" StartAngle="${f16(c.a0)}" EndAngle="${f16(c.a0 + c.sweep)}"/>`];
      geo.push(shaped(geo.length + 1, body[0], body[1], help)); line.push(e.id);
      if (e.pts) { spot(e.pts[0], [i, 1], e.id); spot(e.pts[e.pts.length - 1], [i, 2], e.id); loosened.add('the points a spline runs through'); }
      if (e.p1) { spot(e.p1, [i, 1], e.id); spot(e.p2, [i, 2], e.id); } if (e.c) spot(e.c, [i, 3], e.id);
    }
    const loose = rings || []; for (const [x, y, r] of loose) { geo.push(shaped(geo.length + 1, 'Circle', `<Circle CenterX="${f16(x)}" CenterY="${f16(y)}" CenterZ="0" ${z} Radius="${f16(r)}"/>`, 0)); line.push(null); }
    if (loose.length) for (const e of sk.sketch.entities) if (e.hole) { const i = loose.findIndex(([x, y]) => Math.hypot(x - e.x, y - e.y) < 1e-9); if (i >= 0) pos.set(e.id, [geo.length - loose.length + i, 3]); }
    const middle = r => pos.get(sk.sketch.entities.find(e => e.id === r)?.c), round = r => !!middle(r), at = r => r === 'O' ? [-1, 1] : r === 'H' ? [-1, 0] : r === 'V' ? [-2, 0] : pos.get(r) || (line.indexOf(r) >= 0 ? [line.indexOf(r), 0] : null);
    for (const c of sk.sketch.constraints || []) {
      const held = C.length, tied = done.has([...c.refs].sort().join());
      const [a, b, d] = c.refs.map(at), isPt = r => r === 'O' || pos.has(r); if (!a || (c.refs.length > 1 && !b)) { loosened.add(wordOf(c).label.toLowerCase()); continue; } const v = c.value === undefined ? 0 : V(c.value), xy = r => r === 'O' ? [0, 0] : t.xy(r);
      if (c.type === 'coincident') { if (isPt(c.refs[0]) && isPt(c.refs[1])) con(1, a, b); else con(13, isPt(c.refs[0]) ? a : b, isPt(c.refs[0]) ? b : a); }
      if (c.type === 'horizontal' || c.type === 'vertical') con(c.type === 'horizontal' ? 2 : 3, a, b); if (c.type === 'parallel') con(4, a, b); if (c.type === 'perpendicular') con(10, a, b); if (c.type === 'tangent' && !done.has([...c.refs].sort().join())) con(5, a, b); if (c.type === 'equal') con(12, a, b);
      if (c.type === 'symmetric' && d && isPt(c.refs[0]) && isPt(c.refs[1])) con(14, a, b, d); if (c.type === 'length') con(6, a, null, null, v); if (c.type === 'radius') con(11, a, null, null, v); if (c.type === 'diameter') con(18, a, null, null, v);
      if (c.type === 'distanceX' || c.type === 'distanceY') { const i = c.type === 'distanceX' ? 0 : 1, [p, q] = c.refs.map((r, j) => round(r) ? middle(r) : isPt(r) ? [a, b][j] : null), [u, w] = c.refs.map(r => round(r) ? xy(sk.sketch.entities.find(e => e.id === r).c) : isPt(r) ? xy(r) : null); if (p && q) { const s = w[i] - u[i]; con(7 + i, s < 0 ? q : p, s < 0 ? p : q, null, v); } }
      // FreeCAD measures to the near edge of a circle. A distance to its center goes to the point there.
      if (c.type === 'distance' && c.rim) { const { d: far, radii } = spanOf(sk.sketch.entities, c.refs); if (`${rimOf(far, radii)}` === `${c.rim}`) { const i = isPt(c.refs[0]) || (round(c.refs[0]) && !isPt(c.refs[1])) ? 0 : 1; con(6, i ? b : a, i ? a : b, null, v); } }
      else if (c.type === 'distance') { const [p0, p1] = c.refs.map(r => isPt(r) || round(r)), [q, w] = c.refs.map((r, i) => round(r) ? middle(r) : [a, b][i]); if (p0 && p1) con(6, q, w, null, v); else if (p0 || p1) con(6, p0 ? q : w, p0 ? w : q, null, v); else { const k = b[0] < 0 ? 0 : 1; con(6, [[a, b][k][0], 1], [a, b][1 - k], null, v); } }
      if (C.length === held && !tied) loosened.add(wordOf(c).label.toLowerCase());
    }
    if (loosened.size) notes.push(`${label}: FreeCAD has no counterpart for ${[...loosened].join(', ')}, or none is written yet. The geometry is the same.`);
    const n = object('Sketcher::SketchObject', label, [P.bool('Visibility', false), P.pick('MapMode', 0), P.place('Placement', fr.o, quaternion(fr.h, fr.v, fr.n)), P.prop('Geometry', 'Part::PropertyGeometryList', `<GeometryList count="${geo.length}">${geo.join('')}</GeometryList>`), P.prop('Constraints', 'Sketcher::PropertyConstraintList', `<ConstraintList count="${C.length}">${C.join('')}</ConstraintList>`)]);
    // FreeCAD takes the place of a sketch from its stored shape, so the shape is drawn on xy and moved there.
    const flat = PLANES.XY, parts = new K.oc.TopoDS_Compound(), B = new K.oc.TopoDS_Builder(); B.MakeCompound(parts);
    for (const c of [...sk.sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, t)), ...loose.map(([x, y, r]) => ({ kind: 'circle', c: [x, y], r }))]) B.Add(parts, K.edgeOf(c, flat, p => new K.oc.BRepBuilderAPI_MakeVertex(K.pnt([...p, 0])).Vertex()));
    const T = new K.oc.gp_Trsf(); T.SetTransformation(new K.oc.gp_Ax3(K.pnt(fr.o), K.dir(fr.n), K.dir(fr.h)), new K.oc.gp_Ax3(K.pnt([0, 0, 0]), K.dir([0, 0, 1]), K.dir([1, 0, 0])));
    objects.find(o => o.name === n).props.push(keep(n, new K.oc.BRepBuilderAPI_Transform(parts, T, false, false).Shape()));
    group.push(n); return n;
  };
  const feature = (type, label, props, state) => { const n = object(`PartDesign::${type}`, label, [P.link('BaseFeature', prev), P.bool('Refine', true), P.bool('Visibility', false), ...props]); objects.find(o => o.name === n).props.push(keep(n, state.body.shape)); group.push(n); prev = n; return n; };
  const index = (b, refs, kind) => { const s = b.shape, list = K.explore(s, kind), ix = K.index(list), t = K.topology(b); return refs.map(k => `${kind === 'EDGE' ? 'Edge' : 'Face'}${ix.of(kind === 'EDGE' ? t.edges[k] : t.faces[k]) + 1}`); };

  // The shape after each copy of a pattern, as FreeCAD stores one with every feature. The last is the one the kernel has.
  const growth = (f, st) => { let body = here, left = st.copied[f.id].length; return (id, place) => { for (const q of st.copied[f.id]) if (q.id === id && (place === undefined || q.place === place)) { body = K.boolean(q.sign > 0 ? 'Fuse' : 'Cut', body, q.tools, f.id); left--; } return { body: left ? body : st.body }; }; };
  for (const f of all.slice(start)) {
    const st = after(f), seen = st.seen[f.id], sk = st.sketches[f.sketch]; if (f.type === 'sketch' || f.type === 'plane') continue;
    const pad = (g, seen, sk, label, move, state) => { const [a, b] = seen.range, isPad = g.type === 'pad', s = sketch(sk, sk.name, { shift: isPad ? a : b, move }); return feature(isPad ? 'Pad' : 'Pocket', label, [P.sub('Profile', s), P.pick('Type', 0), P.len('Length', b - a)], state); };
    if (f.type === 'pad' || f.type === 'pocket') names.set(f.id, pad(f, seen, sk, f.name, null, st));
    else if (f.type === 'hole') {
      const d = V(f.diameter), flip = dot(seen.d, sk.frame.n) > 0, s = sketch(sk, sk.name, { rings: seen.centres.filter(c => !sk.sketch.entities.some(e => e.type === 'circle' && !e.construction && Math.hypot(...sub2(table(sk.sketch).xy(e.c), c)) < 1e-9)).map(c => [...c, d / 2]) }), cut = { counterbored: 1, countersunk: 2 }[f.holeType] || 0, hd = cut ? V(f.headDepth) : 0, D = cut === 1 ? V(f.headDiameter) : cut ? d + 2 * hd * Math.tan(V(f.headAngle) * Math.PI / 360) : 0;
      names.set(f.id, feature('Hole', f.name, [P.sub('Profile', s), P.bool('Reversed', flip), P.len('Diameter', d), P.pick('ThreadType', 0), P.pick('DepthType', f.limit?.mode === 'last' || seen.alone ? 1 : 0), P.len('Depth', seen.depth), P.pick('DrillPoint', f.bottom === 'v' && !['last', 'next'].includes(f.limit?.mode) ? 1 : 0), P.ang('DrillPointAngle', V(f.bottomAngle ?? 120)), P.pick('HoleCutType', cut), ...(cut ? [P.bool('HoleCutCustomValues', true), P.len('HoleCutDiameter', D), P.len('HoleCutDepth', hd), P.ang('HoleCutCountersinkAngle', cut === 2 ? V(f.headAngle) : 90)] : [])], st));
      if (f.thread) notes.push(`${f.name}: the thread is not written to FreeCAD yet. The hole has the tapping size.`);
    } else if (f.type === 'shaft' || f.type === 'groove') {
      // Turned back by the second angle, so that one angle is left.
      const [one, two] = seen.angles, x = seen.axis, k = x.d, a = -two * Math.PI / 180, spin = p => { const w = sub(p, x.o); return add(x.o, add(add(mul(w, Math.cos(a)), mul(cross(k, w), Math.sin(a))), mul(k, dot(k, w) * (1 - Math.cos(a))))); }, s = sketch(sk, sk.name, { move: two ? spin : null });
      names.set(f.id, feature(f.type === 'shaft' ? 'Revolution' : 'Groove', f.name, [P.sub('Profile', s), P.sub('ReferenceAxis', s, [`${f.axis}_Axis`]), P.prop('Angle', 'App::PropertyAngle', `<Float value="${f16(one + two)}"/>`), P.bool('Reversed', false)], st));
    } else if (f.type === 'fillet' || f.type === 'chamfer') {
      const host = here, picked = K.pickedEdges(host, f.edges), subs = index(host, picked, 'EDGE'), one = f.type === 'chamfer' && f.mode === 'lengths';
      if (one && Math.abs(seen.lengths[0] - seen.lengths[1]) > 1e-9) notes.push(`${f.name}: FreeCAD decides itself which side of an edge gets the first length. Check it after a recompute.`);
      names.set(f.id, feature(f.type === 'fillet' ? 'Fillet' : 'Chamfer', f.name, [P.sub('Base', prev, subs), ...(f.type === 'fillet' ? [P.con('Radius', V(f.radius))] : [P.pick('ChamferType', one ? 1 : 2), P.con('Size', seen.lengths[0]), P.con('Size2', seen.lengths[1]), P.ang('Angle', V(f.angle ?? 45)), P.bool('FlipDirection', f.flip)])], st));
    } else if (late.has(f.id)) {
      const grow = growth(f, st);
      for (const [i, m] of moves(seen).entries()) for (const id of f.features) { const g = all.find(q => q.id === id); names.set(f.id, pad(g, st.seen[id], st.sketches[g.sketch], `${f.name} ${i + 2}${id === f.features[0] ? '' : ` ${g.name}`}`, m, grow(id, i))); }
    } else if (f.type === 'shell') names.set(f.id, feature('Thickness', f.name, [P.sub('Base', prev, index(here, K.picked(here, f.faces), 'FACE')), P.len('Value', V(f.thickness)), P.bool('Reversed', true), P.pick('Mode', 0), P.pick('Join', 1)], st));
    else if (f.type === 'circpattern' && Math.abs(Math.abs(unit(seen.axis.d).find(x => Math.abs(x) > 0.5)) - 1) < 1e-9 && Math.hypot(...cross(seen.axis.o, seen.axis.d)) < 1e-9 && f.mode !== 'step' && !seen.inside) {
      const i = seen.axis.d.findIndex(x => Math.abs(x) > 0.5), a = V(f.angle ?? 360); names.set(f.id, feature('PolarPattern', f.name, [P.links('Originals', f.features.map(q => names.get(q))), P.sub('Axis', roles[`${'XYZ'[i]}_Axis`], ['']), P.ang('Angle', Math.abs(a)), P.count('Occurrences', seen.turns.length + 1), P.bool('Reversed', (a < 0) !== (seen.axis.d[i] < 0))], st));
    } else if (f.type === 'rectpattern' && !seen.inside && seen.dirs.length === 1 && Math.abs(Math.max(...seen.dirs[0].d.map(Math.abs)) - 1) < 1e-9) {
      const [q] = seen.dirs, i = q.d.findIndex(x => Math.abs(x) > 0.5); names.set(f.id, feature('LinearPattern', f.name, [P.links('Originals', f.features.map(x => names.get(x))), P.sub('Direction', roles[`${'XYZ'[i]}_Axis`], ['']), P.len('Length', q.s * (q.n - 1)), P.count('Occurrences', q.n), P.bool('Reversed', q.d[i] < 0)], st));
    } else if (f.type === 'mirror') names.set(f.id, feature('Mirrored', f.name, [P.links('Originals', f.features.map(q => names.get(q))), P.sub('MirrorPlane', roles[{ XY: 'XY_Plane', YZ: 'YZ_Plane', ZX: 'XZ_Plane' }[f.plane]], [''])], st));
    else {
      // Two directions or a free axis: every instance becomes a feature of its own.
      const grow = growth(f, st);
      for (const id of f.features) { const g = all.find(q => q.id === id), gs = st.seen[id], gk = st.sketches[g.sketch];
        if (g.type === 'hole' && seen.shifts && seen.shifts.every(s => Math.abs(dot(s, gk.frame.n)) < 1e-9)) {
          const d = V(g.diameter), c = seen.shifts.flatMap(s => gs.centres.map(q => { const p = to2(gk.frame, add(to3(gk.frame, ...q), s)); return [...p, d / 2]; })), s = sketch({ ...gk, sketch: { entities: [], constraints: [] } }, `${gk.name} repeated`, { rings: c }), model = objects.find(o => o.name === names.get(id)).props.filter(p => /name="(Reversed|Diameter|ThreadType|DepthType|Depth|DrillPoint|DrillPointAngle|HoleCut\w+)"/.test(p));
          names.set(f.id, feature('Hole', f.name, [P.sub('Profile', s), ...model], grow(id)));
        } else if (g.type === 'pad' || g.type === 'pocket') moves(seen).forEach((m, i) => names.set(f.id, pad(g, gs, gk, `${f.name} ${i + 2}`, m, grow(id, i)))); else throw new Error(`${f.name}: this pattern is not written to FreeCAD yet`);
      }
    }
    here = st.body;
  }
  const B = objects.find(o => o.name === body); B.props.push(P.links('Group', group), P.link('Tip', prev), P.link('Origin', origin), P.place('Placement'), P.bool('Visibility', true), keep(body, solid.shape));
  }
  const xml = `<?xml version='1.0' encoding='utf-8'?>\n<!-- Written by catre CAD. https://mlyengineering.github.io/catre/cad/ -->\n<Document SchemaVersion="4" ProgramVersion="0.21R33771 (Git)" FileVersion="1">\n<Properties Count="1" TransientCount="0">${P.text('Label', doc.name || 'Part')}</Properties>\n<Objects Count="${objects.length}">\n${objects.map((o, i) => `<Object type="${o.type}" name="${o.name}" id="${i + 1}"/>`).join('\n')}\n</Objects>\n<ObjectData Count="${objects.length}">\n${objects.map(o => `<Object name="${o.name}">\n<Properties Count="${o.props.length}" TransientCount="0">\n${o.props.join('\n')}\n</Properties>\n</Object>`).join('\n')}\n</ObjectData>\n</Document>\n`;
  return { bytes: await zip([['Document.xml', xml], ...files]), notes };
}
// The places of a pattern as functions of a point.
const moves = seen => seen.shifts ? seen.shifts.map(s => p => add(p, s)) : seen.turns.map(a => p => { const r = a * Math.PI / 180, x = seen.axis, k = x.d, w = sub(p, x.o); return add(x.o, add(add(mul(w, Math.cos(r)), mul(cross(k, w), Math.sin(r))), mul(k, dot(k, w) * (1 - Math.cos(r))))); });
// FreeCAD counts from the larger radius.
const ellipse = (c, normal) => { const k = c.r1 >= c.r2 ? 0 : Math.PI / 2, head = `CenterX="${f16(c.c[0])}" CenterY="${f16(c.c[1])}" CenterZ="0" ${normal} MajorRadius="${f16(Math.max(c.r1, c.r2))}" MinorRadius="${f16(Math.min(c.r1, c.r2))}" AngleXU="${f16(c.turn + k)}"`; return c.a ? ['ArcOfEllipse', `<ArcOfEllipse ${head} StartAngle="${f16(c.a0 - k)}" EndAngle="${f16(c.a0 - k + c.sweep)}"/>`] : ['Ellipse', `<Ellipse ${head}/>`]; };
const bspline = g => { const row = (n, f) => Array.from({ length: n }, (_, i) => f(i + 1)).join(''); return `<BSplineCurve PolesCount="${g.NbPoles()}" KnotsCount="${g.NbKnots()}" Degree="${g.Degree()}" IsPeriodic="0">${row(g.NbPoles(), i => { const p = g.Pole(i); return `<Pole X="${f16(p.X())}" Y="${f16(p.Y())}" Z="0" Weight="1"/>`; })}${row(g.NbKnots(), i => `<Knot Value="${f16(g.Knot(i))}" Mult="${g.Multiplicity(i)}"/>`)}</BSplineCurve>`; };
const sub2 = (a, b) => [a[0] - b[0], a[1] - b[1]];
