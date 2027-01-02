"""Recognize one analytic STEP plate in millimetres. Operation order is inferred.

Only the solid is authoritative. Labels, colours and the source program's
history do not participate. Open CASCADE is optional until import is requested.
"""
from io import BytesIO
from math import isfinite, tau
from pathlib import Path

from . import generator
from .scope import need


MAX_BYTES = 16 * 1024 * 1024
_MM = 1e-7


def _bounds(shape):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    need(not box.IsVoid() and not box.IsOpen(), 'missing or open STEP bounds')
    coords = box.Get()
    need(all(map(isfinite, coords)), 'non-finite STEP coordinate')
    return coords


def _volume(shape):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props, True, False, False)
    return props.Mass(), list(props.CentreOfMass().Coord())


def _single(shape):
    """A lone solid, possibly wrapped. Never select one member of a compound."""
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopAbs import TopAbs_COMPOUND, TopAbs_SOLID
    from OCP.TopoDS import TopoDS_Iterator, TopoDS_Shape

    need(isinstance(shape, TopoDS_Shape) and not shape.IsNull(), 'missing STEP shape')
    while shape.ShapeType() == TopAbs_COMPOUND:
        children = TopoDS_Iterator(shape)
        need(children.More(), 'empty STEP compound')
        # The iterator borrows the compound's child list. Keep the parent
        # alive until Next(), and take a shape handle independent of Value().
        value = children.Value()
        child = value.Oriented(value.Orientation())
        children.Next()
        need(not children.More(), 'expected one solid without other shapes')
        shape = child
    need(shape.ShapeType() == TopAbs_SOLID and BRepCheck_Analyzer(shape).IsValid(),
         'expected one valid solid')
    return shape


def _axis(direction):
    vector = direction.Coord()
    axes = [i for i, v in enumerate(vector) if abs(v) > 1e-11]
    need(len(axes) == 1, 'expected axis-aligned geometry')
    return axes[0]


def _faces(shape):
    """Keep the planar boundaries and require complete cylindrical walls.

    STEP can split a wall across seams. Combine only equal analytic cylinders
    with the same axial interval. A partial turn cannot describe a Hole.
    """
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cylinder, GeomAbs_Line, GeomAbs_Plane
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_WIRE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    planes, walls, count = [], {}, 0
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    while faces.More():
        face = TopoDS.Face_s(faces.Current())
        faces.Next()
        count += 1
        surface = BRepAdaptor_Surface(face)
        box = _bounds(face)
        wires, loops = TopExp_Explorer(face, TopAbs_WIRE), 0
        while wires.More():
            wires.Next()
            loops += 1
        if surface.GetType() == GeomAbs_Plane:
            planes.append((_axis(surface.Plane().Axis().Direction()), loops, box))
        else:
            need(surface.GetType() == GeomAbs_Cylinder, 'unsupported STEP surface')
            tube = surface.Cylinder()
            need(_axis(tube.Axis().Direction()) == 2 and loops == 1, 'expected vertical cylindrical wall')
            x, y, _ = tube.Location().Coord()
            key = tuple(round(v, 9) for v in (x, y, tube.Radius(), box[2], box[5]))
            walls[key] = walls.get(key, 0.) + surface.LastUParameter() - surface.FirstUParameter()
        edges = TopExp_Explorer(face, TopAbs_EDGE)
        while edges.More():
            curve = BRepAdaptor_Curve(TopoDS.Edge_s(edges.Current()))
            edges.Next()
            if curve.GetType() == GeomAbs_Line:
                _axis(curve.Line().Direction())
            else:
                need(curve.GetType() == GeomAbs_Circle and _axis(curve.Circle().Axis().Direction()) == 2,
                     'unsupported STEP boundary curve')
    need(all(abs(span-tau) < 1e-8 for span in walls.values()), 'partial or repeated cylindrical wall')
    return planes, sorted(walls), count


