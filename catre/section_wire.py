"""R21 CGM candidate for a rounded orthogonal or straight convex XY section.

Parameters on the circles are positive arc lengths, measured from +X. The
trim always increases. A right turn uses the high end of its chart first.
"""
from dataclasses import dataclass
from math import cos, dist, isfinite, pi, sin
from struct import pack

from .cgm_check import counted, decode_targets, lift, payload
from .cgm_pad import axes, body, incidence
from .scope import need, unpack
from .section_profile import SHARP_SIDES

ROUNDED_EDGES = (8, 12, 16)
EDGE_COUNTS = frozenset(SHARP_SIDES + ROUNDED_EDGES)

_AXES = ((1., 0.), (0., 1.), (-1., 0.), (0., -1.))
_EPS = 1e-8


@dataclass(frozen=True)
class Segment:
    """Traversal endpoints and increasing bounds of the underlying chart."""
    start: tuple
    end: tuple
    lo: float
    hi: float
    direction: tuple | None = None
    center: tuple | None = None
    radius: float = 0.
    reverse: bool = False

    def oriented(self, a, b):
        return (b, a) if self.reverse else (a, b)


def _xy(p):
    need(isinstance(p, (list, tuple)) and len(p) == 2 and
         all(type(v) in (float, int) and -1e6 <= v <= 1e6 for v in p), 'expected finite XY pair')
    return tuple(p)


def polygon_lines(points):
    """Use a local origin on oblique lines to retain the exact stored start.

    Require each other vertex strictly left of every directed side. A
    positive turn at each join alone would allow a self-crossing star.
    """
    need(len(points) in SHARP_SIDES, 'expected five to eight sharp corners')
    lines = []
    for i, a in enumerate(points):
        b = points[(i+1) % len(points)]
        length = dist(a, b)
        need(length > .001, 'short polygon edge')
        dx, dy = ((q-p)/length for p, q in zip(a, b))
        need(all(dx*(y-a[1])-dy*(x-a[0]) > _EPS for j, (x, y) in enumerate(points)
                 if j not in (i, (i+1) % len(points))), 'expected convex polygon with positive winding')
        lines.append(Segment(a, b, 0., length, (dx, dy)) if dx and dy else _line(a, b))
    return lines


def _line(a, b):
    (x, y), (u, v) = a, b
    need((x == u) != (y == v) and dist(a, b) > _EPS, 'expected axis-aligned line')
    direction = (0., 1. if v > y else -1.) if x == u else (1. if u > x else -1., 0.)
    dx, dy = direction
    return Segment(a, b, x*dx + y*dy, u*dx + v*dy, direction)


def _arc(a, b, mid, incoming, outgoing, radius):
    # For a right turn, solve the same CCW quarter starting at the exit
    # with the opposite tangent. Keep the two profile endpoints in order.
    i = _AXES.index(incoming)
    reverse = outgoing == _AXES[i-1]
    need(reverse or outgoing == _AXES[(i+1) % 4], 'expected orthogonal tangent corner')
    q = i if reverse else (i-1) % 4
    low, high = (b, a) if reverse else (a, b)
    r = radius
    need(type(r) in (float, int) and _EPS < r <= 1e6, 'degenerate radius')
    dx, dy = _AXES[q]
    x, y = low[0]-r*dx, low[1]-r*dy
    t = q*pi/2 + pi/4
    need(dist(high, (x-r*dy, y+r*dx)) < _EPS, 'non-tangent arc end')
    need(dist(mid, (x+r*cos(t), y+r*sin(t))) < _EPS, 'wrong arc midpoint')
    return Segment(a, b, q*pi*r/2, (q+1)*pi*r/2, center=(x, y), radius=r, reverse=reverse)


def _winding(parts):
    need(sum(-1 if arc.reverse else 1 for arc in parts[1::2]) == 4,
         'expected counterclockwise profile')


def segments(ring):
    """Resolve the shared indices of section_profile.indexed_ring in traversal order."""
    points = [_xy(p) for p in ring['points']]
    edges = ring['edges']
    n = len(edges)
    need(n == len(points) == len(set(points)) and n in EDGE_COUNTS, 'invalid junction count')
    # Both a sharp octagon and a four-round plate have eight edges.
    polygon = n in SHARP_SIDES and all(isinstance(e, dict) and e.get('kind') == 'line' for e in edges)
    need(polygon or n in ROUNDED_EDGES, 'invalid section edge types')
    for i, edge in enumerate(edges):
        arc = not polygon and i % 2
        need(isinstance(edge, dict) and edge.get('kind') == ('arc' if arc else 'line') and
             (arc or edge.get('via') is None) and
             type(edge.get('start')) is type(edge.get('end')) is int and
             (edge['start'], edge['end']) == (i, (i+1) % n), 'invalid indexed ring')
    if polygon:
        return polygon_lines(points)
    lines = [_line(points[i], points[i+1]) for i in range(0, n, 2)]
    result = []
    for i, line in enumerate(lines):
        nxt = lines[(i+1) % len(lines)]
        arc = edges[2*i+1]
        mid = _xy(arc.get('via'))
        radius = arc.get('radius', abs(nxt.start[0]-line.end[0]))
        result.extend((line, _arc(line.end, nxt.start, mid, line.direction, nxt.direction, radius)))
    _winding(result)
    return result


