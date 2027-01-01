"""H-180. Independent Open CASCADE mounting block and analytic volume in mm."""
from itertools import product
from math import isfinite, pi


def volume(*, outer_r=5, inner_r=7, pocket_depth=14, wall_d=6):
    """Analytic volume while the side bore opens entirely into the Pocket."""
    if not all(type(v) in (float, int) and isfinite(v)
               for v in (outer_r, inner_r, pocket_depth, wall_d)):
        raise ValueError('expected finite dimensions')
    if not (0 <= outer_r <= 18 and 0 <= inner_r < 25):
        raise ValueError('corner rounds outside the control geometry')
    if not (0 < wall_d < 14 and 7 + wall_d/2 < pocket_depth < 24):
        raise ValueError('keep the bore between the pocket floor and the top')
    # Each rounded rectangle loses four squares less four quarter circles.
    stock = (120*86 - (4-pi)*outer_r**2) * 24
    pocket = (80*50 - (4-pi)*inner_r**2) * pocket_depth
    bolts = 4 * pi * 4**2 * 24
    wall = pi * (wall_d/2)**2 * (43-25)
    return stock - pocket - bolts - wall


def _rounded_box(width, length, bottom, top, radius, *, corner_radii=None):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt

    shape = BRepPrimAPI_MakeBox(gp_Pnt(-width/2, -length/2, bottom), width, length, top-bottom).Shape()
    if not radius:
        return shape
    edges = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, TopAbs_EDGE, edges)
    fillet = BRepFilletAPI_MakeFillet(shape)
    for i in range(1, edges.Extent()+1):
        edge = TopoDS.Edge_s(edges.FindKey(i))
        line = BRepAdaptor_Curve(edge).Line()
        if abs(line.Direction().Z()) == 1:
            point = line.Location()
            corner = (-1 if point.X() < 0 else 1, -1 if point.Y() < 0 else 1)
            fillet.Add((corner_radii or {}).get(corner, radius), edge)
    fillet.Build()
    if not fillet.IsDone():
        raise ValueError('control fillet failed')
    return fillet.Shape()


def block(*, outer_r=5, inner_r=7, pocket_depth=14, wall_d=6):
    """Return one 120 × 86 × 24 solid, centered in XY, with base at Z=0.

    Four Ø8 fasteners at (±50, ±33) pass through Z. The centered 80 × 50
    pocket opens from Z=24. A bore at X=0, Z=17 traverses the front wall
    from Y=-43 to Y=-25 and leaves the rear wall intact.
    """
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    volume(outer_r=outer_r, inner_r=inner_r, pocket_depth=pocket_depth, wall_d=wall_d)
    shape = _rounded_box(120, 86, 0, 24, outer_r)
    cutters = [_rounded_box(80, 50, 24-pocket_depth, 25, inner_r)]
    for x, y in product((-50, 50), (-33, 33)):
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        cutters.append(BRepPrimAPI_MakeCylinder(axis, 4, 26).Shape())
    front = gp_Ax2(gp_Pnt(0, -44, 17), gp_Dir(0, 1, 0))
    cutters.append(BRepPrimAPI_MakeCylinder(front, wall_d/2, 20).Shape())
    for cutter in cutters:
        cut = BRepAlgoAPI_Cut(shape, cutter)
        if not cut.IsDone():
            raise ValueError('control cut failed')
        shape = cut.Shape()

    solids = TopExp_Explorer(shape, TopAbs_SOLID)
    if not solids.More():
        raise ValueError('control has no solid')
    solid = TopoDS.Solid_s(solids.Current())
    solids.Next()
    if solids.More() or not BRepCheck_Analyzer(solid).IsValid():
        raise ValueError('expected one valid control solid')
    return solid
