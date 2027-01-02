// The solid modeller: features of a document in, a named boundary representation out. Runs in a worker or in node.
import { add, sub, mul, dot, cross, len, unit, dist, PLANES, frameFor, to3, to2 } from './geom.js';
import { evaluate, scopeOf } from './expr.js';
import { regions, table, curve, chains, sampled, jets, beziers, splineAt, walls, whole, ovalAt, ovalOff } from './profile.js';

// How far apart two edges may state one corner of a stored face, tried from near to far. In mm.
const GAP = 5e-3;                                  // mm, the second try at sewing a stored solid
const REACH = [1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 3e-2];
export class Kernel {
  constructor(oc) {
    this.oc = oc;
    this.cache = [];
    this.stored = new Map();
    this.T = oc.TopAbs_ShapeEnum;
  }

  // ------------------------------------------------------------ small tools
  pnt(p) { return new this.oc.gp_Pnt(p[0], p[1], p[2]); }
  dir(p) { return new this.oc.gp_Dir(p[0], p[1], p[2]); }
  vec(p) { return new this.oc.gp_Vec(p[0], p[1], p[2]); }
  ax2(o, n, x) { return x ? new this.oc.gp_Ax2(this.pnt(o), this.dir(n), this.dir(x)) : new this.oc.gp_Ax2(this.pnt(o), this.dir(n)); }
  xyz(p) { return [p.X(), p.Y(), p.Z()]; }
  explore(shape, kind) {
    // Each face or edge once, in the order of the shape.
    const seen = this.index([]), out = [];
    for (const e = new this.oc.TopExp_Explorer(shape, this.T[`TopAbs_${kind}`]); e.More(); e.Next()) {
      const s = e.Current();
      if (seen.add(s)) out.push(s);
    }
    return out;
  }
  faces(shape) { return this.explore(shape, 'FACE').map(f => this.oc.TopoDS.Face(f)); }
  edges(shape) { return this.explore(shape, 'EDGE').map(f => this.oc.TopoDS.Edge(f)).filter(e => !this.oc.BRep_Tool.Degenerated(e)); }
  // The place of a shape in a list, whatever its orientation.
  index(shapes) {
    const at = new Map(), hash = s => this.oc.ReplicadShapeHasher.HashCode(s, 2147483647);
    let n = 0;
    const of = s => at.get(hash(s))?.find(([t]) => t.IsSame(s))?.[1] ?? -1;
    const add = s => { if (of(s) >= 0) return false; const h = hash(s); if (!at.has(h)) at.set(h, []); at.get(h).push([s, n++]); return true; };
    shapes.forEach(s => { if (!add(s)) n++; });
    return { of, add, free: () => at.clear() };
  }
  list(shapes) { const l = new this.oc.NCollection_List_TopoDS_Shape(); shapes.forEach(s => l.Append(s)); return l; }
  items(l) { const out = []; while (l.Size()) { out.push(l.First()); l.RemoveFirst(); } return out; }
  why(e) {
    try {
      if (e instanceof WebAssembly.Exception || typeof e === 'number') {
        const m = this.oc.getExceptionMessage?.(e);
        return [].concat(m).filter(Boolean).join(': ') || 'the geometry kernel failed';
      }
    } catch { /* fall through */ }
    return e?.message || String(e);
  }

  value(x, scope) { return evaluate(x, scope); }
  // The quick integral of the modeller is off by up to 3e-5 where round walls cross. The adaptive one gives the stored number of CATIA to 1e-8 there
  // (Corpus, 2 January 2027), but is off by as much on surfaces that are no plane, cylinder, cone, sphere or torus. The third one holds on all of
  // them and can take seconds. `fine`: where the first two agree they are right, else the one that is good at these faces decides.
  weighed(shape, fine, all) {
    const G = this.oc.BRepGProp, by = way => { const g = new this.oc.GProp_GProps(); way(g); return g; }, quick = by(g => G.VolumeProperties(shape, g, false, false, false)); if (!fine) return quick;
    const close = by(g => G.VolumeProperties(shape, g, 1e-7, false, false)), v = quick.Mass(); if (Math.abs(close.Mass() - v) < 1e-7 * Math.abs(v)) return quick;
    return this.faces(shape).some(f => this.faceInfo(f).kind === 'surface') ? by(g => G.VolumePropertiesGK(shape, g, 1e-7, true, true, true, !!all, false)) : close;
  }
  props(shape, fine) {
    const a = new this.oc.GProp_GProps(), g = this.weighed(shape, fine, true); this.oc.BRepGProp.SurfaceProperties(shape, a, false, false);
    const volume = g.Mass(), cog = volume ? this.xyz(g.CentreOfMass()) : [0, 0, 0];
    const about = list => list.map(d => volume ? g.MomentOfInertia(new this.oc.gp_Ax1(this.pnt(cog), this.dir(d))) : 0), inertia = about([[1, 0, 0], [0, 1, 0], [0, 0, 1]]);
    // About the axes between two of them, which tells a solid from its mirror image.
    const leaning = about([[1, 1, 0], [1, 0, 1], [0, 1, 1]]);
    return { volume, area: this.area(shape, a.Mass(), fine), cog, inertia, leaning, box: this.box(shape) };
  }
  // The quick area is off by up to 4e-4 on free surfaces (design 253 of the unseen ones), the adaptive one by less than 1e-5.
  area(shape, quick, fine) { if (!fine) return quick; const g = new this.oc.GProp_GProps(); this.oc.BRepGProp.SurfaceProperties(shape, g, 1e-7, false); return Math.abs(g.Mass() - quick) < 1e-7 * quick ? quick : g.Mass(); }
  // The volume and the area, by the first integral of the kernel that gives what is expected, else by the last. The quick one
  // can be off on faces with many knots, where the adaptive ones are slow.
  measured(shape, volume, area) {
    const G = this.oc.BRepGProp, first = (want, ...ways) => { let v; for (const way of ways) { const g = new this.oc.GProp_GProps(); way(g); v = g.Mass(); if (Math.abs(v - want) < 1e-5 * want) break; } return v; };
    return [volume && first(volume, g => G.VolumeProperties(shape, g, false, false, false), g => G.VolumeProperties(shape, g, 1e-7, false, false), g => G.VolumePropertiesGK(shape, g, 1e-7, true, true, true, false, false)),
      area ? first(area, g => G.SurfaceProperties(shape, g, false, false), g => G.SurfaceProperties(shape, g, 1e-7, false)) : area];
  }
  volume(shape, fine) { return this.weighed(shape, fine).Mass(); }
  box(shape) {
    const b = new this.oc.Bnd_Box();
    this.oc.BRepBndLib.AddOptimal(shape, b, false, false);
    if (b.IsVoid()) return null;
    const g = 1e-7, near = x => Math.round(x * 1e6) / 1e6 + 0;
    return [[b.GetXMin() + g, b.GetYMin() + g, b.GetZMin() + g], [b.GetXMax() - g, b.GetYMax() - g, b.GetZMax() - g]].map(p => p.map(near));
  }

  faceInfo(face) {
    const s = new this.oc.BRepAdaptor_Surface(face, true), T = this.oc.GeomAbs_SurfaceType, kind = s.GetType();
    const u = (s.FirstUParameter() + s.LastUParameter()) / 2, v = (s.FirstVParameter() + s.LastVParameter()) / 2;
    const ok = Number.isFinite(u) && Math.abs(u) < 1e50 && Number.isFinite(v) && Math.abs(v) < 1e50;
    const back = face.Orientation() === this.oc.TopAbs_Orientation.TopAbs_REVERSED ? -1 : 1;
    const g = new this.oc.GProp_GProps();
    this.oc.BRepGProp.SurfaceProperties(face, g, false, false);
    const at = this.xyz(g.CentreOfMass()), info = { kind: 'surface', at, area: g.Mass() };
    if (kind === T.GeomAbs_Plane) {
      const q = s.Plane(), n = this.xyz(q.Axis().Direction());
      info.kind = 'plane';
      info.n = mul(n, q.Direct() ? back : -back);
    } else if (kind === T.GeomAbs_Cylinder) {
      const q = s.Cylinder(), a = q.Axis();
      Object.assign(info, { kind: 'cylinder', r: q.Radius(), o: this.xyz(a.Location()), d: this.xyz(a.Direction()) });
      if (ok) {
        const p = this.xyz(s.Value(u, v)), w = sub(p, info.o);
        info.out = unit(sub(w, mul(info.d, dot(w, info.d))));
        info.hollow = (q.Position().Direct() ? back : -back) < 0;
        info.on = p;
      }
    } else if (kind === T.GeomAbs_Cone) info.kind = 'cone';
    else if (kind === T.GeomAbs_Sphere) info.kind = 'sphere';
    else if (kind === T.GeomAbs_Torus) info.kind = 'torus';
    return info;
  }
  edgeInfo(edge) {
    const c = new this.oc.BRepAdaptor_Curve(edge), T = this.oc.GeomAbs_CurveType, a = c.FirstParameter(), b = c.LastParameter();
    const at = t => this.xyz(c.Value(t)), info = { kind: 'curve', p1: at(a), p2: at(b), at: at((a + b) / 2) };
    const g = new this.oc.GProp_GProps();
    this.oc.BRepGProp.LinearProperties(edge, g, false, false);
    info.length = g.Mass();
    if (c.GetType() === T.GeomAbs_Line) { info.kind = 'line'; info.d = unit(sub(info.p2, info.p1)); }
    else if (c.GetType() === T.GeomAbs_Circle) {
      const q = c.Circle(), x = q.Axis();
      Object.assign(info, { kind: 'circle', r: q.Radius(), c: this.xyz(q.Location()), d: this.xyz(x.Direction()), full: b - a > 2 * Math.PI - 1e-6 });
    }
    else {
      // The integral of the kernel is off by up to 1.5 % on a smooth curve of many pieces. Chords of two widths tell the length better.
      const along = n => { let l = 0, p = info.p1; for (let i = 1; i <= n; i++) { const q = at(a + (b - a) * i / n); l += dist(p, q); p = q; } return l; }, one = along(96), two = along(192); info.length = two + (two - one) / 3;
    }
    return info;
  }

  // ------------------------------------------------------------ names
  // A body is { shape, names, also }: one name per face in the order of the shape, and the names of faces that became one with it.
  // A face keeps its name through every later feature, so an edge is found again by its two faces.
  named(maker, shape, sources, prefix, generated) {
    const faces = this.faces(shape), ix = this.index(faces), names = new Array(faces.length).fill(null), also = [];
    for (const { shape: f, name, more = [] } of sources) {
      const now = this.items(maker.Modified(f));
      const kept = now.length ? now : (maker.IsDeleted(f) ? [] : [f]);
      for (const k of kept) { const i = ix.of(k); if (i >= 0) this.join(names, also, i, name, more); }
      if (generated) for (const k of this.items(maker.Generated(f))) { const i = ix.of(k); if (i >= 0 && !names[i]) names[i] = `${prefix}:${generated}:${name}`; }
    }
    let n = 0;
    for (let i = 0; i < names.length; i++) if (!names[i]) names[i] = `${prefix}:${++n}`;
    ix.free();
    return { shape, names, also };
  }
  join(names, also, i, name, more) { const all = [name, ...more]; if (!names[i]) names[i] = all.shift(); const rest = all.filter(n => n !== names[i]); if (rest.length) also[i] = [...new Set([...(also[i] || []), ...rest])]; }
  sources(body) { return this.faces(body.shape).map((shape, i) => ({ shape, name: body.names[i], more: body.also?.[i] })); }

  // The modeller can lose a whole piece of a union and say nothing, and where walls fall together exactly it can give a broken solid.
  // So every result is held against what went in, and another way is taken where it does not fit.
  boolean(kind, body, tools, prefix) {
    if (kind === 'Common' || !tools.length) return this.combined(kind, body, tools, prefix);
    const all = [body, ...tools], beyond = (a, b) => Math.abs(this.volume(new this.oc.BRepAlgoAPI_Cut(a.shape, b.shape).Shape()));
    // Where the quick measure finds a fault, the fine one is asked: by the quick one two right unions of public designs lay 1.1e-6 and 3.2e-5 above the sum of their parts.
    const lost = (made, fine) => {
      const [v, ...parts] = [made, ...all].map(b => this.bulk(b, fine)), big = Math.max(...parts), slack = 1e-6 * (1 + big); if (kind === 'Cut') return v > parts[0] + slack; if (v < big - slack || v > parts.reduce((a, b) => a + b) + slack) return true;
      const k = parts.indexOf(big); return v < big + slack && all.some((b, i) => i !== k && beyond(b, all[k]) > 10 * slack);          // no larger than the largest, though another one sticks out of it
    };
    // Two that meet in a face can leave it standing inside. The volume is right then and the check of the modeller finds nothing, but at its rim three faces
    // meet (design 183: a face of 160 mm² between a rib and a pad).
    const crowd = b => this.topology(b).sides.some(s => s.length > 2), inside = made => crowd(made) && !all.some(crowd);
    let first = null, why = null;
    for (const how of [{}, { fuzzy: 1e-5 }, ...(kind === 'Fuse' ? [{ turned: true }] : []), { fuzzy: 1e-4 }, { bare: true }]) {
      let made; try { made = this.combined(kind, body, tools, prefix, how); } catch (e) { why ??= e; if (!first && !Object.keys(how).length && !/cannot be combined/.test(e.message)) throw e; continue; }
      if (first && inside(made)) continue;             // no better than the first one, and the fine measure takes seconds on free surfaces
      if (lost(made) && lost(made, true)) continue; if (inside(made)) { first ??= made; continue; } if (this.sound(made) || !all.every(b => this.sound(b))) return made; first ??= made;
    }
    if (first) return first; throw why || new Error('the modeller loses a piece when it joins these solids');
  }
  bulk(body, fine) { return body[fine ? 'exact' : 'bulk'] ??= Math.abs(this.volume(body.shape, fine)); }
  // A body of its own, with the same names.
  copied(body) {
    const op = new this.oc.BRepBuilderAPI_Transform(body.shape, new this.oc.gp_Trsf(), true, false), shape = op.Shape(), faces = this.faces(shape), ix = this.index(faces), names = new Array(faces.length), also = [];
    this.sources(body).forEach(({ shape: f, name, more }) => { const i = ix.of(op.ModifiedShape(f)); if (i < 0) return; names[i] = name; if (more) also[i] = more; }); ix.free(); return { shape, names, also };
  }
  // To put faces of one plane or wall together afterwards changes the solid in some parts: a right union came out as another one there, and the body that
  // went in had lost the walls of three holes (Corpus, design 58). So the modeller works on copies, and what it puts together has to be the same solid.
  combined(kind, body, tools, prefix, { fuzzy, turned, bare } = {}) {
    let first = null;
    for (const [edges, faces] of bare ? [[false, false]] : [[true, true], [false, true], [false, false]]) {
      const own = this.copied(body), others = tools.map(t => this.copied(t)), op = new this.oc[`BRepAlgoAPI_${kind}`]();
      op.SetArguments(this.list(turned ? others.map(t => t.shape) : [own.shape]));
      op.SetTools(this.list(turned ? [own.shape] : others.map(t => t.shape)));
      if (fuzzy) op.SetFuzzyValue(fuzzy);
      op.SetRunParallel(false);
      // To put them together can also fail outright (design 583). Then less is put together.
      let v = NaN; try { op.Build(); if (op.HasErrors()) throw 0; v = this.volume(op.Shape()); if (edges || faces) op.SimplifyResult(edges, faces, 1e-7); } catch { if (Number.isNaN(v) || !edges && !faces) throw new Error('the solids cannot be combined'); continue; }
      const shape = op.Shape();
      if (!this.explore(shape, 'SOLID').length) throw new Error(kind === 'Fuse' ? 'nothing was added' : 'nothing of the part is left');
      const made = this.named(op, shape, [...this.sources(own), ...others.flatMap(t => this.sources(t))], prefix);
      if (!edges && !faces || Math.abs(this.volume(shape) - v) < 1e-6 * (1 + Math.abs(v)) && this.sound(made)) return !first || this.sound(made) ? made : first; first ??= made;
    }
  }

  moved(body, trsf, tag) {
    const op = new this.oc.BRepBuilderAPI_Transform(body.shape, trsf, true, false), shape = op.Shape();
    const faces = this.faces(shape), ix = this.index(faces), names = new Array(faces.length), also = [];
    this.sources(body).forEach(({ shape: f, name, more }) => { const i = ix.of(op.ModifiedShape(f)); if (i < 0) return; names[i] = `${name}@${tag}`; if (more) also[i] = more.map(n => `${n}@${tag}`); });
    for (let i = 0; i < names.length; i++) names[i] ??= `${tag}:${i}`;
    ix.free();
    return { shape, names, also };
  }

