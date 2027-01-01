"""H-206 and H-207 through Open CASCADE: does a second kernel accept the boundary that was read?

    python3 -m tools.kernel206 PART...              rebuild, check and measure the shown body
    python3 -m tools.kernel206 --session2           twelve radius edits, both Boolean differences
    python3 -m tools.kernel206 --saves work/n504    pairs of saves by CATIA, the same way
    python3 -m tools.kernel206 --plates DEV         CAAclean plates against a separate construction
    python3 -m tools.kernel206 --survey DEV MANIFEST.csv     every visible body that places

Each face is made from its carrier and its chart curves with the stored limits. Faces are
sewn only where edges meet. No point, normal or sign is corrected, and nothing is healed.
Needs cadquery-ocp 7.8.1.1 (CadQuery 2.7.0).
"""
import argparse
import json
from math import pi
from pathlib import Path

from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import (BRepBuilderAPI_Copy, BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace,
                                BRepBuilderAPI_MakeWire, BRepBuilderAPI_Sewing)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepLib import BRepLib
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.Geom import (Geom_BSplineSurface, Geom_ConicalSurface, Geom_CylindricalSurface, Geom_Plane, Geom_SphericalSurface,
                      Geom_SurfaceOfLinearExtrusion, Geom_ToroidalSurface)
from OCP.Geom2d import Geom2d_BSplineCurve, Geom2d_Circle, Geom2d_Line
from OCP.GeomAPI import GeomAPI
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Ax2, gp_Ax22d, gp_Ax3, gp_Circ2d, gp_Dir, gp_Dir2d, gp_Pln, gp_Pnt, gp_Pnt2d
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal, TColStd_Array2OfReal
from OCP.TColgp import TColgp_Array1OfPnt2d, TColgp_Array2OfPnt
from OCP.TopAbs import TopAbs_SHELL
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Solid

from tools import brep206, radius207
from tools.brep206 import CONE, CYLINDER, JET, LINE, Open, PLANE, SPHERE, dot, cross, need

TOLERANCE = 1e-3                   # of the sewing, the length tolerance CATIA writes at the end of the stream


def carrier(s):
    """The same surface with its chart. Open CASCADE takes angles where the file takes arc lengths."""
    if s.kind in brep206.FREE:
        return free(s)
    frame = gp_Ax3(gp_Pnt(*s.origin), gp_Dir(*s.z), gp_Dir(*s.x))
    if dot(cross(s.x, s.y), s.z) < 0:
        frame.YReverse()
    if s.kind == PLANE:
        return Geom_Plane(frame), (1., 1.)
    if s.kind == CYLINDER:
        return Geom_CylindricalSurface(frame, s.radius), (1/s.scale[0], 1.)
    if s.kind == CONE:
        return Geom_ConicalSurface(frame, pi/2-s.angle, s.radius), (1/s.scale[0], 1.)
    if s.kind == SPHERE:
        return Geom_SphericalSurface(frame, s.minor), (1/s.scale[0], 1/s.scale[1])
    return Geom_ToroidalSurface(frame, s.radius, s.minor), (1/s.scale[0], 1/s.scale[1])


def free(s):
    """Patches and extrusions exactly. The round of a rolling ball has no exact form there and is refused."""
    if s.kind == 0x34:
        nu, nv = len(s.poles), len(s.poles[0])
        grid, weight = TColgp_Array2OfPnt(1, nu, 1, nv), TColStd_Array2OfReal(1, nu, 1, nv)
        for i, row in enumerate(s.poles, 1):
            for j, (x, y, z, w) in enumerate(row, 1):
                grid.SetValue(i, j, gp_Pnt(x/w, y/w, z/w))
                weight.SetValue(i, j, w)
        lanes = []
        for knots, flat in zip(s.knots, s.flat):
            a, b = TColStd_Array1OfReal(1, len(knots)), TColStd_Array1OfInteger(1, len(knots))
            for i, k in enumerate(knots, 1):
                a.SetValue(i, k)
                b.SetValue(i, flat.count(k))
            lanes.append((a, b))
        (ku, mu), (kv, mv) = lanes
        return Geom_BSplineSurface(grid, weight, ku, kv, mu, mv, *s.degree, False, False), (1., 1.)
    need(s.kind == 0x2c, f'{brep206.NAMES[s.kind]} in the kernel')
    plane = s.plane
    need(plane.kind == PLANE, 'profile on a curved face in the kernel')
    frame = gp_Ax3(gp_Pnt(*plane.origin), gp_Dir(*plane.z), gp_Dir(*plane.x))
    line, _, _ = drawn(s.profile, (1., 1.), *s.profile.span)
    scale = 1/s.profile.radius if s.profile.kind == brep206.CIRCLE else 1.
    return Geom_SurfaceOfLinearExtrusion(GeomAPI.To3d_s(line, gp_Pln(frame)), gp_Dir(*s.way)), (scale, 1.)


