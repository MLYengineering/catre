"""Reproduce the two-axis mounting change on a complete four-Hole plate."""
from math import pi

from catre import bolt_grid, editor, generator, machining, step_export, step_import
from catre.scope import need
from tools.transfer175 import _prism, _bore, _cut


def reference(width, length, thickness, pitch_x, pitch_y, diameter):
    """Prism from a closed wire and four cutters from the opposite side."""
    return _cut(_prism(0, 0, 0, width, length, thickness),
                *(_bore(x, y, diameter/2, thickness+1)
                  for x in (-pitch_x/2, pitch_x/2) for y in (-pitch_y/2, pitch_y/2)))


def check(raw, *, pitch_x, pitch_y, diameter, thickness, cadmpeg=None):
    original = bolt_grid.inspect(raw)
    need(original['columns'] == original['rows'] == 2, 'expected a two-by-two grid')
    params = dict(pitch_x=pitch_x, pitch_y=pitch_y, diameter=diameter, thickness=thickness)
    changed = bolt_grid.edit(raw, **params)
    before = editor.inspect(raw)['editable_mm']
    after = editor.inspect(changed)['editable_mm']
    stock = generator.inspect(raw)[0].stock
    data, report = step_export._prepare(changed, None)
    actual = step_import._load_step(data)
    expected = reference(stock.width, stock.depth, **params)
    result = machining.compare(expected, actual)
    analytic = (stock.width*stock.depth-pi*diameter**2)*thickness
    tol = result['volume_tolerance_mm3']
    need(abs(result['volume_mm3']-analytic) <= tol, 'grid volume mismatch')
    stale = reference(stock.width, stock.depth, thickness, original['pitch_x'], original['pitch_y'], diameter)
    mass, center = step_import._volume(stale)
    need(abs(mass-analytic) <= tol and step_import._same(center, result['centroid_mm']),
         'invalid stale position control')
    removed = step_import._volume(step_import._cut(stale, actual))[0]
    added = step_import._volume(step_import._cut(actual, stale))[0]
    need(min(removed, added) > tol, 'old grid must differ on both sides')
    outside = {}
    if cadmpeg:
        from tools.axis178 import compare
        outside = compare(cadmpeg, changed)
    return changed, data, dict(original=original, requested=params, changed=sum(after[k] != v for k, v in before.items()),
                               checked_rows=report['structure']['rows_checked'], cadmpeg=outside,
                               predicted_mm3=analytic, difference_mm3=result['symmetric_difference_mm3'],
                               stale_pitch_differences_mm3=[removed, added], native_edit_verified=False)
