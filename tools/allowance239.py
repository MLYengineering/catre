"""H-239. Exploratory prediction on H-235 cap axes and negative controls for Rib hulls."""
from math import cos, dist, sin
from types import SimpleNamespace
import struct

from tools import bounds230 as m, evidence235 as ev, envelope235 as env
from tools.faces215 import need, roster


def pole(z, radius, sign, half, coefficient=.00313):
    """Empirical reach before the 0.1 mm allowance. Fitted on the H-235 comparison."""
    need(radius > 0 and sign in (-1, 1) and 0 < half < 1.571, 'cap')
    return z+sign*radius*(cos(half)+half*sin(half)*(1-half**2/12+coefficient*half**4))


def cap(a, face):
    (carrier, *loops), _ = a.refs(face)
    if a.kind(carrier) != 0xcb:
        return None
    need(len(loops) == 1, 'cap_loop')
    ev.sphere_limits(a, carrier, loops[0])
    sf = a.surface(carrier)
    need(abs(abs(sf.z[2])-1) < 1e-10, 'axis')
    lo, hi = struct.unpack_from('<2d', a.data(carrier), 121)
    sign = 1 if (lo+hi)*sf.z[2] > 0 else -1
    return sf.origin[2], sf.minor, sign, (hi-lo)/2


def shafts(x, ids, target, geo):
    a = m.Older(x, geo)
    caps = [c for face in ids if (c := cap(a, face))]
    if not caps:
        return None
    need(len(caps) == 2 and len(set(caps)) == 1, 'pair')
    z, r, sign, h = caps[0]
    uses, extra = a.edges(ids)
    points = a.measure(list(a.endpoints(uses)))[1]
    box = list(m.bounds(points+extra))
    axis = 5 if sign > 0 else 4
    need(abs(box[axis]-(z+sign*r)) < 1e-6, 'pole_not_extreme')
    result = dict(stages=1, fixed=m.packed(box, .1) == m.packed(target))
    for label, coefficient in [('nearby', 1/320), ('fitted', .00313)]:
        box[axis] = pole(z, r, sign, h, coefficient)
        fit = m.packed(box, .1)
        result[label+'_axis'] = struct.unpack('<6f', fit)[axis] == target[axis]
        result[label+'_box'] = fit == m.packed(target)
    return result


def cut(points, t):
    """Split a homogeneous Bézier curve at a fraction of its parameter interval."""
    need(0 <= t <= 1, 'fraction')
    left, right = [], []
    while points:
        left.append(points[0])
        right.append(points[-1])
        points = tuple(env.mix(p, q, t) for p, q in zip(points, points[1:]))
    return tuple(left), tuple(reversed(right))


def restrict(points, lo, hi):
    need(0 <= lo < hi <= 1, 'trim')
    if hi < 1:
        points = cut(points, hi)[0]
    return cut(points, lo/hi)[1] if lo else points


def rectangle(h, face, surface, line):
    """Determine the occupied chart rectangle from the four directed trims."""
    need(len(face.loops) == 1 and face.loops[0].outer, 'outer')
    loop, = face.loops
    points = []
    for j, use in enumerate(loop.uses):
        curve = h.curves[use.curve]
        need(curve.kind == line, 'trim_line')
        points.extend(curve.at(t) for t in h.limits[loop.tag, j][:2])
    u, v = zip(*points)
    edges = (min(u), max(u), min(v), max(v))
    domain = tuple(y if abs(x-y) < 1e-8 else x for x, y in zip(edges, surface.domain))
    a, b, c, d = domain
    low, high, bottom, top = surface.domain
    need(low <= a < b <= high and bottom <= c < d <= top, 'patch_range')
    env.patch_edges(h, face, SimpleNamespace(domain=domain), line)
    return domain


def trimmed(surface, domain):
    """Decompose in both directions. Restrict each intersecting span to the active rectangle."""
    p, q = surface.degree
    fu, fv = surface.flat
    a, b, c, d = domain
    need((fu[0], fu[-1], fv[0], fv[-1]) == surface.domain and
         fu[0] <= a < b <= fu[-1] and fv[0] <= c < d <= fv[-1], 'domain')
    for row in surface.poles:
        for point in row:
            env.xyz(point)
    for u0, u1, rows in env.spans(fu, p, surface.poles):
        l, r = max(u0, a), min(u1, b)
        if l >= r:
            continue
        columns = tuple(restrict(col, (l-u0)/(u1-u0), (r-u0)/(u1-u0))
                        for col in zip(*rows, strict=True))
        for v0, v1, grid in env.spans(fv, q, columns):
            low, high = max(v0, c), min(v1, d)
            if low >= high:
                continue
            block = tuple(restrict(row, (low-v0)/(v1-v0), (high-v0)/(v1-v0))
                          for row in zip(*grid, strict=True))
            mid = env.xyz(next(env.divide(block))[-1][-1])
            need(dist(mid, surface.at((l+r)/2, (low+high)/2)) < 1e-7, 'trim_crosscheck')
            yield block


