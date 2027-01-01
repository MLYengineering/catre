"""Optional M6 reference. Build a separate Open CASCADE solid from design dimensions."""
from fractions import Fraction
from math import hypot, isclose, isfinite, tau


def _rims(shape):
    """Measure circular edges on cylindrical faces, once per opening and floor."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    faces = TopExp_Explorer(shape, TopAbs_FACE)
    rims = []
    while faces.More():
        face = TopoDS.Face_s(faces.Current())
        faces.Next()
        if BRepAdaptor_Surface(face).GetType() != GeomAbs_Cylinder:
            continue
        edges = TopExp_Explorer(face, TopAbs_EDGE)
        while edges.More():
            curve = BRepAdaptor_Curve(TopoDS.Edge_s(edges.Current()))
            edges.Next()
            if curve.GetType() == GeomAbs_Circle:
                if not isclose(curve.LastParameter()-curve.FirstParameter(), tau):
                    raise ValueError('Open CASCADE split rim')
                circle = curve.Circle()
                x, y, z = circle.Location().Coord()
                rims.append([x, y, circle.Radius(), z])
    return sorted(rims)


def _window_corners(shape, width, length):
    """Measure vertices of vertical interior planes, excluding cylindrical seams."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_VERTEX, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    corners = set()
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    while faces.More():
        face = TopoDS.Face_s(faces.Current())
        faces.Next()
        surface = BRepAdaptor_Surface(face)
        if surface.GetType() != GeomAbs_Plane or surface.Plane().Axis().Direction().Z() != 0:
            continue
        vertices = TopExp_Explorer(face, TopAbs_VERTEX)
        while vertices.More():
            vertex = TopoDS.Vertex_s(vertices.Current())
            vertices.Next()
            x, y, z = BRep_Tool.Pnt_s(vertex).Coord()
            if abs(x) < width/2 and abs(y) < length/2:
                corners.add((x, y, z))
    if len(corners) != 8:
        raise ValueError('Open CASCADE rectangular Pocket corner count')
    return sorted(map(list, corners))


def check(measured, *, width, length, height, pocket=None, hole=None, second=None, third=None, extra_holes=()):
    """Compare volume, signed centroid, bounds, rectangular corners and rims with a B-rep."""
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

    openings, window = [], None

    def subtract(shape, tool):
        op = BRepAlgoAPI_Cut(shape, tool)
        if not op.IsDone():
            raise ValueError('Open CASCADE cut failed')
        return op.Shape()

    def cut(shape, x, y, radius, depth, *, final=False):
        if not all(type(v) in (float, int) and isfinite(v) for v in (x, y)):
            raise ValueError('invalid center')
        if not (abs(x)+radius < width/2 and abs(y)+radius < length/2):
            raise ValueError('cut reaches edge')
        if any(hypot(x-u, y-v) <= r+radius for u, v, r in openings):
            raise ValueError('overlapping cuts')
        if window:
            a, b, _ = window
            u, v = min(a/2, max(x, -a/2)), min(b/2, max(y, -b/2))
            if hypot(x-u, y-v) <= radius:
                # Only a final cylinder strictly within the opening
                # is allowed to cross the prism. Let the kernel trim it.
                clearance = Fraction(str(radius)) + Fraction(1, 500)
                if not (final and depth > window[2] and
                        abs(Fraction(str(x)))+clearance < Fraction(str(a))/2 and
                        abs(Fraction(str(y)))+clearance < Fraction(str(b))/2):
                    raise ValueError('overlapping cuts')
        openings.append((x, y, radius))
        # Extend past the entrance by 1 mm to avoid coincident end faces.
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        tool = BRepPrimAPI_MakeCylinder(axis, radius, depth+1).Shape()
        return subtract(shape, tool)

    if pocket is not None and len(pocket) == 3:
        window = pocket
        a, b, depth = window
        if not (all(map(dimension, window)) and a < width and b < length and depth < height):
            raise ValueError('invalid rectangular Pocket')
        tool = BRepPrimAPI_MakeBox(gp_Pnt(-a/2, -b/2, -1), a, b, depth+1).Shape()
        stock = subtract(stock, tool)
    elif pocket is not None:
        radius, depth = pocket
        if not (dimension(radius) and dimension(depth) and depth < height):
            raise ValueError('invalid blind pocket')
        stock = cut(stock, 0, 0, radius, depth)
    if second is not None and hole is None:
        raise ValueError('second Hole requires a first Hole')
    if third is not None and second is None:
        raise ValueError('third Hole requires a second Hole')
    blind = False
    bores = [b for b in (hole, second, third) if b is not None]
    if extra_holes:
        if pocket is not None or len(bores) != 3 or any(len(b) != 3 for b in (*bores, *extra_holes)):
            raise ValueError('expected a plain through-drilled Pad')
        bores.extend(extra_holes)
    for i, bore in enumerate(bores):
        x, y, diameter, *limit = bore
        if not dimension(diameter):
            raise ValueError('invalid hole diameter')
        # A through tool extends out of the stock. A fourth coordinate
        # stops a blind tool exactly on its requested floor.
        depth = height+1
        if limit:
            depth, = limit
            if not dimension(depth) or depth >= height:
                raise ValueError('invalid blind Hole depth')
            blind = True
        stock = cut(stock, x, y, diameter/2, depth, final=i == len(bores)-1)
    if stock.IsNull() or not BRepCheck_Analyzer(stock).IsValid():
        raise ValueError('invalid Open CASCADE solid')

    props, box = GProp_GProps(), Bnd_Box()
    BRepGProp.VolumeProperties_s(stock, props, True, False, False)
    BRepBndLib.AddOptimal_s(stock, box, False, False)
    result = dict(engine='Open CASCADE', version=OCP.__version__, volume_mm3=props.Mass(),
                  centroid_mm=list(props.CentreOfMass().Coord()), bounds_mm=list(box.Get()),
                  rims=_rims(stock))
    if len(result['rims']) != 2*len(openings):
        raise ValueError('Open CASCADE rim count')
    if window:
        result['window_corners'] = _window_corners(stock, width, length)
    try:
        solid = measured['solid']
        if not isclose(result['volume_mm3'], solid['volume_mm3'], abs_tol=1e-6, rel_tol=1e-10):
            raise ValueError('Open CASCADE volume mismatch')
        for field in ('centroid_mm', 'bounds_mm'):
            if not all(isclose(a, b, abs_tol=1e-7, rel_tol=0)
                       for a, b in zip(result[field], solid[field], strict=True)):
                raise ValueError('Open CASCADE mismatch in '+field)
        fields = ['window_corners'] if window else []
        if 'rims' in solid or second is not None or blind or window:
            fields.append('rims')
        for field in fields:
            observed = sorted(solid[field])
            if len(observed) != len(result[field]) or not all(
                    isclose(a, b, abs_tol=1e-7, rel_tol=0)
                    for expected, actual in zip(result[field], observed)
                    for a, b in zip(expected, actual, strict=True)):
                label = 'rim' if field == 'rims' else 'rectangular Pocket corner'
                raise ValueError('Open CASCADE '+label+' mismatch')
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError('incomplete solid measurement') from exc
    return result
