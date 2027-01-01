"""H-218 control. Compare the saved cuts to fillets on a sharp extrusion."""
from . import machining, section_solid, step_import
from .check_document import read_regions
from .scope import need


def _stock(plan):
    """Fillet the vertical edges of a sharp solid, without using the sketch arc code."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt, gp_Vec

    polygon = BRepBuilderAPI_MakePolygon()
    radii = {}
    for corner in plan.section:
        polygon.Add(gp_Pnt(*corner.xy, 0.))
        radii[corner.xy] = corner.radius
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    body = BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, plan.length)).Shape()
    if not any(radii.values()):
        return step_import._single(body)
    edges = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(body, TopAbs_EDGE, edges)
    fillet = BRepFilletAPI_MakeFillet(body)
    for i in range(1, edges.Extent()+1):
        edge = TopoDS.Edge_s(edges.FindKey(i))
        line = BRepAdaptor_Curve(edge).Line()
        if abs(line.Direction().Z()) == 1:
            xy = line.Location().Coord()[:2]
            need(xy in radii, 'unmatched vertical edge')
            fillet.Add(radii.pop(xy), edge)
    need(not radii, 'missing control fillet')
    fillet.Build()
    need(fillet.IsDone(), 'control fillet failed')
    return step_import._single(fillet.Shape())


def compare_stages(raw, plan, bodies):
    """Cut each hole from above. Read each saved shell by its history tag."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    cgm = read_regions(raw)[20].payload
    need(len(bodies) == 1+len(plan.bores), 'missing intermediate result')
    reference = _stock(plan)
    stages = []
    for i, tag in enumerate(bodies):
        if i:
            bore = plan.bores[i-1]
            axis = gp_Ax2(gp_Pnt(*bore.center, plan.length+1), gp_Dir(0, 0, -1))
            cutter = BRepPrimAPI_MakeCylinder(axis, bore.diameter/2, plan.length+2)
            reference = step_import._single(BRepAlgoAPI_Cut(reference, cutter.Shape()).Shape())
        shell = section_solid.read(cgm, tag)
        stored = step_import._single(section_solid.solid_from_readback(shell))
        result = machining.compare(reference, stored)
        stages.append(dict(tag=tag, stored_mm3=step_import._volume(stored)[0], **result))
    return stages
