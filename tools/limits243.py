"""H-243. Compute fresh bounds of a rectangular positive-weight tensor spline.

All operations through the extent test are rational on the input numbers.
Coordinates are homogeneous (w*x,w*y,w*z,w). No cached box is an input.
"""
from bisect import bisect_right
from collections import deque
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import groupby
from math import inf, isfinite, nextafter
import struct

from tools.faces215 import need


def transpose(rows):
    return tuple(zip(*rows, strict=True))


def insert(knots, net, degree, t):
    """One exact knot insertion. Rows on either side keep their original support."""
    k = bisect_right(knots, t)-1
    last = k-knots.count(t)
    first = k-degree+1
    need(1 <= first <= last < len(net), 'insert')
    blended = []
    for i in range(first, last+1):
        alpha = (t-knots[i])/(knots[i+degree]-knots[i])
        need(0 <= alpha <= 1, 'alpha')
        blended.append(tuple(tuple(a+alpha*(b-a) for a, b in zip(left, right))
                             for left, right in zip(net[i-1], net[i])))
    net[first:last] = blended
    knots.insert(k+1, t)


def trim(flat, rows, degree, lo, hi, split):
    """Clamp to the requested interval. Optionally split all interior spans too."""
    knots, net = list(map(F, flat)), list(rows)
    need(1 <= degree <= 12 and len(knots) == len(net)+degree+1
         and sorted(knots) == knots, 'knots')
    levels = [(key, len(list(run))) for key, run in groupby(knots)]
    need(2 <= len(levels) <= 256 and levels[0][1] == levels[-1][1] == degree+1
         and all(n <= degree for _, n in levels[1:-1]), 'multiplicity')
    need(knots[0] <= lo < hi <= knots[-1], 'trim')
    cuts = {lo, hi}
    if split:
        cuts.update(t for t, _ in levels if lo < t < hi)
    for t in sorted(cuts):
        while knots.count(t) < degree:
            insert(knots, net, degree, t)
    start, stop = bisect_right(knots, lo)-degree-1, knots.index(hi)
    return ((lo,)*(degree+1) + tuple(t for t in knots if lo < t < hi) + (hi,)*(degree+1),
            tuple(net[start:stop]))


def windows(surface, domain, split=False):
    """Emit the tensor support for each occupied knot rectangle."""
    p, q = surface.degree
    fu, fv = surface.flat
    a, b, c, d = map(F, domain)
    net = tuple(tuple(tuple(map(F, pt)) for pt in row) for row in surface.poles)
    need(net and net[0] and all(len(row) == len(net[0]) for row in net)
         and all(len(pt) == 4 and pt[3] > 0 for row in net for pt in row), 'poles')
    u, net = trim(fu, net, p, a, b, split)
    v, cols = trim(fv, transpose(net), q, c, d, split)
    net = transpose(cols)
    for i in range(len(net)-p):
        if u[i+p] == u[i+p+1]:
            continue
        for j in range(len(cols)-q):
            if v[j+q] < v[j+q+1]:
                yield tuple(row[j:j+q+1] for row in net[i:i+p+1])


def hull(points):
    coords = [(x/w, y/w, z/w) for x, y, z, w in points]
    return tuple(v for col in zip(*coords) for v in (min(col), max(col)))


def combine(boxes):
    return tuple((max if i % 2 else min)(values)
                 for i, values in enumerate(zip(*boxes, strict=True)))


def expand(box, amount):
    return tuple(x+amount if i % 2 else x-amount for i, x in enumerate(box))


def outward(value, upper, single):
    """Convert to binary64 or binary32, rounding toward the outside of the box."""
    x = float(value)
    if single:
        x, = struct.unpack('<f', struct.pack('<f', x))
    need(isfinite(x), 'range')
    if x == value or (x > value) == upper:
        return x
    if not single:
        return nextafter(x, inf if upper else -inf)
    if not x:
        return (1 if upper else -1)*2.**-149
    bits, = struct.unpack('<I', struct.pack('<f', x))
    x, = struct.unpack('<f', struct.pack('<I', bits+(1 if (x > 0) == upper else -1)))
    need(isfinite(x), 'range')
    return x


