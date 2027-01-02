"""H-235. Bound the boundary and interior of clamped, positive-weight Rib patches in mm."""
from bisect import bisect_right
from math import dist, isfinite

from tools.faces215 import need

EPS = 1e-6


def xyz(p):
    need(len(p) == 4 and p[3] > 0 and all(map(isfinite, p)), 'weight')
    return tuple(x/p[3] for x in p[:3])


def mix(a, b, t=.5):
    return tuple((1-t)*x+t*y for x, y in zip(a, b, strict=True))


def spans(flat, degree, grid):
    """Insert internal u knots to multiplicity p. Each row runs along v."""
    knots, rows = list(flat), list(grid)
    p = degree
    need(1 <= p <= 12 and len(knots) == len(rows)+p+1 and
         all(map(isfinite, knots)) and knots == sorted(knots), 'knots')
    levels = sorted(set(knots))
    need(2 <= len(levels) <= 256 and knots.count(levels[0]) == knots.count(levels[-1]) == p+1,
         'clamping')
    for t in levels[1:-1]:
        count = knots.count(t)
        need(count <= p, 'discontinuity')
        for s in range(count, p):
            k = bisect_right(knots, t)-1
            added = []
            for j in range(k-p+1, k-s+1):
                alpha = (t-knots[j])/(knots[j+p]-knots[j])
                added.append(tuple(mix(x, y, alpha) for x, y in zip(rows[j-1], rows[j], strict=True)))
            rows[k-p+1:k-s] = added
            knots.insert(k+1, t)
    for i, (a, b) in enumerate(zip(levels, levels[1:])):
        yield a, b, tuple(rows[i*p:i*p+p+1])


def halves(row):
    """de Casteljau on homogeneous control points."""
    left, right = [], []
    while row:
        left.append(row[0])
        right.append(row[-1])
        row = tuple(mix(x, y) for x, y in zip(row, row[1:]))
    return tuple(left), tuple(reversed(right))


def divide(grid):
    # A boundary curve has one row. A patch is split in both directions.
    for block in zip(*(halves(row) for row in grid)):
        if len(block) == 1:
            yield block
        else:
            for columns in zip(*(halves(col) for col in zip(*block))):
                yield tuple(zip(*columns))


def envelope(blocks, tol=EPS):
    """Inner bounds from evaluated corners. A positive-weight control hull limits each miss."""
    need(tol > 0 and isfinite(tol), 'tolerance')
    stack = [(block, 0) for block in blocks]
    need(stack, 'empty')
    lo, hi = [float('inf')]*3, [float('-inf')]*3
    budget = 100000
    while stack:
        block, depth = stack.pop()
        budget -= 1
        need(budget >= 0 and depth <= 32, 'convergence')
        for row in (block[0], block[-1]):
            for point in (row[0], row[-1]):
                for i, x in enumerate(xyz(point)):
                    lo[i], hi[i] = min(lo[i], x), max(hi[i], x)
        if any(x < lo[i]-tol or x > hi[i]+tol
               for row in block for point in row for i, x in enumerate(xyz(point))):
            stack.extend((part, depth+1) for part in divide(block))
    return tuple(q for pair in zip(lo, hi) for q in pair)


def split_patch(s):
    """The measured Rib patches have just one v span. Check against H-216 at each midpoint."""
    p, q = s.degree
    fu, fv = s.flat
    a, b, c, d = s.domain
    need((a, b) == (fu[0], fu[-1]) and c < d and 1 <= q <= 12 and
         tuple(fv) == (c,)*(q+1)+(d,)*(q+1) and all(len(r) == q+1 for r in s.poles), 'v_spans')
    for row in s.poles:
        for point in row:
            xyz(point)
    blocks, sides = [], []
    for u, v, block in spans(fu, p, s.poles):
        center = next(divide(block))[-1][-1]
        need(dist(xyz(center), s.at((u+v)/2, (c+d)/2)) < 1e-7, 'spline_crosscheck')
        blocks.append(block)
        sides.extend((tuple(row[i] for row in block),) for i in (0, -1))
    sides.extend([(blocks[0][0],), (blocks[-1][-1],)])
    return blocks, sides


def patch_edges(h, f, s, line):
    """Require the four actual trims to be the four full sides. Return edges in increasing UV."""
    need(len(f.loops) == 1 and f.loops[0].outer and len(f.loops[0].uses) == 4, 'patch_loop')
    loop, = f.loops
    a, b, c, d = s.domain
    corners = ((a, c), (b, c), (b, d), (a, d))
    sides = {}
    for j, use in enumerate(loop.uses):
        curve = h.curves[use.curve]
        need(curve.kind == line and not (curve.b[0] and curve.b[1]), 'patch_line')
        lo, hi, _ = h.limits[loop.tag, j]
        ends = [curve.at(t) for t in (lo, hi)]
        keys = [frozenset(i for i, q in enumerate(corners) if dist(point, q) < 1e-8) for point in ends]
        need(all(len(key) == 1 for key in keys), 'corner')
        sides[keys[0] | keys[1]] = use.edge
    ordered = [frozenset((i, (i+1) % 4)) for i in range(4)]
    need(set(sides) == set(ordered) and len(set(sides.values())) == 4, 'sides')
    return [sides[key] for key in ordered]
