"""Compare three independent readings of one vertical through Hole. No writer or STEP."""
from itertools import combinations
from math import isfinite

from catre.scope import need
from tools import driver143, rims143, wall143
from tools.mixed55 import UNSUPPORTED

ERRORS = UNSUPPORTED + (ArithmeticError, AssertionError, StopIteration, RecursionError)
SOURCES = ('specification', 'cgm', 'display')
MODEL_MM = 1e-7
MESH_MM = 1e-5  # sampled binary32 coordinates in the supported R21 layouts


def _reading(reader, data, *fields):
    """One unavailable reader must not erase the other measurements."""
    try:
        row = reader(data)
        radius = row['radius_mm']
        need(isfinite(radius) and radius > 0, 'invalid radius')
        result = dict(radius_mm=radius)
        for key in (*fields, 'z_mm'):
            values = list(row[key])
            need(len(values) == 2 or (key == 'axis_distances_mm' and not values),
                 'expected a pair')
            need(all(map(isfinite, values)), 'invalid coordinate')
            result[key] = values
        need(result['z_mm'][0] < result['z_mm'][1], 'empty interval')
        return result
    except ERRORS:
        return None


def _compare(left, right, tolerance):
    different = []
    for rim in ('entry', 'exit'):
        a, b = [v['xy_mm'] if 'xy_mm' in v else v[rim+'_mm'] for v in (left, right)]
        for axis, x, y in zip('xy', a, b, strict=True):
            if abs(x-y) > tolerance:
                different.append(rim+'_'+axis)
    if abs(left['radius_mm']-right['radius_mm']) > tolerance:
        different.append('radius')
    for label, x, y in zip(('entry_z', 'exit_z'), left['z_mm'], right['z_mm'], strict=True):
        if abs(x-y) > tolerance:
            different.append(label)
    return different


def _judge(specification, cgm, display):
    """Report the dissenting source only when exactly one whole pair agrees."""
    readings = dict(specification=specification, cgm=cgm, display=display)
    missing = [k for k, row in readings.items() if row is None]
    differences, pairs = {}, []
    for a, b in combinations(SOURCES, 2):
        if a in missing or b in missing:
            continue
        diff = _compare(readings[a], readings[b], MESH_MM if b == 'display' else MODEL_MM)
        if diff:
            differences[a+'_vs_'+b] = diff
        else:
            pairs.append((a, b))
    if display is not None:
        axes = [k for k, x, y in zip('xy', display['entry_mm'], display['exit_mm'], strict=True)
                if abs(x-y) > MESH_MM]
        if axes:
            differences['entry_vs_exit'] = axes
    outlier = None
    if missing:
        status = 'unknown'
    elif differences:
        status = 'disagree'
        if len(pairs) == 1 and ('entry_vs_exit' not in differences or 'display' not in pairs[0]):
            outlier, = set(SOURCES).difference(pairs[0])
    else:
        status = 'agree'
    return dict(status=status, outlier=outlier, missing=missing, differences=differences, **readings)


def inspect(raw):
    """Return signed mm observations, never a claim about editability or freshness."""
    spec = _reading(driver143.read, raw, 'xy_mm', 'axis_distances_mm')
    cgm = _reading(wall143.read, raw, 'xy_mm')
    display = _reading(rims143.read, raw, 'entry_mm', 'exit_mm')
    return _judge(spec, cgm, display)