  // ------------------------------------------------------------ references to faces and edges
  topology(body) {
    if (body.topo) return body.topo;
    const faces = this.faces(body.shape), edges = this.edges(body.shape), ix = this.index(edges);
    const sides = edges.map(() => []);
    faces.forEach((f, i) => this.edges(f).forEach(e => { const k = ix.of(e); if (k >= 0 && !sides[k].includes(i)) sides[k].push(i); }));
    ix.free();
    return body.topo = { faces, edges, sides, faceInfo: faces.map(f => this.faceInfo(f)), edgeInfo: edges.map(e => this.edgeInfo(e)) };
  }
  // All pairs of names an edge goes by, where a face beside it is one that several became.
  between(body, k) { const [a, b] = this.topology(body).sides[k].map(i => [body.names[i], ...(body.also?.[i] || [])]); return b && a.length * b.length > 1 ? a.flatMap(x => b.map(y => [x, y].sort().join('|'))).slice(0, 24) : []; }
  edgeNames(body, k) { const t = this.topology(body); return t.sides[k].map(i => body.names[i]).sort(); }
  // The faces beside each of these edges by name, or null where the names do not tell the edge from another one.
  pairs(body, picked) {
    const t = this.topology(body), all = t.edges.map((_, k) => this.edgeNames(body, k).join('|'));
    return picked.map(k => t.sides[k].length === 2 && all.every((n, j) => n !== all[k] || picked.includes(j)) ? this.edgeNames(body, k) : null);
  }
  // The faces whose names fit best those a reference gives: first most names in common, then fewest besides. `more`: then most,
  // because the face that is meant has names besides that the reference could not give.
  fitting(body, want, more) {
    return body.names.map((m, i) => { const has = [m, ...(body.also?.[i] || [])], n = has.filter(x => want.includes(x)).length; return n && n - (has.length - n) / (more ? -1000 : 1000); });
  }
  // `any`: all that fit at all, because a place tells them apart.
  best(fit, any) { const top = any ? 0 : Math.max(0, ...fit); return fit.flatMap((v, i) => v && v > top - 1e-9 ? [i] : []); }
  // Is a point on a face or an edge?
  touches(shape, p, e = 2e-3) { return this.gap(new this.oc.BRepBuilderAPI_MakeVertex(this.pnt(p)).Vertex(), shape) < e; }
  // All a reference stands for. One that was read from a part names every piece of a divided face or edge (`all`), and can
  // say where the piece lay (`on`: points of it). That counts where the name alone does not do.
  findFaces(body, ref) {
    const t = this.topology(body), lies = ({ kind, points }) => t.faceInfo.flatMap((f, i) => (!kind || f.kind === kind) && points.every(p => this.touches(t.faces[i], p)) ? [i] : []);
    let found = ref.f ? this.best(this.fitting(body, [ref.f, ...(ref.or || [])], ref.more?.[0]), ref.at) : [];
    if (ref.on && (!found.length || ref.one && found.length > 1 || ref.more)) { const all = ref.on.map(lies), only = all.every(l => l.length === 1) ? [...new Set(all.flat())] : []; found = ref.more ? only.length ? only : found : found.length ? only.filter(i => found.includes(i)) : only; }
    if (ref.one && found.length > 1) found = this.bounded(body, ref, found, true);
    if (ref.one && found.length > 1) throw new Error('only one piece of a face is meant, and its name does not tell which');
    if (!found.length && ref.at) found = t.faceInfo.map((f, i) => [dist(f.at, ref.at), i]).filter(([d, i]) => d < 0.01 && (!ref.kind || t.faceInfo[i].kind === ref.kind)).map(([, i]) => i);
    if (!found.length) throw new Error('a face that was selected is no longer there');
    return ref.at ? found.sort((a, b) => dist(t.faceInfo[a].at, ref.at) - dist(t.faceInfo[b].at, ref.at)) : found;
  }
  findFace(body, ref) { return this.findFaces(body, ref)[0]; }
  picked(body, refs) { return [...new Set((refs || []).flatMap(r => r.all ? this.findFaces(body, r) : [this.findFace(body, r)]))]; }
  findEdges(body, ref) {
    const t = this.topology(body), pairs = ref.of ? [ref.of] : [ref.f, ...(ref.or || [])].filter(p => p?.length === 2).map(p => p.map(n => [n]));
    const on = list => { const out = ref.on.map(q => list.filter(k => q.every(p => this.near(t, k, p) && this.touches(t.edges[k], p)))); return out.every(k => k.length === 1) ? [...new Set(out.flat())] : []; };
    let found = [];
    for (const pair of pairs) if (!found.length) {
      const [a, b] = pair.map((want, i) => this.fitting(body, want, ref.more?.[i]));
      found = this.best(t.sides.map(s => s.length !== 2 ? 0 : Math.max(0, ...[[0, 1], [1, 0]].map(([i, j]) => a[s[i]] && b[s[j]] ? a[s[i]] + b[s[j]] : 0))), ref.at);
    }
    const every = t.edges.map((_, k) => k);
    if (ref.on && ref.more) { const there = on(every); if (there.length) found = there; }
    else if (ref.on && (!found.length || ref.one && found.length > 1)) found = on(found.length ? found : every);
    if (ref.one && found.length > 1) found = this.bounded(body, ref, found);
    if (ref.one && found.length > 1) throw new Error('only one piece of an edge is meant, and its name does not tell which');
    if (!found.length && ref.at) found = t.edgeInfo.map((e, k) => [dist(e.at, ref.at), k]).filter(([d]) => d < 0.01).map(([, k]) => k);
    if (!found.length) throw new Error('an edge that was selected is no longer there');
    return ref.at ? found.sort((a, b) => dist(t.edgeInfo[a].at, ref.at) - dist(t.edgeInfo[b].at, ref.at)) : found;
  }
  // Of several pieces those that end at the faces CATIA keeps with the one it means: `ends` of an edge, `beside` for the piece of each face.
  // A face that is not here tells nothing. All of them where none fits.
  bounded(body, { bounds, of }, found, faces) {
    if (!bounds) return found; const t = this.topology(body), names = i => [body.names[i], ...(body.also?.[i] || [])], is = (i, want) => names(i).some(x => want.includes(x));
    const there = want => body.names.some((_, i) => is(i, want)), next = i => t.sides.flatMap(s => s.includes(i) ? s.filter(j => j !== i) : []), known = list => (list || []).filter(there);
    const beside = (i, list) => { const around = next(i); return known(list).every(w => around.some(j => is(j, w))); };
    const at = (p, want) => t.faces.some((f, i) => is(i, want) && this.touches(f, p)), meets = (p, list) => known(list).every(w => at(p, w));
    const fits = k => { if (faces) return beside(k, bounds.beside?.[0]); const e = t.edgeInfo[k], [a, b] = bounds.ends || []; if (!(meets(e.p1, a) && meets(e.p2, b) || meets(e.p2, a) && meets(e.p1, b))) return false;
      const [i, j] = t.sides[k], [l, r] = bounds.beside || [], turned = of && !is(i, of[0]); return turned ? beside(i, r) && beside(j, l) : beside(i, l) && beside(j, r); };
    let left = found.filter(fits); if (!left.length) return found;
    // Two halves of a circle can lie between the same two faces. An edge runs along the normal of its right face times that of its left one,
    // so the first of both ends is known (H-190).
    if (!faces && left.length > 1 && of && bounds.left !== undefined) {
      const ahead = left.filter(k => {
        const [i, j] = t.sides[k], l = is(i, of[bounds.left]) ? i : j, [n, m] = [l === i ? j : i, l].map(f => this.outward(t, f, k)); if (!n || !m) return false;
        const c = new this.oc.BRepAdaptor_Curve(t.edges[k]), p = new this.oc.gp_Pnt(), v = new this.oc.gp_Vec(), lo = c.FirstParameter(), hi = c.LastParameter(); c.D1((lo + hi) / 2, p, v);
        const along = dot([v.X(), v.Y(), v.Z()], cross(n, m)) > 0, ends = [lo, hi].map(u => this.xyz(c.Value(u))); return meets(ends[along ? 0 : 1], bounds.ends[0]) && meets(ends[along ? 1 : 0], bounds.ends[1]);
      });
      if (ahead.length) left = ahead;
    }
    return left;
  }
  // A quick look before a distance is measured.
  near(t, k, p) { const e = t.edgeInfo[k], e0 = 2e-3; return e.kind === 'line' ? dist(p, e.p1) < e.length + e0 && Math.hypot(...cross(sub(p, e.p1), e.d)) < e0 : e.kind !== 'circle' || Math.abs(dist(p, e.c) - e.r) < e0; }
  findEdge(body, ref) { return this.findEdges(body, ref)[0]; }
  // The place of a corner. It goes by the faces that meet there, and where several have the same ones by where it lay. CATIA names a picked corner so too.
  corner(body, ref) {
    const t = this.topology(body), all = body.corners ??= t.edgeInfo.reduce((list, e, k) => { if (!e.full) for (const p of [e.p1, e.p2]) { const on = list.find(q => dist(q.at, p) < 1e-5) || (list.push({ at: p, f: new Set() }), list.at(-1)); this.edgeNames(body, k).forEach(n => on.f.add(n)); } return list; }, []).map(q => ({ at: q.at, f: [...q.f].sort() }));
    const key = ref.f?.join('|'), far = q => ref.at ? dist(q.at, ref.at) : 0, one = list => list.sort((a, b) => far(a) - far(b))[0], hit = one(all.filter(q => q.f.join('|') === key)) || ref.at && one(all.filter(q => far(q) < 1e-4)); if (!hit) throw new Error('a corner that was selected is no longer there'); return hit.at;
  }
  // Selected edges, with every edge of a selected face.
  pickedEdges(body, refs) {
    const t = this.topology(body), out = new Set();
    for (const r of refs || []) {
      if (r.k === 'face') { const all = this.picked(body, [r]); t.sides.forEach((s, k) => s.some(i => all.includes(i)) && out.add(k)); }
      else for (const k of r.all ? this.findEdges(body, r) : [this.findEdge(body, r)]) out.add(k);
    }
    if (!out.size) throw new Error('no edge is selected');
    return [...out];
  }
  // For each of these edges that its two faces do not tell from another one: the faces it can be told by at its ends, as CATIA keeps them (H-190). `f`: its two
  // faces, `ways`: [names at its begin, names at its end], those with a face at both ends first. It runs as it does with the first of `f` on its left.
  toldBy(body, picked, pairs) {
    const t = this.topology(body), names = i => [body.names[i], ...(body.also?.[i] || [])].filter(Boolean);
    return picked.map((k, n) => {
      if (pairs[n] || t.sides[k].length !== 2) return null;
      const f = this.edgeNames(body, k), all = t.edges.map((_, j) => j).filter(j => this.edgeNames(body, j).join('|') === f.join('|')), l = t.sides[k].find(i => body.names[i] === f[0]), r = t.sides[k].find(i => i !== l), [u, v] = [r, l].map(i => this.outward(t, i, k)); if (!u || !v || f[0] === f[1]) return null;
      const c = new this.oc.BRepAdaptor_Curve(t.edges[k]), p = new this.oc.gp_Pnt(), d = new this.oc.gp_Vec(), lo = c.FirstParameter(), hi = c.LastParameter(); c.D1((lo + hi) / 2, p, d);
      const ends = [lo, hi].map(x => this.xyz(c.Value(x))); if (dist(...ends) < 1e-6) return null; if (dot([d.X(), d.Y(), d.Z()], cross(u, v)) < 0) ends.reverse();
      const at = ends.map(q => t.faces.flatMap((g, i) => i !== l && i !== r && this.touches(g, q, 1e-5) ? [names(i)] : [])), ways = [];
      for (const a of [...at[0], null]) for (const b of [...at[1], null]) { const way = [a ? [a] : [], b ? [b] : []]; if ((a || b) && this.bounded(body, { bounds: { ends: way, left: 0 }, of: f.map(x => [x]) }, all).join() === `${k}`) ways.push([a, b]); }
      return ways.length ? { f, ways: ways.sort((x, y) => y.filter(Boolean).length - x.filter(Boolean).length) } : null;
    });
  }
  // The further names of faces that several features share, by their first one.
  shared(body) { const out = {}; body.names.forEach((n, i) => { const more = (body.also?.[i] || []).filter(m => m && m !== n); if (more.length) out[n] = [...new Set(more)]; }); return out; }
  // The faces that were picked whole, by name, and the faces beside the edges picked one by one. Null for what its name does not tell.
  wholes(body, refs) {
    const faces = this.picked(body, refs.filter(r => r.k === 'face')).map(i => body.names[i]), rest = refs.filter(r => r.k !== 'face'), edges = rest.length ? this.pickedEdges(body, rest) : [], pairs = this.pairs(body, edges);
    return { faces: faces.map(n => body.names.filter(m => m === n).length === 1 ? n : null), pairs, pieces: this.toldBy(body, edges, pairs) };
  }

  // ------------------------------------------------------------ sketches
  edgeOf(c, frame, vertex) {
    const oc = this.oc, P = q => this.pnt(to3(frame, q[0], q[1]));
    if (c.kind === 'circle') return new oc.BRepBuilderAPI_MakeEdge(new oc.gp_Circ(this.ax2(to3(frame, ...c.c), frame.n, frame.h), c.r)).Edge();
    if (c.kind === 'ellipse') return this.oval(c, frame, vertex);
    const a = vertex(c.a), b = vertex(c.b);
    if (c.kind === 'line') return new oc.BRepBuilderAPI_MakeEdge(a, b).Edge();
    if (c.kind === 'arc') {
      const m = [c.c[0] + c.r * Math.cos(c.a0 + c.sweep / 2), c.c[1] + c.r * Math.sin(c.a0 + c.sweep / 2)];
      return new oc.BRepBuilderAPI_MakeEdge(new oc.GC_MakeArcOfCircle(P(c.a), P(m), P(c.b)).Value(), a, b).Edge();
    }
    const g = this.spline(c.pts, P); return new oc.BRepBuilderAPI_MakeEdge(g, a, b, g.FirstParameter(), g.LastParameter()).Edge();
  }
  // The kernel wants the larger radius first and runs against the clock, so the second axis and the back of the plane are used too.
  oval(c, frame, vertex) {
    const oc = this.oc, far = c.r1 >= c.r2, back = c.sweep < 0, x = far ? 0 : Math.PI / 2, d = ovalAt({ ...c, c: [0, 0], r1: 1, r2: 1 }, x), axis = add(mul(frame.h, d[0]), mul(frame.v, d[1]));
    const g = new oc.gp_Elips(this.ax2(to3(frame, ...c.c), mul(frame.n, back ? -1 : 1), axis), Math.max(c.r1, c.r2), Math.min(c.r1, c.r2));
    if (!c.a) return new oc.BRepBuilderAPI_MakeEdge(g).Edge();
    const from = (c.a0 - x) * (back ? -1 : 1), made = new oc.BRepBuilderAPI_MakeEdge(new oc.GC_MakeArcOfEllipse(g, from, from + Math.abs(c.sweep), true).Value(), vertex(c.a), vertex(c.b));
    if (!made.IsDone()) throw new Error('an end of the arc does not lie on its ellipse');
    return made.Edge();
  }
  // The exact curve of a spline as one B-spline of degree 5 over the chord lengths. It is put together from its pieces.
  // Then the knots between them go down to one each, which changes nothing, because the pieces meet so smoothly.
  spline(pts, P) {
    const oc = this.oc, n = pts.length, { u } = jets(pts), all = [pts[0], ...beziers(pts).flatMap(b => b.slice(1))];
    const poles = new oc.NCollection_Array1_gp_Pnt(1, all.length), knots = new oc.NCollection_Array1_double(1, n), times = new oc.NCollection_Array1_int(1, n);
    all.forEach((q, i) => poles.SetValue(i + 1, P(q))); u.forEach((v, i) => { knots.SetValue(i + 1, v); times.SetValue(i + 1, i && i < n - 1 ? 5 : 6); });
    const g = new oc.Geom_BSplineCurve(poles, knots, times, 5, false);
    for (let i = 2; i < n; i++) for (let m = 1; m < 5; m++) if (g.RemoveKnot(i, m, 1e-8)) break;
    return g;
  }
  wire(loop, frame, closed = true) {
    const made = [], vertex = p => {
      const old = made.find(([q]) => Math.hypot(q[0] - p[0], q[1] - p[1]) < 1e-5);
      if (old) return old[1];
      const v = new this.oc.BRepBuilderAPI_MakeVertex(this.pnt(to3(frame, ...p))).Vertex();
      made.push([p, v]);
      return v;
    };
    const w = new this.oc.BRepBuilderAPI_MakeWire();
    for (const c of loop) w.Add(this.edgeOf(c, frame, vertex));
    if (!w.IsDone()) throw new Error(closed ? 'the profile does not close' : 'the path is broken');
    return w.Wire();
  }
  // Pieces of one degree that go on smoothly, as one curve. In pieces the sweep along them comes out 0.4 % too large (design 253 of the unseen ones).
  joined(pieces) {
    const oc = this.oc, n = pieces[0].length - 1, size = pieces.length, at = [0, 1], poles = new oc.NCollection_Array1_gp_Pnt(1, n * size + 1), knots = new oc.NCollection_Array1_double(1, size + 1), times = new oc.NCollection_Array1_int(1, size + 1);
    // Each piece takes as long as its speed at the joint asks for.
    for (let i = 1; i < size; i++) at.push(at[i] + (at[i] - at[i - 1]) * len(sub(pieces[i][1], pieces[i][0])) / len(sub(pieces[i - 1][n], pieces[i - 1][n - 1])));
    pieces.forEach((p, i) => p.forEach((q, k) => poles.SetValue(i * n + k + 1, this.pnt(q)))); at.forEach((t, i) => { knots.SetValue(i + 1, t); times.SetValue(i + 1, i && i < size ? n : n + 1); });
    const c = new oc.Geom_BSplineCurve(poles, knots, times, n, false); for (let i = size; i > 1; i--) for (let m = n - 1; m > 0 && c.RemoveKnot(i, m, 1e-6); m--);
    return c;
  }
  // A curve that lies in no plane, of lines, arcs, splines in pieces of degree 5 and helices, as tools/wire224.py reads them.
  inSpace(curves) {
    const oc = this.oc, P = q => this.pnt(q), w = new oc.BRepBuilderAPI_MakeWire(), runs = [], onward = (a, b) => a[0] === 'bezier' && b[0] === 'bezier' && a.length === b.length && len(sub(a.at(-1), b[1])) < 1e-6 && dot(unit(sub(a.at(-1), a.at(-2))), unit(sub(b[2], b[1]))) > 1 - 1e-9;
    for (const c of curves) if (runs.length && onward(runs.at(-1).at(-1), c)) runs.at(-1).push(c); else runs.push([c]);
    for (const run of runs) {
      if (run.length > 1) { w.Add(new oc.BRepBuilderAPI_MakeEdge(this.joined(run.map(([, ...c]) => c))).Edge()); continue; }
      const [[kind, ...c]] = run;
      if (kind === 'line') w.Add(new oc.BRepBuilderAPI_MakeEdge(P(c[0]), P(c[1])).Edge());
      else if (kind === 'arc') w.Add(new oc.BRepBuilderAPI_MakeEdge(new oc.GC_MakeArcOfCircle(...c.map(P)).Value()).Edge());
      else if (kind === 'bezier') {
        const poles = new oc.NCollection_Array1_gp_Pnt(1, c.length), knots = new oc.NCollection_Array1_double(1, 2), times = new oc.NCollection_Array1_int(1, 2);
        c.forEach((q, i) => poles.SetValue(i + 1, P(q))); [0, 1].forEach(i => { knots.SetValue(i + 1, i); times.SetValue(i + 1, c.length); });
        w.Add(new oc.BRepBuilderAPI_MakeEdge(new oc.Geom_BSplineCurve(poles, knots, times, c.length - 1, false)).Edge());
      } else if (kind === 'helix') {
        // A straight line on the unrolled cylinder: once around is one pitch up.
        const [o, d, start, pitch, height, hand] = c, r = sub(start, o), up = dot(r, d), x = sub(r, mul(d, up)), turn = 2 * Math.PI, long = Math.hypot(turn, pitch) * height / pitch;
        const round = new oc.Geom_CylindricalSurface(new oc.gp_Ax3(this.ax2(add(o, mul(d, up)), d, unit(x))), Math.hypot(...x));
        const e = new oc.BRepBuilderAPI_MakeEdge(new oc.Geom2d_Line(new oc.gp_Pnt2d(0, 0), new oc.gp_Dir2d(hand * turn, pitch)), round, 0, long).Edge();
        oc.BRepLib.BuildCurves3d(e, 1e-5, oc.GeomAbs_Shape.GeomAbs_C1, 14, 2000); w.Add(e);
      } else throw new Error(`a path of a ${kind} is not built`);
      if (!w.IsDone()) throw new Error('the path is broken');
    }
    return w.Wire();
  }
  face(region, frame) {
    const plane = new this.oc.gp_Pln(this.pnt(frame.o), this.dir(frame.n));
    const f = new this.oc.BRepBuilderAPI_MakeFace(plane, this.wire(region.outer, frame), true);
    for (const h of region.holes) f.Add(this.oc.TopoDS.Wire(this.wire(h, frame).Reversed()));
    if (!f.IsDone()) throw new Error('the profile cannot be filled');
    return f.Face();
  }
  // Which curve of the sketch an edge of a face came from.
  entityAt(p2, curves) {
    let best = null, d0 = 1e-3;
    for (const c of curves) {
      let d;
      if (c.kind === 'circle') d = Math.abs(Math.hypot(p2[0] - c.c[0], p2[1] - c.c[1]) - c.r);
      else if (whole(c)) d = ovalOff(c, p2);
      else if (c.via) d = Math.hypot(p2[0] - c.via[0], p2[1] - c.via[1]);
      else if (c.kind === 'line') d = Math.hypot(p2[0] - (c.a[0] + c.b[0]) / 2, p2[1] - (c.a[1] + c.b[1]) / 2);
      else { const q = splineAt(c.pts, 0.5); d = Math.hypot(p2[0] - q[0], p2[1] - q[1]); }
      if (d < d0) { d0 = d; best = c; }
    }
    return best?.id;
  }

  // ------------------------------------------------------------ sweeps
  // One solid per region of a sketch. `make` turns a face into a sweep.
  swept(f, sk, make, prefix) {
    const t = table(sk.sketch), curves = sk.parts ? sk.parts.flatMap(p => [p.outer, ...p.holes].flat()) : sk.sketch.entities.map(e => curve(e, t)).filter(Boolean);
    return (sk.parts || regions(sk.sketch, sk.name)).map((region, r) => {
      const face = this.face(region, sk.frame), op = make(face), shape = op.Shape();
      const faces = this.faces(shape), ix = this.index(faces), names = new Array(faces.length);
      for (const e of this.edges(face)) {
        const id = this.entityAt(to2(sk.frame, this.edgeInfo(e).at), curves);
        for (const g of this.items(op.Generated(e))) { const i = ix.of(g); if (i >= 0) names[i] = `${prefix}:side:${id}`; }
      }
      // A full turn does not report the flat faces. They hold the edge they came from.
      if (make.full) for (let i = 0; i < faces.length; i++) if (!names[i]) {
        for (const e of this.edges(face)) {
          const m = this.edgeInfo(e).at, v = new this.oc.BRepBuilderAPI_MakeVertex(this.pnt(m)).Vertex(), d = new this.oc.BRepExtrema_DistShapeShape();
          d.LoadS1(v); d.LoadS2(faces[i]); d.Perform(new this.oc.Message_ProgressRange());
          if (d.Value() < 1e-6) { names[i] = `${prefix}:side:${this.entityAt(to2(sk.frame, m), curves)}`; break; }
        }
      }
      for (const end of ['start', 'end', 'first', 'last']) if (op[end]) { const i = ix.of(op[end]); if (i >= 0) names[i] = `${prefix}:${end}${r ? r + 1 : ''}`; }
      for (let i = 0; i < faces.length; i++) if (!names[i]) {
        const info = this.faceInfo(faces[i]), low = Math.abs(dot(sub(info.at, sk.frame.o), sk.frame.n) - (make.from ?? 0)) < 1e-6;
        names[i] = `${prefix}:${low ? 'start' : 'end'}${r ? r + 1 : ''}`;
      }
      ix.free();
      return { shape, names };
    });
  }
  // The sketch of a feature, with the regions of its thin wall where it has one.
  walled(f, sk, V) { return f.thin ? { ...sk, parts: walls(sk.sketch, sk.name, V(f.thin1 ?? 1, 'thickness 1'), V(f.thin2 ?? 0, 'thickness 2')) } : sk; }
  prism(f, sk, a, b) {
    if (b - a < 1e-6) throw new Error('the limits leave no thickness');
    const base = { ...sk, frame: { ...sk.frame, o: to3(sk.frame, 0, 0, a) } };
    const make = face => new this.oc.BRepPrimAPI_MakePrism(face, this.vec(mul(sk.frame.n, b - a)), false, true);
    make.from = 0;
    return this.swept(f, base, make, f.id);
  }

