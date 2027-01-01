"""H-241. Predict a saved Rib group box from the source volume, without a result group."""
from itertools import product
from math import ceil, cos, floor, fsum, isfinite, pi
import struct

from tools import allowance239 as z, bounds230 as m, owners239 as o
from tools.faces215 import need


def chebyshev(fn, a, b, n):
    """Bound each polynomial coordinate of degree < n by its Chebyshev coefficients."""
    angles = [pi*(i+.5)/n for i in range(n)]
    points = [fn((a+b)/2+(b-a)*cos(t)/2) for t in angles]
    for values in zip(*points, strict=True):
        center = fsum(values)/n
        radius = fsum(abs(fsum(v*cos(k*t) for t, v in zip(angles, values)))*2/n
                      for k in range(1, n))
        yield center-radius, center+radius


def jet(curve, a, b, monotone=True):
    """Use on one quintic knot span only. Derivatives have degree at most four."""
    values = chebyshev(curve.at, a, b, 6)
    slopes = chebyshev(curve.slope, a, b, 5)
    for i, (bounds, (low, high)) in enumerate(zip(values, slopes, strict=True)):
        if monotone and (low > 0 or high < 0):
            yield sorted((curve.at(a)[i], curve.at(b)[i]))
        else:
            yield bounds


def circle(curve, a, b, shallow=True):
    """The shallow-arc allowance is an empirical switch, not a known CGM tolerance."""
    a, b = sorted((a, b))
    d = curve.radius*pi/2
    need(d > 0 and 0 < b-a <= 4*d+1e-8, 'arc')
    points = [curve.at(t) for t in (a, b)]
    points.extend(curve.at(d*j) for j in range(ceil(a/d), floor(b/d)+1))
    for values in zip(*points, strict=True):
        lo, hi = min(values), max(values)
        extra = .05 if shallow and hi-lo < .005 else 0.
        yield lo-extra, hi+extra


def plane(h, face, surface, g, monotone, shallow):
    loop, = (item for item in face.loops if item.outer)
    uv = []
    for j, use in enumerate(loop.uses):
        c = h.curves[use.curve]
        need(c.kind in (g.JET, g.CIRCLE), 'profile')
        for a, b in c.pieces(*h.limits[loop.tag, j][:2]):
            limits = jet(c, a, b, monotone) if c.kind == g.JET else circle(c, a, b, shallow)
            uv.extend(product(*limits))
    corners = product(*[(min(col), max(col)) for col in zip(*uv)])
    return m.bounds([surface.at(*p) for p in corners])


def union(boxes):
    need(boxes and all(len(box) == 6 and all(map(isfinite, box))
                       and all(a <= b for a, b in zip(box[::2], box[1::2]))
                       for box in boxes), 'box')
    return tuple((max if i % 2 else min)(col) for i, col in enumerate(zip(*boxes)))


def patch_box(x, tag):
    """Read the original loop, not a normalized copy made by the Geometry adapter."""
    r = x.records[tag]
    data = x.cgm[r.payload:r.end]
    n, p = o.journal210.token(data, 0)
    need(r.kind == 0x62 and n == 9, 'loop')
    if x.family == 'compact':
        _, rest = o.f.cgm_check.decode_targets(tag, data[p:], n)
        need(len(rest) == 79 and rest[:2] == b'\x84\xc1' and rest[4] == 3, 'compact_box')
    else:
        for _ in range(n):
            _, p = o.journal210.token(data, p)
        rest = data[p:]
        need(x.family == 'AB' and len(rest) == 90 and rest[:4] == b'\x84\x03\x05\x03', 'ab_box')
    return struct.unpack('<6f', rest[-24:])


def predictions(x, volumes, adapter):
    """Return binary32 candidate and ablations. The stored loop boxes must be current."""
    g = adapter.b
    if x.family == 'compact':
        records = {t: g.Record(t, r.kind, x.cgm[r.start+1], r.start, r.payload, r.end,
                               x.cgm[r.payload:r.end]) for t, r in x.records.items()}
        book = g.Book(records, min(r.start for r in records.values()),
                      max(r.end for r in records.values()), len(x.cgm))
    else:
        book = adapter.book(x.cgm)[0]
    volume, = volumes
    h = g.shape(book, g.solid(book, volume))
    need(not g.check(h, book), 'shape')
    patches, planes = [], []
    clipped = 0
    for shell in h.solid.shells.values():
        for face in shell:
            surface = h.surfaces[face.tag]
            if surface.kind == g.PLANE:
                planes.append((face, surface))
                continue
            need(surface.kind == 0x34, 'carrier')
            domain = z.rectangle(h, face, surface, g.LINE)
            clipped += domain != surface.domain
            box = patch_box(x, face.loops[0].tag)
            measured = z.env.envelope(list(z.trimmed(surface, domain)))
            need(all(a <= b if i % 2 == 0 else a >= b for i, (a, b)
                     in enumerate(zip(box, measured))), 'patch_extent')
            patches.append(box)
    need(len(planes) == 2, 'ends')
    base = union(patches)
    out = {'patch_only': m.packed(base)}
    for label, monotone, shallow in [('candidate', True, True), ('no_monotonicity', False, True),
                                     ('no_shallow', True, False)]:
        ends = union([plane(h, f, s, g, monotone, shallow) for f, s in planes])
        out[label] = m.packed(union([base, struct.unpack('<6f', m.packed(ends, .1))]))
    return out, len(patches), clipped
