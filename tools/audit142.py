"""H-142. Run both edit orders and independent observations before a cold build."""
import argparse
import json
from math import copysign

from catre.check_document import read_regions
from catre.display_mesh import f32
from catre.scope import need
from tools import (audit141, combine142, display90, k20, material142, mesh142,
                   reader142, solid141)

STARTS = ('base', 'equal', 'mirror', 'positive', 'coincident')


def _fresh(name, xy, height):
    identity = (k20.Identity(1797811200, 19001) if name in k20.CASES
                else k20.Identity(1797811201, 25734, line_id=8000))
    return k20.create(k20.Plate(k20.Block(180, 100, height), 15, 10),
                      k20.Through(*xy, 10), identity, positioned=True)


def _translation_errors(before, after, dx, dy):
    def points(raw):
        scene = read_regions(read_regions(raw)[36].payload)[12].payload
        return display90._coordinates(scene, 7+2*47+45+41)[0]

    old, new = points(before), points(after)
    moved = [(p, q) for p, q in zip(old, new, strict=True) if p != q]
    need(len(moved) == 96, 'unexpected moved sample count')
    return sum(f32((x+dx, y+dy, z)) != p for (x, y, z), p in moved)


def _controls(before, after, start, end, height, step):
    result = {}
    for kind, raw, expected in zip(('old_display', 'old_cgm'), reader142.mixed(before, after),
                                   (start, end), strict=True):
        try:
            combine142._offset(raw, height, 118, abs(start[0]))
        except ValueError:
            pass
        else:
            raise ValueError('accepted mixed state')
        row = dict(refused=True)
        if step:
            measurement = solid141.step(step, raw, expected, height=height)
            row['step_xy_mm'] = measurement['inferred_xy_mm']
        result[kind] = row
    return result


def trial(name, axis, *, solid=False, mesh=False, cadmpeg=None, step=None):
    raw = audit141.build(name, 25)
    start = audit141.CASES[name]
    end = tuple(copysign(abs(v)-5, v) if i == axis else v for i, v in enumerate(start))
    raised, moved, both = combine142.combine(raw, (118, 120)[axis], abs(end[axis]))
    dx, dy = (b-a for a, b in zip(start, end))
    result = dict(start_mm=list(start), end_mm=list(end), same_bytes_both_orders=True,
                  both_inverses=True, file_size_delta=len(both)-len(raw),
                  rounded_translation_errors=_translation_errors(raised, both, dx, dy))
    controls = name == 'base' and axis == 0
    for height, before, after in ((25, raw, moved), (27, raised, both)):
        row = {}
        if controls:
            row['controls'] = _controls(before, after, start, end, height, step)
        if solid:
            row['material'] = material142.compare(before, after, start, end, height)
        if mesh:
            row['mesh'] = mesh142.compare(before, after, start, end, height)
        if cadmpeg:
            row['cadmpeg'] = reader142.compare(cadmpeg, before, after, start, end, height,
                                               controls=controls)
        if step:
            row['step'] = solid141.step(step, after, end, height=height)
        if row:
            result[str(height)] = row
    # Nothing from the cold generator can influence the two edits or controls.
    for raw, xy, h in ((raised, start, 27), (moved, end, 25), (both, end, 27)):
        need(raw == _fresh(name, xy, h), 'cold build mismatch')
    return dict(result, exact_cold_builds=True)


def report(**options):
    cases = {f'{name}_{letter}': trial(name, axis, **options)
             for name in STARTS for axis, letter in enumerate('xy')}
    return dict(hypothesis='H-142', native_edit_verified=False, cases=cases)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--solid', action='store_true', help='measure both crescents with CadQuery')
    cli.add_argument('--mesh', action='store_true', help='read cap triangles with the pinned reader and VTK')
    cli.add_argument('--cadmpeg', help='trusted cadmpeg 1fed334 build for axis and surface origins')
    cli.add_argument('--step', help='trusted STEP-enabled cadmpeg 0.7.15 build')
    print(json.dumps(report(**vars(cli.parse_args())), indent=2, allow_nan=False))
