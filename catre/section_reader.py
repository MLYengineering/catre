"""Infer a prismatic operation sequence from a STEP solid, then discard source topology."""
from math import hypot, tau

from . import section_profile as sketch, step_frame as frame, step_import as step
from .machining import Bore, Plan, Recess, Slot, compare
from .scope import need


def _faces(shape):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    walk = TopExp_Explorer(shape, TopAbs_FACE)
    while walk.More():
        face = TopoDS.Face_s(walk.Current())
        yield face, BRepAdaptor_Surface(face)
        walk.Next()


def _axes(shape):
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder
    candidates = []
    for _, surface in _faces(shape):
        if surface.GetType() == GeomAbs_Cylinder:
            axis = frame._line(surface.Cylinder().Axis())
            if not any(frame._parallel(axis, v) for v in candidates):
                candidates.append(axis)
        else:
            need(surface.GetType() == GeomAbs_Plane, 'unsupported curved face')
    need(1 <= len(candidates) <= 3, 'expected one to three cylinder directions')
    return candidates


def _placement(shape, z):
    from OCP.gp import gp_Trsf
    seed = min(range(3), key=lambda i: (round(abs(z[i]), 8), i))
    horizontal = tuple(int(i == seed)-z[i]*z[seed] for i in range(3))
    x = tuple(v/hypot(*horizontal) for v in horizontal)
    y = frame._cross(z, x)
    t = gp_Trsf()
    t.SetValues(*x, 0., *y, 0., *z, 0.)
    a,b,c,d,e,_ = step._bounds(frame.transform(shape, t))
    t.SetValues(*x, -(a+d)/2, *y, -(b+e)/2, *z, -c)
    return t


def _inners(face):
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_WIRE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    outer = BRepTools.OuterWire_s(face)
    it = TopExp_Explorer(face, TopAbs_WIRE)
    while it.More():
        wire = TopoDS.Wire_s(it.Current())
        it.Next()
        if not wire.IsSame(outer):
            yield wire


def _profile(face, *, exterior=False):
    from OCP.BRepTools import BRepTools
    kind, section = sketch.recover(BRepTools.OuterWire_s(face))
    need(kind == 'profile' or (exterior and kind == 'crown'), 'unsupported section profile')
    return section


def _candidate(shape, pose):
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_REVERSED

    local = frame.transform(shape, pose)
    height = round(step._bounds(local)[5], 9)
    ends, other, floors = [], [], []
    for face, surface in _faces(local):
        bounds = step._bounds(face)
        if surface.GetType() == GeomAbs_Plane:
            if abs(bounds[5]-bounds[2]) > sketch.EPS:
                continue
            z = round(bounds[2], 9)
            if abs(z) < sketch.EPS or abs(z-height) < sketch.EPS:
                ends.append(face)
            else:
                top = surface.Plane().Axis().Direction().Z() > 0
                if face.Orientation() == TopAbs_REVERSED:
                    top = not top
                floors.append(Recess(_profile(face), round(height-z if top else z, 9), top))
        else:
            cylinder = surface.Cylinder()
            axis = step._axis(cylinder.Axis().Direction())
            if axis != 2:
                need(abs(surface.LastUParameter()-surface.FirstUParameter()-tau) < sketch.EPS,
                     'partial transverse cylinder')
                x = cylinder.Location().Coord()
                center = tuple(round(v, 9) for i, v in enumerate(x) if i != axis)
                span = round(bounds[axis], 9), round(bounds[axis+3], 9)
                other.append(Bore(axis, center, round(2*cylinder.Radius(), 9), span))
    need(len(ends) == 2, 'expected two planar ends')
    # The uncut end has fewer inner wires. A missing or wrongly oriented
    # floor will be rejected by the full material comparison.
    cap = min(ends, key=lambda face: len(list(_inners(face))))
    pockets = sorted(floors, key=lambda p: (p.top, p.depth, min(c.xy for c in p.section)))
    bores, slots = list(other), []
    for wire in _inners(cap):
        kind, data = sketch.recover(wire)
        if kind == 'hole':
            bores.append(Bore(2, *data))
        elif kind == 'slot':
            slots.append(Slot(*data))
        else:
            need(kind == 'profile', 'unsupported recess profile')
            pockets.append(Recess(data))
    need(len(bores)+len(slots)+len(pockets) <= 64, 'too many cuts')
    return Plan(height, _profile(cap, exterior=True), tuple(pockets),
                tuple(sorted(bores, key=lambda b: (b.axis, b.center, b.span))),
                tuple(sorted(slots, key=lambda s: (s.start, s.end))),
                tuple(tuple(row) for row in frame.matrix(pose.Inverted())))


def _placements(shape, rectangular):
    # Preserve the existing frame and row order when already usable. If
    # the projection is oblique to the stock, try its actual side planes.
    from OCP.Standard import Standard_Failure
    for axis in _axes(shape):
        try:
            yield _placement(shape, axis)
        except (ValueError, RuntimeError, Standard_Failure, ArithmeticError):
            continue
    if rectangular:
        yield from frame.placements(shape)


def recognize(source, *, rectangular=False):
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    from OCP.Standard import Standard_Failure
    try:
        # Some exporters split a planar end cap at every thickness transition.
        # Fit on the unified copy but require agreement with the untouched input.
        solid = step._single(source)
        join = ShapeUpgrade_UnifySameDomain(solid, True, True, False)
        join.SetSafeInputMode(True)
        join.Build()
        shape = step._single(join.Shape())
        for pose in _placements(shape, rectangular):
            try:
                plan = _candidate(shape, pose)
                if rectangular:
                    need(isinstance(plan.section, tuple) and len(plan.section) == 4,
                         'expected rectangular stock')
                    xs, ys = zip(*(c.xy for c in plan.section))
                    if len(set(xs)) != 2 or len(set(ys)) != 2:
                        continue
                built = plan.solid()
                report = compare(solid, built)
                return plan, report
            except (ValueError, RuntimeError, Standard_Failure, ArithmeticError):
                continue
        raise ValueError('no verified machining plan for this solid')
    except (RuntimeError, Standard_Failure, ArithmeticError) as exc:
        raise ValueError('could not verify STEP solid') from exc
