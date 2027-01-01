"""M5.13. Five to eight straight Pad sides, fixed local stock bounds and positioned through Holes.

The input STEP supplies geometry only. Retain all line directions, even
where the point offsets of two apparently symmetric bevels differ slightly.
"""
from dataclasses import replace
from math import copysign
from secrets import randbelow
from time import time

from . import machining, rounded_part, section_profile, signed_part
from .feature_groups import MAX_THROUGH
from .product import Identity
from .scope import need


def matches(stream):
    """Dispatch only. Two blind Holes also add two lines to a rectangle."""
    kinds = [row.kind for row in stream.rows]
    if 'Hole' not in kinds:
        return False
    first = kinds.index('Hole')
    return ('Sketch_Block' in stream.words and kinds.count('Pad') == 1 and
            '2DCircle' not in kinds and 'Pocket' not in kinds and
            kinds[:first].count('2DLine') in section_profile.SHARP_SIDES and
            kinds[first:].count('2DLine') == kinds.count('Hole'))


def _points(plan):
    return section_profile.indexed_ring(plan.section)['points']


def _offsets(points):
    """Only independent, off-axis coordinates strictly inside the stock bounds.

    The incoming vertical or horizontal fixes a coordinate on its own.
    If the outgoing edge has that constraint, move its other end as well.
    """
    for j, axis in enumerate('xy'):
        bound = max(p[j] for p in points)
        for i, point in enumerate(points):
            if 0 < abs(point[j]) < bound and point[j] != points[i-1][j]:
                yield f'vertex{i+1}.offset_{axis}', i, j


def dimensions(plan):
    values = rounded_part.dimensions(plan)
    points = _points(plan)
    values.update((key, abs(points[i][j])) for key, i, j in _offsets(points))
    # Preserve finer offsets as fixed coordinates. An exposed value must
    # itself be a valid target for the public editor to change back to.
    return {k: v for k, v in values.items() if .01 <= v <= 100000}


def with_values(plan, values):
    """Move the named handles, preserving quadrant, edge order and constraint types."""
    points = _points(plan)
    moved = [list(p) for p in points]
    for key, i, j in _offsets(points):
        value = copysign(values.get(key, abs(points[i][j])), points[i][j])
        moved[i][j] = value
        nxt = (i+1) % len(points)
        if points[nxt][j] == points[i][j]:
            moved[nxt][j] = value
    section = tuple(section_profile.Corner(tuple(p)) for p in moved)
    bores = []
    for i, b in enumerate(plan.bores, 1):
        center = tuple(copysign(values.get(f'bore{i}.offset_{axis}', abs(v)), v)
                       for axis, v in zip('xy', b.center, strict=True))
        bores.append(replace(b, center=center, diameter=values.get(f'bore{i}.diameter', b.diameter)))
    result = replace(plan, length=values.get('pad.height', plan.length), section=section, bores=tuple(bores))
    need(_points(result) == [c.xy for c in section] and dimensions(result) == values,
         'changed polygon dimension binding')
    return result


def inspect(raw):
    return signed_part._inspect(raw, polygon=True)


def build(plan, *, identity=None):
    """Compile and reread the entire document. The stored frame is local XY."""
    need(isinstance(plan, machining.Plan) and isinstance(plan.section, tuple)
         and len(plan.section) in section_profile.SHARP_SIDES and all(isinstance(c, section_profile.Corner) and
         c.radius == 0 for c in plan.section) and 1 <= len(plan.bores) <= MAX_THROUGH,
         'expected five to eight sharp corners and one to seven through Holes')
    # STEP frame rotations can introduce -0.0. The stored wire reader
    # returns +0.0 at an axis. Use the same representation from the start.
    def coordinates(pair):
        return tuple(0. if x == 0 else x for x in pair)

    plan = replace(plan, section=tuple(replace(c, xy=coordinates(c.xy)) for c in plan.section),
                   bores=tuple(replace(b, center=coordinates(b.center)) for b in plan.bores))
    corners = plan.section
    if sum(a.xy[0]*b.xy[1]-a.xy[1]*b.xy[0] for a, b in zip(corners, corners[1:]+corners[:1])) < 0:
        plan = replace(plan, section=corners[::-1])
    uid = identity if identity is not None else Identity(int(time()), 4096+randbelow(61440), line_id=5120)
    need(type(uid) is Identity and uid == Identity(uid.epoch, uid.nonce, line_id=5120)
         and all(type(n) is int and 0 < n < 0xffffffff for n in (uid.epoch, uid.nonce)), 'document identity')
    raw = signed_part._render(plan, uid, polygon=True)
    recovered, report = inspect(raw)
    need(_points(plan) == _points(recovered) and plan.length == recovered.length
         and plan.bores == recovered.bores, 'polygon or Hole binding changed')
    return raw, report