def drawn(c, scale, a, b):
    """A chart curve between two limits, as the second kernel wants it."""
    if c.kind == LINE:
        du, dv = c.b[0]*scale[0], c.b[1]*scale[1]
        size = (du*du+dv*dv)**.5
        line = Geom2d_Line(gp_Pnt2d(c.a[0]*scale[0], c.a[1]*scale[1]), gp_Dir2d(du, dv))
        return line, a*size, b*size
    if c.kind == JET:
        return spline(c, scale), a, b
    if c.kind == 0x21:
        return pole_spline(c, scale), a, b
    need(scale == (1., 1.) and hasattr(c, 'turn') and c.turn in (1, -1), 'circle in a curved chart')
    need(c.kind == brep206.CIRCLE and hasattr(c, 'a'), 'curve in the kernel')
    axis = gp_Ax22d(gp_Pnt2d(*c.a), gp_Dir2d(1, 0), c.turn > 0)
    return Geom2d_Circle(gp_Circ2d(axis, c.radius)), a/c.radius, b/c.radius


def pole_spline(c, scale):
    grid = TColgp_Array1OfPnt2d(1, len(c.poles))
    for i, (u, v) in enumerate(c.poles, 1):
        grid.SetValue(i, gp_Pnt2d(u*scale[0], v*scale[1]))
    knots, times = TColStd_Array1OfReal(1, len(c.knots)), TColStd_Array1OfInteger(1, len(c.knots))
    for i, k in enumerate(c.knots, 1):
        knots.SetValue(i, k)
        times.SetValue(i, c.flat.count(k))
    return Geom2d_BSplineCurve(grid, knots, times, c.degree, False)


def spline(c, scale):
    """The quintic pieces as one spline. Six poles per piece from position and two derivatives at its ends."""
    n = len(c.knots)
    poles = []
    for k in range(n-1):
        h, p, q = c.knots[k+1]-c.knots[k], c.a[k], c.a[k+1]
        row = []
        for i in (0, 1):
            u, v = p[2+i]*h/5, q[2+i]*h/5
            x, y = p[4+i]*h*h/20, q[4+i]*h*h/20
            row.append((p[i], p[i]+u, p[i]+2*u+x, q[i]-2*v+y, q[i]-v, q[i]))
        poles += list(zip(*row))[0 if not k else 1:]
    grid = TColgp_Array1OfPnt2d(1, len(poles))
    for i, (u, v) in enumerate(poles, 1):
        grid.SetValue(i, gp_Pnt2d(u*scale[0], v*scale[1]))
    knots, times = TColStd_Array1OfReal(1, n), TColStd_Array1OfInteger(1, n)
    for i, t in enumerate(c.knots, 1):
        knots.SetValue(i, t)
        times.SetValue(i, 6 if i in (1, n) else 5)
    return Geom2d_BSplineCurve(grid, knots, times, 5, False)


def _cylinder_edge(edge, surface, curve):
    """Lift canonical isoparametric lines without approximating a circle by a spline."""
    need(isinstance(curve, Geom2d_Line), 'expected a cylindrical isoparametric line')
    u, v = curve.Location().Coord()
    direction = curve.Direction().Coord()
    # The 2D and 3D parameter origins, scale and orientation must coincide.
    if direction == (1, 0) and u == 0:
        exact = surface.VIso(v)
    elif direction == (0, 1) and v == 0:
        exact = surface.UIso(u)
    else:
        raise Open('noncanonical cylindrical trim')
    BRep_Builder().UpdateEdge(edge, exact, 1e-9)