def curve(j, name, plane, segment):
    """Allocate the trimmed support curve in XY coordinates of a cap."""
    s = segment
    if s.center is None:
        dx, dy = s.direction
        x, y = s.start
        j.add(name, 0x18, [plane], pack('<H6d', 0, x-dx*s.lo, y-dy*s.lo, dx, dy, s.lo, s.hi))
    else:
        trailer = (s.lo+s.hi)/2 - pi*s.radius
        j.add(name, 0x19, [plane], pack('<5dBd', *s.center, s.radius, s.lo, s.hi, 1, trailer))


def _box(parts):
    xs, ys = zip(*(s.start for s in parts))
    return pack('<6f', min(xs)-.001, max(xs)+.001, min(ys)-.001, max(ys)+.001, -.001, .001)


def add_wire(j, ring):
    """Append the axes and directed profile to a base journal."""
    parts = segments(ring)
    return write_wire(j, parts, _box(parts))


def write_wire(j, parts, bbox):
    """Emit the directed sketch graph for bounded XY segments."""
    n = len(parts)
    axes(j)
    for i, s in enumerate(parts):
        curve(j, f'skc{i}', 'supportplane', s)
    body(j, 'sketch', 'wire', bbox=bbox, terminal=b'\xff\xff')
    j.add('wire', 0x5c, [f'ske{i}' for i in range(n)],
          bytes([128+n])+pack('<H', 1)*(2*n+1)+pack('<H', 3), counted=True)
    for i, s in enumerate(parts):
        j.add(f'skv{i}', 0x5d, [f'skpoint{i}'], b'\0')
        uses = [f'skend{(i-1) % n}', f'skstart{i}']
        j.add(f'skpoint{i}', 5, uses if i else uses[::-1], counted=True)
        vertices = s.oriented(f'skv{i}', f'skv{(i+1) % n}')
        incidences = s.oriented(f'skstart{i}', f'skend{i}')
        j.add(f'ske{i}', 0x5e, [*vertices, *incidences], b'\1')
        j.add(f'skmap{i}', 0x24, [f'skc{i}'], pack('<B2d', 15, s.lo, s.hi), counted=True)
        start, end = s.oriented(s.lo, s.hi)
        incidence(j, f'skstart{i}', f'skmap{i}', f'skc{i}', start)
        incidence(j, f'skend{i}', f'skmap{i}', f'skc{i}', end)
    return parts


def _incidence(book, tag):
    (mapping, chart), data = counted(tag, payload(book, tag, 6))
    t, flag = unpack(data, 0, 'dI')
    need(data[:12] == data[12:] and flag == 1 and isfinite(t), 'wire incidence copies')
    return mapping, chart, t


def _read_edge(book, chart, plane, a, b, reverse, *, polygon=False):
    kind, data = book[chart]
    (support,), data = decode_targets(chart, data, 1)
    need(support == plane and b-a > _EPS, 'wrong wire support or reversed interval')
    if kind == 0x18:
        mode, x, y, dx, dy, lo, hi = unpack(data, 0, 'H6d')
        axis = (dx, dy) in _AXES and x*dx+y*dy == 0
        oblique = polygon and dx and dy and lo == 0 and abs(dx*dx+dy*dy-1) < 1e-12
        need(not reverse and len(data) == 50 and mode == 0 and (lo, hi) == (a, b)
             and (axis or oblique), 'wire line chart')
        p, q = lift(book, plane, chart)
        return Segment(_xy(p[:2]), _xy(q[:2]), a, b, (dx, dy))
    need(kind == 0x19, 'expected a circular arc')
    x, y, r, lo, hi, sense, trailer = unpack(data, 0, '5dBd')
    need(len(data) == 49 and (lo, hi) == (a, b) and sense == 1 and
         _EPS < r <= 1e6 and 0 <= a < b <= 2*pi*r, 'wire arc chart')
    quadrant = round(2*a/(pi*r))
    need(0 <= quadrant < 4 and abs(a-quadrant*pi*r/2) < _EPS and
         abs(b-(quadrant+1)*pi*r/2) < _EPS and abs(trailer-((a+b)/2-pi*r)) < _EPS,
         'wire arc trim')

    def endpoint(u):
        return _xy((x+r*round(cos(u/r)), y+r*round(sin(u/r))))

    p, q = (b, a) if reverse else (a, b)
    return Segment(endpoint(p), endpoint(q), a, b, center=(x, y), radius=r, reverse=reverse)


