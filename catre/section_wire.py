"""H-181 · R21 CGM candidate for a rounded XY rectangle with four tangent arcs.

Parameters on the circles are positive arc lengths, measured from +X. The
trailer extrapolates the H-097 half-turn observation to quarter circles.
"""
from dataclasses import dataclass
from math import cos, dist, isfinite, pi, sin
from struct import pack

from .cgm_check import counted, decode_targets, lift, payload
from .cgm_pad import axes, body, incidence
from .scope import need, unpack

_AXES = ((1., 0.), (0., 1.), (-1., 0.), (0., -1.))
_EPS = 1e-8


@dataclass(frozen=True)
class Segment:
    start: tuple
    end: tuple
    lo: float
    hi: float
    direction: tuple | None = None
    center: tuple | None = None
    radius: float = 0.


def _xy(p):
    need(isinstance(p, (list, tuple)) and len(p) == 2 and
         all(type(v) in (float, int) and -1e6 <= v <= 1e6 for v in p), 'expected finite XY pair')
    return tuple(p)


def _line(a, b):
    (x, y), (u, v) = a, b
    need((x == u) != (y == v) and dist(a, b) > _EPS, 'expected axis-aligned line')
    direction = (0., 1. if v > y else -1.) if x == u else (1. if u > x else -1., 0.)
    dx, dy = direction
    return Segment(a, b, x*dx + y*dy, u*dx + v*dy, direction)


def _arc(a, b, mid, incoming, outgoing, radius):
    # The tangent rotates by +90 degrees. Its right normal at the first
    # junction selects which of the four possible quarter turns to use.
    q = (_AXES.index(incoming) - 1) % 4
    need(outgoing == _AXES[(q+2) % 4], 'expected counterclockwise tangent corner')
    r = radius
    need(type(r) in (float, int) and _EPS < r <= 1e6, 'degenerate radius')
    dx, dy = _AXES[q]
    x, y = a[0]-r*dx, a[1]-r*dy
    t = q*pi/2 + pi/4
    need(dist(b, (x-r*dy, y+r*dx)) < _EPS, 'non-tangent arc end')
    need(dist(mid, (x+r*cos(t), y+r*sin(t))) < _EPS, 'wrong arc midpoint')
    return Segment(a, b, q*pi*r/2, (q+1)*pi*r/2, center=(x, y), radius=r)


def segments(ring):
    """Resolve the shared indices of section_profile.indexed_ring in traversal order."""
    points = [_xy(p) for p in ring['points']]
    edges = ring['edges']
    need(len(edges) == len(points) == len(set(points)) == 8, 'expected eight junctions')
    for i, edge in enumerate(edges):
        need(isinstance(edge, dict) and edge.get('kind') == ('arc' if i % 2 else 'line') and
             (i % 2 or edge.get('via') is None) and
             type(edge.get('start')) is type(edge.get('end')) is int and
             (edge['start'], edge['end']) == (i, (i+1) % 8), 'invalid indexed ring')
    lines = [_line(points[i], points[i+1]) for i in range(0, 8, 2)]
    result = []
    for i, line in enumerate(lines):
        nxt = lines[(i+1) % 4]
        arc = edges[2*i+1]
        mid = _xy(arc.get('via'))
        radius = arc.get('radius', abs(nxt.start[0]-line.end[0]))
        result.extend((line, _arc(line.end, nxt.start, mid, line.direction, nxt.direction, radius)))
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
    """Append the axes and eight-edge profile to a cgm_pad.base_journal()."""
    parts = segments(ring)
    axes(j)
    for i, s in enumerate(parts):
        curve(j, f'skc{i}', 'supportplane', s)
    body(j, 'sketch', 'wire', bbox=_box(parts), terminal=b'\xff\xff')
    j.add('wire', 0x5c, [f'ske{i}' for i in range(8)],
          b'\x88'+pack('<18H', *([1]*17+[3])), counted=True)
    for i, s in enumerate(parts):
        j.add(f'skv{i}', 0x5d, [f'skpoint{i}'], b'\0')
        uses = [f'skend{(i-1) % 8}', f'skstart{i}']
        j.add(f'skpoint{i}', 5, uses if i else uses[::-1], counted=True)
        j.add(f'ske{i}', 0x5e, [f'skv{i}', f'skv{(i+1) % 8}', f'skstart{i}', f'skend{i}'], b'\1')
        j.add(f'skmap{i}', 0x24, [f'skc{i}'], pack('<B2d', 15, s.lo, s.hi), counted=True)
        incidence(j, f'skstart{i}', f'skmap{i}', f'skc{i}', s.lo)
        incidence(j, f'skend{i}', f'skmap{i}', f'skc{i}', s.hi)
    return parts