def face(h, f, *, exact_cylinders=False):
    """Trim the carrier with the stored loops. Loops are handed over in the direction the body runs them."""
    surface, scale = carrier(h.surfaces[f.tag])
    wires, room = [], min(TOLERANCE, max(1e-7, 2*h.gap, 2*h.slack))
    for q in sorted(f.loops, key=lambda q: not q.outer):
        wire = BRepBuilderAPI_MakeWire()
        order = list(range(len(q.uses)))
        # Around the chart normal, as a face with its own normal needs it.
        for k in order if f.sign > 0 else order[::-1]:
            a, b, _ = h.limits[q.tag, k]
            curve, lo, hi = drawn(h.curves[q.uses[k].curve], scale, min(a, b), max(a, b))
            e = BRepBuilderAPI_MakeEdge(curve, surface, lo, hi)
            need(e.IsDone(), 'edge refused')
            e = e.Edge()
            if exact_cylinders and h.surfaces[f.tag].kind == CYLINDER:
                _cylinder_edge(e, surface, curve)
            # BuildCurves3d only fits missing curves, preserving an exact isocurve above.
            BRepLib.BuildCurves3d_s(e)
            # The corners of the file meet within h.gap, which can be just above the fixed 1e-7 of the kernel.
            for v in (TopExp.FirstVertex_s(e), TopExp.LastVertex_s(e)):
                BRep_Builder().UpdateVertex(v, room)
            if (b > a) != (f.sign > 0):
                e = TopoDS.Edge_s(e.Reversed())
            wire.Add(e)
            need(wire.IsDone(), 'wire refused')
        wires.append(wire.Wire())
    made = BRepBuilderAPI_MakeFace(surface, wires[0], False)
    for wire in wires[1:]:
        made.Add(wire)
    need(made.IsDone(), 'face refused')
    made = made.Face()
    return TopoDS.Face_s(made.Reversed()) if f.member < 0 else made


def body(h, tolerance=TOLERANCE, *, exact_cylinders=False):
    """Sew the stored faces. Exact mode requires canonical axis lines on cylinders."""
    need(len(h.solid.shells) == 1, 'one shell only')
    need(not h.poles, 'pole of a chart')
    faces = [f for fs in h.solid.shells.values() for f in fs]
    sewing = BRepBuilderAPI_Sewing(tolerance)
    for f in faces:
        sewing.Add(face(h, f, exact_cylinders=exact_cylinders))
    sewing.Perform()
    need(sewing.NbFreeEdges() == 0 and sewing.NbMultipleEdges() == 0,
         f'{sewing.NbFreeEdges()} free and {sewing.NbMultipleEdges()} shared edges after sewing')
    walk = TopExp_Explorer(sewing.SewedShape(), TopAbs_SHELL)
    need(walk.More(), 'no shell')
    solid, build = TopoDS_Solid(), BRep_Builder()
    build.MakeSolid(solid)
    build.Add(solid, walk.Current())
    walk.Next()
    need(not walk.More(), 'several shells')
    return solid


def volume(shape, free=False):
    """Three ways of the kernel. The plain one was off by 2.7 percent on faces with many knots, so it is not used.

    The adaptive one is right there, but on an extruded spline it does not converge: against the area times
    the height of a plate 1.16 percent above at 1e-3 and 0.68 below at 1e-9. For freeform faces it is Gauss-Kronrod, which is slow.
    """
    p = GProp_GProps()
    if free:
        need(BRepGProp.VolumePropertiesGK_s(shape, p, 1e-7, True, True, True) >= 0, 'volume in the kernel')
    else:
        BRepGProp.VolumeProperties_s(shape, p, 1e-9, True, False)
    c = p.CentreOfMass()
    return p.Mass(), (c.X(), c.Y(), c.Z())


def difference(a, b):
    """What is only in the first and only in the second, in mm3. Checked against the common part.

    The kernel widens tolerances inside its operands. Every operation gets fresh copies,
    without them a second Boolean on one body has returned an empty common part.
    """
    def run(kind, x, y):
        step = kind(BRepBuilderAPI_Copy(x).Shape(), BRepBuilderAPI_Copy(y).Shape())
        need(step.IsDone(), 'Boolean failed')
        return volume(step.Shape())[0]
    out = [run(BRepAlgoAPI_Cut, a, b), run(BRepAlgoAPI_Cut, b, a)]
    both = run(BRepAlgoAPI_Common, a, b)
    need(abs(both+out[0]-volume(a)[0]) < 1e-4 and abs(both+out[1]-volume(b)[0]) < 1e-4, 'Booleans disagree')
    return out


