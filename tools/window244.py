"""H-244. Experimental binary32 box rule for rectangular swept rational patches."""
from functools import lru_cache
from math import comb, cos, dist, fsum, isfinite, pi
import struct

from tools import allowance239 as z, limits243 as lim
from tools.faces215 import need


@lru_cache(maxsize=128)
def transform(weights, count):
    """Bernstein control values to Chebyshev coefficients at the roots of T_count."""
    degree = len(weights)-1
    angles = [pi*(i+.5)/count for i in range(count)]
    matrix = []
    for angle in angles:
        t = (1+cos(angle))/2
        basis = [comb(degree, j)*t**j*(1-t)**(degree-j)*w for j, w in enumerate(weights)]
        scale = fsum(basis)
        matrix.append([b/scale for b in basis])
    return tuple(tuple(fsum(v*cos(k*t) for v, t in zip(col, angles))*(2 if k else 1)/count
                       for col in zip(*matrix)) for k in range(count))


def apply(matrix, rows):
    return [tuple(fsum(v*w for v, w in zip(col, coeff, strict=True)) for col in zip(*rows))
            for coeff in matrix]


def spectral(block, rate=.001, double_tail=True):
    """Estimate three coordinate intervals independently. Not a certified enclosure."""
    weights = tuple(p[3] for p in block[0])
    need(len(block) == 6 and all(abs(p[3]-w) <= 1e-12*w for row in block
                                  for p, w in zip(row, weights, strict=True)), 'u_weights')
    # Constant weights along U make each U column a polynomial of degree five.
    u = transform((1.,)*6, 6)
    cols = [apply(u, [z.env.xyz(p) for p in col]) for col in zip(*block)]
    rows = [tuple(x for xyz in col for x in xyz) for col in cols]
    bounds = [None]*3
    for n in range(8, 33, 4):
        grid = apply(transform(weights, n), rows)
        for axis in range(3):
            if bounds[axis] is not None:
                continue
            center = grid[0][axis]
            radius = fsum(abs(x) for k, row in enumerate(grid)
                          for i, x in enumerate(row[axis::3]) if i or k)
            tail = fsum(abs(x) for row in grid[-2:] for x in row[axis::3])
            if tail <= max(rate*radius, 1e-12):
                if double_tail:
                    radius += tail
                bounds[axis] = center-radius, center+radius
        if all(bounds):
            return tuple(v for pair in bounds for v in pair)
    need(False, 'spectral_limit')


def intersect(*boxes):
    box = tuple((min if i % 2 else max)(values) for i, values in enumerate(zip(*boxes, strict=True)))
    need(all(a <= b for a, b in zip(box[::2], box[1::2])), 'empty_bound')
    return box


def reduce_v(row):
    """Invert one homogeneous degree elevation and check the unused endpoint."""
    need(len(row) == 6, 'degree')
    out = [row[0]]
    for i in range(1, 5):
        out.append(tuple((5*x-i*y)/(5-i) for x, y in zip(row[i], out[-1])))
    need(all(p[3] > 0 for p in out) and dist(out[-1], row[-1]) <= 1e-8, 'elevation')
    return out


def support(net, reduce):
    points = (p for row in net for p in (reduce_v(row) if reduce else row))
    box = lim.hull(points)
    margin = sum(map(abs, box))/1000000
    return tuple(map(float, lim.expand(box, margin)))


def estimate(s, domain, rate=.001, double_tail=True, reduce=True):
    """Use only the surface and chart trim. Intersect per span before taking the union."""
    need(s.degree in ((5, 2), (5, 4), (5, 5)), 'degree')
    d = tuple(min(flat, key=lambda x: abs(x-v)) if min(abs(x-v) for x in flat) < 1e-10 else v
              for v, flat in zip(domain, (s.flat[0], s.flat[0], s.flat[1], s.flat[1]), strict=True))
    extended = closed = False
    if d != s.domain:
        need(s.degree == (5, 5), 'trim_type')
        v = sorted(set(s.flat[1]))
        if len(v) == 2:
            mid = (v[0]+v[1])/2
            need(d[:2] == s.domain[:2] and s.turns[1] and
                 d[2:] in ((v[0], mid), (mid, v[1])), 'half_span')
            closed = True
        else:
            need(len(v) == 6 and d[2:] == tuple(v[2:4]), 'extension')
            extended = True
    outer = s.domain if closed else d
    nets = lim.windows(s, outer)
    full = z.trimmed(s, outer)
    parts = []
    if closed:
        for net, block, cut in zip(nets, full, z.trimmed(s, d), strict=True):
            parts.append(intersect(support(net, False), spectral(block, rate, double_tail),
                                   spectral(cut, rate, double_tail)))
    else:
        for net, block in zip(nets, full, strict=True):
            parts.append(intersect(support(net, extended and reduce), spectral(block, rate, double_tail)))
    need(parts, 'empty')
    return lim.combine(parts)


def pack(bounds):
    need(len(bounds) == 6 and all(isfinite(x) and abs(x) < 1e7 for x in bounds)
         and all(a <= b for a, b in zip(bounds[::2], bounds[1::2])), 'box')
    return struct.pack('<6f', *(x+.1 if i % 2 else x-.1 for i, x in enumerate(bounds)))
