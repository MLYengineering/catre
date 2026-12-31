"""H-175. Generate an independent synthetic STEP example for the import walkthrough."""
from pathlib import Path
from tempfile import TemporaryDirectory


def _prism(x, y, z, width, length, height):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt, gp_Vec

    wire = BRepBuilderAPI_MakePolygon()
    for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        wire.Add(gp_Pnt(x+i*width/2, y+j*length/2, z))
    wire.Close()
    face = BRepBuilderAPI_MakeFace(wire.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, height)).Shape()


def _bore(x, y, radius, end):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    # The source surface axis can point in either direction.
    axis = gp_Ax2(gp_Pnt(x, y, end), gp_Dir(0, 0, -1))
    return BRepPrimAPI_MakeCylinder(axis, radius, end+1).Shape()


def _cut(part, *tools):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut

    for tool in tools:
        part = BRepAlgoAPI_Cut(part, tool).Shape()
    return part


def sample(*, height=20, recess=6):
    """Make the floor bore first, before opening the Pocket. STEP carries no feature order."""
    return _cut(_prism(0, 0, 0, 180, 110, height),
                _bore(10, 4, 5, height+1), _bore(53, -23, 6, 10), _bore(-56, 24, 4, 9),
                _prism(0, 0, -1, 52, 32, recess+1))


def write_step(shape, path):
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    writer = STEPControl_Writer()
    if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone or writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError('failed to construct synthetic STEP control')


def _moments(shape):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass(), props.CentreOfMass().Coord()


def measure_pair(original, edited, *, cadmpeg=None):
    """Check only the two published synthetic requests. Never include a path or a digest."""
    import OCP
    from tools import floor168
    result = dict(hypothesis='H-175', native_edit_verified=False, history_inferred=True,
                  kernel=OCP.__version__, source='synthetic STEP', states=[])
    for path, height, recess in ((original, 20, 6), (edited, 23, 8)):
        expected = dict(width=180, length=110, height=height, pocket=(52, 32, recess),
                        hole=(-56, 24, 8, 9), second=(53, -23, 12, 10), third=(10, 4, 10))
        target = _moments(sample(height=height, recess=recess))
        row = floor168.compare(path.read_bytes(), expected, target, True, cadmpeg)
        result['states'].append(row)
    return result


def main():
    """Only the example path is written. Do not overwrite an existing design."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, nargs='?', help='write a new synthetic STEP example')
    parser.add_argument('--check', type=Path, nargs=2, metavar=('ORIGINAL', 'EDITED'))
    parser.add_argument('--cadmpeg', help='optional Rust executable for the example pair')
    args = parser.parse_args()
    if args.check:
        import json
        if args.output:
            parser.error('choose example generation or pair measurement')
        print(json.dumps(measure_pair(*args.check, cadmpeg=args.cadmpeg), indent=2, allow_nan=False))
        return
    if not args.output or args.cadmpeg:
        parser.error('give an example path or use --check')
    target = args.output
    if target.suffix.lower() not in ('.step', '.stp') or target.exists():
        parser.error('expected an unused .step or .stp path')
    with TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder)/'control.step'
        write_step(sample(), temp)
        target.hardlink_to(temp)


if __name__ == '__main__':
    main()