def inspect(h):
    solid = body(h)
    mine, (theirs, centre) = h.integrate(), volume(solid, any(s.kind in brep206.FREE for s in h.surfaces.values()))
    return dict(valid=BRepCheck_Analyzer(solid).IsValid(), volume_mm3=theirs,
                volume_error_mm3=abs(theirs-mine['volume']), centroid_error_mm=brep206.dist(centre, mine['centroid']))


def cylinder(x, y, z, r, height):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1)), r, height).Shape()


def session2():
    """Turn the first body into the second with one ring of material, then compare on both sides."""
    import io
    import zipfile
    manifest = json.loads((radius207.ROOT/'state/h144.json').read_text())
    out = {}
    with zipfile.ZipFile(io.BytesIO(radius207.PACKAGE.read_bytes())) as box:
        for name, case in manifest['cases'].items():
            kind = case['dimension'].rsplit('.', 1)[-1]
            if kind not in ('radius', 'diameter', 'head_diameter'):
                continue
            half = 1 if kind == 'radius' else 2
            r, t = case['from_mm']/half, case['to_mm']/half
            first, second = (brep206.shown(box.read(case[s]['file']))[1] for s in ('original', 'edited'))
            wall = radius207.walls(first, r, radius207.CHOICE.get(name))
            s = first.surfaces[wall[0].tag]
            z = [first.places[v][2] for f in wall for u in f.loops[0].uses for e in [first.solid.edges[u.edge]]
                 for v in (e.start, e.end)]
            x, y, lo, hi = s.origin[0], s.origin[1], min(z), max(z)
            ring = BRepAlgoAPI_Cut(cylinder(x, y, lo, max(r, t), hi-lo), cylinder(x, y, lo, min(r, t), hi-lo)).Shape()
            old, new = body(first), body(second)
            want = (BRepAlgoAPI_Cut if t > r else BRepAlgoAPI_Fuse)(old, ring).Shape()
            off = difference(old, new)
            out[name] = dict(valid=[BRepCheck_Analyzer(v).IsValid() for v in (old, new)],
                             old_to_new_mm3=off, expected_mm3=pi*abs(t*t-r*r)*(hi-lo),
                             forecast_to_new_mm3=difference(want, new))
    return out


def saves(folder):
    """Pairs of saves by CATIA: rings of material turn the first stored body into the second, on both sides."""
    out = {}
    for name, (*blobs, changes) in radius207.SAVES.items():
        first, second = (brep206.shown((Path(folder)/(b+'.CATPart')).read_bytes())[1] for b in blobs)
        try:
            radius207.forecasts(first, changes)
        except Open:
            continue
        want, old, more, less = body(first), body(first), [], []
        for r, t, near in changes:
            for wall in radius207.stretches(first, radius207.walls(first, r, near)):
                s = first.surfaces[wall[0].tag]
                z = [dot(brep206.add(first.places[v], s.origin, -1), s.z) for f in wall for u in f.loops[0].uses
                     for e in [first.solid.edges[u.edge]] for v in (e.start, e.end)]
                foot = gp_Ax2(gp_Pnt(*brep206.add(s.origin, s.z, min(z))), gp_Dir(*s.z))
                big, small = (BRepPrimAPI_MakeCylinder(foot, q, max(z)-min(z)).Shape() for q in (max(r, t), min(r, t)))
                ring = BRepAlgoAPI_Cut(big, small).Shape()
                (less if (t > r) == radius207.hollow(first, wall[0]) else more).append(ring)
        # A thin wall can move past itself. So the new material comes first.
        for ring in more:
            want = BRepAlgoAPI_Fuse(want, ring).Shape()
        for ring in less:
            want = BRepAlgoAPI_Cut(want, ring).Shape()
        new = body(second)
        out[name] = dict(valid=[BRepCheck_Analyzer(v).IsValid() for v in (old, new)],
                         old_to_new_mm3=difference(old, new), forecast_to_new_mm3=difference(want, new))
    return out