def floats(box, single=False):
    return tuple(outward(x, bool(i % 2), single) for i, x in enumerate(box))


def halves(row):
    """Midpoint de Casteljau in homogeneous coordinates."""
    left, right = [], []
    while row:
        left.append(row[0])
        right.append(row[-1])
        row = tuple(tuple((a+b)/2 for a, b in zip(x, y)) for x, y in zip(row, row[1:]))
    return tuple(left), tuple(reversed(right))


def divide(block, limit, depth):
    """Split only the direction that needs refinement along an exposed boundary.

    A trim one ulp beyond a knot creates a very thin strip. Splitting
    both axes on every pass duplicates work along its short direction.
    """
    top = hull(pt for row in (block[0], block[-1]) for pt in row)
    side = hull(pt for row in block for pt in (row[0], row[-1]))
    across_v = combine((top, limit)) != limit
    across_u = combine((side, limit)) != limit
    if across_v == across_u:
        across_v = bool(depth % 2)
    if across_v:
        yield from zip(*(halves(row) for row in block))
    else:
        for cols in zip(*(halves(col) for col in transpose(block))):
            yield transpose(cols)


@dataclass(frozen=True)
class Extent:
    outer: tuple
    inner: tuple
    visited: int

    def packed(self, margin=0):
        """Conservative binary32 bytes, not a reconstruction of a native heuristic."""
        need(isfinite(margin) and margin >= 0, 'margin')
        return struct.pack('<6f', *floats(expand(self.outer, F(margin)), True))


def measure(surface, domain, tolerance=1e-6, budget=100000):
    """Bracket six extrema. Fail closed if subdivision cannot certify the requested gap."""
    need(isfinite(tolerance) and tolerance > 0, 'tolerance')
    eps = F(tolerance)
    return enclose(list(windows(surface, domain, True)), eps, budget)


def enclose(blocks, eps, budget):
    """Common subdivision for exact homogeneous Bézier nets and single-row curves."""
    need(blocks and len(blocks) <= budget, 'budget')
    inner = hull(pt for b in blocks for r in (b[0], b[-1]) for pt in (r[0], r[-1]))
    pending = deque((b, 0) for b in blocks)
    outer, visited = inner, 0
    while pending:
        b, depth = pending.popleft()
        visited += 1
        need(visited <= budget and depth <= 80, 'budget')
        if depth:
            corners = hull(pt for r in (b[0], b[-1]) for pt in (r[0], r[-1]))
            inner = combine((inner, corners))
        bound = hull(pt for row in b for pt in row)
        limit = expand(inner, eps)
        if combine((limit, bound)) == limit:
            outer = combine((outer, bound))
        else:
            pending.extend((child, depth+1) for child in divide(b, limit, depth))
    need(all(abs(x-y) <= eps for x, y in zip(outer, inner)), 'convergence')
    return Extent(outer, inner, visited)


def estimate(surface, domain, split=False):
    """Candidate saved-box rule. The 0.1 mm allowance and packing follow the union."""
    boxes = []
    for window in windows(surface, domain, split):
        box = hull(pt for row in window for pt in row)
        boxes.append(expand(box, sum(map(abs, box))/1000000))
    return combine(boxes)


def main():
    """Standalone spline calculator. No CATPart modules from the Geometry branch needed."""
    import argparse
    import json
    from types import SimpleNamespace
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('json', type=argparse.FileType('r'))
    parser.add_argument('--tolerance', type=float, default=1e-6)
    args = parser.parse_args()
    with args.json as file:
        data = json.load(file, parse_float=F)
    try:
        s = SimpleNamespace(degree=data['degree'], flat=data['flat'], poles=data['poles'])
        extent = measure(s, data['domain'], args.tolerance)
        out = dict(bounds_mm=floats(extent.outer), conservative_24_bytes=extent.packed().hex(),
                   max_gap_mm=max(float(abs(a-b)) for a, b in zip(extent.outer, extent.inner)),
                   visited=extent.visited)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
