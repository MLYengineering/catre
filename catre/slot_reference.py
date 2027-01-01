"""Independent cutters and comparisons for slotted plates in the local Pad frame."""
from math import dist

from . import machining, signed_reference, step_import as step
from .scope import need


def cutter(slot, height, margin=1.):
    """Union of three primitives. Independent of the half-circle maps and wire builder."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    (x, y), (a, b) = slot.start, slot.end
    length, radius, depth = dist(slot.start, slot.end), slot.width/2, height+2*margin
    u, v = (a-x)/length, (b-y)/length
    z = gp_Dir(0, 0, 1)
    frame = gp_Ax2(gp_Pnt(x+v*radius, y-u*radius, -margin), z, gp_Dir(u, v, 0))
    solid = BRepPrimAPI_MakeBox(frame, length, slot.width, depth).Shape()
    for point in (slot.start, slot.end):
        axis = gp_Ax2(gp_Pnt(*point, -margin), z)
        cylinder = BRepPrimAPI_MakeCylinder(axis, radius, depth).Shape()
        solid = step._single(BRepAlgoAPI_Fuse(solid, cylinder).Shape())
    return solid


def references(plan):
    """Use vertical-edge fillets, descending drills, then independent slot tools."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    result = signed_reference._stock(plan)
    yield result
    for bore in plan.bores:
        axis = gp_Ax2(gp_Pnt(*bore.center, plan.length+1), gp_Dir(0, 0, -1))
        drill = BRepPrimAPI_MakeCylinder(axis, bore.diameter/2, plan.length+2).Shape()
        result = step._single(step._cut(result, drill))
        yield result
    for slot in plan.slots:
        result = step._single(step._cut(result, cutter(slot, plan.length)))
        yield result


def stored(book, tag):
    """Sew just the specified body, following the saved face and trim charts."""
    from tools import brep206, kernel206

    target, = brep206.refs(book.get(tag))[0]
    shape = brep206.shape(book, brep206.solid(book, target))
    need(not brep206.check(shape, book), 'invalid saved slot shell')
    return step._single(kernel206.body(shape, exact_cylinders=True))


def compare_stages(cgm, plan, bodies):
    from tools import brep206

    book = brep206.walk(cgm)
    checks = []
    for tag, reference in zip(bodies, references(plan), strict=True):
        saved = stored(book, tag)
        checks.append(dict(tag=tag, stored_mm3=step._volume(saved)[0], **machining.compare(reference, saved)))
    return checks, saved
