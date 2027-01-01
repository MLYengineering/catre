"""H-180. Check an eight-edge sketch handoff against a separately filleted block."""
from itertools import product
from math import pi

from catre import machining, section_profile, section_reader, step_import
from catre.scope import need
from tools.controls180 import _rounded_box
from tools.transfer175 import _bore, _cut


def control(radius, side=-1):
    """Round vertical edges in 3D without deriving any sketch geometry."""
    blank = _rounded_box(36.3, 29., 0., 6., 2., corner_radii={(side, -1): radius})
    return _cut(blank, *(_bore(x, y, 1.6, 7.) for x, y in product((-10, 10), repeat=2)))


def handoff(plan, radius):
    ring = section_profile.indexed_ring(plan.section)
    points, edges = ring['points'], ring['edges']
    need(len(points) == 8 and sum(e['kind'] == 'arc' for e in edges) == 4, 'expected four rounds')
    need(len(plan.bores) == 4 and all(b.axis == 2 and b.span is None for b in plan.bores)
         and not plan.slots and not plan.recesses, 'expected four through bores only')
    # Build only from the numbers being handed to the sketch writer.
    outline = [(points[e['start']], e.get('via'), points[e['end']]) for e in edges]
    pad = section_profile.prism(outline, 0., plan.length)
    cuts = [(*b.center, b.diameter) for b in plan.bores]
    result = _cut(pad, *(_bore(x, y, d/2, plan.length+1) for x, y, d in cuts))
    reference = control(radius)
    check = machining.compare(reference, result)
    area = 36.3*29 - (1-pi/4)*(3*2**2 + radius**2) - 4*pi*1.6**2
    need(abs(check['volume_mm3']-6*area) < 1e-6, 'analytic volume')
    return dict(profile=ring, height_mm=plan.length, through_x_y_d_mm=cuts, comparison=check)


def check(source=None):
    if source is None:
        plan, baseline = section_reader.recognize(control(2.))
    else:
        plan, baseline = machining.read(source)
    before = handoff(plan, 2.)
    edited = plan.edit({'round1.radius': 2.5})
    after = handoff(edited, 2.5)
    need(before['through_x_y_d_mm'] == after['through_x_y_d_mm'], 'bore grid moved')
    wrong = control(2.5, side=1)
    volume, center = step_import._volume(wrong)
    need(abs(volume-after['comparison']['volume_mm3']) < 1e-6, 'control differs in volume')
    need(center[0] < 0 < after['comparison']['centroid_mm'][0], 'corner direction')
    expected = edited.local()
    residuals = [step_import._volume(step_import._cut(a, b))[0]
                 for a, b in ((expected, wrong), (wrong, expected))]
    loss = before['comparison']['volume_mm3']-volume
    need(all(abs(v-loss) < 1e-6 for v in residuals), 'wrong-corner residual')
    return dict(input='synthetic' if source is None else 'STEP', source_check=baseline,
                before=before, after=after, wrong_corner_centroid_mm=center,
                wrong_corner_residuals_mm3=residuals, catpart_written=False, native_edit_verified=False)


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path)
    print(json.dumps(check(parser.parse_args().source), indent=2, allow_nan=False))
