"""Optional M6 reference. Build a separate Open CASCADE solid from design dimensions."""
from math import hypot, isclose


def check(measured, *, width, length, height, pocket=None, hole=None):
    """Compare final CGM volume, signed centroid and bounds with an independent B-rep."""
    import OCP
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.GProp import GProp_GProps
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    def dimension(v):
        return type(v) in (float, int) and .01 <= v <= 100000

    if not all(map(dimension, (width, length, height))):
        raise ValueError('invalid stock')
    stock = BRepPrimAPI_MakeBox(gp_Pnt(-width/2, -length/2, 0), width, length, height).Shape()

    def cut(shape, x, y, radius, depth):
        if not (abs(x)+radius < width/2 and abs(y)+radius < length/2):
            raise ValueError('cut reaches edge')
        # Extend past the entrance by 1 mm to avoid coincident end faces.
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        tool = BRepPrimAPI_MakeCylinder(axis, radius, depth+1).Shape()
        op = BRepAlgoAPI_Cut(shape, tool)
        if not op.IsDone():
            raise ValueError('Open CASCADE cut failed')
        return op.Shape()

    if pocket is not None:
        radius, depth = pocket
        if not (dimension(radius) and dimension(depth) and depth < height):
            raise ValueError('invalid blind pocket')
        stock = cut(stock, 0, 0, radius, depth)
    if hole is not None:
        x, y, diameter = hole
        if not dimension(diameter) or (pocket is not None and hypot(x, y) <= radius+diameter/2):
            raise ValueError('invalid through hole')
        stock = cut(stock, x, y, diameter/2, height+1)
    if stock.IsNull() or not BRepCheck_Analyzer(stock).IsValid():
        raise ValueError('invalid Open CASCADE solid')

    props, box = GProp_GProps(), Bnd_Box()
    BRepGProp.VolumeProperties_s(stock, props, True, False, False)
    BRepBndLib.AddOptimal_s(stock, box, False, False)
    result = dict(engine='Open CASCADE', version=OCP.__version__, volume_mm3=props.Mass(),
                  centroid_mm=list(props.CentreOfMass().Coord()), bounds_mm=list(box.Get()))
    try:
        solid = measured['solid']
        if not isclose(result['volume_mm3'], solid['volume_mm3'], abs_tol=1e-6, rel_tol=1e-10):
            raise ValueError('Open CASCADE volume mismatch')
        for field in ('centroid_mm', 'bounds_mm'):
            if not all(isclose(a, b, abs_tol=1e-7, rel_tol=0)
                       for a, b in zip(result[field], solid[field], strict=True)):
                raise ValueError('Open CASCADE mismatch in '+field)
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError('incomplete solid measurement') from exc
    return result
