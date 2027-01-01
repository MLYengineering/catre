"""Trace one inward quarter and its two planar neighbors in the H-206 reconstruction.

    PYTHONPATH="$H206:." python3 -m tools.bounds221 PART.CATPart EXPORTED.step

H206 is a separate directory containing the partner's tools modules. A completed
measurement can still report a failed strict comparison. No boxes are adjusted.
"""
import argparse
import json
from math import dist, pi
from pathlib import Path

from catre import machining, mounting_io, step_import as step
from catre.scope import need


def _parts(shape, kind, cast):
    from OCP.TopExp import TopExp_Explorer
    walk = TopExp_Explorer(shape, kind)
    while walk.More():
        yield cast(walk.Current())
        walk.Next()


def bounds(shape):
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    points = [BRep_Tool.Pnt_s(v).Coord() for v in _parts(shape, TopAbs_VERTEX, TopoDS.Vertex_s)]
    need(points, 'expected vertices')
    return dict(optimal_mm=step._bounds(shape),
                vertices_mm=tuple(op(axis) for op in (min, max) for axis in zip(*points)))


def curve(edge):
    """Measure the bounded 3D curve directly, then the edge holding it."""
    from OCP.Bnd import Bnd_Box
    from OCP.BndLib import BndLib_Add3dCurve
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_BSplineCurve
    c, box = BRepAdaptor_Curve(edge), Bnd_Box()
    BndLib_Add3dCurve.AddOptimal_s(c, 0., box)
    limits = c.FirstParameter(), c.LastParameter()
    row = dict(kind=c.GetType().name, limits_3d=limits, xyz_mm=[c.Value(t).Coord() for t in limits],
               curve_gap_mm=box.GetGap(), curve_box_mm=box.Get(), edge_box_mm=step._bounds(edge))
    if c.GetType() == GeomAbs_BSplineCurve:
        spline = c.BSpline()
        row.update(degree=spline.Degree(), rational=spline.IsRational(),
                   poles_mm=[spline.Pole(i+1).Coord() for i in range(spline.NbPoles())])
    return row


def snapshot(face):
    from OCP.BRepAdaptor import BRepAdaptor_Curve2d
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    edges = []
    for edge in _parts(face, TopAbs_EDGE, TopoDS.Edge_s):
        c = BRepAdaptor_Curve2d(edge, face)
        limits = c.FirstParameter(), c.LastParameter()
        edges.append(dict(curve(edge), limits_2d=limits, uv=[c.Value(t).Coord() for t in limits]))
    need(len(edges) == 4, 'expected four wall trims')
    return dict(bounds(face), uv_box=BRepTools.UVBounds_s(face), edges=sorted(edges, key=lambda e: e['uv']))


def check_trims(before, after):
    """Match uses in the same surface chart even if sewing replaced a 3D curve."""
    need(before['uv_box'] == after['uv_box'], 'wall limits moved')
    shift = 0.
    for a, b in zip(before['edges'], after['edges'], strict=True):
        need(all(a[k] == b[k] for k in ('limits_2d', 'uv', 'limits_3d')), 'trim limits moved')
        shift = max(shift, *(dist(p, q) for p, q in zip(a['xyz_mm'], b['xyz_mm'], strict=True)))
    need(shift <= 1e-12, 'trim endpoint moved')
    return shift


def patch(h, quarter):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS
    from tools import brep206, kernel206, radius207
    shell, = h.solid.shells.values()
    walls = []
    for f in shell:
        if h.surfaces[f.tag].kind == brep206.CYLINDER and radius207.hollow(h, f):
            lo, hi, _, _ = BRepTools.UVBounds_s(kernel206.face(h, f))
            if abs(hi-lo-pi/2) < 1e-12:
                walls.append(f)
    need(1 <= quarter <= len(walls), 'missing inward quarter')
    wall = walls[quarter-1]
    edges = {u.edge for u in wall.loops[0].uses}
    # Keep shell order. A common edge may take its 3D curve from either face.
    faces = {}
    for f in shell:
        surface = h.surfaces[f.tag]
        side = surface.kind == brep206.PLANE and surface.z[2] == 0
        if f is wall or (side and any(u.edge in edges for u in f.loops[0].uses)):
            faces[f.tag] = kernel206.face(h, f)
    need(len(faces) == 3, 'expected two adjacent planar walls')
    before = {tag: snapshot(face) for tag, face in faces.items()}
    sewing = BRepBuilderAPI_Sewing(kernel206.TOLERANCE)
    for face in faces.values():
        sewing.Add(face)
    sewing.Perform()
    need(sewing.NbFreeEdges() == 8 and not sewing.NbMultipleEdges(), 'unexpected patch seams')
    rows = []
    for tag, face in faces.items():
        sewn = TopoDS.Face_s(sewing.Modified(face)) if sewing.IsModified(face) else face
        after = snapshot(sewn)
        shift = check_trims(before[tag], after)
        rows.append(dict(tag=tag, before=before[tag], after=after, max_endpoint_shift_mm=shift))
    return dict(quarter=wall.tag, radius_mm=h.surfaces[wall.tag].radius, faces=rows)


def solids(body, exported):
    """Only closed solids support material differences. Keep the strict verdict separate."""
    left, right = bounds(body), bounds(exported)

    def largest_delta(key):
        return max(abs(a-b) for a, b in zip(left[key], right[key], strict=True))

    need(step._same(step._volume(body)[1], step._volume(exported)[1]), 'centroid mismatch')
    strict = 'passed'
    try:
        machining.compare(body, exported)
    except ValueError as exc:
        if str(exc) != 'centroid or stock mismatch' or step._same(left['optimal_mm'], right['optimal_mm']):
            raise
        strict = str(exc)
    # _residual rejects even a single face with zero volume.
    missing, extra = step._residual(body, exported), step._residual(exported, body)
    need(missing == extra == 0., 'material difference')
    return dict(h206=left, step=right, strict=strict, max_box_delta_mm=largest_delta('optimal_mm'),
                max_vertex_delta_mm=largest_delta('vertices_mm'),
                h206_minus_step_mm3=missing, step_minus_h206_mm3=extra)


def measure(raw, exported, quarter=1):
    from tools import brep206, kernel206
    h = brep206.shown(raw)[1]
    return dict(patch=patch(h, quarter), solids=solids(step._single(kernel206.body(h)), exported))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('part', type=Path)
    parser.add_argument('step', type=Path)
    parser.add_argument('--quarter', type=int, default=1, help='inward quarter in shell order, starting at 1')
    args = parser.parse_args()
    try:
        result = measure(mounting_io.load(args.part), step.read_solid(args.step), args.quarter)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ImportError, OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
