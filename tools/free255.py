"""H-255. Compare the saved plate to an independent construction and check the sketch with the SDK.

python3 -m tools.free255     needs the SDK Git object of H-223, SciPy and cadquery-ocp
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt

from catre import plate_measure, studio
from tools import brep206, bridge223, kernel206 as kernel
from tools.read223 import require


def nominal(size, pocket, holes):
    """The box and cylindrical cuts called for, in mm, independent of the Studio generator."""
    w, length, h = size
    shape = BRepPrimAPI_MakeBox(gp_Pnt(-w/2, -length/2, 0), w, length, h).Shape()
    cuts = [(0, 0, *pocket)] if pocket else []
    cuts.extend((x, y, d/2, limit[0] if limit else h) for x, y, d, *limit in holes)
    for x, y, radius, depth in cuts:
        shape = BRepAlgoAPI_Cut(shape, kernel.cylinder(x, y, 0, radius, depth)).Shape()
    return shape


def solid(raw):
    shape = kernel.body(brep206.shown(raw)[1], 1e-6, exact_cylinders=True)
    require(BRepCheck_Analyzer(shape).IsValid(), 'invalid stored body')
    return shape


def trial(folder, part, size, pocket, holes, held=False):
    raw = (bridge223.ROOT/'examples/features'/(part+'.CATPart')).read_bytes()
    source = solid(raw)
    expected, states = list(holes), {}
    for step in ('rewrite', 'move', 'resize'):
        plan, notes = studio.read(raw)
        require(not notes, 'incomplete input')
        if step != 'rewrite':
            key, i = ('x', 0) if step == 'move' else ('diameter', 2)
            plan['operations'][-1][key] += 1
            changed = list(expected[-1])
            changed[i] += 1
            expected[-1] = tuple(changed)
        raw, report = studio.write(plan)
        require(report['route'] == 'complete' and not {'dimensioned', 'not_dimensioned'} & report.keys(), 'binding changed')
        plate_measure.check(raw, width=size[0], length=size[1], height=size[2], pocket=pocket,
                            hole=expected[0], second=expected[1] if len(expected) == 2 else None)
        body = solid(raw)
        delta = kernel.difference(body, nominal(size, pocket, expected))
        require(max(map(abs, delta)) < 1e-6, 'saved cut differs from the requested cut')
        original = kernel.difference(body, source)
        if step == 'rewrite':
            require(max(map(abs, original)) < 1e-6, 'original body changed')
        elif step == 'move':
            require(min(original) > 1 and abs(original[0]-original[1]) < 1e-6, 'missed equal-volume move')
        (folder/step).write_bytes(raw)
        states[step] = dict(holes_mm=expected.copy(), vs_nominal_mm3=[round(x, 6) for x in delta],
                            vs_input_mm3=[round(x, 6) for x in original])
    for step, records in bridge223.worker('sdk', folder, *states).items():
        state = states[step]
        offsets = []
        for record, (x, y, diameter, *_) in zip(records, state['holes_mm'], strict=True):
            actual = [(o['axis'], o['mm']) for o in record['offsets']]
            want = list(zip(bridge223.AXES, (abs(x), abs(y)))) if held else []
            require(actual == want and record['mm'] == diameter, 'wrong axis distance or diameter')
            offsets.append(actual)
        state['offsets_mm'] = offsets
    return states


def run():
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        bridge223.unpack(root, ('sdk',))
        folder = root/'parts'
        folder.mkdir()
        stock = (180, 100, 25)
        pocket = (15, 10)
        through = [(-55, -25, 10)]
        return dict(sdk=bridge223.PINS['sdk'], native_edit_verified=False,
                    K13=trial(folder, 'K13_blind', (140, 80, 16), None, [(-22, 13, 14, 9)]),
                    K18=trial(folder, 'K18_two_holes', stock, None, [(-65, -25, 10, 12), (-30, -25, 10)]),
                    K19=trial(folder, 'K19_pocket_hole', stock, pocket, through),
                    K20=trial(folder, 'K20_positioned', stock, pocket, through, held=True))


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, allow_nan=False))