def _infer(bounds, planes, walls):
    x0, y0, z0, x1, y1, z1 = bounds
    need(max(abs(x0+x1), abs(y0+y1), abs(z0)) <= _MM, 'stock must be centered on XY with base at Z=0')
    width, length, height = (round(v, 9) for v in (x1-x0, y1-y0, z1))
    design = generator.pad(width, length, height)
    # Interior planes parallel to the stock sides must be the four pocket walls.
    sides = [(a, box) for a, _, box in planes
             if a < 2 and abs(abs(box[a])-bounds[3+a]) > _MM]
    floor = None
    if sides:
        xs, ys = (sorted(b[a] for a, b in sides if a == i) for i in (0, 1))
        need(len(xs) == len(ys) == 2 and abs(sum(xs)) <= _MM and abs(sum(ys)) <= _MM,
             'expected one centered rectangular pocket')
        floor = round(sides[0][1][5], 9)
        need(floor < height and all(abs(b[2]) <= _MM and abs(b[5]-floor) <= _MM for _, b in sides),
             'expected a blind rectangular pocket from Z=0')
        design = design.rectangular_pocket(round(xs[1]-xs[0], 9), round(ys[1]-ys[0], 9), floor)

    holes, raised = [], []
    for x, y, radius, lo, hi in walls:
        through = abs(hi-height) <= _MM
        if abs(lo) > _MM:
            need(floor is not None and abs(lo-floor) <= _MM, 'unsupported Hole entry')
            raised.append((x, y, 2*radius, None if through else hi))
        elif abs(x) <= _MM and abs(y) <= _MM and not through:
            design = design.pocket(radius, hi)
        else:
            holes.append((x, y, 2*radius, None if through else hi))
    if not design.recess and holes and all(depth is None for *_, depth in holes):
        from .drill_plan import Plan
        return Plan(width, length, height, tuple(h[:3] for h in holes)).as_design()
    need(len(holes)+len(raised) <= 3 and len(raised) <= 1, 'unsupported Hole count')
    # Stable order, independent of the order of the STEP entities.
    for number, (x, y, diameter, depth) in enumerate(holes, 1):
        if depth is None:
            design = design.hole(x, y, diameter, number=number, positioned=True)
        else:
            design = design.blind_hole(x, y, diameter, depth, number=number)
    if raised:
        x, y, diameter, end = raised[0]
        if end is None:
            design = design.floor_hole(x, y, diameter, number=len(holes)+1)
        else:
            design = design.floor_blind_hole(x, y, diameter, end, number=len(holes)+1)
    return design