def read_trims(book, sketch_tag, counts):
    """Check all topological joins, incidence copies and chart links before reading geometry."""
    (wire,), bbox = counted(sketch_tag, payload(book, sketch_tag, 0x5b))
    edges, flags = counted(wire, payload(book, wire, 0x5c))
    n = len(edges)
    need(n in counts and n == len(set(edges)) and len(flags) == 4*n+5 and flags[0] == 128+n
         and unpack(flags, 1, f'{2*n+2}H') == (1,)*(2*n+1)+(3,), 'wire roster')
    links, reversed_edges = [], set()
    for i, edge in enumerate(edges):
        row, trailer = decode_targets(edge, payload(book, edge, 0x5e), 4)
        need(trailer == b'\1', 'sketch edge sense')
        # Straight edges anchor the direction. At each arc, topology alone
        # determines whether its high-parameter vertex comes first.
        if n in ROUNDED_EDGES and i % 2 and row[1] == links[-1][1]:
            reversed_edges.add(i)
            row = [row[1], row[0], row[3], row[2]]
        links.append(row)
    need(len({row[0] for row in links}) == n, 'reused vertex')

    trims, curves = [], set()
    for i, (start, end, left, right) in enumerate(links):
        need(end == links[(i+1) % n][0], 'disconnected wire')
        (point,), flag = decode_targets(start, payload(book, start, 0x5d), 1)
        uses, tail = counted(point, payload(book, point, 5))
        need(flag == b'\0' and not tail and len(uses) == 2 and
             set(uses) == {links[i-1][3], left}, 'vertex incidence links')
        mapping, chart, a = _incidence(book, left)
        other, target, b = _incidence(book, right)
        if i in reversed_edges:
            a, b = b, a
        (mapped,), domain = counted(mapping, payload(book, mapping, 0x24))
        need(mapping == other and chart == target == mapped and chart not in curves and
             len(domain) == 17 and domain[0] == 15 and unpack(domain, 1, '2d') == (a, b),
             'curve mapping')
        curves.add(chart)
        trims.append((chart, a, b))

    return bbox, trims, reversed_edges


def read_wire(book, sketch_tag, support=None):
    """Follow a sketch body in cgm_check.objects without trusting writer IDs or point order."""
    bbox, trims, reversed_edges = read_trims(book, sketch_tag, EDGE_COUNTS)
    n = len(trims)
    # Classify the complete wire by its carriers, before accepting any
    # oblique plane chart. One replaced arc cannot turn it into a polygon.
    polygon = n in SHARP_SIDES and all(k in book and book[k][0] == 0x18 for k, _, _ in trims)
    need(polygon or n in ROUNDED_EDGES, 'invalid wire curve types')
    parts = []
    for i, (chart, a, b) in enumerate(trims):
        payload(book, chart, 0x19 if not polygon and i % 2 else 0x18)
        if i == 0:
            if support is None:
                (support,), _ = decode_targets(chart, book[chart][1], 1)
            plane = payload(book, support, 0x27)
            need(len(plane) == 41 and unpack(plane, 0, '3dB2d') == (0, 0, 0, 238, 1, 1),
                 'wire requires unit XY')
        parts.append(_read_edge(book, chart, support, a, b, i in reversed_edges, polygon=polygon))

    need(bbox == pack('<IB', 1, 1)+_box(parts)+b'\xff\xff', 'wire bounds')
    if polygon:
        lines = polygon_lines([s.start for s in parts])
        for s, expected in zip(parts, lines, strict=True):
            need(s.direction == expected.direction and (s.lo, s.hi) == (expected.lo, expected.hi)
                 and dist(s.end, expected.end) < _EPS, 'wrong polygon line or trim')
        return lines
    _winding(parts)
    for i in range(1, n, 2):
        arc = parts[i]
        for line, p, q in ((parts[i-1], parts[i-1].end, arc.start),
                           (parts[(i+1) % n], parts[(i+1) % n].start, arc.end)):
            need(dist(p, q) < _EPS, 'open wire endpoint')
            r = -arc.radius if arc.reverse else arc.radius
            tangent = ((arc.center[1]-q[1])/r, (q[0]-arc.center[0])/r)
            need(dist(line.direction, tangent) < _EPS, 'non-tangent junction')
    return parts
