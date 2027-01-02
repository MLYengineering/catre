"""Transfer a diameter pick between congruent, canonical rounded plates.

Local frames are centered on the Pad. There are only eight ways to
align the rectangular stock, including turns that exchange its two caps.
A pick is safe only when every compatible alignment agrees on its target.
"""
from hashlib import sha256
from itertools import product
from math import dist

from . import rounded_part, step_import
from .scope import need


def _bijection(points, candidates, transform):
    """Match every center and size exactly once, without a nearest fallback."""
    result = []
    for xy, size in points:
        center = transform(*xy)
        hits = [i for i, (other, value) in enumerate(candidates)
                if dist(center, other) <= step_import._MM and abs(size-value) <= step_import._MM]
        if len(hits) != 1 or hits[0] in result:
            return None
        result.append(hits[0])
    return tuple(result) if len(result) == len(candidates) else None


def _registrations(a, b):
    # Both plans come from rounded_part.inspect. It verifies centered,
    # axis-aligned stock, four tangent corners and only axial through cuts.
    if abs(a.length-b.length) > step_import._MM:
        return
    corners, other = ([(c.xy, c.radius) for c in p.section] for p in (a, b))
    holes, target = ([(h.center, h.diameter) for h in p.bores] for p in (a, b))
    for swap, sx, sy in product((False, True), (1, -1), (1, -1)):
        def transform(x, y):
            return (sx*y, sy*x) if swap else (sx*x, sy*y)

        if _bijection(corners, other, transform) is None:
            continue
        mapping = _bijection(holes, target, transform)
        if mapping is not None:
            # A proper 3D rotation reversing the in-plane handedness must
            # also reverse the Pad normal. Its depth coordinate is h - z.
            sign = sx*sy*(-1 if swap else 1)
            yield 'same' if sign == 1 else 'opposite', mapping


def candidates(source: bytes, target: bytes, *, face=None) -> dict:
    """List possible diameter drivers for all Holes on two pre-edit files.

    face is an optional operator assertion about where the source z=0
    cap lands in target coordinates. Opposite means z=height. A wrong
    assertion cannot in general be detected on symmetric stock.
    """
    need(face in (None, 'same', 'opposite'), 'expected same or opposite Pad face')
    a, _ = rounded_part.inspect(source)
    b, _ = rounded_part.inspect(target)
    matches = [mapping for side, mapping in _registrations(a, b)
               if face is None or side == face]
    need(matches, 'no complete registration of the stock and all through Holes')
    keys = [f'bore{i+1}.diameter' for i in range(len(a.bores))]
    choices = {key: [keys[j] for j in sorted({m[i] for m in matches})]
               for i, key in enumerate(keys)}
    return dict(choices=choices, registrations=len(matches), face=face,
                reference_sha256=sha256(source).hexdigest(),
                target_sha256=sha256(target).hexdigest(), native_edit_verified=False)


def resolve(source: bytes, target: bytes, key: str, *, face=None) -> dict:
    """Return one verified diameter pick. Refuse a tie even with a cap datum."""
    report = candidates(source, target, face=face)
    choices = report.pop('choices')
    need(isinstance(key, str) and key in choices, 'pick a through-Hole diameter in the reference part')
    need(len(choices[key]) == 1, 'ambiguous Hole pick among ' + ', '.join(choices[key]))
    return dict(source=key, target=choices[key][0], **report)
