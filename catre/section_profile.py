"""Reconstruct tangent line/arc sketches from planar STEP wires using only numeric dimensions."""
from dataclasses import dataclass
from math import dist, hypot, sqrt, pi
from .scope import need

EPS = 1e-6
# Supported edge counts for the driven, strictly convex straight-sided Pad.
SHARP_SIDES = (5, 6, 7, 8)


def _unit(a, b):
    length = dist(a, b)
    need(length > EPS, 'zero-length sketch segment')
    return tuple((j-i)/length for i, j in zip(a, b, strict=True))


def _along(p, v, t):
    return p[0]+t*v[0], p[1]+t*v[1]


def _cross(a, b):
    return a[0]*b[1]-a[1]*b[0]


def _vertex(first, second):
    a, b = first[:2]
    c, d = second[:2]
    u, v = _unit(a, b), _unit(c, d)
    det = _cross(u, v)
    need(abs(det) > 1e-7, 'parallel profile sides')
    point = _along(a, u, _cross((c[0]-a[0], c[1]-a[1]), v)/det)
    return tuple(round(x, 9) for x in point)


@dataclass(frozen=True)
class Corner:
    """The intersection of the extensions of two sides, before trimming."""
    xy: tuple
    radius: float = 0.


def tangent(section, i):
    """Incoming trim, point on arc, outgoing trim and circle center."""
    c = section[i]
    p, r = c.xy, c.radius
    if not r:
        return p, None, p, None
    u, v = _unit(p, section[i-1].xy), _unit(p, section[(i+1) % len(section)].xy)
    cosine = sum(a*b for a, b in zip(u, v))
    need(1-abs(cosine) > 1e-12 and r > 0, 'degenerate fillet')
    setback = r*sqrt((1+cosine)/(1-cosine))
    center = _along(p, (u[0]+v[0], u[1]+v[1]), r/abs(_cross(u, v)))
    return _along(p, u, setback), _along(center, _unit(center, p), r), _along(p, v, setback), center


def outline(section):
    nodes = [tangent(section, i) for i in range(len(section))]
    for i, (start, mid, stop, _) in enumerate(nodes):
        previous = nodes[i-1][2]
        need(dist(section[i-1].xy, previous)+dist(start, section[i].xy)+EPS
             < dist(section[i-1].xy, section[i].xy), 'fillets consume a straight edge')
        yield previous, None, start
        if mid:
            yield start, mid, stop


def indexed_ring(section):
    """Local mm, one shared point per junction, in traversal order.

    Indices are local to this ring. Three ordered points fix the arc
    and its direction. There is no assumption about CATIA object IDs.
    """
    # STEP may start a wire at any edge. Anchor it to the lexicographically
    # first untrimmed corner so a radius edit keeps the shared indices.
    need(len(section) >= 3, 'short profile')
    first = min(range(len(section)), key=lambda i: section[i].xy)
    ordered = section[first:] + section[:first]
    segments = list(outline(ordered))
    radii = iter(c.radius for c in ordered if c.radius)
    points = [start for start, _, _ in segments]
    need(len(points) >= 3 and len(set(points)) == len(points), 'ambiguous profile junction')
    edges = []
    for i, (_, mid, end) in enumerate(segments):
        j = (i+1) % len(points)
        need(points[j] == end, 'open profile')
        edge = dict(start=i, end=j, kind='line' if mid is None else 'arc')
        if mid is not None:
            edge['via'] = mid
            # Keep the actual driver. Differencing two far-away junctions
            # can lose low bits, even for an ordinary 2.2 mm corner.
            edge['radius'] = next(radii)
        edges.append(edge)
    return dict(points=points, edges=edges)


def capsule(a, b, radius):
    u = _unit(a, b)
    n = (-u[1], u[0])
    p, q, r, s = _along(a, n, radius), _along(b, n, radius), _along(b, n, -radius), _along(a, n, -radius)
    return [(p, None, q), (q, _along(b, u, radius), r), (r, None, s), (s, _along(a, u, -radius), p)]


def prism(edges, z, height):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire, BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.gp import gp_Pnt, gp_Vec
    from .step_import import _single

    def point(p):
        return gp_Pnt(*p, z)

    wire = BRepBuilderAPI_MakeWire()
    for a, m, b in edges:
        if m is None:
            edge = BRepBuilderAPI_MakeEdge(point(a), point(b))
        else:
            edge = BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(point(a), point(m), point(b)).Value())
        wire.Add(edge.Edge())
        need(wire.IsDone(), 'profile wire is disconnected')
    face = BRepBuilderAPI_MakeFace(wire.Wire(), True)
    need(face.IsDone(), 'invalid profile face')
    return _single(BRepPrimAPI_MakePrism(face.Face(), gp_Vec(0, 0, height)).Shape())


def _segments(wire):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Line

    walk = BRepTools_WireExplorer(wire)
    while walk.More():
        edge = walk.Current()
        curve = BRepAdaptor_Curve(edge)
        lo, hi = curve.FirstParameter(), curve.LastParameter()
        ends = [curve.Value(t).Coord()[:2] for t in (lo, hi)]
        if edge.Orientation() == TopAbs_REVERSED:
            ends.reverse()
        if curve.GetType() == GeomAbs_Line:
            yield *ends, None, 0., 0.
        else:
            need(curve.GetType() == GeomAbs_Circle, 'expected straight or circular profile edges')
            circle = curve.Circle()
            yield *ends, circle.Location().Coord()[:2], round(circle.Radius(), 9), hi-lo
        walk.Next()


def recover(wire):
    """Return polygon corners, a filleted crown, a round bore or an obround slot."""
    edges = list(_segments(wire))
    need(0 < len(edges) <= 256, 'unsupported profile size')
    lines = [i for i, e in enumerate(edges) if e[2] is None]
    arcs = [e for e in edges if e[2] is not None]
    if not lines:
        center, radius = arcs[0][2:4]
        need(all(dist(e[2], center) < EPS and abs(radius-e[3]) < EPS for e in arcs)
             and abs(sum(e[4] for e in arcs)-2*pi) < EPS, 'noncircular bore')
        return 'hole', (tuple(round(v, 9) for v in center), 2*radius)
    if len(lines) == 2:
        need(len(arcs) == 2 and all(abs(e[4]-pi) < EPS for e in arcs)
             and arcs[0][3] == arcs[1][3], 'unsupported two-sided profile')
        ends = sorted(tuple(round(v, 9) for v in e[2]) for e in arcs)
        return 'slot', (*ends, 2*arcs[0][3])
    need(len(lines) >= 3, 'unsupported profile')
    if any(e[2] is not None and edges[i-1][2] is not None for i, e in enumerate(edges)):
        from . import crown_profile
        return 'crown', crown_profile.recover(edges)
    corners, trims = [], []
    for i, k in enumerate(lines):
        j = lines[i-1]
        between = (k-j-1) % len(edges)
        arc = edges[k-1] if between else None
        if arc:
            need(arc[4] < pi, 'reflex blend')
        corners.append(Corner(_vertex(edges[j], edges[k]), arc[3] if arc else 0.))
        trims.append((edges[j][1], edges[k][0], arc[2] if arc else None))
    for i, (a, b, center) in enumerate(trims):
        start, _, stop, actual = tangent(corners, i)
        need(dist(start, a) <= EPS and dist(stop, b) <= EPS and
             (center is None or dist(actual, center) <= EPS), 'non-tangent fillet')
    return 'profile', tuple(corners)