  // The range of a pad or pocket along the normal of its sketch.
  range(f, sk, state, V, sign) {
    const far = () => {
      if (!state.body) throw new Error('there is no solid yet to reach through');
      const b = this.box(state.body.shape), c = [];
      for (let i = 0; i < 8; i++) c.push(dot(sub([b[i & 1][0], b[i >> 1 & 1][1], b[i >> 2 & 1][2]], sk.frame.o), sk.frame.n));
      return [Math.min(...c), Math.max(...c)];
    };
    let slant = null; this.slant = null;
    const reach = (limit, d) => {
      const mode = limit?.mode || 'dim';
      if (mode === 'dim') return V(limit?.value ?? 0, 'length');
      if (mode === 'last') { const [lo, hi] = far(); return Math.max(0, d > 0 ? hi : -lo); }
      if (mode === 'next') { const [lo, hi] = far(); return Math.max(0, d > 0 ? hi : -lo) + 1; }
      if (mode === 'plane') {
        const p = this.plane(limit.ref, state), off = V(limit.value ?? 0, 'offset');
        if (Math.abs(Math.abs(dot(p.n, sk.frame.n)) - 1) > 1e-9) {
          // A plane at a slant: as far as it can matter, then cut off at the plane.
          if (Math.abs(dot(p.n, sk.frame.n)) < 0.02) throw new Error('the limiting plane runs along the direction');
          const o = add(p.o, mul(p.n, off)), T = table(sk.sketch), at = (sk.parts ? sk.parts.flatMap(p => p.outer) : sk.sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, T)).filter(Boolean)).flatMap(c => sampled(c));
          const hit = at.map(q => dot(sub(o, to3(sk.frame, ...q)), p.n) / dot(p.n, sk.frame.n) * d), spread = Math.max(...hit) - Math.min(...hit);
          (slant ||= []).push({ o, n: mul(p.n, Math.sign(dot(p.n, sk.frame.n)) * d) }); this.slant = slant;
          return Math.max(...hit) + spread + 1;
        }
        return d * dot(sub(p.o, sk.frame.o), sk.frame.n) + off;
      }
      throw new Error(`unknown limit ${mode}`);
    };
    const d = f.reverse ? -sign : sign;
    const one = reach(f.limit1, d), two = f.symmetric ? one : reach(f.limit2 || { value: 0 }, -d);
    if (slant && f.symmetric) throw new Error('a mirrored extent needs a limit that is parallel to the sketch');
    return d > 0 ? [-two, one] : [-one, two];
  }

  // Everything on the side of a plane its normal points to, as a solid large enough for the part.
  beyond(o, n, size) {
    const L = 4 * size + 100, face = new this.oc.BRepBuilderAPI_MakeFace(new this.oc.gp_Pln(this.pnt(o), this.dir(n)), -L, L, -L, L).Face();
    return new this.oc.BRepPrimAPI_MakePrism(face, this.vec(mul(n, 2 * L)), false, true).Shape();
  }
  reach(...points) { return Math.max(...points.flat().map(p => Math.hypot(...p)), 1); }
  // The pieces of a body, each with the names of its faces.
  pieces(body) {
    const all = this.faces(body.shape), ix = this.index(all);
    const out = this.explore(body.shape, 'SOLID').map(shape => { const at = this.faces(shape).map(f => ix.of(f)); return { shape, names: at.map(i => body.names[i]), also: at.map(i => body.also?.[i]) }; }); ix.free(); return out;
  }
  gap(a, b) { const d = new this.oc.BRepExtrema_DistShapeShape(); d.LoadS1(a); d.LoadS2(b); d.Perform(new this.oc.Message_ProgressRange()); return d.Value(); }
  // A pad or pocket whose limit is the next face or a plane at a slant: the far prism, cut to what is meant.
  limited(f, tools, sk, state, slant, next) {
    let out = tools;
    for (const q of slant || []) {
      const far = { shape: this.beyond(q.o, q.n, this.reach(...out.map(t => this.box(t.shape)))), names: [] }; const end = dot(q.n, sk.frame.n) > 0 ? 'end' : 'start';
      // The slanted face takes the name of the flat end it replaces, so that what refers to the end still finds it.
      out = out.map((t, i) => this.boolean('Cut', t, [{ ...far, names: this.faces(far.shape).map(() => `${f.id}:${end}${i ? i + 1 : ''}`) }], f.id));
    }
    if (next) out = out.flatMap(t => {
      const cut = this.pieces(this.boolean(f.type === 'pad' ? 'Cut' : 'Common', t, [state.body], `${f.id}:next`)), start = cut.map(c => Math.abs(Math.min(...this.along(c.shape, sk.frame).map(Math.abs))));
      // A wall can divide the profile. Every piece that begins where the first one does belongs to the feature.
      const first = Math.min(...start); let kept = cut.filter((_, i) => start[i] < first + 1e-6);
      const open = c => f.type === 'pad' && this.along(c.shape, sk.frame).some(z => Math.abs(z - next) < 1e-6); kept = kept.flatMap(c => open(c) && this.stopped(t, c, sk.frame, state.body, next, f.id) || [c]);
      for (const c of kept) { c.also = null; c.names = c.names.map(n => n.startsWith(f.id) ? n : `${f.id}:at:${n}`); if (f.type === 'pad' && this.along(c.shape, sk.frame).some(z => Math.abs(z - next) < 1e-6)) throw new Error('there is no face in this direction that closes the whole profile'); }
      return kept;
    });
    return out;
  }
  // A profile as wide as the round wall it runs against touches it in a line on either side, and what lies before and behind hangs together there. Cut at the
  // middle of what it meets, the piece in front is whole if that wall closes it: then nothing of it lies open at the cut. Else null.
  stopped(t, piece, fr, body, far, id) {
    try {
      const way = Math.sign(far) || 1, [hit] = this.pieces(this.combined('Common', t, [body], `${id}:next`)).map(q => dot(sub(this.props(q.shape).cog, fr.o), fr.n)).sort((a, b) => (a - b) * way), at = add(fr.o, mul(fr.n, hit));
      const back = { shape: this.beyond(at, mul(fr.n, way), this.reach(this.box(t.shape), this.box(piece.shape))), names: [] }; back.names = this.faces(back.shape).map(() => `${id}:cut`);
      const front = this.pieces(this.combined('Cut', this.combined('Cut', t, [back], id), [body], `${id}:next`)).map(q => [Math.min(...this.along(q.shape, fr).map(z => z * way)), q]), low = Math.min(...front.map(([z]) => z)), near = front.filter(([z]) => z < low + 1e-6).map(([, q]) => q);
      return near.length && near.every(c => this.topology(c).faceInfo.every(q => !(q.kind === 'plane' && Math.abs(Math.abs(dot(q.n, fr.n)) - 1) < 1e-9 && Math.abs(dot(sub(q.at, at), fr.n)) < 1e-6 && q.area > 1e-6))) ? near : null;
    } catch { return null; }
  }
  // The heights of a shape over a sketch plane: lowest and highest.
  along(shape, fr) {
    const T = new this.oc.gp_Trsf(); T.SetTransformation(new this.oc.gp_Ax3(this.pnt(fr.o), this.dir(fr.n), this.dir(fr.h)));
    const b = this.box(new this.oc.BRepBuilderAPI_Transform(shape, T, true, false).Shape()); return [b[0][2], b[1][2]];
  }

  // The body that holds a face or an edge. A sketch, a limit or a direction may stand on any body, the current one first.
  host(ref, state) {
    const all = [state.body, ...Object.values(state.bodies)].filter(Boolean), find = { edge: 'findEdge', vertex: 'corner' }[ref.k] || 'findFace'; if (!all.length) throw new Error(`the ${ref.k} is not there`);
    for (const q of [{ ...ref, at: undefined }, ref]) for (const b of all) try { this[find](b, q); return b; } catch { /* the next one */ }
    return all[0];
  }
  // Every body that holds a solid, the PartBody first: [id, body].
  solids(state) { const all = { ...state.bodies, [state.at]: state.body }; return Object.entries(all).filter(([, b]) => b).sort(([a], [b]) => (b === 'main') - (a === 'main')); }
  // Several bodies as one shape, side by side.
  together(bodies) { if (bodies.length === 1) return bodies[0].shape; const all = new this.oc.TopoDS_Compound(), B = new this.oc.TopoDS_Builder(); B.MakeCompound(all); bodies.forEach(b => B.Add(all, b.shape)); return all; }

  plane(ref, state) {
    if (typeof ref === 'string' && PLANES[ref]) return PLANES[ref];
    if (typeof ref === 'string') { const p = state.planes[ref]; if (!p) throw new Error('the plane is not there'); return p; }
    if (ref?.k === 'face') {
      const on = this.host(ref, state), info = this.topology(on).faceInfo[this.findFace(on, ref)];
      if (info.kind !== 'plane') throw new Error('the selected face is not flat');
      return frameFor(info.at, info.n);
    }
    throw new Error('no plane is selected');
  }
  // Planes that follow other geometry: between two planes, against a round face, across an edge, through two lines or a flat curve.
  laid(f, state, V) {
    const need = (ok, why) => { if (!ok) throw new Error(why); }, edge = ref => { const on = this.host(ref, state), k = this.findEdge(on, ref); return { on, k, info: this.topology(on).edgeInfo[k] }; };
    if (f.mode === 'middle') {
      const p = this.plane(f.ref, state), q = this.plane(f.ref2, state), c = dot(p.n, q.n);
      if (Math.abs(c) > 1 - 1e-9) return { ...p, o: add(p.o, mul(p.n, dot(sub(q.o, p.o), p.n) / 2)) };
      // Two planes at an angle have two planes between them. Both stand on the line where they meet.
      const on = add(mul(p.n, (dot(p.o, p.n) - c * dot(q.o, q.n)) / (1 - c * c)), mul(q.n, (dot(q.o, q.n) - c * dot(p.o, p.n)) / (1 - c * c))); return frameFor(on, unit(f.reverse ? add(p.n, q.n) : sub(p.n, q.n)));
    }
    if (f.mode === 'tangent') {
      const [ref] = f.round || []; need(ref, 'a round face is needed'); const on = this.host(ref, state), i = this.topology(on).faceInfo[this.findFace(on, ref)], p = this.plane(f.ref, state); need(i.kind === 'cylinder', 'the face has to be a cylinder');
      need(Math.abs(dot(i.d, p.n)) < 1e-7, 'the axis of the round face has to run along the reference plane'); return { ...p, o: add(p.o, mul(p.n, dot(sub(i.o, p.o), p.n) + (f.reverse ? -i.r : i.r))) };
    }
    const spots = (f.corners || []).map(r => this.corner(this.host(r, state), r));
    if (f.mode === 'through') { need(spots.length, 'a corner is needed'); const p = this.plane(f.ref, state); return { ...p, o: add(p.o, mul(p.n, dot(sub(spots[0], p.o), p.n))) }; }
    if (f.mode === 'points') { need(spots.length === 3, 'three corners are needed'); const n = cross(sub(spots[1], spots[0]), sub(spots[2], spots[0])); need(len(n) > 1e-6, 'the three corners lie in one line'); return frameFor(spots[0], mul(unit(n), f.reverse ? -1 : 1)); }
    const refs = f.edges || [];
    if (f.mode === 'normal') {
      need(refs.length === 1, 'one edge is needed'); const { on, k } = edge(refs[0]), c = new this.oc.BRepAdaptor_Curve(this.edges(on.shape)[k]), a = c.FirstParameter(), b = c.LastParameter(), share = V(f.share ?? 50, 'place') / 100, N = 400, at = Array.from({ length: N + 1 }, (_, i) => this.xyz(c.Value(a + (b - a) * i / N))); need(share >= 0 && share <= 1, 'the place on the edge lies between 0 and 100 %');
      const run = [0]; for (let i = 1; i <= N; i++) run.push(run[i - 1] + dist(at[i], at[i - 1])); const want = share * run[N], i = Math.max(1, run.findIndex(x => x >= want - 1e-12)), t = a + (b - a) * (i - 1 + (want - run[i - 1]) / (run[i] - run[i - 1])) / N, o = new this.oc.gp_Pnt(), d = new this.oc.gp_Vec(); c.D1(t, o, d); return frameFor(this.xyz(o), unit([d.X(), d.Y(), d.Z()].map(x => f.reverse ? -x : x)));
    }
    const way = refs.map(r => edge(r).info); need(way.length === 1 || way.length === 2, 'two straight edges or one flat curve are needed');
    if (way.length === 1) { need(way[0].kind === 'circle', 'a straight edge alone gives no plane'); return frameFor(way[0].c, mul(way[0].d, f.reverse ? -1 : 1)); }
    const [p, q] = way; need(p.kind === 'line' && q.kind === 'line', 'two straight edges or one flat curve are needed'); const gap = sub(q.p1, p.p1), same = Math.abs(dot(p.d, q.d)) > 1 - 1e-9, n = same ? cross(p.d, gap) : cross(p.d, q.d); need(len(n) > 1e-6, 'both edges lie in one line');
    need(same || Math.abs(dot(gap, unit(n))) < 1e-6, 'the two edges do not lie in one plane'); return frameFor(p.p1, mul(unit(n), f.reverse ? -1 : 1));
  }
  // What other programs know by another name: a tritangent fillet is a fillet of two edges, with the radius it came to.
  spelled(doc, { state: { seen } }) { return doc.features.some(f => f.type === 'tritangent') ? { ...doc, features: doc.features.map(f => f.type === 'tritangent' && seen[f.id]?.refs ? { ...f, type: 'fillet', radius: seen[f.id].radius, edges: seen[f.id].refs } : f) } : doc; }
  // An axis for a pattern or a shaft: an origin axis, the normal of a plane, a straight edge or a round face.
  axis(ref, state) {
    const A = { X: [1, 0, 0], Y: [0, 1, 0], Z: [0, 0, 1] };
    if (typeof ref === 'string' && A[ref]) return { o: [0, 0, 0], d: A[ref] };
    if (ref?.k === 'edge') {
      const on = this.host(ref, state), e = this.topology(on).edgeInfo[this.findEdge(on, ref)];
      if (e.kind === 'line') return { o: e.p1, d: e.d };
      if (e.kind === 'circle') return { o: e.c, d: e.d };
      throw new Error('the selected edge has no direction');
    }
    if (ref?.k === 'face') {
      const on = this.host(ref, state), i = this.topology(on).faceInfo[this.findFace(on, ref)];
      if (i.kind === 'cylinder') return { o: i.o, d: i.d };
      if (i.kind === 'plane') return { o: i.at, d: i.n };
      throw new Error('the selected face has no axis');
    }
    // The axis of a plane stands on its origin, that of a fixed one on the point it was given.
    const p = this.plane(ref, state);
    return { o: p.through || p.o, d: p.n };
  }
  sketchAxis(f, sk) {
    if (f.axis === 'H' || f.axis === 'V') return { o: sk.frame.o, d: f.axis === 'H' ? sk.frame.h : sk.frame.v };
    const t = table(sk.sketch), e = sk.sketch.entities.find(e => e.type === 'line' && (f.axis ? e.id === f.axis : e.axis));
    if (!e) throw new Error('the sketch has no axis. Draw one, or take H or V');
    const a = to3(sk.frame, ...t.xy(e.p1)), b = to3(sk.frame, ...t.xy(e.p2));
    return { o: a, d: unit(sub(b, a)) };
  }

  // The cutter of a hole, turned about its axis. Lengths follow CATIA: the depth reaches the shoulder of a pointed
  // bottom, and the cone of a countersunk head ends at the bore at the head depth.
  holeProfile(f, depth, V) {
    const r = V(f.diameter, 'diameter') / 2, rad = a => a * Math.PI / 360, pts = [];
    if (!(r > 0)) throw new Error('the diameter has to be positive');
    if (!(depth > 0)) throw new Error('the depth has to be positive');
    const hd = f.headDepth === undefined ? 0 : V(f.headDepth, 'head depth'), type = f.holeType || 'simple';
    let names = [];
    if (type === 'simple') { pts.push([0, 0], [r, 0]); names = ['top']; }
    if (type === 'tapered') { pts.push([0, 0], [r + depth * Math.tan(rad(V(f.headAngle, 'angle'))), 0]); names = ['top']; }
    if (type === 'counterbored') {
      const R = V(f.headDiameter, 'head diameter') / 2;
      if (R <= r || hd >= depth || !(hd > 0)) throw new Error('the head has to be wider and shorter than the hole');
      pts.push([0, 0], [R, 0], [R, hd], [r, hd]); names = ['top', 'head', 'seat'];
    }
    if (type === 'countersunk') {
      const a = Math.tan(rad(V(f.headAngle, 'head angle')));
      if (!(hd > 0) || hd >= depth) throw new Error('the head has to be shorter than the hole');
      pts.push([0, 0], [r + hd * a, 0], [r, hd]); names = ['top', 'sink'];
    }
    if (type === 'counterdrilled') {
      const R = V(f.headDiameter, 'head diameter') / 2, h = (R - r) / Math.tan(rad(V(f.headAngle, 'head angle')));
      if (R <= r || hd + h >= depth || !(hd > 0)) throw new Error('the head has to be wider and shorter than the hole');
      pts.push([0, 0], [R, 0], [R, hd], [r, hd + h]); names = ['top', 'head', 'sink'];
    }
    pts.push([r, depth]); names.push('wall');
    const v = f.bottom === 'v' && !['last', 'next'].includes(f.limit?.mode) ? V(f.bottomAngle ?? 120, 'bottom angle') : 0;
    pts.push([0, depth + (v ? r / Math.tan(rad(v)) : 0)]); names.push('bottom');
    return { pts, names };
  }
  // In a hollow round face the rim lies in front of the start of the hole. CATIA takes away what stands there within the hole or its head.
  lift(f, at, d, V) {
    const wide = ['simple', undefined].includes(f.holeType) ? V(f.diameter) / 2 : ['counterbored', 'counterdrilled'].includes(f.holeType) ? V(f.headDiameter) / 2 : 0, b = this.now; if (!wide || !b) return 0;
    for (const q of this.topology(b).faceInfo) { if (q.kind !== 'cylinder' || !q.hollow || !(q.r > wide)) continue; const w = sub(at, q.o), out = sub(w, mul(q.d, dot(w, q.d))); if (Math.abs(Math.hypot(...out) - q.r) < 1e-5 && dot(unit(out), d) > 1 - 1e-9) return q.r - Math.sqrt(q.r ** 2 - wide ** 2) + 1e-3; }
    return 0;
  }
  // A round wall closes along a line. Where two features share a wall, both lines have to be one: else a union can keep a slit from one to the other, or
  // find nothing (Corpus, 2 January 2027, design 401). A circle on an origin plane closes at the first axis of that plane, so a turn and a hole do too.
  seam(d) { return [[[0, 0, 1], [1, 0, 0]], [[1, 0, 0], [0, 1, 0]], [[0, 1, 0], [0, 0, 1]]].find(([a]) => Math.abs(Math.abs(dot(a, d)) - 1) < 1e-9)?.[1]; }
  holeTool(f, at, d, depth, V, tag) {
    const { pts, names } = this.holeProfile(f, depth, V), up = this.lift(f, at, d, V); if (up) pts.forEach(p => { if (p[1] === 0) p[1] = -up; });
    const x = this.seam(d) || unit(cross(d, Math.abs(d[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0]));
    const P = ([r, z]) => this.pnt(add(add(at, mul(x, r)), mul(d, z)));
    const w = new this.oc.BRepBuilderAPI_MakeWire(), edges = [];
    pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length]; const e = new this.oc.BRepBuilderAPI_MakeEdge(P(p), P(q)).Edge(); edges.push(e); w.Add(e); });
    const face = new this.oc.BRepBuilderAPI_MakeFace(w.Wire(), true).Face();
    const op = new this.oc.BRepPrimAPI_MakeRevol(face, new this.oc.gp_Ax1(this.pnt(at), this.dir(d)), false), shape = op.Shape();
    const faces = this.faces(shape), ix = this.index(faces), out = faces.map((_, i) => `${f.id}:${tag}:${i}`);
    const mids = pts.map((p, i) => { const q = pts[(i + 1) % pts.length]; return [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]; });
    for (const e of this.edges(face)) {
      const m = sub(this.edgeInfo(e).at, at), rz = [dot(m, x), dot(m, d)];
      const k = mids.findIndex(q => Math.hypot(q[0] - rz[0], q[1] - rz[1]) < 1e-5);
      for (const g of this.items(op.Generated(e))) { const i = ix.of(g); if (i >= 0 && names[k]) out[i] = `${f.id}:${names[k]}:${tag}`; }
    }
    // A full turn does not report its flat faces. They are told by their depth.
    const named = new Set(out);
    faces.forEach((g, i) => { const info = this.faceInfo(g); if (info.kind !== 'plane') return; const z = dot(sub(info.at, at), d), k = pts.findIndex((p, j) => Math.abs(p[1] - z) < 1e-6 && Math.abs(pts[(j + 1) % pts.length][1] - z) < 1e-6), name = `${f.id}:${names[k]}:${tag}`; if (k >= 0 && names[k] && !named.has(name)) out[i] = name; });
    ix.free();
    return { shape, names: out };
  }

  // ------------------------------------------------------------ features
  apply(f, state, V) {
    const need = (ok, why) => { if (!ok) throw new Error(why); };
    const sketchOf = id => { const s = state.sketches[id]; need(s, 'its sketch is not there'); return s; };
    const body = () => { need(state.body, 'there is no solid yet'); return state.body; };
    const put = (tools, sign) => {
      const first = !state.body && state.at !== 'main';
      if (sign > 0) state.hollow = { ...state.hollow, [state.at]: false }; else if (first) state.hollow = { ...state.hollow, [state.at]: true };
      if (sign > 0) return state.body ? this.boolean('Fuse', state.body, tools, f.id)
        : tools.length === 1 ? tools[0] : this.boolean('Fuse', tools[0], tools.slice(1), f.id);
      // A further body that starts with a cut is the volume of that cut, for an operation to take away. More cuts make it larger.
      if (first) return tools.length === 1 ? tools[0] : this.boolean('Fuse', tools[0], tools.slice(1), f.id);
      if (state.hollow?.[state.at]) return this.boolean('Fuse', body(), tools, f.id);
      return this.boolean('Cut', body(), tools, f.id);
    };
    const keep = (tools, sign, more = {}) => { state.tools[f.id] = { tools, sign, b: state.at, anchor: more.at?.[0], ...(sign < 0 && state.body && !state.hollow?.[state.at] ? { from: state.body } : {}) }; state.seen[f.id] = { ...(state.seen[f.id] || {}), ...more }; state.body = put(tools, sign); };
    const note = more => { state.seen[f.id] = { ...(state.seen[f.id] || {}), ...more }; };

    switch (f.type) {
      case 'plane': {
        if (f.mode === 'fixed') { need(f.at && f.normal, 'a fixed plane keeps the place of a plane that was there'); state.planes[f.id] = { ...frameFor(f.at, f.normal), through: f.at }; }
        else if (f.mode === 'angle') {
          const p = this.plane(f.ref, state), x = this.axis(f.axis, state), a = V(f.angle, 'angle') * Math.PI / 180, k = x.d;
          const turn = w => add(add(mul(w, Math.cos(a)), mul(cross(k, w), Math.sin(a))), mul(k, dot(k, w) * (1 - Math.cos(a))));
          state.planes[f.id] = frameFor(x.o, turn(p.n));
        } else if (['middle', 'tangent', 'normal', 'lines', 'points', 'through'].includes(f.mode)) state.planes[f.id] = this.laid(f, state, V);
        else {
          const p = this.plane(f.ref, state), d = V(f.offset ?? 0, 'offset') * (f.reverse ? -1 : 1);
          state.planes[f.id] = { ...p, o: add(p.o, mul(p.n, d)) };
        }
        note({ frame: state.planes[f.id] });
        return;
      }
      case 'sketch': {
        const frame = this.plane(f.support, state);
        state.sketches[f.id] = { id: f.id, name: f.name, frame, sketch: f };
        note({ frame });
        return;
      }
      case 'pad': case 'pocket': {
        const sign = f.type === 'pad' ? 1 : -1, sk = this.walled(f, sketchOf(f.sketch), V), [a, b] = this.range(f, sk, state, V, sign);
        const slant = this.slant, next = f.limit1?.mode === 'next' ? ((f.reverse ? -sign : sign) > 0 ? b : a) : 0;
        if (next) { need(state.body, 'there is no solid yet to reach'); need(!f.symmetric && (f.limit2?.mode || 'dim') === 'dim', 'up to next goes with a dimension as the second limit'); }
        let tools = this.prism(f, sk, a, b), range = [a, b], shaped = false;
        if (slant || next) {
          tools = this.limited(f, tools, sk, state, slant, next);
          const ends = tools.map(t => this.along(t.shape, sk.frame)); range = [Math.min(...ends.map(e => e[0])), Math.max(...ends.map(e => e[1]))].map(z => Math.round(z * 1e6) / 1e6 + 0);
          // Where both ends are flat the feature is the same as one with dimensions.
          const plain = this.prism(f, sk, ...range).reduce((v, t) => v + this.volume(t.shape), 0), real = tools.reduce((v, t) => v + this.volume(t.shape), 0); shaped = Math.abs(plain - real) > 1e-6 * plain;
        }
        if (f.outside) {
          // What lies outside the outline goes: a block around everything less what the outline holds.
          need(sign < 0, 'only a pocket takes away what lies outside'); need(!shaped, 'what lies outside ends at a flat limit'); const far = 2 * this.reach(state.body ? this.box(state.body.shape) : [], [sk.frame.o], ...tools.map(t => this.box(t.shape))) + 1, P = (i, x, y) => ({ id: i, type: 'point', x, y }), L = (i, p1, p2) => ({ id: i, type: 'line', p1, p2 });
          const [block] = this.prism({ id: `${f.id}:around` }, { ...sk, parts: undefined, sketch: { entities: [P('a', -far, -far), P('b', far, -far), P('c', far, far), P('d', -far, far), L('1', 'a', 'b'), L('2', 'b', 'c'), L('3', 'c', 'd'), L('4', 'd', 'a')] } }, ...range);
          // Its two ends are those of the pocket.
          tools = [this.boolean('Cut', { ...block, names: block.names.map(n => n.replace(':around:', ':')) }, tools, f.id)];
        }
        keep(tools, sign, { range, frame: sk.frame, ...(shaped ? { shaped } : {}) });
        return;
      }
      case 'shaft': case 'groove': {
        const sk = this.walled(f, sketchOf(f.sketch), V), x = this.sketchAxis(f, sk), one = V(f.angle1 ?? 360, 'angle'), two = V(f.angle2 ?? 0, 'angle'), all = one + two;
        need(all > 0 && all <= 360 + 1e-9, 'the angles add up to more than a full turn');
        const ax = new this.oc.gp_Ax1(this.pnt(x.o), this.dir(x.d)), T = new this.oc.gp_Trsf();
        T.SetRotation(ax, -two * Math.PI / 180);
        // To both sides of its sketch the ends are `first` and `last`. Saved documents call every face of such a turn start or end.
        const seam = this.seam(x.d);
        const make = face => {
          if (all >= 360 - 1e-9 && seam) { const w = sub(this.faceInfo(face).at, x.o), r = sub(w, mul(x.d, dot(w, x.d))); T.SetRotation(ax, Math.hypot(...r) > 1e-9 ? Math.atan2(dot(cross(r, seam), x.d), dot(r, seam)) : 0); }
          const turn = two || all >= 360 - 1e-9 && seam ? new this.oc.BRepBuilderAPI_Transform(face, T, true, false) : null, start = turn ? this.oc.TopoDS.Face(turn.Shape()) : face, full = all >= 360 - 1e-9;
          const op = full ? new this.oc.BRepPrimAPI_MakeRevol(start, ax, false) : new this.oc.BRepPrimAPI_MakeRevol(start, ax, all * Math.PI / 180, false);
          return { Shape: () => op.Shape(), Generated: e => op.Generated(turn ? turn.ModifiedShape(e) : e), ...(full ? {} : turn ? { first: op.FirstShape(), last: op.LastShape() } : { start: op.FirstShape(), end: op.LastShape() }) };
        };
        make.full = all >= 360 - 1e-9;
        const tools = this.swept(f, sk, make, f.id);
        for (const t of tools) if (this.volume(t.shape) < 0) t.shape = t.shape.Reversed();
        keep(tools, f.type === 'shaft' ? 1 : -1, { axis: x, frame: sk.frame, angles: [one, two] });
        return;
      }
      case 'hole': {
        const sk = sketchOf(f.sketch), t = table(sk.sketch), d = mul(sk.frame.n, f.reverse ? 1 : -1);
        const centres = sk.sketch.entities.filter(e => !e.construction && (e.type === 'circle' || (e.type === 'point' && e.hole))).map(e => e.type === 'circle' ? t.xy(e.c) : [e.x, e.y]);
        need(centres.length, 'the sketch of a hole needs at least one point');
        const next = f.limit?.mode === 'next'; let depth;
        if (f.limit?.mode === 'last' || next) {
          const b = this.box(body().shape);
          depth = 1;
          for (let i = 0; i < 8; i++) depth = Math.max(depth, dot(sub([b[i & 1][0], b[i >> 1 & 1][1], b[i >> 2 & 1][2]], sk.frame.o), d) + 1);
          // A head can be as deep as the part, and a hole that meets nothing leaves the part as it is.
          const head = ['counterbored', 'countersunk', 'counterdrilled'].includes(f.holeType) ? V(f.headDepth) + (f.holeType === 'counterdrilled' ? (V(f.headDiameter) - V(f.diameter)) / 2 / Math.tan(V(f.headAngle) * Math.PI / 360) : 0) : 0; depth = Math.max(depth, head + 1);
        } else depth = V(f.limit?.value, 'depth');
        this.now = state.body;
        const at = centres.map(c => to3(sk.frame, ...c));
        let tools = at.map((p, i) => this.holeTool(f, p, d, depth, V, i + 1)), more = {};
        if (next) {
          // Down to where the first piece of material ends. `alone`: there is no other piece behind it, so it is a hole through everything.
          const ends = tools.map(t => { let met = []; try { met = this.pieces(this.boolean('Common', t, [body()], `${f.id}:next`)); } catch { /* they share nothing */ } need(met.length, 'the hole meets no material'); const mine = this.limited(f, [t], sk, state, null, true); return { mine, depth: Math.max(...mine.map(q => Math.max(...this.along(q.shape, sk.frame).map(Math.abs)))), alone: met.length === mine.length }; });
          const depths = ends.map(e => Math.round(e.depth * 1e6) / 1e6), alone = ends.every(e => e.alone), volume = list => list.reduce((v, q) => v + this.volume(q.shape), 0);
          const flat = tools.every((_, i) => Math.abs(volume([this.boolean('Common', this.holeTool(f, at[i], d, depths[i], V, i + 1), [body()], `${f.id}:flat`)]) - volume(ends[i].mine)) < 1e-6 * volume(ends[i].mine));
          tools = ends.flatMap(e => e.mine); depth = Math.max(...depths); more = { depths, ...(alone ? { alone } : flat && depths.every(x => x === depths[0]) ? {} : { shaped: true }) };
        }
        keep(tools, -1, { at, d, depth, frame: sk.frame, centres, ...more });
        if (f.thread) state.threads = [...state.threads, ...at.map(o => ({ id: f.id, b: state.at, o, d, r: V(f.diameter) / 2, depth: V(f.thread.depth, 'thread depth'), pitch: V(f.thread.pitch, 'pitch'), inner: true, left: !!f.thread.left }))];
        return;
      }
      case 'rib': case 'slot': {
        const sk = this.walled(f, sketchOf(f.sketch), V), space = !f.path && f.along, path = space ? null : sketchOf(f.path);
        const curves = space ? [] : path.sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, table(path.sketch))).filter(Boolean);
        const { loops, open } = chains(curves), all = [...loops, ...open];
        need(space || all.length === 1, 'the path has to be one connected curve');
        const spine = space ? this.inSpace(space) : this.wire(all[0], path.frame, false);
        const carried = loop => {
          const op = new this.oc.BRepOffsetAPI_MakePipeShell(spine);
          if (space && f.steps) op.SetDiscreteMode(); else op.SetMode(space ? !!f.twist : this.dir(path.frame.n));       // in space: in small steps, turned as little as it can be, or with the curve
          op.SetTransitionMode(this.oc.BRepBuilderAPI_TransitionMode.BRepBuilderAPI_RightCorner);
          op.Add(this.wire(loop, sk.frame), false, false);
          op.Build();
          need(op.MakeSolid(), 'the sweep does not close to a solid');
          let shape = op.Shape();
          if (this.volume(shape) < 0) shape = shape.Reversed();
          return shape;
        };
        let n = 0; const tools = (sk.parts || regions(sk.sketch, sk.name)).map(r => {
          const named = shape => ({ shape, names: this.faces(shape).map(() => `${f.id}:${n++}`) }), full = named(carried(r.outer));
          return r.holes.length ? this.boolean('Cut', full, r.holes.map(h => named(carried(h))), f.id) : full;
        });
        keep(tools, f.type === 'rib' ? 1 : -1);
        return;
      }
      case 'loft': case 'removedloft': {
        need((f.sketches || []).length >= 2, 'at least two sections are needed');
        const op = new this.oc.BRepOffsetAPI_ThruSections(true, !!f.ruled, 1e-6);
        for (const id of f.sketches) {
          const s = sketchOf(id), r = regions(s.sketch, s.name);
          need(r.length === 1 && !r[0].holes.length, `${s.name}: a section is one closed outline`);
          op.AddWire(this.wire(r[0].outer, s.frame));
        }
        op.CheckCompatibility(true);
        op.Build();
        let shape = op.Shape();
        if (this.volume(shape) < 0) shape = shape.Reversed();
        keep([{ shape, names: this.faces(shape).map((_, i) => `${f.id}:${i}`) }], f.type === 'loft' ? 1 : -1);
        return;
      }
      case 'fillet': {
        const b = body(), r = V(f.radius, 'radius'), picked = this.pickedEdges(b, f.edges), t = this.topology(b);
        need(r > 0, 'the radius has to be positive');
        const r2 = f.variable ? V(f.radius2, 'second radius') : r;
        need(r2 > 0, 'the radius has to be positive');
        const fit = (u, all) => this.fitted(u, all.map(([, e]) => e), Math.max(r, r2), less => {
          const op = new this.oc.BRepFilletAPI_MakeFillet(u.shape, this.oc.ChFi3d_FilletShape.ChFi3d_Rational), { edges } = this.topology(u);
          for (const [, e] of all) if (f.variable) op.Add((f.flip ? r2 : r) - less, (f.flip ? r : r2) - less, edges[e]); else op.Add(r - less, edges[e]);
          return op;
        }, 'the radius does not fit on these edges');
        const doubt = () => note({ mixed: true }), make = () => this.parted(b, picked, (u, all) => this.dressed(fit(u, all), u, all.map(([, e]) => e), f.id), doubt, k => f.variable ? null : this.rim(b, k, r, r, true, f.id), f.variable ? null : { round: true, a: r, b: r }, f.id);
        let made = f.variable ? make() : this.weighedUp(b, picked, make, r, r, true, f.id, doubt); if (!f.variable) made = this.runOn(b, picked, made, r, f.id);
        const told = this.pairs(b, picked); note({ edges: picked.map(k => t.edgeInfo[k]), sides: picked.map(k => t.sides[k].map(i => t.faceInfo[i])), pairs: told, pieces: this.toldBy(b, picked, told), wholes: this.wholes(b, f.edges), shared: this.shared(b) });
        state.worn = { ...state.worn, [f.id]: { kind: 'fillet', edges: picked.map(k => t.edgeInfo[k]), size: r, two: r2 } };
        state.body = made;
        return;
      }
      // A round that touches three faces and leaves nothing of the middle one: two rounds that meet in it in one line.
      case 'tritangent': {
        const b = body(), t = this.topology(b), [mid] = this.picked(b, f.middle), walls = this.picked(b, f.faces); need(mid !== undefined && walls.length === 2, 'two faces and the one between them are needed');
        need([mid, ...walls].every(i => t.faceInfo[i].kind === 'plane'), 'the three faces have to be flat'); need(!walls.includes(mid), 'the face between has to be another one than the two');
        const rows = walls.map(w => t.sides.map((q, k) => q.includes(mid) && q.includes(w) ? k : -1).filter(k => k >= 0)); need(rows.every(q => q.length), 'the face between has to meet both others');
        const [e, g] = rows.map(([k]) => t.edgeInfo[k]), along = e.d, gap = sub(g.at, e.at), across = len(sub(gap, mul(along, dot(gap, along)))); need(e.d && g.d && Math.abs(Math.abs(dot(e.d, g.d)) - 1) < 1e-9, 'the two edges have to be parallel');
        // On the middle face a round of radius r reaches r * tan(a / 2) far, where a is the turn from one normal to the other.
        const turn = walls.map(w => Math.acos(Math.max(-1, Math.min(1, dot(t.faceInfo[mid].n, t.faceInfo[w].n))))), r = across / turn.reduce((s, a) => s + Math.tan(a / 2), 0); need(turn.every(a => a > 1e-6 && a < Math.PI - 1e-6) && r > 0, 'no round touches these three faces');
        const edges = rows.flat().map(k => ({ k: 'edge', f: this.edgeNames(b, k), at: t.edgeInfo[k].at }));
        this.apply({ ...f, type: 'fillet', radius: r, edges, variable: false }, state, V); note({ radius: r, refs: edges }); const left = this.topology(state.body).faceInfo.reduce((s, q, i) => state.body.names[i] === b.names[mid] ? s + q.area : s, 0); need(left < 1e-4 * t.faceInfo[mid].area, 'something of the face between is left. It has to be the whole width between the two');
        return;
      }
      case 'chamfer': {
        const b = body(), picked = this.pickedEdges(b, f.edges), t = this.topology(b), one = V(f.length, 'length');
        const two = f.mode === 'lengths' ? V(f.length2, 'length 2') : one * Math.tan(V(f.angle ?? 45, 'angle') * Math.PI / 180);
        need(one > 0 && two > 0, 'the lengths have to be positive');
        // Where all edges lie on one face, and a part that was read says so, the first length is on that face.
        const rim = f.edges.every(r => r.all) && t.sides[picked[0]].find(i => picked.every(k => t.sides[k].includes(i)));
        // A part that was read can say on which face of each edge the first length lies.
        const lead = new Map(); for (const r of f.edges) if (r.first) for (const k of this.pickedEdges(b, [r])) { const i = t.sides[k].find(i => r.first.some(n => b.names[i] === n || b.also?.[i]?.includes(n))); if (i !== undefined) lead.set(k, i); }
        const on = k => lead.get(k) ?? (t.sides[k].includes(rim) ? rim : t.sides[k][0]), faced = this.pairs(b, picked);
        // The first length lies on that face and the angle stands at its end. Where the two faces do not meet at a right angle that is not
        // the same on both, and the second length is another one than the tangent says (Corpus, 2 January 2027: 10,335.0700 as stored).
        const angle = f.mode === 'lengths' ? null : V(f.angle ?? 45, 'angle') * Math.PI / 180, square = k => { const [p, q] = t.sides[k].map(i => this.outward(t, i, k)); return !p || !q || Math.abs(dot(p, q)) < 1e-7; };
        const cutter = (u, all, less) => {
          const op = new this.oc.BRepFilletAPI_MakeChamfer(u.shape), { edges, faces, sides } = this.topology(u);
          for (const [k, e, i] of all) if (angle === null || square(k)) op.Add((f.flip ? two : one) - less, (f.flip ? one : two) - less, edges[e], faces[i]); else op.AddDA(one - less, angle, edges[e], faces[f.flip ? sides[e].find(x => x !== i) ?? i : i]);
          return op;
        };
        const fit = (u, all) => this.fitted(u, all.map(([, e]) => e), Math.max(one, two), less => cutter(u, all, less), 'the chamfer does not fit on these edges'), skew = !picked.every(square);
        const cut = (u, all, other) => { const q = this.topology(u), full = all.map(([k, e]) => { const i = q.sides[e].find(i => (u.names[i] === b.names[on(k)]) !== !!(other && square(k))); if (i === undefined) throw new Error('a face is gone'); return [k, e, i]; }); return this.dressed(fit(u, full), u, all.map(([, e]) => e), f.id); };
        // With two equal lengths either face can be named first, and the modeller does not always manage both ways.
        const either = Math.abs(one - two) < 1e-9 && picked.some(square), laid = k => (t.faceInfo[on(k)].kind === 'plane') !== !!f.flip, begun = ways => this.parted(b, picked, ways, () => note({ mixed: true }), k => square(k) ? this.rim(b, k, laid(k) ? one : two, laid(k) ? two : one, false, f.id) : null);
        const model = () => { try { return begun(cut); } catch (e) { if (!either) throw e; try { return begun((u, all) => cut(u, all, true)); } catch { throw e; } } };
        // The legs of an edge, the first length on its face. With an angle the other one follows from where the two faces lean.
        const legs = (k, { faces: [p], bend }) => { const first = t.sides[k].includes(rim) ? rim : lead.get(k) ?? p, [q, r] = t.sides[k].map(i => this.outward(t, i, k)), turn = Math.PI - Math.acos(Math.max(-1, Math.min(1, dot(q, r)))), other = angle === null || square(k) ? two : one * Math.sin(angle) / Math.sin(turn + angle); void bend; return (first === p) !== !!f.flip ? [one, other] : [other, one]; };
        const made = this.weighedUp(b, picked, model, legs, null, false, f.id, () => note({ mixed: true }));
        note({ edges: picked.map(k => t.edgeInfo[k]), sides: picked.map(k => t.sides[k].map(i => t.faceInfo[i])), lengths: [one, two], laid: f.flip ? [two, one] : [one, two], pairs: faced, pieces: this.toldBy(b, picked, faced), firsts: picked.map(k => this.edgeNames(b, k)[0] === b.names[on(k)] ? 0 : 1), ...(skew ? { skew } : {}), wholes: this.wholes(b, f.edges), shared: this.shared(b) });
        state.worn = { ...state.worn, [f.id]: { kind: 'chamfer', edges: picked.map(k => t.edgeInfo[k]), size: one, two: skew && angle !== null ? NaN : two } };
        state.body = this.pointed(b, picked, made, (u, k, e) => cut(u, [[k, e]]));
        return;
      }
      case 'shell': {
        const b = body(), t = this.topology(b), s = V(f.thickness, 'thickness'), out = V(f.outside ?? 0, 'outside thickness');
        need(s >= 0 && out >= 0 && s + out > 0, 'the wall needs a thickness');
        const open = this.picked(b, f.faces);
        need(open.length, 'at least one face to open is needed');
        const skin = (base, offset) => {
          // Sharp inner corners first. Rounded parts need the other way of joining the walls.
          const q = this.topology(base);
          let op, shape;
          for (const join of ['GeomAbs_Intersection', 'GeomAbs_Arc']) {
            op = new this.oc.BRepOffsetAPI_MakeThickSolid();
            try {
              op.MakeThickSolidByJoin(base.shape, this.list(open.map(i => q.faces[i])), offset, 1e-4, this.oc.BRepOffset_Mode.BRepOffset_Skin, false, false, this.oc.GeomAbs_JoinType[join], false);
              this.finish(op, '');
              shape = op.Shape();
              if (Math.abs(this.volume(shape)) > 1e-9 && this.explore(shape, 'SOLID').length) break;
            } catch { /* the other way */ }
            shape = null;
          }
          if (!shape) throw new Error('the wall is too thick for this shape');
          if (this.volume(shape) < 0) shape = shape.Reversed();
          return this.named(op, shape, this.sources(base), f.id, 'wall');
        };
        let made = s ? skin(b, -s) : null;
        if (out) { const o = skin(b, out); made = made ? this.boolean('Fuse', made, [o], f.id) : o; }
        need(this.volume(made.shape) > 0, 'the wall is too thick for this shape');
        note({ open: open.map(i => t.faceInfo[i]), names: open.map(i => b.names.filter(n => n === b.names[i]).length === 1 ? b.names[i] : null) });
        state.body = made;
        return;
      }
      case 'draft': {
        const b = body(), t = this.topology(b), p = this.plane(f.neutral, state), a = V(f.angle, 'angle') * Math.PI / 180;
        need((f.faces || []).length, 'no face is selected');
        const op = new this.oc.BRepOffsetAPI_DraftAngle(b.shape), picked = this.picked(b, f.faces);
        for (const i of picked) { op.Add(t.faces[i], this.dir(p.n), f.reverse ? -a : a, new this.oc.gp_Pln(this.pnt(p.o), this.dir(p.n)), true); need(op.AddDone(), 'this face cannot be drafted from that plane'); }
        this.finish(op, 'the draft does not fit');
        const shape = op.Shape(), faces = this.faces(shape), ix = this.index(faces), names = new Array(faces.length), also = [];
        this.sources(b).forEach(({ shape: x, name, more }) => { const i = ix.of(op.ModifiedShape(x)); if (i >= 0) { names[i] = name; if (more) also[i] = more; } });
        for (let i = 0; i < names.length; i++) names[i] ??= `${f.id}:${i}`;
        note({ faces: picked.map(i => t.faceInfo[i]), neutral: p });
        state.body = { shape, names, also };
        return;
      }
      case 'thickness': {
        const b = body(), t = this.topology(b), d = V(f.thickness, 'thickness');
        need((f.faces || []).length && d, 'a face and a thickness are needed');
        const picked = this.picked(b, f.faces), tools = picked.map((i, k) => {
          const info = t.faceInfo[i];
          need(info.kind === 'plane', 'only flat faces can be thickened');
          const shape = new this.oc.BRepPrimAPI_MakePrism(t.faces[i], this.vec(mul(info.n, d)), true, true).Shape();
          return { shape, names: this.faces(shape).map((_, j) => `${f.id}:${k}:${j}`) };
        });
        note({ faces: picked.map(i => t.faceInfo[i]) });
        for (const q of tools) if (this.volume(q.shape) < 0) q.shape = q.shape.Reversed();
        state.body = this.boolean(d > 0 ? 'Fuse' : 'Cut', b, tools, f.id);
        return;
      }
      case 'mirror': {
        const p = this.plane(f.plane, state), T = new this.oc.gp_Trsf();
        T.SetMirror(this.ax2(p.o, p.n));
        note({ plane: p });
        if (!(f.features || []).length) { state.body = this.boolean('Fuse', body(), [this.moved(state.body, T, f.id)], f.id); return; }
        this.repeat(f, state, [T]);
        return;
      }
      case 'rectpattern': {
        const dirs = [[f.dir1, f.count1, f.step1, f.flip1], [f.dir2, f.count2, f.step2, f.flip2]].filter(([d, n]) => d && n !== undefined)
          .map(([d, n, s, flip]) => ({ d: mul(this.axis(d, state).d, flip ? -1 : 1), n: Math.round(V(n, 'count')), s: V(s, 'spacing') }));
        need(dirs.length, 'a direction is needed');
        dirs.forEach(d => need(d.n >= 1 && d.n <= 200, 'between 1 and 200 instances fit in one direction'));
        // The feature can stand anywhere in the grid: *Position of object in pattern*, counted from 1.
        const shifts = [], at = [[f.at1, dirs[0]], [f.at2, dirs[1]]].map(([p, d]) => { const k = d ? Math.round(V(p || 1, 'position')) : 1; need(k >= 1 && k <= (d?.n ?? 1), 'the feature stands at one of the places of the pattern'); return k - 1; });
        for (let j = 0; j < (dirs[1]?.n ?? 1); j++) for (let i = 0; i < dirs[0].n; i++) if (i !== at[0] || j !== at[1]) shifts.push(add(mul(dirs[0].d, (i - at[0]) * dirs[0].s), dirs[1] ? mul(dirs[1].d, (j - at[1]) * dirs[1].s) : [0, 0, 0]));
        need(shifts.length <= 400, 'more than 400 instances');
        note({ dirs, shifts, ...(at[0] || at[1] ? { inside: at.map(k => k + 1) } : {}) });
        this.repeat(f, state, shifts.map(s => { const T = new this.oc.gp_Trsf(); T.SetTranslation(this.vec(s)); return T; }));
        return;
      }
      case 'circpattern': {
        const x = this.axis(f.axis, state), n = Math.round(V(f.count, 'count'));
        need(n >= 2 && n <= 200, 'between 2 and 200 instances');
        const step = f.mode === 'step' ? V(f.angle, 'angle') : V(f.angle ?? 360, 'angle') / (Math.abs(V(f.angle ?? 360, 'angle')) >= 360 - 1e-9 ? n : n - 1);
        const at = Math.round(V(f.at1 || 1, 'position')) - 1; need(at >= 0 && at < n, 'the feature stands at one of the places of the pattern');
        const turns = Array.from({ length: n }, (_, i) => (i - at) * step).filter((_, i) => i !== at);
        note({ axis: x, step, turns, ...(at ? { inside: [at + 1] } : {}) });
        this.repeat(f, state, turns.map(a => { const T = new this.oc.gp_Trsf(); T.SetRotation(new this.oc.gp_Ax1(this.pnt(x.o), this.dir(x.d)), a * Math.PI / 180); return T; }));
        return;
      }
      case 'solid': {
        need(f.brep, f.why || 'the imported solid does not read');
        const shape = this.oc.BRepToolsWrapper.Read(f.brep), made = { shape, names: this.faces(shape).map((_, i) => `${f.id}:${f.faces?.[i] ?? i}`) };
        need(!shape.IsNull(), 'the imported solid does not read');
        const how = f.operation || 'add';
        if (how === 'intersect') state.body = this.boolean('Common', body(), [made], f.id);
        else keep([made], how === 'remove' ? -1 : 1);
        return;
      }
      case 'body': {
        // With a body named it leads back there, else it begins a new one.
        const all = { ...state.bodies, [state.at]: state.body }, to = f.body || f.id; need(!f.body || to === 'main' || to in all, 'this body is no longer there. An operation took it');
        state.body = all[to] ?? null; state.at = to; delete all[to]; state.bodies = all;
        return;
      }
      case 'booladd': case 'boolremove': case 'boolintersect': {
        // `into` names the body it works in. Without it that is the PartBody.
        const host = f.into || 'main', all = { ...state.bodies, [state.at]: state.body }, tool = all[f.body], base = all[host];
        need(f.body && f.body !== 'main' && f.body !== host && f.body in all, 'choose the body to take'); need(host in all, 'the body it works in is no longer there. An operation took it'); need(tool, 'the chosen body is empty');
        delete all[f.body]; delete all[host];
        if (f.type === 'booladd' && !base) state.body = tool;
        else { need(base, host === 'main' ? 'the PartBody is empty' : 'the body it works in is empty'); state.body = this.boolean({ booladd: 'Fuse', boolremove: 'Cut', boolintersect: 'Common' }[f.type], base, [tool], f.id); }
        state.threads = state.threads.map(q => q.b === f.body ? { ...q, b: host } : q); for (const [id, t] of Object.entries(state.tools)) if (t.b === f.body) state.tools[id] = { ...t, b: host };
        state.bodies = all; state.at = host;
        return;
      }
      // What is between a surface and its flat lids, or within a closed one.
      case 'close': { const from = this.surface(f), { shape, tags } = this.closed(from, f.faces || []); keep([{ shape, names: tags.map((t, i) => `${f.id}:${t ?? `lid${i}`}`) }], f.remove ? -1 : 1); return; }
      case 'thick': { const shape = this.thickened(this.surface(f), f.sides || [0, 0]); keep([{ shape, names: this.faces(shape).map((_, i) => `${f.id}:${i}`) }], 1); return; }
      case 'split': {
        if (f.brep !== undefined) { state.body = this.parting(body(), this.surface(f), f.reverse, f.id, f.faces || []); note({ after: this.volume(state.body.shape) }); return; }
        const b = body(), p = this.plane(f.plane, state), n = mul(p.n, f.reverse ? -1 : 1), away = { shape: this.beyond(p.o, mul(n, -1), this.reach(this.box(b.shape), [p.o])) }; away.names = this.faces(away.shape).map(() => `${f.id}:cut`);
        state.body = this.boolean('Cut', b, [away], f.id); note({ plane: { ...p, n }, after: this.volume(state.body.shape) });
        return;
      }
      case 'combine': {
        const sks = (f.sketches || []).map(sketchOf); need(sks.length === 2, 'two outlines are needed');
        const far = this.reach(...sks.map(s => s.sketch.entities.filter(e => e.type === 'point' || e.type === 'circle').map(e => e.type === 'point' ? to3(s.frame, e.x, e.y) : mul([1, 1, 1], 2 * e.r + Math.hypot(...to3(s.frame, ...table(s.sketch).xy(e.c)))))), state.body ? this.box(state.body.shape) : []) * 4;
        need(Math.abs(dot(sks[0].frame.n, sks[1].frame.n)) < 1 - 1e-6, 'the two sketches need different directions');
        const [one, two] = sks.map((s, i) => this.prism({ id: `${f.id}:${i + 1}` }, s, -far, far)); need(one.length === 1 && two.length === 1, 'each sketch holds one outline');
        keep([this.boolean('Common', one[0], two, f.id)], 1);
        return;
      }
      case 'stiffener': {
        const sk = sketchOf(f.sketch), b = body(), t = table(sk.sketch), w = V(f.thickness, 'thickness'), { open, loops } = chains(sk.sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, t)).filter(Boolean));
        need(w > 0, 'the thickness has to be positive'); need(open.length === 1 && !loops.length, 'the profile of a stiffener is one open line');
        const c = open[0], A = c[0].a, B = c[c.length - 1].b, mid = c[Math.floor(c.length / 2)], L = 4 * this.reach(this.box(b.shape), [sk.frame.o]), chord = [B[0] - A[0], B[1] - A[1]], l = Math.hypot(...chord), cog = to2(sk.frame, this.props(b.shape).cog);
        let u = [-chord[1] / l, chord[0] / l]; const side = (cog[0] - A[0]) * u[0] + (cog[1] - A[1]) * u[1]; if (side < 0 !== !!f.reverse) u = mul([...u, 0], -1).slice(0, 2);
        // The ends run on along the profile until they are inside the material.
        const on = (p, q) => { const k = Math.hypot(p[0] - q[0], p[1] - q[1]); return [p[0] + (p[0] - q[0]) / k * L, p[1] + (p[1] - q[1]) / k * L]; }, line = (a, b, i) => ({ kind: 'line', a, b, id: `x${i}` });
        const start = c[0].kind === 'line' ? on(A, c[0].b) : on(A, B), stop = c[c.length - 1].kind === 'line' ? on(B, c[c.length - 1].a) : on(B, A), deep = p => [p[0] + u[0] * 3 * L, p[1] + u[1] * 3 * L];
        const outer = [line(start, A, 1), ...c, line(B, stop, 2), line(stop, deep(stop), 3), line(deep(stop), deep(start), 4), line(deep(start), start, 5)], from = f.symmetric === false ? 0 : -w / 2;
        const face = this.face({ outer, holes: [] }, { ...sk.frame, o: to3(sk.frame, 0, 0, from) }), plate = new this.oc.BRepPrimAPI_MakePrism(face, this.vec(mul(sk.frame.n, w)), false, true).Shape(), made = { shape: plate, names: this.faces(plate).map((_, i) => `${f.id}:${i}`) };
        const p = mid.kind === 'line' ? [(mid.a[0] + mid.b[0]) / 2, (mid.a[1] + mid.b[1]) / 2] : mid.via || mid.pts[Math.floor(mid.pts.length / 2)], v = new this.oc.BRepBuilderAPI_MakeVertex(this.pnt(to3(sk.frame, ...p))).Vertex();
        const piece = this.pieces(this.boolean('Cut', made, [b], f.id)).find(q => this.gap(v, q.shape) < 1e-6);
        need(piece, 'the profile lies inside the material'); need(this.reach(this.box(piece.shape)) < L, 'the material does not close the stiffener');
        piece.also = null; piece.names = piece.names.map(n => n.startsWith(f.id) ? n : `${f.id}:at:${n}`); keep([piece], 1); note({ after: this.volume(state.body.shape) });
        return;
      }
      case 'thread': {
        const b = body(), t = this.topology(b), i = this.findFace(b, (f.faces || [])[0] || need(false, 'choose a cylindrical face')), info = t.faceInfo[i]; need(info.kind === 'cylinder', 'a thread needs a cylindrical face');
        const ends = this.edges(t.faces[i]).flatMap(e => { const q = this.edgeInfo(e); return [q.p1, q.p2, q.at]; }).filter(Boolean).map(p => dot(sub(p, info.o), info.d)), lo = Math.min(...ends), hi = Math.max(...ends), depth = V(f.depth, 'depth'), pitch = V(f.pitch, 'pitch');
        need(pitch > 0 && depth > 0, 'pitch and depth have to be positive');
        // A part can state more than its wall is long, by up to 3 mm in 16 public designs, and its solid is the same. Then the thread runs as far as the wall.
        need(f.limit || depth <= hi - lo + 1e-6, `the face is only ${Math.round((hi - lo) * 1000) / 1000} mm long`);
        const big = info.d.reduce((m, x) => Math.abs(x) > Math.abs(m) + 1e-9 ? x : m, 0), inner = info.hollow;
        // One that was read from a part starts at the end where its limit is. `reverse` takes the other end.
        // A bore that goes through has no face at its end. `top` says which way that was.
        let first = big > 0; if (f.limit) try { const z = dot(sub(t.faceInfo[this.findFace(b, f.limit)].at, info.o), info.d); first = Math.abs(z - hi) < Math.abs(z - lo); } catch (e) { if (f.limit.top === undefined) throw e; first = big > 0 === f.limit.top; }
        const up = first !== !!f.reverse, one = { id: f.id, b: state.at, o: add(info.o, mul(info.d, up ? hi : lo)), d: mul(info.d, up ? -1 : 1), r: info.r, depth, pitch, inner, left: !!f.left, nominal: Math.round((2 * info.r + (inner ? 1.082532 * pitch : 0)) * 100) / 100 };
        state.threads = [...state.threads, { ...one, depth: Math.min(depth, hi - lo) }]; const flat = t.edges.map((_, k) => k).filter(k => t.sides[k].includes(i)).flatMap(k => t.sides[k]).filter(j => j !== i && t.faceInfo[j].kind === 'plane' && Math.abs(dot(t.faceInfo[j].n, info.d)) > 1 - 1e-9).find(j => Math.abs(dot(sub(t.faceInfo[j].at, one.o), info.d)) < 1e-6);
        note({ thread: one, face: info, limit: flat === undefined ? null : t.faceInfo[flat], names: [b.names[i], flat === undefined ? null : b.names[flat]] });
        return;
      }
      case 'userpattern': {
        const sk = sketchOf(f.sketch), id = (f.features || [])[0]; need(f.features?.length, 'choose the features to repeat'); const from = state.seen[id]; need(from && state.tools[id], 'only features with a sketch of their own can be repeated');
        const points = sk.sketch.entities.filter(e => e.type === 'point' && e.hole).map(e => to3(sk.frame, e.x, e.y)); need(points.length, 'the sketch needs at least one point');
        // The first position of a hole, or the middle of the first tool, is carried to each point, seen along the sketch.
        const a = state.tools[id].anchor || this.props(state.tools[id].tools[0].shape).cog, shifts = points.map(p => { const w = sub(p, a); return sub(w, mul(sk.frame.n, dot(w, sk.frame.n))); }).filter(w => Math.hypot(...w) > 1e-6);
        need(shifts.length, 'every point lies on the original'); note({ shifts, anchor: a });
        this.repeat(f, state, shifts.map(w => { const T = new this.oc.gp_Trsf(); T.SetTranslation(this.vec(w)); return T; }));
        return;
      }
      case 'translate': case 'rotate': case 'symmetry': case 'scaling': {
        const b = body(), T = new this.oc.gp_Trsf();
        if (f.type === 'translate') { const d = [f.dx, f.dy, f.dz].map(x => V(x ?? 0, 'distance')); need(Math.hypot(...d) > 0, 'a distance is needed'); T.SetTranslation(this.vec(d)); note({ shift: d }); }
        if (f.type === 'rotate') { const x = this.axis(f.axis, state), a = V(f.angle, 'angle'); T.SetRotation(new this.oc.gp_Ax1(this.pnt(x.o), this.dir(x.d)), a * Math.PI / 180); note({ axis: x, angle: a }); }
        if (f.type === 'symmetry') { const p = this.plane(f.plane, state); T.SetMirror(this.ax2(p.o, p.n)); note({ plane: p }); }
        if (f.type === 'scaling') { const k = V(f.ratio, 'ratio'); need(k > 0 && k <= 1000, 'the ratio has to be positive'); T.SetScale(this.pnt([0, 0, 0]), k); note({ ratio: k }); }
        const own = n => n.endsWith(`@${f.id}`) ? n.slice(0, -f.id.length - 1) : n, along = x => { const m = this.moved(x, T, f.id); return { ...m, names: m.names.map(own), also: m.also.map(a => a?.map(own)) }; }, m = along(b); if (this.volume(m.shape) < 0) m.shape = m.shape.Reversed(); state.body = m; state.threads = state.threads.map(q => q.b === state.at ? this.carried(q, T) : q);
        // What later features repeat moves along and keeps its names.
        for (const [id, t] of Object.entries(state.tools)) if (t.b === state.at) state.tools[id] = { ...t, bite: undefined, tools: t.tools.map(along), ...(t.from ? { from: along(t.from) } : {}), anchor: t.anchor && this.xyz(this.pnt(t.anchor).Transformed(T)) };
        return;
      }
      default: throw new Error(`unknown feature ${f.type}`);
    }
  }
  // A thread moved along with its feature.
  carried(q, T) {
    const o = this.xyz(this.pnt(q.o).Transformed(T)), e = this.xyz(this.pnt(add(q.o, q.d)).Transformed(T)), k = dist(o, e), turned = T.IsNegative?.();
    return { ...q, o, d: unit(sub(e, o)), r: q.r * k, depth: q.depth * k, pitch: q.pitch * k, left: turned ? !q.left : q.left };
  }
  // Two rounds that meet in one line leave the kernel without a face between them. A few millionths of a millimetre are enough for it.
  // It also hands out solids that lost far more than a rim. `most` is more than any rounding of these edges can take or add.
  // That grows with the sharpness of an edge: r * r * (tan(a / 2) - a / 2), where a is the angle between the normals beside it.
  fitted(body, picked, size, make, why) {
    const t = this.topology(body), v = this.volume(body.shape), normal = (i, k) => { const c = new this.oc.BRepAdaptor_Curve2d(t.edges[k], t.faces[i]), q = c.Value((c.FirstParameter() + c.LastParameter()) / 2), n = new this.oc.gp_Vec(); new this.oc.BRepGProp_Face(t.faces[i], false).Normal(q.X(), q.Y(), new this.oc.gp_Pnt(), n); return n.Magnitude() > 1e-9 ? unit(this.xyz(n)) : null; };
    const most = picked.reduce((sum, k) => { const e = t.edgeInfo[k], [a, b] = t.sides[k].map(i => normal(i, k)); return sum + (e.length + 5 * size) * size * size * Math.max(12, a && b ? 3 * Math.tan(Math.acos(Math.max(-1, Math.min(1, dot(a, b)))) / 2) : 0); }, 0);
    for (const less of this.exact ? [0] : [0, 1e-6, 2e-5, 1e-4, 1e-3]) if (less < 6e-4 * size || less < 5e-5) try { const op = make(less); this.finish(op, why); if (Math.abs(this.volume(op.Shape()) - v) < most && (!this.sound(body) || this.sound({ shape: op.Shape() }))) return op; } catch { /* a little smaller */ }
    throw new Error(why);
  }
  // The normal of a face at the middle of an edge beside it, or null where there is none.
  outward(t, i, k) { const c = new this.oc.BRepAdaptor_Curve2d(t.edges[k], t.faces[i]), q = c.Value((c.FirstParameter() + c.LastParameter()) / 2), n = new this.oc.gp_Vec(); new this.oc.BRepGProp_Face(t.faces[i], false).Normal(q.X(), q.Y(), new this.oc.gp_Pnt(), n); return n.Magnitude() > 1e-9 ? unit(this.xyz(n)) : null; }
  // Where an edge of `body` is now, after other edges were worked on: all pieces of it that lie where it lay, between the same two faces.
  again(body, k, now) {
    const t = this.topology(body), q = this.topology(now), e = t.edgeInfo[k], mine = this.edgeNames(body, k).join('|'), inside = x => { const s = dot(sub(x.at, e.p1), e.d); return s > 0 && s < e.length && Math.hypot(...cross(sub(x.at, e.p1), e.d)) < 1e-4; };
    const on = x => e.kind === 'line' ? x.kind === 'line' && inside(x) : x.kind === e.kind && (e.kind === 'circle' ? dist(x.c, e.c) < 1e-4 && Math.abs(x.r - e.r) < 1e-4 : dist(x.at, e.at) < 1e-3);
    return now === body ? [k] : q.edges.map((_, i) => i).filter(i => this.edgeNames(now, i).join('|') === mine && on(q.edgeInfo[i]));
  }
  // The rim of a flat face on a round wall, all the way round: its chamfer or round is a ring that is taken away, or added in a hollow. The modeller gives
  // up where such a rim runs into a bore beside it. `a` lies on the flat face, `b` on the wall. Null for any other edge.
  rim(body, k, a, b, round, id) {
    const t = this.topology(body), e = t.edgeInfo[k], [p, w] = ['plane', 'cylinder'].map(q => t.sides[k].find(i => t.faceInfo[i].kind === q)); if (!e.full || p === undefined || w === undefined) return null;
    const n = t.faceInfo[p].n, x = this.seam(n) || unit(cross(n, Math.abs(n[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0])), on = (i, q) => this.gap(new this.oc.BRepBuilderAPI_MakeVertex(this.pnt(q)).Vertex(), t.faces[i]) < 1e-6, at = (r, z) => add(add(e.c, mul(x, r)), mul(n, z)), turned = (r, z, u) => { const y = cross(n, x), g = add(mul(x, Math.cos(u)), mul(y, Math.sin(u))); return add(add(e.c, mul(g, r)), mul(n, z)); };
    const around = [0.3, 1.7, 2.9, 4.1, 5.3], some = (i, r, z) => around.some(u => on(i, turned(r, z, u))), far = Math.min(a, b) * 1e-2, inward = some(p, e.r - far, 0), down = some(w, e.r, -far); if (inward === some(p, e.r + far, 0) || down === some(w, e.r, far)) return null;
    // Down the wall from a flat face that ends there: an edge that stands out. Up the wall from a flat face that begins there: a hollow.
    const flat = e.r + (inward ? -a : a), deep = down ? -b : b; if (!(flat > 0)) return null; const P = [at(flat, 0), at(e.r, 0), at(e.r, deep)], m = new this.oc.BRepBuilderAPI_MakeWire();
    const line = (u, v) => m.Add(new this.oc.BRepBuilderAPI_MakeEdge(this.pnt(u), this.pnt(v)).Edge()); line(P[0], P[1]); line(P[1], P[2]);
    if (round) { const c = at(flat, deep), g = unit(sub(P[1], c)); m.Add(new this.oc.BRepBuilderAPI_MakeEdge(new this.oc.GC_MakeArcOfCircle(this.pnt(P[2]), this.pnt(add(c, mul(g, a))), this.pnt(P[0])).Value()).Edge()); } else line(P[2], P[0]);
    const s = new this.oc.BRepPrimAPI_MakeRevol(new this.oc.BRepBuilderAPI_MakeFace(m.Wire(), true).Face(), new this.oc.gp_Ax1(this.pnt(e.c), this.dir(n)), false).Shape(), tool = { shape: this.volume(s) < 0 ? s.Reversed() : s, names: this.faces(s).map(() => `${id}:(${this.edgeNames(body, k).join('|')})`), also: [] };
    const made = this.boolean(down ? 'Cut' : 'Fuse', body, [tool], id); return this.sound(made) && [p, w].every(i => made.names.includes(body.names[i])) ? made : null;
  }
  // All edges at once, as far as the modeller can. If not, edges that do not touch each other go one group after the other, which is the same solid: in a
  // public part it found -1,574 mm³ for four small feet at once and the stored 3.35 for each by itself. In a group that still fails the hollow edges go
  // first and then the others. Where both kinds meet in a corner CATIA has a way of its own, and the stored solid has to say whether ours is right.
  parted(...all) {
    // With the exact size first, also edge by edge. A size that is less by a hair leaves a face as narrow as that hair where two rounds meet, and what comes after fails on it (design 342).
    this.exact = true; try { return this.parts(...all); } catch { /* then with less */ } finally { this.exact = false; }
    return this.parts(...all);
  }
  // Whether an edge lies in a hollow (1) or stands out (-1), by where its faces lead from it. 0 where they go on smoothly.
  bend(body, k) {
    const t = this.topology(body), e = t.edgeInfo[k], [i, j] = t.sides[k]; if (j === undefined) return 0; const [p, q] = [i, j].map(f => this.outward(t, f, k)); if (!p || !q) return 0;
    const c = new this.oc.BRepAdaptor_Curve(t.edges[k]), o = new this.oc.gp_Pnt(), d = new this.oc.gp_Vec(); c.D1((c.FirstParameter() + c.LastParameter()) / 2, o, d); const way = unit(cross(p, [d.X(), d.Y(), d.Z()])), far = Math.min(1e-2, e.length * 1e-2), on = w => this.gap(new this.oc.BRepBuilderAPI_MakeVertex(this.pnt(add(e.at, mul(w, far)))).Vertex(), t.faces[i]), into = on(way) < on(mul(way, -1)) ? way : mul(way, -1), v = dot(into, q); return Math.abs(v) < 1e-6 ? 0 : v > 0 ? 1 : -1;
  }
  // The section of a round or chamfer at a place `o` of an edge that runs along d, as the corners of its outline: o, a place on the first face, one on the
  // second, and the middle of the arc between both. At an edge that stands out it lies in the material, in a hollow beside it. Flat traces only.
  section(o, d, n, m, bend, a, b, round) {
    const leg = (q, other) => { const w = unit(cross(q, d)); return dot(w, other) * bend > 0 ? w : mul(w, -1); }, u = leg(n, m), v = leg(m, n), w = Math.acos(Math.max(-1, Math.min(1, dot(n, m)))), far = round ? a * Math.tan(w / 2) : 0, A = add(o, mul(u, round ? far : a)), B = add(o, mul(v, round ? far : b));
    if (!round) return { P: [o, A, B], area: a * b * Math.sin(w) / 2, heavy: mul(add(mul(u, a), mul(v, b)), 1 / 3) };
    const c = add(A, mul(n, bend * a)), g = unit(sub(o, c)), half = w / 2, kite = a * a * Math.tan(half), fan = a * a * half, gap = a / Math.cos(half), area = kite - fan;
    // The middle of weight: that of the kite between o, both places and the centre, less that of the fan about the centre.
    const kiteAt = gap * (1 + Math.cos(half) ** 2) / 3, fanAt = 2 * a * Math.sin(half) / (3 * half), at = (kite * kiteAt - fan * fanAt) / area; return { P: [o, A, B], mid: add(c, mul(g, a)), area, heavy: sub(add(c, mul(g, at)), o) };
  }
  // The faces beside an edge where a section can be drawn: two flat ones at a straight edge, or a flat one and a round wall about the same axis at an arc.
  plainEdge(body, k) {
    const t = this.topology(body), e = t.edgeInfo[k], [i, j] = t.sides[k], bend = j === undefined ? 0 : this.bend(body, k); if (!bend) return null; const f = [i, j].map(q => t.faceInfo[q]);
    if (e.kind === 'line') return f.every(q => q.kind === 'plane') ? { e, bend, faces: [i, j] } : null;
    if (e.kind !== 'circle') return null; const q = f.findIndex(x => x.kind === 'plane' && Math.abs(Math.abs(dot(x.n, e.d)) - 1) < 1e-9); return q >= 0 && f[1 - q].kind === 'cylinder' ? { e, bend, faces: q ? [j, i] : [i, j] } : null;
  }
  // `a` and `b` are the two legs on the first and the second of these faces, or `a` is a function that gives them for an edge.
  sectionAt(body, k, q, o, a, b, round) { if (typeof a === 'function') [a, b] = a(k, q); const t = this.topology(body), [i, j] = q.faces, n = t.faceInfo[i].n, r = q.e.kind === 'circle' ? unit(sub(o, q.e.c)) : null, m = r ? mul(r, t.faceInfo[j].hollow ? -1 : 1) : t.faceInfo[j].n; return this.section(o, r ? unit(cross(q.e.d, r)) : q.e.d, n, m, q.bend, a, b, round); }
  // What a round or chamfer takes (less than nothing) or adds by the lengths of its edges, and how far the corners between them can change that. NaN where a section is not plain.
  worth(body, picked, a, b, round) {
    let sum = 0, play = 0; for (const k of picked) { const q = this.plainEdge(body, k); if (!q) return { sum: NaN, play }; const { area, heavy } = this.sectionAt(body, k, q, q.e.at, a, b, round), part = area * q.e.length * (q.e.kind === 'circle' ? 1 + dot(heavy, unit(sub(q.e.at, q.e.c))) / q.e.r : 1); sum += q.bend * part; play += .02 * part + (q.e.full ? 0 : 1.2 * area * Math.sqrt(2 * area)); }
    return { sum, play };
  }
  // The edges that go on smoothly from the picked ones belong to them.
  chained(body, picked) {
    const t = this.topology(body), near = (p, q) => dist(p, q) < 1e-5, out = [...picked], ways = new Map(), tips = k => { if (!ways.has(k)) { const e = t.edgeInfo[k]; if (e.full) ways.set(k, []); else { const c = new this.oc.BRepAdaptor_Curve(t.edges[k]), at = (x, s) => { const p = new this.oc.gp_Pnt(), d = new this.oc.gp_Vec(); c.D1(x, p, d); return { p: this.xyz(p), d: unit([d.X(), d.Y(), d.Z()].map(y => s * y)) }; }; ways.set(k, [at(c.FirstParameter(), -1), at(c.LastParameter(), 1)]); } } return ways.get(k); };
    // From each end to the edge that leaves it the same way and lies between faces that go on as smoothly.
    for (let i = 0; i < out.length; i++) for (const a of tips(out[i])) for (let k = 0; k < t.edges.length; k++) { if (out.includes(k) || t.sides[k].length < 2) continue; if (tips(k).some(b => near(a.p, b.p) && dot(a.d, b.d) < -1 + 1e-7) && t.sides[k].some(f => t.sides[out[i]].includes(f)) && this.bend(body, k) === this.bend(body, out[i])) out.push(k); }
    return out;
  }
  // Rounds and chamfers made by hand: the section goes along each edge, and where the edge ends it runs on as far as the face there, carried on. So CATIA ends
  // them (Corpus, designs 277 and 183, both to the last digit it stores). null where an edge is not plain, or where three rounds meet in a corner.
  drawnAlong(body, picked, a, b, round, id) {
    picked = this.chained(body, picked); const t = this.topology(body), near = (p, q) => dist(p, q) < 1e-5, far = this.reach(this.box(body.shape)), size = typeof a === 'function' ? Math.max(...picked.flatMap(k => { const q = this.plainEdge(body, k); return q ? a(k, q) : [0]; })) : Math.max(a, b), cuts = [], adds = [], on = [], plain = new Map(picked.map(k => [k, this.plainEdge(body, k)])); if ([...plain.values()].includes(null)) return null;
    const way = (k, p) => { const { e } = plain.get(k); return e.kind === 'line' ? e.d : unit(cross(e.d, sub(p, e.c))); }, tips = k => t.edgeInfo[k].full ? [] : [t.edgeInfo[k].p1, t.edgeInfo[k].p2], name = k => `${id}:(${this.edgeNames(body, k).join('|')})`;
    const face = ({ P, mid }) => { const W = new this.oc.BRepBuilderAPI_MakeWire(), line = (p, q) => W.Add(new this.oc.BRepBuilderAPI_MakeEdge(this.pnt(p), this.pnt(q)).Edge()); line(P[0], P[1]); if (mid) W.Add(new this.oc.BRepBuilderAPI_MakeEdge(new this.oc.GC_MakeArcOfCircle(this.pnt(P[1]), this.pnt(mid), this.pnt(P[2])).Value()).Edge()); else line(P[1], P[2]); line(P[2], P[0]); return new this.oc.BRepBuilderAPI_MakeFace(W.Wire(), true).Face(); };
    const named = (shape, k) => { const s = this.volume(shape) < 0 ? shape.Reversed() : shape; return { shape: s, names: this.faces(s).map(() => name(k)) }; };
    for (const k of picked) {
      const q = plain.get(k), { e, bend } = q, to = bend < 0 ? cuts : adds, at = p => face(this.sectionAt(body, k, q, p, a, b, round)), turned = (p, angle) => new this.oc.BRepPrimAPI_MakeRevol(at(p), new this.oc.gp_Ax1(this.pnt(e.c), this.dir(mul(e.d, Math.sign(angle) || 1))), Math.abs(angle), false).Shape();
      // Both legs have to end on their faces, or behind a wall that ends the edge. Else the size is too large.
      const walls = [...new Set(t.sides.flatMap((r, j) => tips(k).some(p => tips(j).some(x => near(p, x))) ? r : []))].filter(i => !q.faces.includes(i)).map(i => t.faceInfo[i]).filter(g => g.kind === 'plane'), behind = p => walls.some(g => dot(sub(p, g.at), g.n) * dot(sub(e.at, g.at), g.n) < 0);
      const mid = this.sectionAt(body, k, q, e.at, a, b, round); if (![0, 1].every(i => { if (behind(mid.P[i + 1])) return true; const p = new this.oc.BRepBuilderAPI_MakeVertex(this.pnt(mid.P[i + 1])).Vertex(); return [t.faces[q.faces[i]], ...t.faces].some(f => this.gap(p, f) < 1e-5); })) return null;
      if (e.full) { to.push(named(new this.oc.BRepPrimAPI_MakeRevol(at(e.p1), new this.oc.gp_Ax1(this.pnt(e.c), this.dir(e.d)), false).Shape(), k)); continue; }
      // From the first end to the second, through the middle.
      let span = null; if (e.kind === 'circle') { const g = unit(sub(e.p1, e.c)), x = Math.atan2(dot(cross(g, sub(e.at, e.c)), e.d), dot(g, sub(e.at, e.c))); span = Math.sign(x) * e.length / e.r; }
      to.push(named(e.kind === 'line' ? new this.oc.BRepPrimAPI_MakePrism(at(e.p1), this.vec(sub(e.p2, e.p1)), false, true).Shape() : turned(e.p1, span), k));
      for (const [n, p] of tips(k).entries()) {
        if (picked.some(j => j !== k && tips(j).some(r => near(p, r)) && Math.abs(Math.abs(dot(way(k, p), way(j, p))) - 1) < 1e-6)) continue;
        if (round && new Set(picked.filter(j => tips(j).some(r => near(p, r)))).size > 2) return null;
        // What lies beyond the end, as far as every other face there allows, and only what hangs together with the section at the end.
        const out = mul(way(k, p), Math.sign(dot(way(k, p), sub(p, e.at))) || 1), ends = [...new Set(t.sides.flatMap((r, j) => tips(j).some(x => near(p, x)) ? r : []))].filter(i => !q.faces.includes(i) && !picked.some(j => j !== k && tips(j).some(x => near(p, x)) && t.sides[j].includes(i)));
        const free = () => named(e.kind === 'line' ? new this.oc.BRepPrimAPI_MakePrism(at(p), this.vec(mul(out, 3 * size)), false, true).Shape() : turned(p, (n ? 1 : -1) * Math.sign(span) * Math.min(3 * size / e.r, 1)), k);
        // Two that meet in a corner run on until they cut: what lies within both belongs to it. At a corner that stands out nothing of the part is there.
        const beyond = free(); for (const o of on) if (near(o.p, p) && o.to === to) { const both = this.met('Common', beyond, o.tool, id); if (both) to.push(...this.pieces(both)); } on.push({ p, to, tool: beyond });
        const flush = ends.every(i => t.faceInfo[i].kind === 'plane' && Math.abs(Math.abs(dot(t.faceInfo[i].n, out)) - 1) < 1e-9); if (flush) continue;
        let more = beyond, cutBack = null;
        for (const i of ends) {
          const g = t.faceInfo[i]; let keep; if (g.kind === 'plane') { const side = dot(sub(e.at, g.at), g.n); if (Math.abs(side) < 1e-6) continue; keep = { shape: this.beyond(g.at, mul(g.n, Math.sign(side)), far), names: [] }; keep.names = this.faces(keep.shape).map(() => `${id}:end`); more = more && this.met('Common', more, keep, id); cutBack = [...(cutBack || []), ['Common', keep]]; }
          else return null;
        }
        // The face at the end can also lean over the edge. Then the piece over the edge itself is cut there as well.
        for (const [kind, keep] of cutBack || []) { const own = to.at(-1).own === false ? null : to.findLast(x => x.names[0] === name(k)); const less = own && this.met(kind, own, keep, id); if (less && this.bulk(less, true) < this.bulk(own, true) * (1 - 1e-9)) to[to.indexOf(own)] = less; }
        if (more) for (const piece of this.pieces(more)) if (this.topology(piece).faceInfo.some(g => g.kind === 'plane' && Math.abs(Math.abs(dot(g.n, out)) - 1) < 1e-7 && Math.abs(dot(sub(g.at, p), out)) < 1e-6 && g.area > 1e-9)) to.push(piece);
      }
    }
    if (cuts.length && adds.length) return null;
    // Two that do not touch may not run into each other.
    const all = [...cuts, ...adds], rows = picked.map(k => ({ k, own: all.filter(x => x.names[0] === name(k)) })); for (const [i, r] of rows.entries()) for (const o of rows.slice(i + 1)) if (!tips(r.k).some(p => tips(o.k).some(x => near(p, x)))) for (const x of r.own) for (const y of o.own) { const [[p, q], [u, v]] = [x, y].map(z => this.box(z.shape)); if (p.every((c, n) => c < v[n] - 1e-6 && u[n] < q[n] - 1e-6)) { const both = this.met('Common', x, y, id); if (both && this.bulk(both, true) > 1e-7) return null; } }
    const made = this.boolean(cuts.length ? 'Cut' : 'Fuse', body, cuts.length ? cuts : adds, id); return this.sound(made) ? made : null;
  }
  // The modeller first. Where it gives up, or takes far more or less than the lengths of the edges say, the same by hand. It filled a wedge in one public part
  // and took an eighth too much in another, and said nothing.
  weighedUp(body, picked, make, a, b, round, id, doubt) {
    let made = null, why = null; try { made = make(); } catch (e) { why = e; } const all = this.chained(body, picked), w = this.worth(body, all, a, b, round), fair = m => Math.abs(this.bulk(m, true) - this.bulk(body, true) - w.sum) <= w.play; if (made && (Number.isNaN(w.sum) || fair(made))) return made;
    let own = null; if (!Number.isNaN(w.sum)) try { own = this.drawnAlong(body, picked, a, b, round, id); } catch { /* the modeller's stands */ } if (own && fair(own)) return own; if (!made) throw why;
    // Rounds at outer edges alone never add anything, and those in hollows never take.
    const by = this.bulk(made, true) - this.bulk(body, true), ways = new Set(all.map(k => this.bend(body, k))); if (ways.size === 1 && by * [...ways][0] < -1e-6) throw new Error(round ? 'the radius does not fit on these edges' : 'the chamfer does not fit on these edges'); doubt(); return made;
  }
  // A cut or what two solids share, null where nothing is left.
  met(kind, one, two, id) { try { return this.combined(kind, one, [two], id); } catch { return null; } }
  // Two hollow rounds that end beside each other, each at a wall the other one lies on. CATIA carries both on until they cut, and the modeller stops at the wall
  // (Corpus, design 269). What lies within both is added.
  runOn(body, picked, made, r, id) {
    const t = this.topology(body), rows = picked.filter(k => { const q = t.sides[k]; return t.edgeInfo[k].kind === 'line' && q.length === 2 && q.every(i => t.faceInfo[i].kind === 'plane') && Math.abs(dot(t.faceInfo[q[0]].n, t.faceInfo[q[1]].n)) < 1e-9; }), more = [], on = (i, p) => Math.abs(dot(sub(p, t.faceInfo[i].at), t.faceInfo[i].n)) < 1e-6; if (rows.length < 2) return made;
    const strip = k => { const { p1, p2, at } = t.edgeInfo[k], [n, m] = t.sides[k].map(i => t.faceInfo[i].n), d = unit(sub(p2, p1)), o = sub(p1, mul(d, 2 * r)), w = new this.oc.BRepBuilderAPI_MakeWire(), P = [o, add(o, mul(n, r)), add(o, mul(m, r))], line = (u, v) => w.Add(new this.oc.BRepBuilderAPI_MakeEdge(this.pnt(u), this.pnt(v)).Edge()), mid = add(o, mul(add(n, m), r * (1 - Math.SQRT1_2))); void at;
      line(P[0], P[1]); w.Add(new this.oc.BRepBuilderAPI_MakeEdge(new this.oc.GC_MakeArcOfCircle(this.pnt(P[1]), this.pnt(mid), this.pnt(P[2])).Value()).Edge()); line(P[2], P[0]); const s = new this.oc.BRepPrimAPI_MakePrism(new this.oc.BRepBuilderAPI_MakeFace(w.Wire(), true).Face(), this.vec(mul(d, dist(p1, p2) + 4 * r)), false, true).Shape(), shape = this.volume(s) < 0 ? s.Reversed() : s; return { shape, names: this.faces(shape).map(() => `${id}:(${this.edgeNames(body, k).join('|')})`) }; };
    try {
      rows.forEach((h, i) => rows.slice(i + 1).forEach(k => { const [e, g] = [h, k].map(x => t.edgeInfo[x]); if (Math.abs(dot(e.d, g.d)) > 1e-9) return;
        for (const p of [e.p1, e.p2]) for (const q of [g.p1, g.p2]) { const w = dist(p, q); if (w > 1e-5 && w < r && t.sides[k].some(j => on(j, p)) && t.sides[h].some(j => on(j, q)) && this.bend(body, h) === 1 && this.bend(body, k) === 1) more.push([h, k]); } }));
      if (!more.length) return made; const tools = more.flatMap(([h, k]) => this.pieces(this.combined('Cut', this.combined('Common', strip(h), [strip(k)], id), [made], id))).filter(p => this.bulk(p, true) > 1e-9); if (!tools.length) return made;
      const both = this.boolean('Fuse', made, tools, id); return this.sound(both) && this.explore(both.shape, 'SOLID').length === 1 ? both : made;
    } catch { return made; }
  }
  // A hollow edge and one that stands out meet at a face that goes on past both. CATIA makes the outer one first. The hollow round then runs on around it, a piece
  // of a torus about the axis of the outer one, as far as that face carried on (Corpus, design 269). The modeller puts a patch of its own there.
  // `form`: the two legs and whether it is a round. null where no such corner is among the edges, or something does not fit.
  corners(body, picked, step, form, id) {
    if (!form || picked.length < 2) return null; const t = this.topology(body), P = k => t.edgeInfo[k].full ? [] : [t.edgeInfo[k].p1, t.edgeInfo[k].p2], near = (a, b) => dist(a, b) < 1e-5, flat = i => t.faceInfo[i].kind === 'plane', hits = [];
    const lines = picked.filter(k => t.edgeInfo[k].kind === 'line'); if (lines.length < 2) return null; const kind = new Map(), of = k => kind.get(k) ?? kind.set(k, this.bend(body, k)).get(k);
    for (const h of lines) for (const c of lines) { if (h === c) continue; const at = P(h).find(p => P(c).some(q => near(p, q))), one = at && t.sides[h].find(i => t.sides[c].includes(i)); if (one === undefined || !at || of(h) !== 1 || of(c) !== -1) continue;
      const floor = t.sides[h].find(i => i !== one), end = t.sides[c].find(i => i !== one), up = mul(unit(sub(add(...P(c)), mul(at, 2))), 1); if (!flat(one) || !flat(floor) || Math.abs(dot(t.faceInfo[floor].n, up) - 1) > 1e-9) return null; hits.push({ h, c, at, one, floor, end, up }); }
    if (!hits.length) return null;
    const hollow = picked.filter(k => of(k) === 1), outer = picked.filter(k => !hollow.includes(k)), ends = new Map(); if (outer.some(k => of(k) === 0)) return null;
    const own = list => { try { return this.parts(body, list, (u, all) => step(u, all)); } catch (e) { const r = this.drawnAlong(body, list, form.a, form.b, form.round, id); if (!r) throw e; return r; } }, first = own(outer), added = own(hollow), far = this.reach(this.box(body.shape)), q = this.topology(first), half = (p, n) => { const shape = this.beyond(p, n, far); return { shape, names: this.faces(shape).map(() => 'corner') }; };
    let strips = this.combined('Cut', added, [body], 'corner'); const more = [];
    for (const { h, c, at, one, floor, end, up } of hits) {
      const n = t.faceInfo[one].n, name = this.edgeNames(body, c), round = q.faceInfo.find((f, i) => first.names[i]?.startsWith(`${id}:`) && name.every(x => first.names[i].includes(x)) && (!form.round || f.kind === 'cylinder' && Math.abs(Math.abs(dot(f.d, up)) - 1) < 1e-9)); if (!form.round || !round) return null;
      const o = add(round.o, mul(up, dot(sub(at, round.o), up))), R = round.r, foot = add(o, mul(n, R)), out = unit(sub(at, foot)); if (Math.abs(dot(sub(at, foot), n)) > 1e-6 || !(dist(at, foot) > 1e-6)) return null;
      strips = this.combined('Cut', strips, [half(foot, out)], 'corner'); ends.set(h, 1);
      // The section of the hollow round beside the foot, turned about the axis of the outer one as far as the face at its end leans.
      const [a, b] = [form.a, form.b], p = [foot, add(foot, mul(n, a)), add(foot, mul(up, b))], m = new this.oc.BRepBuilderAPI_MakeWire(), line = (u, v) => m.Add(new this.oc.BRepBuilderAPI_MakeEdge(this.pnt(u), this.pnt(v)).Edge()), mid = sub(add(foot, mul(add(n, up), a)), mul(add(n, up), a * Math.SQRT1_2));
      line(p[0], p[1]); m.Add(new this.oc.BRepBuilderAPI_MakeEdge(new this.oc.GC_MakeArcOfCircle(this.pnt(p[1]), this.pnt(mid), this.pnt(p[2])).Value()).Edge()); line(p[2], p[0]);
      const to = this.outward(t, end, c), axis = cross(n, out), turn = Math.acos(Math.max(-1, Math.min(1, dot(n, to)))), s = new this.oc.BRepPrimAPI_MakeRevol(new this.oc.BRepBuilderAPI_MakeFace(m.Wire(), true).Face(), new this.oc.gp_Ax1(this.pnt(o), this.dir(axis)), turn, false).Shape();
      let piece = { shape: this.volume(s) < 0 ? s.Reversed() : s, names: [] }; piece.names = this.faces(piece.shape).map(() => `${id}:(${this.edgeNames(body, h).join('|')})`);
      if (flat(end)) piece = this.combined('Cut', piece, [half(t.faceInfo[end].at, t.faceInfo[end].n)], 'corner'); else { const f = t.faceInfo[end]; if (f.kind !== 'cylinder' || f.hollow) return null; const k = new this.oc.BRepPrimAPI_MakeCylinder(new this.oc.gp_Ax2(this.pnt(sub(f.o, mul(f.d, far))), this.dir(f.d)), f.r, 2 * far).Shape(); piece = this.combined('Common', piece, [{ shape: k, names: this.faces(k).map(() => 'corner') }], 'corner'); }
      more.push(piece);
    }
    const made = this.boolean('Fuse', first, [...this.pieces(strips), ...more], id); return this.sound(made) && this.explore(made.shape, 'SOLID').length === 1 ? made : null;
  }
  parts(body, picked, cut, mixed = () => {}, ring = null, form = null, id = '') {
    const t = this.topology(body), step = (now, ks) => { const all = ks.flatMap(k => this.again(body, k, now).map(e => [k, e])); if (!all.length) throw new Error('an edge is gone'); return cut(now, all); }; let why;
    if (form) { let own = null; try { own = this.corners(body, picked, cut, form, id); } catch { /* as the modeller does it */ } if (own) return own; }
    try { return step(body, picked); } catch (e) { why = e; }
    const shelf = (from, g, fails) => this.shelf(body, from, g, fails, u => step(u, g));
    if (picked.length < 2) { const r = ring?.(picked[0]) || shelf(body, picked, () => true); if (r) return r; throw why; }
    // A round runs on over the edges that go on smoothly. So an edge stands for its whole chain, and what lies in the chain of another one comes with it.
    const near = (p, q) => dist(p, q) < 1e-4, ix = this.index(t.edges), chains = new Map(picked.map(k => { const all = [k]; try { const op = new this.oc.BRepFilletAPI_MakeFillet(body.shape, this.oc.ChFi3d_FilletShape.ChFi3d_Rational); op.Add(1e-3, t.edges[k]); for (let c = 1; c <= op.NbContours(); c++) for (let n = 1; n <= op.NbEdges(c); n++) { const e = ix.of(op.Edge(c, n)); if (e >= 0) all.push(e); } } catch { /* alone */ } return [k, all]; })); ix.free();
    const ends = k => chains.get(k).filter(e => !t.edgeInfo[e].full).flatMap(e => [t.edgeInfo[e].p1, t.edgeInfo[e].p2]), touch = (a, b) => ends(a).some(p => ends(b).some(q => near(p, q))), groups = []; picked = picked.filter((k, i) => !picked.slice(0, i).some(j => chains.get(j).includes(k)));
    for (const k of picked) { const hit = groups.filter(g => g.some(j => touch(j, k))); for (const g of hit) groups.splice(groups.indexOf(g), 1); groups.push([...hit.flat(), k]); }
    const v = this.bulk(body), grows = k => { try { return this.bulk(step(body, [k])) > v; } catch { return null; } };
    const one = (from, g) => {
      try { return step(from, g); } catch (e) { if (g.length < 2) { const r = ring && from === body && ring(g[0]) || shelf(from, g, () => true); if (r) return r; throw e; } }
      const split = shelf(from, g, k => grows(k) === null); if (split) return split; if (this.exact) throw why;
      const hollow = g.filter(k => grows(k)), rest = g.filter(k => !hollow.includes(k)); mixed();
      if (hollow.length && rest.length) try { return step(step(from, hollow), rest); } catch { /* one by one */ }
      return g.reduce((u, k) => step(u, [k]), from);
    };
    try {
      // Each group is made on the part as it was and then joined with the others. What one adds or takes the others do not touch, so it counts in full.
      return groups.reduce((now, g) => {
        if (now === body) return one(body, g); const m = one(body, g);
        // A face that each of them leaves has to be there after both: else two rounds run into each other, and the radius is too large. It may be gone where they use it up to nothing.
        const size = (b, n) => this.topology(b).faceInfo.reduce((sum, q, i) => b.names[i] === n ? sum + q.area : sum, 0), spent = n => Math.abs(size(m, n) + size(now, n) - size(body, n)) < 1e-6 * size(body, n);
        const by = this.bulk(m, true) - this.bulk(body, true), left = now.names.filter(n => m.names.includes(n)), full = u => Math.abs(this.bulk(u, true) - this.bulk(now, true) - by) < 1e-7 * v + 1e-5 * Math.abs(by) && left.every(n => u.names.includes(n) || u.also?.some(a => a?.includes(n)) || spent(n));
        // Where all of them add or all of them take away the two solids are joined as they are. Else what this one changed is added or taken by itself.
        for (const join of [() => this.boolean(by > 0 ? 'Fuse' : 'Common', now, [m], 'joined'), () => by > 0 ? this.boolean('Fuse', now, [this.combined('Cut', m, [body], 'piece')], 'joined') : this.boolean('Cut', now, [this.combined('Cut', body, [m], 'piece')], 'joined')]) try { const both = join(); if (full(both)) return both; } catch { /* another way */ }
        const on = one(now, g); if (!full(on)) throw why; return on;
      }, body);
    } catch { throw why; }
  }
  // A straight edge can end at a step that is narrower than the radius, and the modeller finds no end for the round there (designs 269 and 752). Where the
  // face it ends at stands square to it, the round ends in that plane. So the part is divided there, the edges are made on their side, and both are joined.
  shelf(body, from, g, fails, make) {
    const t = this.topology(body), near = (p, q) => dist(p, q) < 1e-6, tips = k => t.edgeInfo[k].full ? [] : [t.edgeInfo[k].p1, t.edgeInfo[k].p2], cuts = [];
    try {
      for (const k of g) { const e = t.edgeInfo[k]; if (e.kind !== 'line' || !fails(k)) continue; const d = unit(sub(e.p2, e.p1));
        for (const [p, n] of [[e.p1, mul(d, -1)], [e.p2, d]]) {
          if (g.some(j => j !== k && tips(j).some(q => near(p, q)))) continue;
          const square = t.faceInfo.some((q, i) => q.kind === 'plane' && Math.abs(Math.abs(dot(q.n, d)) - 1) < 1e-9 && Math.abs(dot(sub(q.at, p), d)) < 1e-6 && t.sides.some((s, j) => s.includes(i) && tips(j).some(r => near(p, r))));
          if (square && g.every(j => [...tips(j), t.edgeInfo[j].at].every(q => dot(sub(q, p), n) < 1e-6))) cuts.push([p, n]);
        } }
      if (!cuts.length) return null;
      const far = this.reach(this.box(from.shape)), half = ([p, n]) => { const shape = this.beyond(p, n, far); return { shape, names: this.faces(shape).map(() => 'shelf') }; };
      const own = cuts.reduce((u, c) => this.combined('Cut', u, [half(c)], 'shelf'), from), rest = this.combined('Cut', from, [own], 'shelf'), made = make(own), by = this.bulk(made, true) - this.bulk(own, true), both = this.boolean('Fuse', rest, [made], 'joined');
      return this.sound(both) && Math.abs(this.bulk(both, true) - this.bulk(from, true) - by) < 1e-7 * this.bulk(from) + 1e-5 * Math.abs(by) && !both.names.some(n => n?.includes('shelf')) ? both : null;
    } catch { return null; }
  }
  // Where three chamfers meet, CATIA's run on into a point. All at once the modeller puts a small flat face there, which takes more. One edge after
  // the other gives the point (Corpus, 2 January 2027). `one` cuts a single edge: the body, the edge as it was, and where it is now.
  pointed(body, picked, made, one) {
    const t = this.topology(body), ends = new Map(); for (const k of picked) for (const p of [t.edgeInfo[k].p1, t.edgeInfo[k].p2]) { const c = p.map(x => Math.round(x * 1e4)).join(); ends.set(c, (ends.get(c) || 0) + 1); } if (![...ends.values()].some(n => n > 2)) return made;
    try {
      let now = body;
      for (const k of picked) { const found = this.again(body, k, now); if (found.length !== 1) return made; now = one(now, k, found[0]); }
      return this.sound(now) && this.bulk(now) > this.bulk(made) ? now : made;
    } catch { return made; }
  }
  finish(op, why) { try { op.Build(); } catch { throw new Error(why); } if (!op.IsDone()) throw new Error(why); }
  dressed(op, b, picked, id) {
    const shape = op.Shape(), t = this.topology(b), faces = this.faces(shape), ix = this.index(faces), names = new Array(faces.length).fill(null), also = [];
    if (!this.explore(shape, 'SOLID').length || !(this.volume(shape) > 0)) throw new Error('the result is not a solid');
    for (const { shape: f, name, more = [] } of this.sources(b)) {
      const now = this.items(op.Modified(f));
      for (const k of now.length ? now : op.IsDeleted(f) ? [] : [f]) { const i = ix.of(k); if (i >= 0) this.join(names, also, i, name, more); }
    }
    t.edges.forEach((e, k) => { for (const g of this.items(op.Generated(e))) { const i = ix.of(g); if (i >= 0 && !names[i]) this.join(names, also, i, `${id}:(${this.edgeNames(b, k).join('|')})`, this.between(b, k).map(n => `${id}:(${n})`)); } });
    let n = 0;
    for (let i = 0; i < names.length; i++) names[i] ??= `${id}:${++n}`;
    ix.free();
    return { shape, names, also };
  }
  // What a cut took from the part when it was made. CATIA keeps the tool cut down to that, and a pattern repeats it: `DesignIntent` 0, in 267
  // public designs. With 1, in 43, it cuts with the whole tool at each place (Corpus, formats/h196.md). Five designs tell the two apart.
  bitten(t, id) {
    if (!t.from) return t.tools;
    return t.bite ??= t.tools.flatMap(tool => { let piece; try { piece = this.combined('Common', tool, [t.from], `${id}:bite`); } catch { return []; } return Math.abs(this.bulk(piece) - this.bulk(tool)) < 1e-7 * (1 + this.bulk(tool)) ? [tool] : [piece]; });
  }
  // A pattern of a pattern repeats what the first one began with too: seven holes and not six in a public part (Corpus, 2 January 2027). A list that names
  // both is taken as it is.
  spread(ids, state) { const all = ids.flatMap(id => [...(state.tools[id]?.seeds || []).filter(q => !ids.includes(q)), id]); return [...new Set(all)]; }
  repeat(f, state, transforms) {
    const ids = this.spread(f.features || [], state);
    if (!ids.length) {
      const all = transforms.map((T, i) => this.moved(state.body, T, `${f.id}.${i + 1}`));
      state.body = this.boolean('Fuse', state.body, all, f.id);
      return;
    }
    const made = { tools: [], sign: 0, b: state.at, seeds: ids }, steps = [], copied = [];
    // All features at one place, then the next place, as CATIA does it. What goes the same way in a row is one step.
    transforms.forEach((T, i) => ids.forEach(id => {
      const t = state.tools[id], worn = state.worn?.[id];
      if (worn) { steps.push({ worn, T }); return; }
      if (!t) throw new Error('only features with a sketch of their own can be repeated');
      const copies = (f.specs || f.type === 'mirror' ? t.tools : this.bitten(t, id)).map(b => this.moved(b, T, `${f.id}.${i + 1}`)), last = steps[steps.length - 1];
      if (last?.sign === t.sign) last.copies.push(...copies); else steps.push({ sign: t.sign, copies: [...copies] });
      made.tools.push(...copies); made.sign = t.sign; copied.push({ id, place: i, sign: t.sign, tools: copies });
    }));
    state.copied = { ...state.copied, [f.id]: copied };
    const threads = transforms.flatMap(T => state.threads.filter(q => ids.includes(q.id)).map(q => ({ ...this.carried(q, T), id: f.id })));
    for (const q of steps) state.body = q.worn ? this.worn(state.body, q.worn, q.T, f.id) : this.boolean(q.sign > 0 || state.hollow?.[state.at] ? 'Fuse' : 'Cut', state.body, q.copies, f.id);
    state.threads = [...state.threads, ...threads];
    if (new Set(copied.map(c => c.sign)).size < 2 && !steps.some(q => q.worn)) state.tools[f.id] = made;
  }
  // A fillet or chamfer once more, on the edges that lie where its own lead to at another place.
  worn(body, { kind, edges, size, two }, T, id) {
    if (!(Math.abs(size - two) < 1e-9)) throw new Error('a fillet or chamfer with two sizes is not repeated yet');
    const to = p => this.xyz(this.pnt(p).Transformed(T)), t = this.topology(body), near = (p, q) => dist(p, q) < 1e-4;
    const picked = edges.map(e => { const [a, b, m] = [e.p1, e.p2, e.at].map(to), k = e.full ? t.edgeInfo.findIndex(q => q.full && near(q.c, to(e.c)) && Math.abs(q.r - e.r) < 1e-4) : t.edgeInfo.findIndex(q => near(q.at, m) && (near(q.p1, a) && near(q.p2, b) || near(q.p1, b) && near(q.p2, a))); if (k < 0) throw new Error(`an edge of the ${kind} is not there at each place`); return k; });
    const op = this.fitted(body, picked, size, less => {
      const op = kind === 'fillet' ? new this.oc.BRepFilletAPI_MakeFillet(body.shape, this.oc.ChFi3d_FilletShape.ChFi3d_Rational) : new this.oc.BRepFilletAPI_MakeChamfer(body.shape);
      for (const k of picked) if (kind === 'fillet') op.Add(size - less, t.edges[k]); else op.Add(size - less, size - less, t.edges[k], t.faces[t.sides[k][0]]);
      return op;
    }, `the ${kind} does not fit at each place`);
    return this.dressed(op, body, picked, id);
  }
  // FreeCAD and SolidCraft repeat one feature at all places and then the next one. Where that comes to another solid,
  // this gives the patterns of one feature each that say the same as their way. Else null.
  apart(features, parameters, f) {
    const ids = f.features || [], sign = id => { const g = features.find(q => q.id === id); return !g ? 0 : g.features ? sign(g.features[0]) : g.type === 'solid' ? (g.operation || 'add') === 'add' : ['pad', 'shaft', 'rib', 'loft', 'combine', 'stiffener'].includes(g.type); };
    if (new Set(ids.map(sign)).size < 2) return null;
    const at = features.indexOf(f), rows = ids.map((id, i) => ({ ...f, id: `${f.id}${i ? `_${i + 1}` : ''}`, name: `${f.name}${i ? `_${i + 1}` : ''}`, features: [id] }));
    const [one, two] = [[f], rows].map(list => { const r = new this.constructor(this.oc).build({ features: [...features.slice(0, at), ...list], parameters }); return list.some(g => r.errors[g.id]) ? null : r.state.body.shape; });
    if (!one || !two) return one || two ? rows : null;
    const more = (a, b) => Math.abs(this.volume(new this.oc.BRepAlgoAPI_Cut(a, b).Shape()));
    return more(one, two) + more(two, one) > 1e-6 * this.volume(one) + 1e-4 ? rows : null;
  }

  // ------------------------------------------------------------ the document
  // Builds the features in order, starting behind the last one that did not change.
  build(doc, upto = doc.features.length) {
    const { scope, errors: wrong } = scopeOf(doc.parameters), errors = {};
    const V = (x, what) => { if (x === undefined || x === null || x === '') throw new Error(`${what} is missing`); return evaluate(x, scope); };
    const keyOf = f => JSON.stringify([f, f.type === 'sketch' ? 0 : scope]);
    let state = { body: null, at: 'main', bodies: {}, threads: [], sketches: {}, planes: {}, tools: {}, seen: {} }, k = 0;
    while (k < this.cache.length && k < upto && this.cache[k].key === keyOf(doc.features[k])) { state = this.cache[k].state; if (this.cache[k].error) errors[doc.features[k].id] = this.cache[k].error; k++; }
    this.cache.length = k;
    for (; k < upto; k++) {
      const f = doc.features[k], next = { ...state, sketches: { ...state.sketches }, planes: { ...state.planes }, tools: { ...state.tools }, seen: { ...state.seen } };
      let error = null;
      if (!f.suppressed) {
        try { this.apply(f, next, V); if (this.broke(f, state, next)) throw new Error('the result is a broken solid'); state = next; }
        catch (e) { error = errors[f.id] = this.foreign(f, state) || this.why(e); }
      }
      // An operation with a body leads back to the PartBody or the body it works in, also where it is switched off or fails. The body then stays as it is.
      if (/^bool/.test(f.type) && (f.suppressed || error)) { const all = { ...state.bodies, [state.at]: state.body }, host = f.into in all ? f.into : 'main'; if (state.at !== host) { const { [host]: body, ...rest } = all; state = { ...state, bodies: rest, body: body ?? null, at: host }; } }
      this.cache.push({ key: keyOf(f), state, error });
    }
    return { state, errors, parameterErrors: wrong, scope };
  }

  // Whether faces, edges and loops of a solid hold together. A fillet that runs into itself can leave one that does not.
  // What was broken before, or is drawn so that it touches itself, is not the fault of this feature.
  broke(f, before, now) { return !!now.body && now.body !== before.body && !this.sound(now.body) && (!before.body || this.sound(before.body)) && (now.tools[f.id]?.tools || []).every(t => this.sound(t)); }
  sound(body) { return body.sound ??= new this.oc.BRepCheck_Analyzer(body.shape, true, false).IsValid(); }

  // A dress-up works on the current body only. Says so where a face or edge of another one was chosen.
  foreign(f, state) {
    const refs = [f.edges, f.faces].flat().filter(r => r?.k), has = (b, r) => { try { this[r.k === 'edge' ? 'findEdge' : 'findFace'](b, r); return true; } catch { return false; } };
    return refs.some(r => !(state.body && has(state.body, r)) && Object.values(state.bodies).some(b => b && has(b, r))) ? 'a selected face or edge belongs to another body. Work in that body first' : null;
  }

  // ------------------------------------------------------------ display
  mesh(body, tol) {
    if (!body) return null;
    if (body.mesh && body.mesh.tol === tol) return body.mesh;
    const oc = this.oc, s = body.shape, t = this.topology(body), box = this.box(s), size = Math.max(0.01, dist(box[0], box[1]));
    const d = tol ?? Math.min(0.2, size / 900), m = oc.ReplicadMeshExtractor.extract(s, d, 0.25, false), mem = oc.wasmMemory.buffer;
    const take = (T, p, n) => new T(mem.slice(p, p + 4 * n));
    const positions = take(Float32Array, m.getVerticesPtr(), m.getVerticesSize()), normals = take(Float32Array, m.getNormalsPtr(), m.getNormalsSize());
    const indices = take(Uint32Array, m.getTrianglesPtr(), m.getTrianglesSize()), groups = take(Int32Array, m.getFaceGroupsPtr(), m.getFaceGroupsSize());
    m.delete();
    const hash = f => oc.ReplicadShapeHasher.HashCode(f, 2147483647), byHash = new Map(t.faces.map((f, i) => [hash(f), i])), faces = [];
    for (let i = 0; i < groups.length; i += 3) { const k = byHash.get(groups[i + 2]) ?? i / 3; faces.push({ start: groups[i], count: groups[i + 1], name: body.names[k], ...t.faceInfo[k] }); }
    const edges = [], points = [];
    t.edges.forEach((e, k) => {
      const c = new oc.BRepAdaptor_Curve(e), info = t.edgeInfo[k], a = c.FirstParameter(), b = c.LastParameter();
      const n = info.kind === 'line' ? 1 : info.kind === 'circle' ? Math.max(4, Math.ceil(Math.abs(b - a) / 0.13)) : Math.max(24, 8 * this.spans(c)), start = points.length / 3;
      for (let i = 0; i <= n; i++) points.push(...this.xyz(c.Value(a + (b - a) * i / n)));
      edges.push({ start, count: n + 1, f: this.edgeNames(body, k), smooth: t.sides[k].length === 2 && this.smooth(t, k), ...info });
      c.delete();
    });
    return body.mesh = { tol, positions, normals, indices, faces, edges, points: new Float32Array(points) };
  }
  spans(c) { try { return c.NbKnots(); } catch { return 0; } }
  // All bodies as one picture. Every face and edge knows its body.
  meshes(solids, tol) {
    const all = solids.map(([id, b]) => [id, this.mesh(b, tol)]); if (!all.length) return null;
    const size = k => all.reduce((s, [, m]) => s + m[k].length, 0), out = { positions: new Float32Array(size('positions')), normals: new Float32Array(size('normals')), indices: new Uint32Array(size('indices')), points: new Float32Array(size('points')), faces: [], edges: [] };
    let p = 0, i = 0, q = 0;
    for (const [b, m] of all) {
      out.positions.set(m.positions, p); out.normals.set(m.normals, p); out.indices.set(m.indices.map(k => k + p / 3), i); out.points.set(m.points, q);
      out.faces.push(...m.faces.map(f => ({ ...f, start: f.start + i, b }))); out.edges.push(...m.edges.map(e => ({ ...e, start: e.start + q / 3, b })));
      p += m.positions.length; i += m.indices.length; q += m.points.length;
    }
    return out;
  }
  smooth(t, k) {
    const [a, b] = t.sides[k].map(i => t.faceInfo[i]);
    if (a.kind === 'plane' && b.kind === 'plane') return false;
    try { return this.oc.BRep_Tool.Continuity(t.edges[k], t.faces[t.sides[k][0]], t.faces[t.sides[k][1]]) !== this.oc.GeomAbs_Shape.GeomAbs_C0; } catch { return false; }
  }

  // ------------------------------------------------------------ files
  step(shape, name = 'Part') {
    const oc = this.oc, w = new oc.STEPControl_Writer(), M = oc.STEPControl_StepModelType;
    try { oc.Interface_Static.SetCVal('write.step.product.name', name); } catch { /* older kernels */ }
    w.Transfer(shape, M.STEPControl_AsIs, true, new oc.Message_ProgressRange());
    if (w.Write('out.step') !== oc.IFSelect_ReturnStatus.IFSelect_RetDone) throw new Error('the STEP file was not written');
    const text = oc.FS.readFile('out.step', { encoding: 'utf8' });
    oc.FS.unlink('out.step');
    return text;
  }
  fromStep(bytes) {
    const oc = this.oc;
    oc.FS.writeFile('in.step', bytes);
    const r = new oc.STEPControl_Reader();
    try {
      if (r.ReadFile('in.step') !== oc.IFSelect_ReturnStatus.IFSelect_RetDone) throw new Error('this is not a STEP file that can be read');
      r.TransferRoots(new oc.Message_ProgressRange());
      const shape = r.OneShape();
      if (shape.IsNull() || !this.explore(shape, 'SOLID').length) throw new Error('the STEP file holds no solid');
      return shape;
    } finally { oc.FS.unlink('in.step'); }
  }
  // A solid from trimmed faces, as catre.studio.solid reads them from a CATPart. Each face is cut from its surface with
  // the curves of its chart, then the faces are sewn. Nothing is moved or healed. (After tools/kernel206.py.)
  fromFaces(data) { return this.fromStored(data).shape; }
  // The same with the record of every face, in the order of the faces of the shape. What was built last is kept.
  fromStored(data) {
    // Six public designs leave gaps of up to 0.0055 mm between their faces and do not say so. All of them close at this width, with the
    // volume and the area that are stored (Corpus, 1 January 2027). Both are checked as strictly as before.
    try { return this.sewn(data); } catch (e) {
      if (!/edges of the stored solid do not close/.test(e.message)) throw e; const wide = Math.max(data.reach || 0, 3 * (data.width || 0));
      // Solids taken over from elsewhere hold layers 0.001 mm thick. Sewn wider than that, top and bottom become one.
      if (wide > 3e-3) try { return this.sewn(data, 0, 1e-3); } catch { /* not that */ }
      if (wide < GAP) try { return this.sewn(data, GAP); } catch { /* nor that */ }
      // One edge of two curves that lie 0.08 mm apart in their middle, in a public solid of 213 faces. Its volume and area are asked as strictly as ever.
      if (+e.message.split(' ')[0] <= 4) try { return this.sewn(data, GAP, .1); } catch { /* it stays open */ }
      throw e;
    }
  }
  sewn(data, least = 0, sew = 0) {
    // Two parts can have the same records and the same volume, such as a plate and the same plate turned. Only the faces tell.
    const key = data.tags && JSON.stringify([data.volume, data.area, data.lumps, data.shells]); if (key && this.stored.has(key)) return this.stored.get(key);
    const oc = this.oc, made = [], solid = s => new oc.BRepBuilderAPI_MakeSolid(oc.TopoDS.Shell(s)).Solid(), turned = (s, sign) => this.volume(solid(s)) * sign < 0 ? s.Reversed() : s;
    // Older parts can state a corner up to 0.01 mm apart. They are sewn that wide, and may differ by that times the surface.
    // `reach`: the whole solid was checked with that distance and not with less.
    const reach = Math.max(data.reach || 0, 3 * (data.width || 0), least), loose = reach > 3e-3, slack = least ? 0 : (data.width || 0) * data.area;
    const shells = data.shells.map(faces => {
      const op = new oc.BRepBuilderAPI_Sewing(sew || (loose ? reach : 1e-3), true, true, true, false), mine = faces.map(f => [this.trimmed(f, reach), f.tag]); for (const [f] of mine) op.Add(f); op.Perform(new oc.Message_ProgressRange());
      if (op.NbFreeEdges() || op.NbMultipleEdges()) throw new Error(`${op.NbFreeEdges() + op.NbMultipleEdges()} edges of the stored solid do not close`);
      const all = this.explore(op.SewedShape(), 'SHELL'); if (all.length !== 1) throw new Error('the faces of the stored solid do not form one shell');
      for (const [f, tag] of mine) made.push([op.IsModified(f) ? op.Modified(f) : f, tag]); return all[0];
    });
    const lumps = (data.lumps || shells.map((_, i) => [i])).map(([outer, ...walls]) => {
      const whole = turned(shells[outer], 1); if (!walls.length) return solid(whole);
      // The walls of a cavity look the other way. The cavity has to lie inside.
      const op = new oc.BRepBuilderAPI_MakeSolid(oc.TopoDS.Shell(whole));
      for (const w of walls) { const own = solid(turned(shells[w], 1)), v = this.volume(own); if (!(Math.abs(this.volume(new oc.BRepAlgoAPI_Common(solid(whole), own).Shape()) - v) < 1e-5 * v)) throw new Error('a cavity of the stored solid does not lie inside of it'); op.Add(oc.TopoDS.Shell(turned(shells[w], -1))); }
      return op.Solid();
    });
    // CATIA itself works to 0.001 mm. Of a solid that is not much larger the two measures cannot be told closer.
    const shape = this.together(lumps.map(shape => ({ shape }))), off = (a, b, least) => !(Math.abs(a - b) < 1e-5 * b + slack + least), [v, size] = this.measured(shape, data.volume, data.area);
    if (off(v, data.volume, 1e-5)) throw new Error(`the rebuilt solid has ${v.toFixed(3)} mm³ instead of ${data.volume.toFixed(3)}`);
    if (data.area && off(size, data.area, 1e-3)) throw new Error(`the rebuilt solid has ${size.toFixed(3)} mm² of surface instead of ${data.area.toFixed(3)}`);
    const faces = this.faces(shape), ix = this.index(faces), tags = new Array(faces.length).fill(null); for (const [f, tag] of made) { const i = ix.of(f); if (i >= 0) tags[i] = tag ?? null; } ix.free();
    const out = { shape, tags }; if (key) { if (this.stored.size > 7) this.stored.delete(this.stored.keys().next().value); this.stored.set(key, out); } return out;
  }
  // Does a stored solid stay inside the box that stands beside it in the file? Null without one.
  inside(shape, box) {
    if (!box) return null; const own = this.box(shape);
    return [0, 1, 2].every(k => own[0][k] > box[0][k] - 1e-3 && own[1][k] < box[1][k] + 1e-3);
  }
  trimmed(f, wide) {
    if (f.kind === 'spline') return this.cutOut(f, this.patch(f), [1, 1], wide);
    const oc = this.oc, frame = new oc.gp_Ax3(this.pnt(f.origin), this.dir(f.z), this.dir(f.x)); if (dot(cross(f.x, f.y), f.z) < 0) frame.YReverse();
    // Angles here, arc lengths in the file.
    const [su, sv] = f.scale, R = Math.PI, whole = face => oc.BRep_Tool.Surface(face);
    const [surface, k] = f.kind === 'plane' ? [whole(new oc.BRepBuilderAPI_MakeFace(new oc.gp_Pln(frame)).Face()), [1, 1]] : f.kind === 'cylinder' ? [new oc.Geom_CylindricalSurface(frame, f.radius), [1 / su, 1]]
      : f.kind === 'cone' ? [new oc.Geom_ConicalSurface(frame, R / 2 - f.angle, Math.abs(f.radius) < 1e-9 ? 0 : f.radius), [1 / su, 1]] : f.kind === 'sphere' ? [new oc.Geom_SphericalSurface(frame, f.minor), [1 / su, 1 / sv]]
      : [whole(this.faces(new oc.BRepPrimAPI_MakeTorus(new oc.gp_Ax2(this.pnt(f.origin), this.dir(f.z), this.dir(f.x)), f.radius, f.minor).Shape())[0]), [1 / su, 1 / sv]];
    return this.cutOut(f, surface, k, wide);
  }
  // A surface from trimmed faces, as tools/skin260.py reads it from a CATPart. Its rim stays open. `tags` as in fromStored.
  skin(data) {
    const oc = this.oc, reach = Math.max(data.reach || 0, 3 * (data.width || 0)), op = new oc.BRepBuilderAPI_Sewing(Math.max(1e-3, reach), true, true, true, false), mine = data.shells.flat().map(f => [this.trimmed(f, reach), f.tag]);
    for (const [f] of mine) op.Add(f); op.Perform(new oc.Message_ProgressRange()); const shape = op.SewedShape(), area = this.measured(shape, 0, data.area)[1];
    if (op.NbMultipleEdges()) throw new Error('more than two of its faces meet in an edge'); if (op.NbFreeEdges() !== data.free) throw new Error(`${op.NbFreeEdges()} of its edges stay open in place of ${data.free}`);
    if (!(Math.abs(area - data.area) < 1e-3 * data.area)) throw new Error('its faces have another area than in the file');
    return { shape, tags: this.marked(shape, mine.map(([f, tag]) => [op.IsModified(f) ? op.Modified(f) : f, tag])) };
  }
  // By the order of the faces of a shape what was known of each.
  marked(shape, known) { const faces = this.faces(shape), ix = this.index(faces), out = new Array(faces.length).fill(null); for (const [f, tag] of known) { const i = ix.of(f); if (i >= 0) out[i] = tag ?? null; } ix.free(); return out; }
  surface(f) { const shape = f.brep && this.oc.BRepToolsWrapper.Read(f.brep); if (!shape || shape.IsNull()) throw new Error(f.why || 'the stored surface does not read'); return shape; }
  // The open edges of a surface, as closed rings.
  rims(shape) {
    const oc = this.oc, t = this.topology({ shape }), left = t.edges.filter((_, k) => t.sides[k].length === 1 && !oc.BRep_Tool.IsClosed(t.edges[k], t.faces[t.sides[k][0]])), rings = [];
    const ends = e => this.explore(e, 'VERTEX').map(v => this.xyz(oc.BRep_Tool.Pnt(oc.TopoDS.Vertex(v)))), near = (p, q) => len(sub(p, q)) < 1e-2;
    while (left.length) {
      const ring = [left.shift()], [a, b = a] = ends(ring[0]); let at = b;
      while (!near(at, a)) { const k = left.findIndex(e => ends(e).some(p => near(p, at))); if (k < 0) throw new Error('its rim is no closed ring'); const [e] = left.splice(k, 1), [p, q = p] = ends(e); at = near(p, at) ? q : p; ring.push(e); }
      rings.push(ring);
    }
    return rings;
  }
  // The solid within a surface, with flat lids where it is open.
  closed(shape, tags) {
    const oc = this.oc, rings = this.rims(shape), op = new oc.BRepBuilderAPI_Sewing(1e-3, true, true, true, false); let known = this.faces(shape).map((f, i) => [f, tags[i]]); op.Add(shape);
    for (const ring of rings) { const w = new oc.BRepBuilderAPI_MakeWire(); ring.forEach(e => w.Add(e)); const lid = w.IsDone() && new oc.BRepBuilderAPI_MakeFace(w.Wire(), true); if (!lid || !lid.IsDone()) throw new Error('its rim is not flat'); op.Add(lid.Face()); }
    let whole = shape; if (rings.length) { op.Perform(new oc.Message_ProgressRange()); if (op.NbFreeEdges() || op.NbMultipleEdges()) throw new Error('it does not close with flat lids'); whole = op.SewedShape(); known = known.map(([f, t]) => [op.IsModified(f) ? op.Modified(f) : f, t]); }
    const solid = this.lump(this.explore(whole, 'SHELL').map(s => new oc.BRepBuilderAPI_MakeSolid(oc.TopoDS.Shell(s)).Solid())); return { shape: solid, tags: this.marked(solid, known) };
  }
  lump(solids) {
    if (!solids.length) throw new Error('it gives no solid'); const all = solids.map(s => this.volume(s) < 0 ? s.Reversed() : s); if (all.length === 1) return all[0];
    // Pieces that lie apart stay as they are, and so do their faces.
    const boxes = all.map(s => this.box(s)), clear = (i, j) => [0, 1, 2].some(k => boxes[i][0][k] > boxes[j][1][k] + 1e-3 || boxes[j][0][k] > boxes[i][1][k] + 1e-3) || this.gap(all[i], all[j]) > 1e-3;
    if (all.every((_, i) => all.slice(0, i).every((_, j) => clear(i, j)))) return this.together(all.map(shape => ({ shape })));
    return all.slice(1).reduce((a, b) => this.boolean('Fuse', a, [{ shape: b, names: this.faces(b).map(String) }], 'x'), { shape: all[0], names: this.faces(all[0]).map(String) }).shape;
  }
  // `sides`: how far to the side its faces look to, and how far to the other.
  thickened(shape, sides) {
    const oc = this.oc, faces = this.faces(shape), info = faces.map(f => this.faceInfo(f)), flat = info.every(q => q.kind === 'plane' && Math.abs(dot(q.n, info[0].n) - 1) < 1e-9);
    if (flat) { const [up, low] = sides, n = info[0].n, T = new oc.gp_Trsf(); T.SetTranslation(this.vec(mul(n, -low))); const base = new oc.BRepBuilderAPI_Transform(shape, T, true, false).Shape(); return this.lump(this.explore(new oc.BRepPrimAPI_MakePrism(base, this.vec(mul(n, up + low)), false, true).Shape(), 'SOLID')); }
    return this.lump(sides.map((d, i) => i ? -d : d).filter(d => d).map(d => {
      const op = new oc.BRepOffsetAPI_MakeThickSolid(); try { op.MakeThickSolidBySimple(shape, d); } catch { throw new Error('the surface cannot be thickened'); } const made = op.Shape();
      if (!op.IsDone() || !this.explore(made, 'SOLID').length) throw new Error('the surface cannot be thickened'); return oc.TopoDS.Solid(this.explore(made, 'SOLID')[0]);
    }));
  }
  // A solid without what lies on one side of a surface.
  parting(b, shape, reverse, id, tags) {
    const oc = this.oc, op = new oc.BRepAlgoAPI_Splitter(), own = this.faces(shape); op.SetArguments(this.list([b.shape])); op.SetTools(this.list([shape])); op.SetNonDestructive(true); this.finish(op, 'the surface does not split the solid');
    const side = piece => {
      // The side of a piece shows at a face it has from the surface: it looks there as the surface does, or against it.
      const faces = this.faces(piece), ix = this.index(faces);
      for (const g of own) for (const k of this.items(op.Modified(g)).concat(g)) { const i = ix.of(k); if (i < 0) continue; ix.free(); return faces[i].Orientation() === k.Orientation() ? 1 : -1; }
      ix.free(); return 0;
    };
    const pieces = this.explore(op.Shape(), 'SOLID').map(s => [s, side(s)]), kept = pieces.filter(([, k]) => k !== (reverse ? 1 : -1)).map(([s]) => s);
    if (pieces.length < 2 || !pieces.some(([, k]) => k)) throw new Error('the surface does not split the solid'); if (!kept.length || kept.length === pieces.length) throw new Error('nothing is left on this side of the surface');
    const all = new oc.TopoDS_Compound(), build = new oc.TopoDS_Builder(); build.MakeCompound(all); kept.forEach(s => build.Add(all, s)); return this.named(op, kept.length === 1 ? kept[0] : all, [...this.sources(b), ...own.map((g, i) => ({ shape: g, name: `${id}:${tags[i] ?? `cut${i}`}` }))], id);
  }
  // A spline surface over the same chart, as tools/solid224.py hands it over.
  patch(f) {
    const oc = this.oc, n = f.poles.length, m = f.poles[0].length, grid = new oc.NCollection_Array2_gp_Pnt(1, n, 1, m), lanes = [f.u, f.v].map(q => this.lane(q));
    f.poles.forEach((row, i) => row.forEach((p, j) => grid.SetValue(i + 1, j + 1, this.pnt(p)))); const rest = [lanes[0][0], lanes[1][0], lanes[0][1], lanes[1][1], ...f.degree, false, false];
    if (!f.weights) return new oc.Geom_BSplineSurface(grid, ...rest);
    const weights = new oc.NCollection_Array2_double(1, n, 1, m); f.weights.forEach((row, i) => row.forEach((w, j) => weights.SetValue(i + 1, j + 1, w))); return new oc.Geom_BSplineSurface(grid, weights, ...rest);
  }
  lane({ knots: k, times: t }) {
    const oc = this.oc, knots = new oc.NCollection_Array1_double(1, k.length), times = new oc.NCollection_Array1_int(1, k.length); k.forEach((x, i) => { knots.SetValue(i + 1, x); times.SetValue(i + 1, t[i]); }); return [knots, times];
  }
  cutOut(f, surface, k, wide) {
    const oc = this.oc, usual = oc.BRepLib.Precision(), round = loop => {
      const w = new oc.BRepBuilderAPI_MakeWire(), way = loop.filter(c => !c.pole);
      for (const c of f.sign > 0 ? way : way.reverse()) {
        const lo = Math.min(c.from, c.to), hi = Math.max(c.from, c.to), [curve, a, b] = this.charted(c, k, lo, hi), m = new oc.BRepBuilderAPI_MakeEdge(curve, surface, a, b); if (!m.IsDone()) throw new Error('an edge of the stored solid is refused');
        let e = m.Edge(); oc.BRepLib.BuildCurves3d(e); if (c.to > c.from !== f.sign > 0) e = oc.TopoDS.Edge(e.Reversed()); w.Add(e); if (!w.IsDone()) return null;
      }
      const made = w.Wire(), shut = made.Closed() || way.length < 2;
      if (way.length === loop.length) return [made, shut];
      // A chart that closes to a point: the way goes on there without an edge. The kernel wants an empty one.
      const fix = new oc.ShapeFix_Wire(made, new oc.BRepBuilderAPI_MakeFace(surface, made, false).Face(), 1e-5); return [fix.FixDegenerated() ? fix.Wire() : made, true];
    };
    // The corners of a loop are stated by both edges. They are one corner as far as the part itself states them apart, no further.
    const wires = f.loops.map(loop => {
      let left = null; const far = Math.max(wide || 0, 1e-6);
      for (const reach of REACH.filter((_, i) => !i || REACH[i - 1] < far)) try { oc.BRepLib.Precision(reach); const [w, shut] = round(loop) || []; if (shut) return w; left ||= w; } finally { oc.BRepLib.Precision(usual); }
      if (left) return left;
      throw new Error('a loop of the stored solid is refused');
    });
    const made = new oc.BRepBuilderAPI_MakeFace(surface, wires[0], false); for (const w of wires.slice(1)) made.Add(w); if (!made.IsDone()) throw new Error('a face of the stored solid is refused');
    return f.member < 0 ? made.Face().Reversed() : made.Face();
  }
  charted(c, [ku, kv], lo, hi) {
    // A part can state an end up to 0.0003 mm beyond the last knot, the modeller takes none there. The corner is sewn all the same.
    const oc = this.oc, P = (u, v) => new oc.gp_Pnt2d(u, v), k = c.knots || []; if (k.length > 1) { if (lo < k[0] && lo > k[0] - 1e-3) lo = k[0]; if (hi > k.at(-1) && hi < k.at(-1) + 1e-3) hi = k.at(-1); }
    if (c.kind === 'line') { const du = c.b[0] * ku, dv = c.b[1] * kv, s = Math.hypot(du, dv); return [new oc.Geom2d_Line(P(c.a[0] * ku, c.a[1] * kv), new oc.gp_Dir2d(du, dv)), lo * s, hi * s]; }
    if (c.kind === 'circle') { if (ku !== 1 || kv !== 1) throw new Error('a circle in a curved chart'); return [new oc.Geom2d_Circle(new oc.gp_Circ2d(new oc.gp_Ax22d(P(...c.a), new oc.gp_Dir2d(1, 0), c.turn > 0), c.radius)), lo / c.radius, hi / c.radius]; }
    if (c.kind === 'spline') { const grid = new oc.NCollection_Array1_gp_Pnt2d(1, c.poles.length); c.poles.forEach(([u, v], i) => grid.SetValue(i + 1, P(u * ku, v * kv))); return [new oc.Geom2d_BSplineCurve(grid, ...this.lane(c), c.degree, false), lo, hi]; }
    // One quintic between two knots: six poles from the position and two derivatives at both ends.
    const n = c.knots.length, poles = [];
    for (let j = 0; j + 1 < n; j++) {
      const h = c.knots[j + 1] - c.knots[j], p = c.a[j], q = c.a[j + 1], row = [0, 1].map(i => { const u = p[2 + i] * h / 5, v = q[2 + i] * h / 5, x = p[4 + i] * h * h / 20, y = q[4 + i] * h * h / 20; return [p[i], p[i] + u, p[i] + 2 * u + x, q[i] - 2 * v + y, q[i] - v, q[i]]; });
      for (let i = j ? 1 : 0; i < 6; i++) poles.push([row[0][i], row[1][i]]);
    }
    const grid = new oc.NCollection_Array1_gp_Pnt2d(1, poles.length), knots = new oc.NCollection_Array1_double(1, n), times = new oc.NCollection_Array1_int(1, n);
    poles.forEach(([u, v], i) => grid.SetValue(i + 1, P(u * ku, v * kv))); c.knots.forEach((t, i) => { knots.SetValue(i + 1, t); times.SetValue(i + 1, i === 0 || i === n - 1 ? 6 : 5); });
    return [new oc.Geom2d_BSplineCurve(grid, knots, times, 5, false), lo, hi];
  }
  brep(shape) { return this.oc.BRepToolsWrapper.Write(shape); }
  fromBrep(text) { return this.oc.BRepToolsWrapper.Read(text); }
}
