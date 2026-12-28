"""H-137. Repair the two planar fans inverted by the 6 mm through-Hole move."""
import argparse
import json
from math import atan2, fsum, tau
from pathlib import Path

from catre.scope import need
from tools import display136, mesh136, shift135

TARGET = (-30, -19)


def _score(points, cycle, level):
    """Minimum signed triangle area. Reject a fan that winds around its pivot."""
    x, y, _ = points[cycle[0]]
    rays = [(points[i][0]-x, points[i][1]-y) for i in cycle[1:]]
    sign = 1 if level else -1
    areas, angles = [], []
    for (a, b), (c, d) in zip(rays, rays[1:]):
        cross = sign*(a*d-b*c)
        areas.append(cross/2)
        angles.append(atan2(cross, a*c+b*d))
    minimum = min(areas)
    if minimum > 0:
        need(fsum(angles) < tau, 'overlapping fan')
    return minimum


def _rotate(points, cycle, level):
    """Keep the directed polygon. Change the pivot only when necessary."""
    need(len(cycle) >= 3 and len(set(cycle)) == len(cycle), 'invalid fan ranks')
    need(level in (0, 25) and all(abs(points[i][2]-level) < 1e-5 for i in cycle),
         'nonplanar fan')
    if _score(points, cycle, level) > 0:
        return cycle
    # Prefer the largest minimum signed area. Preserve order on ties.
    choices = (cycle[k:]+cycle[:k] for k in range(1, len(cycle)))
    best = max(choices, key=lambda ranks: _score(points, ranks, level))
    need(_score(points, best, level) > 0, 'no positive fan triangulation')
    return best


def _repair(translated, layout):
    _, points, fans = layout
    result = bytearray(translated)
    changes = []
    for level, normal, lo, hi in fans:
        need(normal == (0, 0, 1 if level else -1), 'outward plane normal')
        old = translated[lo:hi]
        new = _rotate(points, old, level)
        if new == old:
            continue
        result[lo:hi] = new
        changes.append(dict(z_mm=level, span=[lo, hi], triangles=len(old)-2,
                            minimum_before_mm2=round(_score(points, old, level), 9),
                            minimum_after_mm2=round(_score(points, new, level), 9)))
    return bytes(result), changes


def _rebuild(raw, model):
    """Accept only the H-137 target. Require both planes and the external reader."""
    translated, target, layout = display136._translated(raw, model, (TARGET,))
    fresh, changes = _repair(translated, layout)
    need({c['z_mm'] for c in changes} == {0, 25}, 'expected both planes')
    need(display136._layout(fresh, shift135._inspect(fresh)) == layout, 'layout changed')
    mesh = mesh136.compare(raw, fresh, target)
    need(mesh, 'missing mesh comparison')
    count = sum(a != b for a, b in zip(translated, fresh, strict=True))
    return fresh, dict(target_mm=list(target), repairs=changes, changed_rank_bytes=count, mesh=mesh)


def report(folder, *, solid=False):
    raw = next(shift135.inputs(folder))
    fresh, result = _rebuild(raw, shift135._move(raw, TARGET))
    if solid:
        from tools.stage135 import compare
        result['solid'] = compare(raw, fresh, TARGET)
    return dict(hypothesis='H-137', status='offline_display', native_edit_verified=False, **result)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local SHA-named H-048 inputs')
    cli.add_argument('--solid', action='store_true', help='check all seven stages with CadQuery')
    args = cli.parse_args(argv)
    try:
        result = report(args.directory, solid=args.solid)
    except shift135.UNSUPPORTED + (ImportError, OSError, ArithmeticError, RuntimeError):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
