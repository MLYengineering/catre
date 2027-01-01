"""M5 offline benchmark. Count geometry, layouts and optional kernel checks separately."""
import argparse
from collections import Counter
import json

from catre.generator import pad
from catre.product import Identity
from catre.scope import need
from tools import plate_reference


def designs():
    """Twenty geometries per layout. Geometry keys exclude identities and bindings."""
    for n in range(20):
        for j, layout in enumerate(('Pad', 'Pocket', 'Hole', 'Pocket+Hole', 'Pocket+PositionedHole')):
            design = pad(150+3*n+j, 88+4*(n % 6), 16+n % 8)
            if 'Pocket' in layout:
                design = design.pocket(10+n % 7, 5+n % 5)
            if 'Hole' in layout:
                x = (-1 if n % 2 else 1)*(41+n % 9)
                y = (-1 if n % 4 < 2 else 1)*(15+n % 11)
                design = design.hole(x, y, 8+2*(n % 4), positioned='Positioned' in layout)
            yield layout, design


def survey(*, kernel=False):
    counts, signed, shapes = Counter(), set(), set()
    reference = None
    for layout, design in designs():
        dims = design.geometry()
        key = tuple(dims.values())
        need(key not in shapes, 'duplicate geometry')
        shapes.add(key)
        # Reuse one synthetic identity in memory so allocation changes do not count.
        raw, report = design.build(identity=Identity(1797811200, 19001))
        need(raw and report['design_mm'] == dims and not report['native_edit_verified'], 'recovery')
        if design.bore:
            signed.add((design.bore.x > 0, design.bore.y > 0))
        if kernel:
            result = plate_reference.check(report, **dims)
            if reference is None:
                reference = dict(engine=result['engine'], version=result['version'], compared=0)
            reference['compared'] += 1
        counts[layout] += 1
    return dict(designs=len(shapes), by_layout=dict(counts), quadrants=len(signed),
                reference=reference, native_edit_verified=False)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--kernel', action='store_true', help='also construct independent Open CASCADE solids')
    print(json.dumps(survey(kernel=cli.parse_args().kernel), indent=2, sort_keys=True))
