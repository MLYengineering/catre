"""H-222 and H-231. Drive a convex sketch of five to eight straight edges.

Keep the R21 Pad, support and limit slots of an ordinary four-line sketch.
Additional lines, endpoint handles and coincidence pairs follow the Pad group.
An axis distance drives each independent coordinate. The stored point
chooses the side. Exact zeros use point-on-axis coincidence instead.
"""
from collections import Counter

from . import history218, rounded_sketch as sketch, rounded_spec, section_profile, section_wire
from .check_document import read_regions
from .construct import constraint_fields, frame, integer, offset_fields, scalar, specification, u32
from .foundation import compact, obj, prefix, stamp
from .links import CORNER_TYPE, indexed, offset_links, profile_links, vector
from .scope import need
from .signed_spec import _count


def _slots(n):
    """Keep the original four edges in place and extend each group in order."""
    extra = n-4
    edges = (*range(21, 25), *range(53, 53+extra))
    points = (*range(37, 45), *range(53+extra, 53+3*extra))
    ties = (*range(45, 49), *range(53+3*extra, 53+4*extra))
    return edges, points, ties


def _path(plan):
    need(len(plan.section) in section_profile.SHARP_SIDES and all(c.radius == 0 for c in plan.section),
         'expected five to eight sharp corners')
    return section_wire.segments(section_profile.indexed_ring(plan.section))


def _rules(path, edges, points):
    """Tie adjacent endpoint handles. Then fix two coordinates per vertex.

    A vertical incoming line already fixes this vertex's X relative to
    its predecessor. Use one vertical relation in place of another offset.
    The same argument applies to Y after a horizontal line.
    """
    for i, point in enumerate(points[1::2]):
        yield 34, (point, points[(2*i+2) % len(points)]), None
    for i, edge in enumerate(path):
        start = points[2*i]
        for j, (axis, coordinate) in enumerate(zip((20, 19), edge.start, strict=True)):
            if coordinate == path[i-1].start[j]:
                yield 50-j, (edges[i-1], axis), None
            elif coordinate == 0:
                yield 34, (start, axis), None
            else:
                yield 33, (axis, start), abs(coordinate)


def _rows(block, plan, base, root, reserve):
    """Make just the polygon group, allocating extra IDs after the reserved Hole range."""
    path = _path(plan)
    n = len(path)
    edges, points, ties = _slots(n)
    plain = specification(block, base, 'Sketch_Block', 'Pad_Block', base.stamp-13, base.group)
    rows = dict(enumerate(plain.values(), 15))
    rel = dict(enumerate(profile_links(base), 15))
    key = base.ref

    def oid(s):
        return base.ident+reserve+s

    def add(s, ordinal, kind, role, code, ident, attrs, items):
        rule = kind == 'ConstraintDYS'
        tick = base.stamp+sketch._tick(s)
        ids = compact(ordinal)+integer(ident)+integer(base.group)*2
        rows[s] = obj(base, kind, role, s, tick, ids, 129+code, 8 if rule else 12, attrs, tick+1)
        rel[s] = sketch._link(base, code, (15, 2 if rule else 15), items)

    for i, (serial, seg) in enumerate(zip(edges, path, strict=True)):
        start, end = points[2*i:2*i+2]
        add(serial, i+1, '2DLine', 'Line', 16, base.ident+i if i < 4 else oid(serial),
            sketch._curve(seg, i+1), [('StartPoint', start), ('EndPoint', end)])
        for j, (s, (x, y)) in enumerate(((start, seg.start), (end, seg.end)), 2*i):
            data = bytes.fromhex('d53de8e407378381')+scalar(x)+scalar(y)
            add(s, j+1, '2DPoint', 'Point', 26, base.ident+14+j if j < 8 else oid(s),
                [('DataBloc', data)], [])

    roster, children = [], []
    for i, (typ, pair, value) in enumerate(_rules(path, edges, points)):
        if value is None:
            serial = ties[i] if i < n else max(rows)+1
            targets = vector(*pair)
            desc = CORNER_TYPE[:30]+u32(typ)+CORNER_TYPE[34:]
            items = [('ftype', desc), ('elts', targets), ('blocs', targets), ('father', 15)]
            attrs = constraint_fields(key, bytes.fromhex)
        else:
            length = max(rows)+1
            serial = length+1
            header = (b'\0\0'+key('LENGTH')+key('Offset')+b'\xea'+u32(length)
                      +stamp(base.stamp+sketch._tick(length))+integer(oid(length))
                      +integer(base.group)+b'\x81\x03'+compact(21))
            tail = b'\x84\x96\x82'+key('LENGTH')+scalar(value)+b'\x81I'
            rows[length] = frame(5, b'\2'+frame(6, header)+frame(7, b'\xfe')+tail)
            rel[length] = frame(9, b'\x14\x01'+compact(21)+compact(serial)+frame(10, b'\xfe'))
            attrs = offset_fields(key, oid(length))
            items = offset_links(15, *pair, length, oid(length))
        ident = base.ident+30+i if i < 4 else oid(serial)
        add(serial, i+1, 'ConstraintDYS', 'ConstraintDYS', 27, ident, attrs, items)
        roster.append((serial, ident))
        children.extend(s for s in pair if s not in children)

    members = [16, 17, *sorted((*edges, *points, *ties)), *(s for s, _ in roster[n:])]
    for label, old, size in (('_FtrList', 18, len(members)), ('bloc_children', 8, len(children))):
        rows[15] = _count(rows[15], key(label), old, size)

    def last(size):
        return compact(619+size)+bytes.fromhex('e8c01c37')+compact(size)

    rows[15] = sketch._operand(rows[15], key('LastReportName'), last(4), last(n))
    rows[16] = sketch._operand(rows[16], key('Constraints'), integer(base.ident+33),
                               integer(roster[-1][1]))
    rel[15] = sketch._link(base, 10, (3, 2), [
        ('_FtrList', vector(*members)), ('SolveManager', 16), ('bloc_children', vector(*children)),
        ('AbsoluteAxis', 17), ('Geometries', b'\xfd'+compact(16)+key('OutputGeoms'))])
    rel[16] = sketch._link(base, 11, (15, 15), [
        ('Constraints', indexed(roster)), ('OutputGeoms', indexed([(18+i, base.ident+36+i)
                                                                    for i in range(3)])), ('AbsoluteAxis', 17)])
    objects = list(prefix(base, root).values())+[rows[s] for s in range(15, max(rows)+1)]
    links = [None]*14+[rel[s] for s in range(15, max(rows)+1)]
    return objects, links


