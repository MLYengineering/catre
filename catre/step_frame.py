"""Fit a rigid, right-handed plate frame to planar and cylindrical STEP faces."""
from math import dist

from .scope import need


def transform(shape, placement):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    return BRepBuilderAPI_Transform(shape, placement, True).Shape()


def matrix(placement):
    """Three rows mapping local CATPart points to STEP coordinates in mm."""
    return [[placement.Value(i, j) for j in range(1, 5)] for i in range(1, 4)]


def _dot(a, b):
    return sum(i*j for i, j in zip(a, b, strict=True))


def _cross(a, b):
    x, y, z = a
    u, v, w = b
    return (y*w-z*v, z*u-x*w, x*v-y*u)


def _line(axis):
    v = axis.Direction().Coord()
    largest = max(range(3), key=lambda i: abs(v[i]))
    return tuple(c if v[largest] >= 0 else -c for c in v)


def _parallel(a, b):
    return min(dist(a, b), dist(a, tuple(-x for x in b))) <= 1e-10


def _directions(shape):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    faces = TopExp_Explorer(shape, TopAbs_FACE)
    axes, bore = [], None
    while faces.More():
        surface = BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
        faces.Next()
        if surface.GetType() == GeomAbs_Cylinder:
            v = _line(surface.Cylinder().Axis())
            need(bore is None or _parallel(v, bore), 'nonparallel cylinder axes')
            bore = v
        else:
            need(surface.GetType() == GeomAbs_Plane, 'unsupported STEP surface')
            v = _line(surface.Plane().Axis())
            if not any(_parallel(v, a) for a in axes):
                need(len(axes) < 3 and all(abs(_dot(v, a)) < 1e-10 for a in axes),
                     'expected three perpendicular stock directions')
                axes.append(v)
    need(len(axes) == 3, 'missing rectangular stock directions')
    return axes, bore


def placements(shape):
    """Candidate source-to-local transforms. A blind cut determines which face is first."""
    from OCP.gp import gp_Trsf
    from .step_import import _bounds

    axes, bore = _directions(shape)
    candidates = []
    for z in axes:
        if bore is not None and not _parallel(z, bore):
            continue
        x = max((v for v in axes if v != z), key=lambda v: (abs(v[0]), abs(v[1]), v))
        for sign in (1, -1):
            normal = tuple(sign*i for i in z)
            y = _cross(normal, x)
            t = gp_Trsf()
            t.SetValues(*x, 0., *y, 0., *normal, 0.)
            a,b,c,d,e,f = _bounds(transform(shape, t))
            t.SetValues(*x, -(a+d)/2, *y, -(b+e)/2, *normal, -c)
            # If no Hole or Pocket selects a direction, take the thinnest
            # dimension. Prefer +Z and +X for ties, independently of face order.
            candidates.append(((round(f-c, 8), -normal[2], -normal[1], -normal[0]), t))
    need(candidates, 'cylinder axis does not match the stock')
    for _, t in sorted(candidates, key=lambda item: item[0]):
        yield t