def _cut(a, b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopTools import TopTools_ListOfShape

    args, tools = TopTools_ListOfShape(), TopTools_ListOfShape()
    args.Append(a)
    tools.Append(b)
    op = BRepAlgoAPI_Cut()
    op.SetNonDestructive(True)
    op.SetArguments(args)
    op.SetTools(tools)
    op.Build()
    need(op.IsDone(), 'Open CASCADE difference failed')
    shape = op.Shape()
    need(not shape.IsNull() and BRepCheck_Analyzer(shape).IsValid(), 'invalid solid difference')
    return shape


def _rebuild(design):
    """Cut new primitives using only dimensions the generator accepted."""
    dims = design.geometry()
    cuts = tuple(dims[k] for k in ('hole', 'second', 'third') if dims.get(k))
    return _primitives(dims, cuts + dims.get('extra_holes', ()))


def _primitives(dims, cuts):
    """Make an analytic plate independently of CATPart layout and numbering limits."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    def box(w, length, z0, z1):
        return BRepPrimAPI_MakeBox(gp_Pnt(-w/2, -length/2, z0), w, length, z1-z0).Shape()

    def cylinder(x, y, radius, depth):
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        return BRepPrimAPI_MakeCylinder(axis, radius, depth+1).Shape()

    shape = box(dims['width'], dims['length'], 0, dims['height'])
    pocket = dims['pocket']
    if pocket:
        cutter = (cylinder(0, 0, *pocket) if len(pocket) == 2
                  else box(pocket[0], pocket[1], -1, pocket[2]))
        shape = _cut(shape, cutter)
    for x, y, diameter, *limit in cuts:
        shape = _cut(shape, cylinder(x, y, diameter/2, limit[0] if limit else dims['height']+1))
    return _single(shape)


def _same(a, b):
    return all(abs(x-y) <= _MM for x, y in zip(a, b, strict=True))


def _residual(a, b):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    delta = _cut(a, b)
    need(not TopExp_Explorer(delta, TopAbs_FACE).More(), 'STEP difference retains a boundary')
    return abs(_volume(delta)[0])


def _verify(source, design, planes, walls, faces, bounds):
    return _compare(source, _rebuild(design), planes, walls, faces, bounds)


def _compare(source, built, planes, walls, faces, bounds):
    import OCP

    targets, cylinders, _ = _faces(built)
    need(len(walls) == len(cylinders) and all(_same(a, b) for a, b in zip(walls, cylinders)),
         'cylindrical boundaries disagree')
    for axis, loops, box in planes:
        hits = [t for t in targets if t[:2] == (axis, loops) and _same(t[2], box)]
        need(len(hits) == 1, 'unmatched STEP plane or opening')
        targets.remove(hits[0])
    need(not targets, 'missing STEP plane')
    volume, center = _volume(source)
    rebuilt, centroid = _volume(built)
    tolerance = max(1e-6, volume * 1e-10)
    need(isfinite(volume) and volume > 0 and abs(volume-rebuilt) <= tolerance, 'STEP volume mismatch')
    need(_same(center, centroid) and _same(bounds, _bounds(built)), 'STEP centroid or bounds mismatch')

    removed, added = _residual(source, built), _residual(built, source)
    need(removed+added <= tolerance, 'STEP symmetric difference mismatch')
    return dict(engine='Open CASCADE', version=OCP.__version__, volume_mm3=volume,
                centroid_mm=center, bounds_mm=list(bounds), faces=faces,
                source_minus_design_mm3=removed, design_minus_source_mm3=added,
                symmetric_difference_mm3=removed+added, volume_tolerance_mm3=tolerance,
                history_inferred=True, native_edit_verified=False)


def _local(solid):
    bounds = _bounds(solid)
    planes, walls, count = _faces(solid)
    design = _infer(bounds, planes, walls)
    return design, _verify(solid, design, planes, walls, count, bounds)


def recognize(shape, *, normalize=False):
    """Return (Design, report) for one OCCT shape in mm. Never modifies the shape."""
    try:
        from OCP.Standard import Standard_Failure
    except ImportError as exc:
        raise ValueError('STEP recognition requires cadquery-ocp') from exc
    try:
        solid = _single(shape)
        from .step_frame import matrix, placements, transform
        from OCP.gp import gp_Trsf
        if not normalize:
            design, report = _local(solid)
            report.update(normalized=False, local_to_source_mm=matrix(gp_Trsf()))
            return design, report
        # Always apply the same ranking in this mode. A pure translation
        # of an already centered bar must not change its inferred thickness.
        for placement in placements(solid):
            try:
                design, report = _local(transform(solid, placement))
            except ValueError:
                continue
            inverse = placement.Inverted()
            restored = transform(_rebuild(design), inverse)
            delta = _residual(restored, solid) + _residual(solid, restored)
            need(delta <= report['volume_tolerance_mm3'], 'STEP placement mismatch')
            moved = any(not _same(a, b) for a, b in zip(matrix(inverse), matrix(gp_Trsf())))
            report.update(normalized=moved, local_to_source_mm=matrix(inverse),
                          restored_difference_mm3=delta)
            return design, report
        raise ValueError('no supported plate in any rigid frame')
    except (Standard_Failure, RuntimeError, OverflowError) as exc:
        raise ValueError('Open CASCADE could not verify this solid') from exc


def _clean(checks):
    checks.Start()
    while checks.More():
        need(not checks.Value().NbFails(), 'STEP model or transfer check failed')
        checks.Next()


def _load_step(raw):
    """Read one complete exchange. Do not select a solid from a partial transfer."""
    try:
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_Reader
        from OCP.Standard import Standard_Failure
    except ImportError as exc:
        raise ValueError('STEP import requires cadquery-ocp') from exc
    need(0 < len(raw) <= MAX_BYTES, 'expected a nonempty STEP file up to 16 MiB')
    # OCCT can stop at the first END marker and return success even when
    # the file contains a second exchange. Accept one plain Part 21 wrapper.
    raw = raw.strip()
    end = b'END-ISO-10303-21;'
    need(raw.startswith(b'ISO-10303-21;') and raw.endswith(end) and raw.count(end) == 1,
         'expected one complete STEP exchange')
    try:
        reader = STEPControl_Reader()
        need(reader.ReadStream('part.step', BytesIO(raw)) == IFSelect_RetDone, 'invalid STEP stream')
        _clean(reader.WS().ModelCheckList())
        reader.SetSystemLengthUnit(1.0)
        need(reader.NbRootsForTransfer() == 1 and reader.TransferRoots() == 1 and reader.NbShapes() == 1,
             'expected one transferable STEP root')
        _clean(reader.WS().TransferReader().LastCheckList())
        return _single(reader.OneShape())
    except (Standard_Failure, RuntimeError, OverflowError) as exc:
        raise ValueError('Open CASCADE could not read this STEP file') from exc


def read_solid(path):
    path = Path(path)
    need(path.is_file() and not path.is_symlink(), 'expected a regular STEP file')
    with path.open('rb') as stream:
        return _load_step(stream.read(MAX_BYTES+1))


def read(path, *, normalize=False):
    return recognize(read_solid(path), normalize=normalize)


def convert(source, destination, *, normalize=False, rounded=False, tangencies=False, constrain_outline=False,
            polygon=False, slots=False):
    """Recognize, compile, check the emitted solid against STEP, then publish once."""
    from . import editor
    from .mounting_io import publish

    out = Path(destination)
    need(out.suffix.lower() == '.catpart' and not out.exists() and not out.is_symlink(),
         'expected an unused .CATPart destination')
    need(not tangencies or rounded, 'tangencies require a rounded import')
    need(not constrain_outline or rounded, 'outline constraints require a rounded import')
    if slots:
        from . import slot_step
        need(not (polygon or rounded or normalize), 'slot import fits its own placement and stock')
        return slot_step.convert(source, out)
    if polygon or rounded:
        from . import rounded_step
        need(not (polygon and rounded), 'select only one section family')
        need(not normalize, 'polygon import fits a placement' if polygon else 'rounded import already fits a placement')
        return rounded_step.convert(source, out, tangencies=tangencies, constrain_outline=constrain_outline,
                                    polygon=polygon)
    design, comparison = read(source, normalize=normalize)
    raw, result = design.build(verify_structure=True)
    solid = result['solid']
    need(abs(solid['volume_mm3']-comparison['volume_mm3']) <= comparison['volume_tolerance_mm3']
         and _same(solid['centroid_mm'], comparison['centroid_mm']), 'CATPart measurements disagree with STEP')
    dimensions = editor.inspect(raw)['editable_mm']
    need(dimensions, 'no verified driving dimensions')
    publish(out, raw)
    return dict(result, step=comparison, editable_mm=dimensions)
