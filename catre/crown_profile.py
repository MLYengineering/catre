"""Planar profiles with a circular crown joined to straight sides by equal fillets."""
from dataclasses import dataclass, replace
from math import atan2, dist, isfinite, pi, sqrt

from .scope import need
from .section_profile import EPS, _along, _cross, _unit, _vertex


@dataclass(frozen=True)
class Side:
    """An oriented support line and the turn at its end. None denotes a crown."""
    direction: tuple
    offset: float
    turn: int
    corner: float | None

    @property
    def normal(self):
        x, y = self.direction
        return -y, x


def _arc(a, center, b, turn):
    u, v = _unit(center, a), _unit(center, b)
    need(turn*_cross(u, v) > 1e-8, 'collapsed or reflex crown arc')
    mid = _along(center, _unit((0., 0.), (u[0]+v[0], u[1]+v[1])), dist(a, center))
    return a, mid, b


@dataclass(frozen=True)
class Crown:
    """One parent circle, possibly interrupted by several runs of filleted sides."""
    sides: tuple
    center: tuple
    radius: float
    fillet: float

    def drivers(self):
        return {'crown1.radius': self.radius, 'crown1.fillet': self.fillet}

    def edit(self, changes):
        values = self.drivers()
        need(changes and set(changes) <= values.keys(), 'unknown crown dimension')
        for k, v in changes.items():
            need(type(v) in (float, int) and isfinite(v) and .001 < v <= 100000 and v != values[k],
                 'invalid or unchanged crown dimension')
        values.update(changes)
        result = replace(self, radius=values['crown1.radius'], fillet=values['crown1.fillet'])
        result.outline()
        return result

    def _join(self, incoming, outgoing):
        turn = incoming.turn
        r = self.fillet if incoming.corner is None else incoming.corner
        lines = (incoming, outgoing)
        if incoming.corner is not None:
            # Ordinary corners are intersections of two offset support lines.
            def offset(side):
                p = _along((0., 0.), side.normal, side.offset + turn*r)
                return p, _along(p, side.direction, 1)
            c = _vertex(*map(offset, lines))
            a, b = (_along(c, side.normal, -turn*r) for side in lines)
            return [_arc(a, c, b, turn)]

        # The fillet centres lie on the offset lines and on a concentric
        # circle of radius R-r. Take the outward root at each end.
        def solve(side, sign):
            u = side.direction
            h = side.offset + turn*r - _cross(u, self.center)
            need(self.radius-r > abs(h)+EPS, 'crown cannot meet the offset line')
            t = sign*sqrt((self.radius-r)**2 - h*h)
            n = side.normal
            c = _along(_along(self.center, n, h), u, t)
            return _along(c, n, -turn*r), c, _along(self.center, _unit(self.center, c), self.radius)

        a, c, p = solve(incoming, 1)
        b, d, q = solve(outgoing, -1)
        return [_arc(a, c, p, turn), _arc(p, self.center, q, turn), _arc(q, d, b, turn)]

    def outline(self):
        joins = [self._join(side, self.sides[(i+1) % len(self.sides)])
                 for i, side in enumerate(self.sides)]
        result = []
        for i, join in enumerate(joins):
            a, b = joins[i-1][-1][2], join[0][0]
            need(dist(_unit(a, b), self.sides[i].direction) <= EPS, 'crown consumes a straight side')
            result.append((a, None, b))
            result.extend(join)
        return result


def _groups(edges):
    """Start at a line and merge only contiguous co-circular arc fragments."""
    lines = [i for i, e in enumerate(edges) if e[2] is None]
    need(3 <= len(lines) and len(edges) <= 256, 'unsupported crown profile size')
    groups = []
    for i in range(lines[0], lines[0]+len(edges)):
        a, b, c, r, angle = edges[i % len(edges)]
        need(dist(edges[(i-1) % len(edges)][1], a) <= EPS, 'disconnected crown profile')
        if c is None:
            groups.append(((a, b), []))
            continue
        need(r > EPS and abs(dist(c, a)-r) <= EPS and abs(dist(c, b)-r) <= EPS,
             'invalid crown radius')
        u, v = _unit(c, a), _unit(c, b)
        sweep = atan2(_cross(u, v), sum(x*y for x, y in zip(u, v)))
        need(0 < angle < pi and abs(abs(sweep)-angle) <= EPS, 'invalid crown sweep')
        arcs = groups[-1][1]
        if arcs and dist(arcs[-1][2], c) <= EPS:
            start, _, _, previous, prior = arcs.pop()
            need(abs(r-previous) <= EPS and prior*sweep > 0 and abs(prior+sweep) < pi,
                 'invalid split crown arc')
            a, sweep = start, prior+sweep
        arcs.append((a, b, c, r, sweep))
    return groups


def recover(edges):
    """Fit one circle and shared transitions. Reject any unmatched source arc."""
    groups = _groups(edges)
    sides, parent = [], None
    for (a, b), arcs in groups:
        need(len(arcs) in (1, 3), 'expected a corner or a filleted crown')
        u = _unit(a, b)
        turn = 1 if arcs[0][4] > 0 else -1
        radius = arcs[0][3]
        if len(arcs) == 3:
            if parent is None:
                parent = (tuple(arcs[1][2]), arcs[1][3], radius)
            need(dist(arcs[1][2], parent[0]) <= EPS and abs(arcs[1][3]-parent[1]) <= EPS and
                 all(abs(e[3]-parent[2]) <= EPS for e in arcs[::2]), 'inconsistent crown dimensions')
            radius = None
        sides.append(Side(u, _cross(u, a), turn, radius))
    need(parent is not None, 'missing parent arc')
    result = Crown(tuple(sides), *parent)
    outline = iter(result.outline())
    for _, arcs in groups:
        next(outline)
        for a, b, c, _, sweep in arcs:
            p, mid, q = next(outline)
            expected = _arc(a, c, b, 1 if sweep > 0 else -1)
            need(max(dist(p, a), dist(q, b), dist(mid, expected[1])) <= EPS, 'non-tangent crown')
    return result