def nominal(height, shift=0):
    """The CAAclean plate from the sizes in its script: a box and five cuts. The through bore can be moved."""
    want = BRepPrimAPI_MakeBox(gp_Pnt(-75, -50, 0), 150, 100, height).Shape()
    island = BRepAlgoAPI_Cut(cylinder(38, 15, 0, 22, 14), cylinder(38, 15, 0, 8, 14)).Shape()
    for tool in (cylinder(-45, -20, 0, 12, 9), cylinder(shift, -20, 0, 10, height), island,
                 cylinder(-35, 25, 0, 8, 6), cylinder(-5, 25, 0, 8, 6)):
        want = BRepAlgoAPI_Cut(want, tool).Shape()
    return want


def plates(folder):
    """The two CAAclean saves against that construction, and against one of equal volume with a bore 1 mm off."""
    out = {}
    for label, digest, height in zip(('v1', 'v2'), radius207.NATIVE, (25, 31)):
        h = brep206.shown((Path(folder)/digest).read_bytes())[1]
        solid, wrong = body(h, 1e-6), nominal(height, 1)
        out[label] = dict(inspect(h), against_the_construction_mm3=difference(solid, nominal(height)),
                          bore_1_mm_off=dict(volume_change_mm3=abs(volume(wrong)[0]-volume(solid)[0]),
                                             difference_mm3=difference(solid, wrong)))
    return out


def one(path):
    """(stream, solid, result) for the visible bodies of one part."""
    from hashlib import sha256
    out = []
    try:
        stream, _, history = brep206.extents(Path(path).read_bytes())
        book = brep206.walk(stream)
        visible = brep206.current(book, history)
    except Open:
        return out
    for tag in visible:
        try:
            h = brep206.shape(book, brep206.solid(book, tag))
        except Open:
            continue
        try:
            row = inspect(h)
            row['free'] = any(s.kind in brep206.FREE for s in h.surfaces.values())
            row['relative_volume_error'] = row['volume_error_mm3']/row['volume_mm3']
        except Open as why:
            row = dict(open=str(why))
        except Exception as why:                        # the kernel has its own exceptions
            row = dict(open=f'kernel: {type(why).__name__}')
        out.append((sha256(stream).hexdigest(), tag, row))
    return out


def survey(folder, manifest, workers=3):
    import csv
    from collections import Counter
    from multiprocessing import Pool
    with open(manifest, encoding='utf8', newline='') as file:
        listed = {r['sha256'] for r in csv.DictReader(file) if r['split'] == 'dev' and r['kind'] == 'part'}
    with Pool(workers) as pool:
        rows = sum(pool.map(one, sorted(str(p) for p in Path(folder).iterdir() if p.name in listed), chunksize=4), [])
    built = [r for _, _, r in rows if 'valid' in r]
    return dict(bodies=len(rows), built=len(built), valid=sum(r['valid'] for r in built),
                with_freeform_faces=dict(built=sum(r['free'] for r in built), valid=sum(r['free'] and r['valid'] for r in built)),
                not_valid=[[d[:12], t] for d, t, r in rows if r.get('valid') is False],
                not_built=dict(Counter(r['open'] for _, _, r in rows if 'open' in r)),
                largest_relative_volume_error=float('%.1e' % max(r['relative_volume_error'] for r in built)),
                largest_centroid_error_mm=float('%.1e' % max(r['centroid_error_mm'] for r in built)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('parts', nargs='*', type=Path)
    parser.add_argument('--session2', action='store_true')
    parser.add_argument('--plates', type=Path)
    parser.add_argument('--saves', type=Path)
    parser.add_argument('--survey', nargs=2, type=Path)
    args = parser.parse_args()
    out = {}
    if args.session2:
        out['session2'] = session2()
    if args.saves:
        out['saves'] = saves(args.saves)
    if args.plates:
        out['plates'] = plates(args.plates)
    if args.survey:
        out['survey'] = survey(*args.survey)
    for p in args.parts:
        try:
            out[p.name] = inspect(brep206.shown(p.read_bytes())[1])
        except Open as why:
            out[p.name] = dict(open=str(why))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
