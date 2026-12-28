"""H-142. Measure the two crescents left by moving a K20 through Hole."""
from math import dist, pi, sqrt

from catre.scope import need
from tools import solid141
from tools.audit74 import reconstruction


def _crescent(shape, center, midpoint, height):
    # Two equal circles separated by their radius intersect in a lens.
    # Each half is a 120-degree sector less an equilateral triangle.
    cylinder = 25*pi*height
    lens = 25*(2*pi/3 - sqrt(3)/2)*height
    volume = solid141._mass(shape)
    need(len(shape.Solids()) == 1 and abs(volume - (cylinder-lens)) < 1e-6,
         'crescent volume')
    # The common lens is centrally symmetric around the midpoint.
    xy = [(cylinder*c - lens*m)/(cylinder-lens) for c, m in zip(center, midpoint)]
    measured = shape.Center().toTuple()
    need(dist(measured, (*xy, height/2)) < 1e-7, 'crescent first moment')
    return dict(volume_mm3=round(volume, 8), centroid_mm=[round(v, 8) for v in measured])


def compare(before: bytes, after: bytes, start: tuple, end: tuple, height: int):
    """Compare CGM stages and each direction of material transfer at one height."""
    need(height in (25, 27) and len(start) == len(end) == 2 and
         sorted(abs(p-q) for p, q in zip(start, end)) == [0, 5], 'expected 5 mm axis move')
    old, new = reconstruction(before), reconstruction(after)
    solid141._position(old[-1], height, start)
    xy = solid141._position(new[-1], height, end)
    errors = [solid141._difference(stage, target)
              for stages, center in ((old, start), (new, end))
              for stage, target in zip(stages, solid141._targets(height, center), strict=True)]
    need(max(errors) < 1e-6, 'stored stage difference')
    a, b = old[-1], new[-1]
    need(abs(b.Volume()-a.Volume()) < 1e-6, 'volume drift')
    midpoint = [(p+q)/2 for p, q in zip(start, end)]
    return dict(volume_mm3=round(b.Volume(), 6), inferred_xy_mm=xy,
                max_stage_error_mm3=round(max(errors), 8),
                added=_crescent(b.cut(a), start, midpoint, height),
                removed=_crescent(a.cut(b), end, midpoint, height))
