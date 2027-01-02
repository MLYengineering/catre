"""Plan relative R21 object identifiers before emitting section records.

The first Hole shares a numbering interval with the eight outline
constraints. The two private Hole sketches must end *before* those
constraints. Serial numbers are independent and shrink on axis hits.
"""
from dataclasses import dataclass

from .feature_groups import MAX_THROUGH
from .mixed_geometry import MAX_POLYGON_HOLES, MAX_ROUNDED_HOLES
from .scope import need


@dataclass(frozen=True)
class Allocation:
    holes: tuple[int, ...]
    slots: tuple[int, ...]
    outline: int
    product: int


def allocate(holes, slots=0, *, polygon=False):
    """Retain the complete writers' original spacing, including short layouts."""
    need(type(slots) is int and 0 <= slots <= 5, 'slot count')
    if slots:
        limit = MAX_POLYGON_HOLES if polygon else MAX_THROUGH
    else:
        limit = MAX_THROUGH if polygon else MAX_ROUNDED_HOLES
    minimum = 0 if slots else 1
    need(type(holes) is int and minimum <= holes <= limit, 'Hole allocation limit')
    # Preserve the old polygon extension offsets even for fewer Holes.
    outline = (800 if slots else 500 if holes > 4 else 400) if polygon else 0
    drills = tuple(140 + 60*i for i in range(holes))
    pockets = tuple((1000 if polygon else 600) + 80*i for i in range(slots))
    product = 1600 if slots else 800 if polygon else drills[-1] + 6

    used = set()

    def reserve(start, stop):
        ids = range(start, stop)
        need(used.isdisjoint(ids), 'overlapping section identifiers')
        used.update(ids)

    reserve(0, 93)  # Pad, profile, radius and tangent rows
    if polygon:
        reserve(outline + 53, outline + 101)  # up to eight sides
    else:
        reserve(132, 140)  # direction and offset constraints
    for op in drills:
        reserve(op - 47, op - 8)  # private rows 53..91, including both offsets
        reserve(op, op + 2)       # Hole and Solid
    for first in pockets:
        reserve(first, first + 50)
        reserve(first + 54, first + 80)  # extended slot points and constraints
    result = pockets[-1] + 49 if pockets else drills[-1] + 1
    reserve(result + 1, result + 4)  # body, part properties and part
    reserve(product, product + 1)
    return Allocation(drills, pockets, outline, product)