def ribs(x, volumes, target, adapter):
    g = adapter.b
    if x.family == 'compact':
        records = {t: g.Record(t, r.kind, x.cgm[r.start+1], r.start, r.payload, r.end,
                               x.cgm[r.payload:r.end]) for t, r in x.records.items()}
        book = g.Book(records, min(r.start for r in records.values()),
                      max(r.end for r in records.values()), len(x.cgm))
    else:
        book = adapter.book(x.cgm)[0]
    need(len(volumes) == 1, 'volumes')
    h = g.shape(book, g.solid(book, volumes[0]))
    patches = [s for s in h.surfaces.values() if s.kind == 0x34]
    if not patches:
        return None
    need(not g.check(h, book), 'shape')
    need(all(s.kind in (0x34, g.PLANE) for s in h.surfaces.values()), 'mixed')
    grids, blocks, halves = [], [], []
    clipped = 0
    for shell in h.solid.shells.values():
        for face in shell:
            surface = h.surfaces[face.tag]
            if surface.kind == 0x34:
                domain = rectangle(h, face, surface, g.LINE)
                clipped += domain != surface.domain
                grids.append(surface.poles)
                blocks.extend(trimmed(surface, domain))
    for block in blocks:
        halves.extend(env.divide(block))
    lo, hi = m.common_margin(env.envelope(blocks), target)
    result = dict(stages=1, clipped=clipped, pieces=len(blocks), measured_uniform=lo-hi <= 2*env.EPS)
    for label, nets in [('poles', grids), ('knots', blocks), ('halves', halves)]:
        box = m.bounds([env.xyz(p) for grid in nets for row in grid for p in row])
        lo, hi = m.common_margin(box, target)
        result[label+'_uniform'] = lo <= hi
        result[label+'_fixed'] = m.packed(box, .1) == m.packed(target)
        result[label+'_outside'] = all((b-a)*(1 if j % 2 else -1) >= 0
                                       for j, (a, b) in enumerate(zip(box, target)))
    return result


def wider(x, geo, stats):
    """Check all boxed E5 result rows with a single supported cap geometry, including repeats."""
    if x.family != 'E5' or not any(r.kind == 0xcb for r in x.records.values()):
        return
    a = m.Older(x, geo)
    p = x.part
    cases = []
    first_caps = set()
    for key, row in x.past['results'].items():
        if len(x.tags[key]) != 1:
            continue
        tag = x.tags[key][0][1]
        serial = row['entity']
        if tag not in x.records or a.kind(tag) != 0x1f4 or serial not in p.rows:
            continue
        try:
            target = m.root.group_data(x, tag)[2]
            if target is None:
                continue
            paths = roster(x.cgm, x.family, x.records, tag)
            caps = {c for path in paths if (c := cap(a, path[-1]))}
        except (ValueError, KeyError, IndexError, struct.error):
            continue
        if len(caps) != 1:
            continue
        shape, = caps
        feature = p.rows[serial][1]['owner'] if p.kind(serial) == 'Solid' else serial
        first_stage = p.kind(feature) == 'Shaft' and p.link(feature, 'ResultIN') is None
        if first_stage:
            first_caps.add(shape)
        sign = shape[2]
        predicted, = struct.unpack('<f', struct.pack('<f', pole(*shape)+sign*.1))
        actual = target[5 if sign > 0 else 4]
        cases.append((first_stage, shape, (actual-predicted)*sign))
    for first_stage, shape, excess in cases:
        row = stats['cap_rows.first' if first_stage else 'cap_rows.other']
        row['rows'] += 1
        row['same_cap_as_first'] += shape in first_caps
        row['axis_match'] += excess == 0
        row['farther'] += excess > 0


def first(x, adapter, groups):
    """Compare only H-230 first stages with an existing Solid box and matching face paths."""
    wider(x, adapter.b, groups)
    p = x.part
    for i in p.rows:
        kind = p.kind(i)
        if kind != ('Shaft' if x.family == 'E5' else 'Rib') or p.link(i, 'ResultIN') is not None:
            continue
        j = p.link(i, 'ResultOUT')
        if p.kind(j) != 'Solid' or not p.results_of.get(j):
            continue
        try:
            a, b = x.stage(i), x.stage(j)
            need(a['group'] != b['group'] and ev.s.signature(a) == ev.s.signature(b), 'signature')
            target = m.root.group_data(x, b['group'])[2]
            if target is None:
                continue
            volumes, _, src, _ = m.root.group_data(x, a['group'])
            if kind == 'Shaft':
                result = shafts(x, [f['path'][-1] for f in a['faces']], target, adapter.b)
            elif src is None:
                result = ribs(x, volumes, target, adapter)
            else:
                continue
            if result:
                sample = 'shared' if src is not None else 'target'
                groups[kind+'.'+x.family+'.'+sample].update({k: int(v) for k, v in result.items()})
        except (ValueError, KeyError, IndexError, struct.error):
            groups['open'][x.family+'.'+kind] += 1
