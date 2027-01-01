"""Edit a complete centered rectangular drilling grid as one design decision.

The association is inferred and applied on request. The CATPart contains
individual positioned Holes. It does not contain a native Pattern feature.
"""
from itertools import product
from math import isfinite

from . import editor, generator
from .scope import need


def _layout(design):
    need(design.positioned and not design.recess and not design.has_blind,
         'expected positioned through Holes on bare stock')
    holes = design.holes
    x, y = sorted({h.x for h in holes}), sorted({h.y for h in holes})
    for coords in (x, y):
        need(len(coords) in (2, 3) and coords[0] == -coords[-1]
             and (len(coords) == 2 or coords[1] == 0), 'expected a centered regular grid')
    need(len(holes) == len(x)*len(y) and {(h.x, h.y) for h in holes} == set(product(x, y)),
         'incomplete grid')
    need(len({h.diameter for h in holes}) == 1, 'mixed diameters')
    return dict(columns=len(x), rows=len(y), pitch_x=x[1]-x[0], pitch_y=y[1]-y[0],
                diameter=holes[0].diameter, thickness=design.stock.height)


def inspect(raw):
    """Read the spacing of a verified grid in the local Pad frame, in mm."""
    return _layout(generator.inspect(raw)[0])


def edit(raw, *, pitch_x=None, pitch_y=None, diameter=None, thickness=None):
    """Apply one regeneration with fixed stock footprint, grid center and Hole identities."""
    original = generator.inspect(raw)[0]
    target = _layout(original)
    fields = {}
    for key, value in (('pitch_x', pitch_x), ('pitch_y', pitch_y),
                       ('diameter', diameter), ('thickness', thickness)):
        if value is None:
            continue
        need(type(value) in (float, int) and isfinite(value) and 0 < value <= 100000,
             'expected positive finite mm')
        if value == target[key]:
            continue
        target[key] = value
        if key == 'thickness':
            fields['pad.height'] = value
            continue
        for number, hole in original.groups:
            if key == 'diameter':
                fields[f'hole{number}.diameter'] = value
            else:
                axis = key[-1]
                if getattr(hole, axis):
                    count = target['columns' if axis == 'x' else 'rows']
                    fields[f'hole{number}.offset_{axis}'] = value*(count-1)/2
    need(fields, 'no grid change')
    changed = editor.edit_many(raw, fields)
    need(inspect(changed) == target, 'unexpected grid after edit')
    return changed