def compose(block, *, identity, plan):
    groups, words, base, root = rounded_spec._start(block, identity, plan, long_series=True)
    from . import section_ids
    allocation = section_ids.allocate(len(groups), polygon=True)
    objects, links = _rows(block, plan, base, root, allocation.outline)
    return rounded_spec._finish(block, groups, words, base, root, objects, links, allocation)


def _verify_outline(spec, path, part, checks, ranks):
    from tools import constraints191

    n = len(path)
    edges, points, ties = _slots(n)
    need(history218._check_profile(spec, 15, path) == edges, 'polygon line order')
    need(not part.unread, 'incomplete polygon readback')
    # Distinct point handles at a shared corner have equal coordinates.
    # Checking their locations alone would allow exchanging both bindings.
    for i, line in enumerate(edges):
        need(part.links(line, 'StartPoint') == [points[2*i]]
             and part.links(line, 'EndPoint') == [points[2*i+1]], 'polygon endpoint binding')
    need(all(not failures for _, _, failures in checks.values()), 'polygon constraint references')
    rank = ranks[15]
    actual = part.constraints(15)
    need(len(actual) == 3*n and rank.get('unknowns') == rank.get('rank') == 6*n,
         'underconstrained polygon')
    need(tuple(actual[:n]) == ties and part.links(16, 'Constraints') == actual,
         'polygon constraint roster')
    counts = Counter()
    for serial, (kind, pair, mm) in zip(actual, _rules(path, edges, points), strict=True):
        need(part.rows[serial].get('number') == kind and part.links(serial, 'elts') == list(pair)
             and part.value(serial, 'mode_integer') == constraints191.DRIVING,
             'wrong polygon driver')
        values = [part.rows[s]['value'] for s in part.links(serial, 'values')]
        need(values == ([] if mm is None else [mm]), 'wrong polygon dimension')
        residuals = constraints191.fit(part, serial)
        need(residuals and max(map(abs, residuals)) < 1e-6, 'unverified polygon constraint')
        counts[constraints191.KINDS[kind]] += 1
    return dict(outline=rank, constraints=dict(counts), checked_pad_relations=len(actual),
                geometric_fits=checks['the geometry fits the constraint'][0])


def _verify(spec, plan):
    from tools import constraints191

    path = _path(plan)
    part = constraints191.Part(spec)
    return _verify_outline(spec, path, part, *constraints191.check(part))


def verify(raw, plan):
    return _verify(read_regions(raw)[16].payload, plan)