def _incidence(book, tag):
    (mapping, chart), data = counted(tag, payload(book, tag, 6))
    t, flag = unpack(data, 0, 'dI')
    need(data[:12] == data[12:] and flag == 1 and isfinite(t), 'wire incidence copies')
    return mapping, chart, t


def _read_edge(book, chart, plane, a, b):
    kind, data = book[chart]
    (support,), data = decode_targets(chart, data, 1)
    need(support == plane and b-a > _EPS, 'wrong wire support or reversed interval')
    if kind == 0x18:
        mode, x, y, dx, dy, lo, hi = unpack(data, 0, 'H6d')
        need(len(data) == 50 and mode == 0 and (lo, hi) == (a, b) and
             (dx, dy) in _AXES and x*dx+y*dy == 0, 'wire line chart')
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

    return Segment(endpoint(a), endpoint(b), a, b, center=(x, y), radius=r)


def read_wire(book, sketch_tag, support=None):
    """Follow a sketch body in cgm_check.objects without trusting writer IDs or point order."""
    (wire,), bbox = counted(sketch_tag, payload(book, sketch_tag, 0x5b))
    edges, flags = counted(wire, payload(book, wire, 0x5c))
    need(len(edges) == len(set(edges)) == 8 and len(flags) == 37 and flags[0] == 136 and
         unpack(flags, 1, '18H') == (1,)*17+(3,), 'wire roster')
    links = []
    for edge in edges:
        row, trailer = decode_targets(edge, payload(book, edge, 0x5e), 4)
        need(trailer == b'\1', 'sketch edge sense')
        links.append(row)
    need(len({row[0] for row in links}) == 8, 'reused vertex')

    parts, curves = [], set()
    for i, (start, end, left, right) in enumerate(links):
        need(end == links[(i+1) % 8][0], 'disconnected wire')
        (point,), flag = decode_targets(start, payload(book, start, 0x5d), 1)
        uses, tail = counted(point, payload(book, point, 5))
        need(flag == b'\0' and not tail and len(uses) == 2 and
             set(uses) == {links[i-1][3], left}, 'vertex incidence links')
        mapping, chart, a = _incidence(book, left)
        other, target, b = _incidence(book, right)
        (mapped,), domain = counted(mapping, payload(book, mapping, 0x24))
        need(mapping == other and chart == target == mapped and chart not in curves and
             len(domain) == 17 and domain[0] == 15 and unpack(domain, 1, '2d') == (a, b),
             'curve mapping')
        curves.add(chart)
        payload(book, chart, 0x19 if i % 2 else 0x18)
        if i == 0:
            if support is None:
                (support,), _ = decode_targets(chart, book[chart][1], 1)
            plane = payload(book, support, 0x27)
            need(len(plane) == 41 and unpack(plane, 0, '3dB2d') == (0, 0, 0, 238, 1, 1),
                 'wire requires unit XY')
        parts.append(_read_edge(book, chart, support, a, b))

    for i in range(1, 8, 2):
        arc = parts[i]
        for line, p, q in ((parts[i-1], parts[i-1].end, arc.start),
                           (parts[(i+1) % 8], parts[(i+1) % 8].start, arc.end)):
            need(dist(p, q) < _EPS, 'open wire endpoint')
            tangent = ((arc.center[1]-q[1])/arc.radius, (q[0]-arc.center[0])/arc.radius)
            need(dist(line.direction, tangent) < _EPS, 'non-tangent junction')
    need(bbox == pack('<IB', 1, 1)+_box(parts)+b'\xff\xff', 'wire bounds')
    return parts
