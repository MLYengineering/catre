// A design as a CATIA macro. CATIA runs it and builds every feature itself, so nothing of the file format is needed.
// The calls are in part those of the harvest macro that ran in CATIA V5R21 (docs/NATIVE-RUN-2.md), and others from the same
// interfaces that have not run there. Each step is named, so a stop says where it was.
import { add, sub, mul, dot, cross, PLANES } from './geom.js';
import { table, curve } from './profile.js';
import { spanOf } from './solver.js';

const n = x => { const r = Math.round(x * 1e9) / 1e9; return Object.is(r, -0) || r === 0 ? '0.0' : /e/.test(String(r)) ? r.toFixed(9) : Number.isInteger(r) ? `${r}.0` : String(r); };
const xyz = p => p.map(n).join(', ');
const text = s => `"${String(s).replace(/[^\x20-\x7e]/g, '_').replace(/"/g, "'")}"`;
// CATIA's numbers for the kinds of constraint.
const KIND = { equidistant: 17, distance: 1, distanceX: 1, distanceY: 1, coincident: 2, concentric: 3, tangent: 4, midpoint: 16, length: 5, angle: 6, parallel: 8, horizontal: 10, perpendicular: 11, vertical: 13, radius: 14, diameter: 14 };

export function macroFor(K, doc, built) {
  doc = K.spelled(doc, built);
  const { state, scope } = built, out = [], V = x => typeof x === 'number' ? x : K.value(x, scope);
  const say = s => out.push(s ? `    ${s}` : ''), stage = f => { say(); say(`Stage = ${text(f.name)}`); };
  const axes = [], bodies = new Map([['main', 'Part.MainBody']]), many = doc.features.some(f => f.type === 'body' && !f.suppressed); let planes = 0, sketches = 0;
  const bad = doc.features.find(f => !f.suppressed && built.errors[f.id]);
  if (bad) throw new Error(`${bad.name} is not built. Correct it first.`);

  // A plane as a reference. Origin planes are named, parallel ones are offsets, others an equation.
  const plane = f => {
    for (const [name, p] of Object.entries(PLANES)) {
      const s = dot(f.n, p.n); if (Math.abs(Math.abs(s) - 1) > 1e-9) continue;
      const d = dot(f.o, p.n), base = `Part.OriginElements.Plane${name}`; if (Math.abs(d) < 1e-9) return base;
      const v = `Plane${++planes}`; say(`Set ${v} = Geo.AddNewPlaneOffset(Ref(${base}), ${n(d)}, False)`); say(`Body.InsertHybridShape ${v}`); say('Part.Update'); return v;
    }
    const v = `Plane${++planes}`; say(`Set ${v} = Geo.AddNewPlaneEquation(${xyz(f.n)}, ${n(dot(f.o, f.n))})`); say(`Body.InsertHybridShape ${v}`); say('Part.Update'); return v;
  };
  const line = (o, d) => { const key = [...o, ...d].map(n).join(), old = axes.find(a => a.key === key); if (old) return old.v; const v = `Axis${axes.length + 1}`; axes.push({ key, v }); say(`Set ${v} = Line3(${xyz(o)}, ${xyz(add(o, mul(d, 10)))})`); return v; };

  // A sketch with its points shared and its constraints. `move` carries a copy for a repeated feature.
  const sketch = (sk, name, { move = p => p, axis, keep = true } = {}) => {
    const fr = sk.frame, o = move(fr.o), h = sub(move(add(fr.o, fr.h)), o), v = sub(move(add(fr.o, fr.v)), o), f = { o, h, v, n: cross(h, v) };
    const id = `Sketch${++sketches}`, t = table(sk.sketch), ids = new Map(), E = [...sk.sketch.entities];
    say(`Set ${id} = NewSketch(${text(name)}, ${plane(f)}, ${xyz(o)}, ${xyz(h)}, ${xyz(v)})`);
    const used = new Set(E.flatMap(e => [e.p1, e.p2, e.c, ...(e.pts || [])])), held = new Set((sk.sketch.constraints || []).flatMap(c => c.refs));
    // A spline makes its own points. One that something else needs as well is tied to it.
    const ends = new Set([...E.flatMap(e => [e.p1, e.p2, e.c]), ...held]);
    for (const e of E) if (e.type === 'point' && ends.has(e.id)) { const q = `P${ids.size}`; ids.set(e.id, q); say(`Set ${q} = Draw.CreatePoint(${n(e.x)}, ${n(e.y)})`); if (e.construction || !used.has(e.id)) say(`${q}.Construction = True`); }
    for (const e of E) {
      if (e.type === 'point') continue;
      const c = curve(e, t), q = `E${ids.size}`; ids.set(e.id, q); if (c.kind === 'ellipse') throw new Error(`${name}: an ellipse is not written to a macro yet`);
      if (c.kind === 'line') say(`Set ${q} = Draw.CreateLine(${[...c.a, ...c.b].map(n).join(', ')})`);
      if (c.kind === 'circle') say(`Set ${q} = Draw.CreateClosedCircle(${[...c.c, c.r].map(n).join(', ')})`);
      if (c.kind === 'arc') say(`Set ${q} = Draw.CreateCircle(${[...c.c, c.r, c.a0, c.a0 + c.sweep].map(n).join(', ')})`);
      if (c.kind === 'spline') { say(`ReDim Poles(${c.pts.length - 1})`); c.pts.forEach((p, i) => say(`Set Poles(${i}) = Draw.CreateControlPoint(${n(p[0])}, ${n(p[1])})`)); say(`Set ${q} = Draw.CreateSpline(Poles)`); if (keep) e.pts.forEach((p, i) => { if (ids.has(p) && e.pts.indexOf(p) === i) say(`Hold2 ${id}, 2, Poles(${i}), ${ids.get(p)}`); }); }
      if (e.c) say(`${q}.CenterPoint = ${ids.get(e.c)}`);
      if (e.p1) { say(`${q}.StartPoint = ${ids.get(e.p1)}`); say(`${q}.EndPoint = ${ids.get(e.p2)}`); }
      if (e.construction) say(`${q}.Construction = True`);
      if (e.axis) say(`${id}.CenterLine = ${q}`);
    }
    if (axis === 'H' || axis === 'V') say(`${id}.CenterLine = Draw.CreateLine(0.0, 0.0, ${axis === 'H' ? '100.0, 0.0' : '0.0, 100.0'})`);
    if (keep) for (const c of sk.sketch.constraints || []) {
      const at = r => r === 'O' ? `${id}.AbsoluteAxis.Origin` : r === 'H' ? `${id}.AbsoluteAxis.HorizontalReference` : r === 'V' ? `${id}.AbsoluteAxis.VerticalReference` : ids.get(r);
      // What is skipped here is counted with what CATIA does not accept.
      const skip = () => say('Lost = Lost + 1');
      let refs = c.refs, kind = KIND[c.type]; const centre = r => E.find(e => e.id === r)?.c || r;
      // CATIA decides itself whether it measures to a center or to an edge. So the center is named, and where an edge is
      // meant the value is compared.
      if (c.rim) { if (refs.every(at)) { const { d, radii } = spanOf(E, refs); say(`HoldAt ${id}, ${refs.map(at).join(', ')}, ${n(Math.abs(d + c.rim[0] * radii[0] + c.rim[1] * radii[1]))}`); } else skip(); continue; }
      if (c.type === 'distance') refs = refs.map(centre);
      if (c.type === 'distanceX' || c.type === 'distanceY') { if (!refs.includes('O')) { skip(); continue; } refs = [centre(refs.find(r => r !== 'O')), c.type === 'distanceX' ? 'V' : 'H']; }
      if (c.type === 'symmetric' || c.type === 'equidistant') { if (c.type === 'symmetric' && refs[2] === 'O' || !refs.every(at)) { skip(); continue; } say(`Hold3 ${id}, ${kind || 15}, ${refs.map(at).join(', ')}`); continue; }
      if (!kind || refs.some(r => !at(r)) || refs.length > 2) { skip(); continue; }
      if (refs.length === 2 && ['horizontal', 'vertical'].includes(c.type)) { skip(); continue; }
      if (refs.length === 2) say(`Hold2 ${id}, ${kind}, ${refs.map(at).join(', ')}`); else say(`Hold1 ${id}, ${kind}, ${at(refs[0])}`);
    }
    say(`EndSketch ${id}`);
    return { id, f };
  };
  const named = (v, f, tag) => say(`${v}.Name = ${text(tag ? `${f.name}.${tag}` : f.name)}`);

  // One feature that stands on a sketch. `move` makes the copies CATIA's patterns cannot.
  const base = (f, v, move, tag) => {
    if (f.type === 'solid') throw new Error(`${f.name}: an imported solid has no steps that a macro could repeat`);
    if (f.thin) throw new Error(`${f.name}: a thin wall is not written to a macro yet`);
    if (f.outside) throw new Error(`${f.name}: a pocket that takes away what lies outside is not written to a macro yet`);
    const sk = state.sketches[f.sketch], seen = state.seen[f.id], name = tag ? `${sk.name}.${tag}` : sk.name;
    if (f.type === 'pad' || f.type === 'pocket') {
      if (seen.shaped) throw new Error(`${f.name}: a limit that is not flat is not written to a macro yet`);
      const s = sketch(sk, name, { move }), flip = move && dot(s.f.n, sub(move(add(sk.frame.o, sk.frame.n)), move(sk.frame.o))) < 0, [a, b] = flip ? [-seen.range[1], -seen.range[0]] : seen.range, pocket = f.type === 'pocket';
      say(`Set ${v} = Solid.AddNew${pocket ? 'Pocket' : 'Pad'}(${s.id}, 1000.0)`);
      if (pocket) say(`${v}.DirectionOrientation = 0`);
      say(`${v}.FirstLimit.Dimension.Value = ${n(b)}`); say(`${v}.SecondLimit.Dimension.Value = ${n(-a)}`);
    } else if (f.type === 'shaft' || f.type === 'groove') {
      const s = sketch(sk, name, { move, axis: f.axis });
      say(`Set ${v} = Solid.AddNew${f.type === 'shaft' ? 'Shaft' : 'Groove'}(${s.id})`); say(`${v}.FirstAngle.Value = ${n(seen.angles[0])}`); say(`${v}.SecondAngle.Value = ${n(seen.angles[1])}`);
    } else if (f.type === 'rib' || f.type === 'slot') {
      if (!f.path && f.along) throw new Error(`${f.name}: a path that lies in no plane is not written to a macro yet`);
      const p = sketch(state.sketches[f.path], tag ? `${state.sketches[f.path].name}.${tag}` : state.sketches[f.path].name, { move }), s = sketch(sk, name, { move });
      say(`Set ${v} = Solid.AddNew${f.type === 'rib' ? 'Rib' : 'Slot'}(${s.id}, ${p.id})`);
    } else if (f.type === 'hole') {
      const pl = plane({ o: seen.at[0], n: seen.d });
      seen.at.forEach((p, i) => {
        const w = i ? `${v}_${i + 1}` : v, type = ['simple', 'tapered', 'counterbored', 'countersunk', 'counterdrilled'].indexOf(f.holeType || 'simple'), q = move ? move(p) : p;
        say(`Set ${w} = NewHole(${xyz(q)}, ${move ? plane({ o: q, n: sub(move(add(p, seen.d)), q) }) : pl}, ${n(seen.depth)}, ${n(V(f.diameter))})`);
        if (type) say(`${w}.Type = ${type}`);
        if (type === 2 || type === 4) say(`${w}.HeadDiameter.Value = ${n(V(f.headDiameter))}`);
        if (type >= 2) say(`${w}.HeadDepth.Value = ${n(V(f.headDepth))}`);
        if (type === 1 || type >= 3) say(`${w}.HeadAngle.Value = ${n(V(f.headAngle))}`);
        if (f.limit?.mode === 'last') say(`${w}.BottomLimit.LimitMode = 2`);
        if (f.limit?.mode === 'next') say(`${w}.BottomLimit.LimitMode = 1`);
        else if (f.bottom === 'v') { say(`${w}.BottomType = 1`); say(`${w}.BottomAngle.Value = ${n(V(f.bottomAngle ?? 120))}`); }
        if (f.thread) { say(`${w}.ThreadingMode = 0`); say(`${w}.ThreadDiameter.Value = ${n(Number(String(f.thread.designation).replace(/^M/, '')))}`); say(`${w}.ThreadPitch.Value = ${n(V(f.thread.pitch))}`); say(`${w}.ThreadDepth.Value = ${n(V(f.thread.depth))}`); if (f.thread.left) say(`${w}.ThreadSide = 1`); }
        named(w, f, [tag, i ? i + 1 : ''].filter(Boolean).join('.'));
      });
      say('Part.Update'); return;
    } else if (f.type === 'loft' || f.type === 'removedloft') {
      const s = f.sketches.map(id => sketch(state.sketches[id], tag ? `${state.sketches[id].name}.${tag}` : state.sketches[id].name, { move }));
      say(`Set ${v} = Solid.AddNew${f.type === 'loft' ? 'Loft' : 'RemovedLoft'}()`); s.forEach(q => say(`${v}.HybridShape.AddSectionToLoft Ref(${q.id}), 1, Nothing`));
    } else if (f.type === 'stiffener') {
      const s = sketch(sk, name, { move }); say(`Set ${v} = Solid.AddNewStiffener(${s.id})`); say(`${v}.IsSymmetric = True`); say(`${v}.Thickness.Value = ${n(V(f.thickness))}`);
      say(`Part.Update`); say(`If Abs(Volume() * 1000000000 - ${n(seen.after)}) > ${n(Math.max(1e-3, seen.after * 1e-6))} Then ${v}.ReverseDepth`);
    } else if (f.type === 'combine') {
      const s = f.sketches.map(id => sketch(state.sketches[id], state.sketches[id].name, { move })); say(`Set ${v} = Solid.AddNewSolidCombine(Ref(${s[0].id}), Ref(${s[1].id}))`);
    } else throw new Error(`${f.name}: an imported solid has no steps that a macro could repeat`);
    named(v, f, tag); say('Part.Update');
  };

  const at = new Map(), edge = e => e.kind === 'circle' && e.full ? `RoundEdge(${xyz(e.c)}, ${xyz(e.d)}, ${n(e.r)})` : `EdgeAt(${xyz(e.at)}, ${xyz(e.p1)}, ${xyz(e.p2)})`, face = i => `FaceAt(${xyz(i.at)}, ${n(i.area)})`;
  doc.features.forEach((f, i) => {
    if (f.suppressed && /^bool/.test(f.type) && many) { say(`Set Body = ${bodies.get(f.into) || 'Part.MainBody'}`); say('Part.InWorkObject = Body'); return; }
    if (f.suppressed || f.type === 'sketch' || f.type === 'plane') return;
    const v = `F${i + 1}`, seen = state.seen[f.id]; at.set(f.id, v); stage(f);
    // A pattern of a pattern, or of what stands before a transformation, has no single feature in the macro that it could repeat.
    const turned = doc.features.findLastIndex((g, k) => k < i && !g.suppressed && ['translate', 'rotate', 'symmetry', 'scaling'].includes(g.type));
    for (const id of f.features || []) { const k = doc.features.findIndex(x => x.id === id), g = doc.features[k]; if (['rectpattern', 'circpattern', 'userpattern', 'mirror'].includes(g?.type)) throw new Error(`${f.name}: a pattern of a pattern is not written to a macro yet`); if (k < turned) throw new Error(`${f.name}: ${g.name} stands before a transformation and cannot be repeated by a macro`); }
    // Place by place. CATIA's own pattern is made for one feature here, so several go as copies where their order matters.
    const copies = moves => moves.forEach((m, k) => { for (const id of f.features) { const g = doc.features.find(x => x.id === id); if (!seen || !state.sketches[g.sketch] && !g.sketches) throw new Error(`${f.name}: ${g.name} cannot be repeated by a macro`); base(g, `${v}_${at.get(id)}_${k + 1}`, m, `${f.name}.${k + 1}`); } });
    const late = ['rectpattern', 'circpattern'].includes(f.type) && f.features?.length > 1 && K.apart(doc.features, doc.parameters, f);
    switch (f.type) {
      case 'body': if (f.body) { say(`Set Body = ${bodies.get(f.body)}`); say('Part.InWorkObject = Body'); return; }
        say(`Set Body = Part.Bodies.Add()`); say(`Part.InWorkObject = Body`); say(`Body.Name = ${text(f.name)}`); bodies.set(f.id, v); say(`Set ${v} = Body`); return;
      case 'booladd': case 'boolremove': case 'boolintersect': say(`Set Body = ${bodies.get(f.into || 'main')}`); say('Part.InWorkObject = Body'); say(`Set ${v} = Solid.AddNew${{ booladd: 'Add', boolremove: 'Remove', boolintersect: 'Intersect' }[f.type]}(${bodies.get(f.body)})`); break;
      // catPositiveSide is 0 and keeps what lies along the normal. The volume tells whether CATIA sees it the same way.
      case 'split': { const p = plane(seen.plane); say(`Set ${v} = Solid.AddNewSplit(Ref(${p}), 0)`); say('Part.Update'); say(`If Abs(Volume() * 1000000000 - ${n(seen.after)}) > ${n(Math.max(1e-3, seen.after * 1e-6))} Then ${v}.SplittingSide = 1`); break; }
      case 'thread': { const t = seen.thread; if (!seen.limit) throw new Error(`${f.name}: the thread starts at no flat face, which a macro needs`); say(`Set ${v} = Solid.AddNewThreadWithRef(${face(seen.face)}, ${face(seen.limit)})`); say(`${v}.Side = ${t.left ? 1 : 0}`); say(`${v}.Diameter = ${n(t.nominal)}`); say(`${v}.Depth = ${n(t.depth)}`); say(`${v}.Pitch = ${n(t.pitch)}`); break; }
      case 'userpattern': copies(seen.shifts.map(s => p => add(p, s))); return;
      case 'translate': { const d = Math.hypot(...seen.shift); say(`Set ${v} = Solid.AddNewTranslate2(${n(d)})`); say(`${v}.HybridShape.VectorType = 0`); say(`${v}.HybridShape.Direction = Geo.AddNewDirectionByCoord(${xyz(mul(seen.shift, 1 / d))})`); say(`${v}.HybridShape.DistanceValue = ${n(d)}`); break; }
      case 'rotate': say(`Set ${v} = Solid.AddNewRotate2(Ref(${line(seen.axis.o, seen.axis.d)}), ${n(seen.angle)})`); break;
      case 'symmetry': say(`Set ${v} = Solid.AddNewSymmetry2(Ref(${plane(seen.plane)}))`); break;
      case 'scaling': say(`Set ${v} = Solid.AddNewScaling(Ref(Point3(0.0, 0.0, 0.0)), ${n(seen.ratio)})`); break;
      case 'fillet': if (f.variable) throw new Error(`${f.name}: a fillet with two radii is not written to a macro yet`); say(`Set ${v} = Solid.AddNewSolidEdgeFilletWithConstantRadius(Part.CreateReferenceFromName(""), 1, ${n(V(f.radius))})`); seen.edges.forEach(e => say(`${v}.AddObjectToFillet ${edge(e)}`)); break;
      case 'chamfer': { const two = f.mode === 'lengths'; say(`Set ${v} = Solid.AddNewChamfer(Part.CreateReferenceFromName(""), 0, ${two ? 0 : 1}, 0, ${n(seen.lengths[0])}, ${n(two ? seen.lengths[1] : V(f.angle ?? 45))})`); seen.edges.forEach(e => say(`${v}.AddElementToChamfer ${edge(e)}`)); break; }
      case 'shell': say(`Set ${v} = Solid.AddNewShell(${face(seen.open[0])}, ${n(V(f.thickness))}, ${n(V(f.outside ?? 0))})`); seen.open.slice(1).forEach(q => say(`${v}.AddFaceToRemove ${face(q)}`)); break;
      case 'thickness': say(`Set ${v} = Solid.AddNewThickness(${face(seen.faces[0])}, ${n(V(f.thickness))})`); seen.faces.slice(1).forEach(q => say(`${v}.AddFaceToThicken ${face(q)}`)); break;
      case 'draft': { const p = plane(seen.neutral); say(`Set ${v} = Solid.AddNewDraft(${face(seen.faces[0])}, Ref(${p}), 0, Nothing, ${xyz(seen.neutral.n)}, 0, ${n(V(f.angle) * (f.reverse ? -1 : 1))}, 0)`); seen.faces.slice(1).forEach(q => say(`${v}.DraftDomains.Item(1).AddFaceToDraft ${face(q)}`)); break; }
      case 'mirror':
        if (f.features?.length) { copies([p => sub(p, mul(seen.plane.n, 2 * dot(sub(p, seen.plane.o), seen.plane.n)))]); return; }
        say(`Set ${v} = Solid.AddNewMirror(Ref(${plane(seen.plane)}))`); break;
      case 'rectpattern': {
        const [a, b] = seen.dirs, ids = f.features?.length ? f.features : null; if (late) { copies(seen.shifts.map(s => p => add(p, s))); return; }
        if (!ids) throw new Error(`${f.name}: a pattern of the whole body is not written to a macro yet`);
        ids.forEach((id, k) => { const g = doc.features.find(x => x.id === id), w = k ? `${v}_${k + 1}` : v, many = state.seen[id]?.at?.length > 1; if (many) throw new Error(`${f.name}: a pattern of a hole with several positions is not written to a macro yet`);
          const o = cross(a.d, Math.abs(a.d[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]); say(`Set ${w} = Solid.AddNewRectPattern(${at.get(id)}, ${a.n}, ${b?.n || 1}, ${n(a.s)}, ${n(b?.s || 10)}, ${seen.inside?.[0] || 1}, ${seen.inside?.[1] || 1}, Ref(${line([0, 0, 0], a.d)}), Ref(${line([0, 0, 0], b ? b.d : o)}), True, True, 0.0)`); named(w, { name: k ? `${f.name}_${k + 1}` : f.name }); void g; });
        say('Part.Update'); return;
      }
      case 'circpattern': {
        if (!f.features?.length) throw new Error(`${f.name}: a pattern of the whole body is not written to a macro yet`);
        if (late) { const x = seen.axis, k = x.d; copies(seen.turns.map(a => p => { const r = a * Math.PI / 180, w = sub(p, x.o); return add(x.o, add(add(mul(w, Math.cos(r)), mul(cross(k, w), Math.sin(r))), mul(k, dot(k, w) * (1 - Math.cos(r))))); })); return; }
        f.features.forEach((id, k) => { const w = k ? `${v}_${k + 1}` : v; if (state.seen[id]?.at?.length > 1) throw new Error(`${f.name}: a pattern of a hole with several positions is not written to a macro yet`);
          const x = line(seen.axis.o, seen.axis.d); say(`Set ${w} = Solid.AddNewCircPattern(${at.get(id)}, 1, ${seen.turns.length + 1}, 20.0, ${n(seen.step)}, 1, ${seen.inside?.[0] || 1}, Ref(Point3(${xyz(seen.axis.o)})), Ref(${x}), False, 0.0, True)`); named(w, { name: k ? `${f.name}_${k + 1}` : f.name }); });
        say('Part.Update'); return;
      }
      default: base(f, v); return;
    }
    named(v, f); say('Part.Update');
  });
  // The volume of every body that is left, one after the other.
  const left = K.solids(state), p = K.props(K.together(left.map(([, b]) => b)), true);
  say(); for (const [b] of left) { say(`Set Body = ${bodies.get(b)}`); say('Total = Total + Volume()'); }
  return HEAD.replace('%NAME%', text(doc.name)).replace('%MANY%', many ? 'True' : 'False') + out.join('\r\n') + `\r\n\r\n    Finish ${n(p.volume)}\r\n` + TAIL;
}

const lines = s => s.replace(/^\n/, '').replace(/\r?\n/g, '\r\n');
const HEAD = lines(`
Language="VBSCRIPT"
' A part of catre CAD as a macro for CATIA V5. https://mlyengineering.github.io/catre/cad/
' Run it with Tools, Macro, Macros. It opens a new part, builds every feature and measures the volume.
' It opens, changes and saves no file. If a step stops, a message names it.

Dim Part, Body, Solid, Geo, Draw, Stage, Lost, DocName, Current, Poles(), Total, Many

Sub CATMain()
    DocName = %NAME%
    Stage = "new part"
    Lost = 0
    Total = 0
    Many = %MANY%
    On Error Resume Next
    Build
    If Err.Number <> 0 Then MsgBox "Stopped at " & Stage & ": " & Err.Description, 48, "catre CAD"
End Sub

Sub Build()
    Set Current = CATIA.Documents.Add("Part")
    Set Part = Current.Part
    Set Body = Part.MainBody
    Set Solid = Part.ShapeFactory
    Set Geo = Part.HybridShapeFactory
`);
const TAIL = lines(`
End Sub

Function Ref(thing)
    Set Ref = Part.CreateReferenceFromObject(thing)
End Function

' A sketch whose origin and directions are given, so that its numbers mean the same as in the program.
Function NewSketch(name, support, ox, oy, oz, hx, hy, hz, vx, vy, vz)
    Dim made, place(8)
    place(0) = ox : place(1) = oy : place(2) = oz
    place(3) = hx : place(4) = hy : place(5) = hz
    place(6) = vx : place(7) = vy : place(8) = vz
    Set made = Body.Sketches.Add(Ref(support))
    made.SetAbsoluteAxisData place
    made.Name = name
    Part.InWorkObject = made
    Set Draw = made.OpenEdition()
    Set NewSketch = made
End Function

Sub EndSketch(made)
    made.CloseEdition
    Part.InWorkObject = Body
    Part.Update
End Sub

' A constraint takes its value from the drawing. One that CATIA does not accept is counted and left out.
Sub Hold1(made, kind, a)
    Dim c
    On Error Resume Next
    Set c = made.Constraints.AddMonoEltCst(kind, Ref(a))
    c.Mode = 0
    If Err.Number <> 0 Then Lost = Lost + 1
    Err.Clear
End Sub

Sub Hold2(made, kind, a, b)
    Dim c
    On Error Resume Next
    Set c = made.Constraints.AddBiEltCst(kind, Ref(a), Ref(b))
    c.Mode = 0
    If Err.Number <> 0 Then Lost = Lost + 1
    Err.Clear
End Sub

Sub Hold3(made, kind, a, b, d)
    Dim c
    On Error Resume Next
    Set c = made.Constraints.AddTriEltCst(kind, Ref(a), Ref(b), Ref(d))
    If Err.Number <> 0 Then Lost = Lost + 1
    Err.Clear
End Sub

' A distance to the edge of a circle. If CATIA measured another one, it is taken out again and counted.
Sub HoldAt(made, a, b, wanted)
    Dim c
    On Error Resume Next
    Set c = made.Constraints.AddBiEltCst(1, Ref(a), Ref(b))
    c.Mode = 0
    If Err.Number <> 0 Then
        Lost = Lost + 1
        Err.Clear
        Exit Sub
    End If
    If Abs(c.Dimension.Value - wanted) > 0.001 Then
        made.Constraints.Remove c.Name
        Lost = Lost + 1
    End If
    Err.Clear
End Sub

Function Point3(x, y, z)
    Set Point3 = Geo.AddNewPointCoord(x, y, z)
    Body.InsertHybridShape Point3
    Part.Update
End Function

Function Line3(x1, y1, z1, x2, y2, z2)
    Set Line3 = Geo.AddNewLinePtPt(Ref(Point3(x1, y1, z1)), Ref(Point3(x2, y2, z2)))
    Body.InsertHybridShape Line3
    Part.Update
End Function

' A flat blind hole. If it removes nothing it is turned round, as in the harvest macro.
Function NewHole(x, y, z, support, depth, diameter)
    Dim before, made
    before = Volume()
    Set made = Solid.AddNewHoleFromPoint(x, y, z, Ref(support), depth)
    made.Type = 0
    made.BottomType = 0
    made.Diameter.Value = diameter
    Part.Update
    If before - Volume() < before * 0.0000001 Then
        made.Reverse
        Part.Update
    End If
    Set NewHole = made
End Function

Function Volume()
    Volume = Current.GetWorkbench("SPAWorkbench").GetMeasurable(Ref(Body)).Volume
End Function

Function Near(a, b)
    Near = (Abs(a - b) < 0.01)
End Function

' All edges or faces, with several bodies only those of the one that is worked on.
Function All(kind)
    Current.Selection.Clear
    If Many Then
        Current.Selection.Add Body
        Current.Selection.Search "Topology." & kind & ",sel"
    Else
        Current.Selection.Search "Topology." & kind & ",all"
    End If
    Set All = Current.Selection
End Function

' The edge with this middle, or with these ends.
Function EdgeAt(mx, my, mz, ax, ay, az, bx, by, bz)
    Dim found, i, p(8), spa, one
    Set EdgeAt = Nothing
    Set spa = Current.GetWorkbench("SPAWorkbench")
    Set found = All("CGMEdge")
    For i = 1 To found.Count
        Set one = found.Item(i).Reference
        spa.GetMeasurable(one).GetPointsOnCurve p
        If Near(p(3), mx) And Near(p(4), my) And Near(p(5), mz) Then
            If (Near(p(0), ax) And Near(p(1), ay) And Near(p(2), az)) Or (Near(p(0), bx) And Near(p(1), by) And Near(p(2), bz)) Then Set EdgeAt = one
        End If
    Next
    found.Clear
    If EdgeAt Is Nothing Then Err.Raise 5, , "an edge was not found"
End Function

Function RoundEdge(cx, cy, cz, dx, dy, dz, r)
    Dim found, i, k, p(8), spa, one, fits, x, y, z
    Set RoundEdge = Nothing
    Set spa = Current.GetWorkbench("SPAWorkbench")
    Set found = All("CGMEdge")
    For i = 1 To found.Count
        Set one = found.Item(i).Reference
        spa.GetMeasurable(one).GetPointsOnCurve p
        fits = True
        For k = 0 To 2
            x = p(3 * k) - cx : y = p(3 * k + 1) - cy : z = p(3 * k + 2) - cz
            If Not Near(Sqr(x * x + y * y + z * z), r) Or Not Near(x * dx + y * dy + z * dz, 0) Then fits = False
        Next
        If fits Then Set RoundEdge = one
    Next
    found.Clear
    If RoundEdge Is Nothing Then Err.Raise 5, , "a round edge was not found"
End Function

Function FaceAt(x, y, z, area)
    Dim found, i, c(2), spa, one
    Set FaceAt = Nothing
    Set spa = Current.GetWorkbench("SPAWorkbench")
    Set found = All("CGMFace")
    For i = 1 To found.Count
        Set one = found.Item(i).Reference
        spa.GetMeasurable(one).GetCOG c
        If Near(c(0), x) And Near(c(1), y) And Near(c(2), z) Then Set FaceAt = one
    Next
    found.Clear
    If FaceAt Is Nothing Then Err.Raise 5, , "a face was not found"
End Function

Sub Finish(expected)
    Dim measured, note
    Stage = "measuring"
    measured = Total * 1000000000
    note = DocName & " is built." & Chr(10) & "Volume here: " & measured & " mm3" & Chr(10) & "Volume in catre CAD: " & expected & " mm3"
    If Abs(measured - expected) > expected * 0.00001 Then note = note & Chr(10) & "The two differ. Please check the part."
    If Lost > 0 Then note = note & Chr(10) & Lost & " sketch constraints were left out. The geometry is the same."
    MsgBox note, 64, "catre CAD"
End Sub
`);
