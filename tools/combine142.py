"""H-142. Combine one driving offset and thickness on generated K20 documents."""
from math import copysign, dist

from catre.check_document import read_regions
from catre.scope import need
from tools import display142, height141, motion115


def _offset(raw, height, constraint, mm):
    """Use the binding, never an assumed coordinate or a numeric search."""
    need(height in (25, 27) and type(constraint) is int and type(mm) in (float, int)
         and .01 <= mm <= 90, 'expected a K20 distance')
    _, (source, _, _, pocket) = height141._model(raw, height)
    info, plans = motion115.locate(raw)
    need(constraint in plans, 'expected bound offset')
    axis, fields = plans[constraint]
    signed = copysign(mm, source[axis])
    target = list(source)
    target[axis] = signed
    target = tuple(target)
    need(abs(signed-source[axis]) == 5 and abs(target[0]) < 85 and abs(target[1]) < 45
         and dist(target, (0, 0)) > 20, 'expected a clear 5 mm move')
    patched = bytearray(raw)
    for field in fields:
        value = field.encode(signed, info['radius'], axis)
        patched[field.start:field.start+len(value)] = value
    moved = display142.rebuild(raw, bytes(patched), source, target, height)
    _, (xy, _, _, fixed) = height141._model(moved, height)
    need(xy == target and fixed == pocket, 'offset solution or Pocket changed')
    return moved


def _unchanged(raw, final):
    a, b = read_regions(raw), read_regions(final)
    need(a.keys() == b.keys(), 'changed directory')
    changed = {i for i in a if a[i].payload != b[i].payload}
    need(changed == {16, 20, 36} and all(a[i].times == b[i].times for i in a),
         'unexpected payload or clock change')


def combine(raw: bytes, constraint: int, mm: float):
    """Return three states in memory. Confirm all four inverse edges of the square."""
    _, (source, offsets, _, _) = height141._model(raw, 25)
    need(type(constraint) is int and constraint in offsets['constraints'], 'expected bound offset')
    axis, _ = motion115.locate(raw)[1][constraint]
    old = abs(source[axis])
    raised = height141._project(raw, 25, 27)
    moved = _offset(raw, 25, constraint, mm)
    both = _offset(raised, 27, constraint, mm)
    need(both == height141._project(moved, 25, 27), 'different order')
    _unchanged(raw, both)
    need(_offset(both, 27, constraint, old) == raised, 'wrong upper inverse')
    need(_offset(moved, 25, constraint, old) == raw, 'wrong lower inverse')
    height141.verify(raw, raised)
    height141.verify(moved, both)
    return raised, moved, both
