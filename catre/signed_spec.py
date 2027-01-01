"""Recompile a fully driven orthogonal Pad with one or two re-entrant turns.

Keep the built R21 Pad and Hole groups of H-184. The first four edge,
eight endpoint and four coincidence slots precede the extensible part
of the sketch. Additional geometry is numbered beyond all four Hole
groups, regardless of how many cuts are currently present.
"""
from . import rounded_sketch as sketch, rounded_spec, section_profile, section_wire
from .construct import constraint_fields, frame, integer, offset_fields, scalar, u32
from .foundation import compact, obj, prefix, stamp
from .links import CORNER_TYPE, indexed, offset_links, vector
from .scope import need
from .sections import end_of
from tools.outline182 import COINCIDENCE, TANGENCY


def _count(row, key, old, size):
    """Update both enclosing lengths if a 7C07 count outgrows its first byte."""
    start = end_of(row, 7, len(row), 6)
    stop = end_of(row, start, len(row), 7)
    body = row[start+6:stop]
    search = key+compact(old)
    need(body.count(search) == 1, 'ambiguous sketch count')
    fields = body.replace(search, key+compact(size))
    return frame(5, row[6:start]+frame(7, fields)+row[stop:])


def compose(block, *, identity, plan):
    groups, words, base, root = rounded_spec._start(block, identity, plan, ('Tolerance', 'Range'))
    ring = section_profile.indexed_ring(plan.section)
    path = section_wire.segments(ring)
    n = len(path)
    need(n in (12, 16), 'expected six or eight turns')
    rows, rel = sketch._base(block, base)
    key = base.ref

    def oid(serial):
        return base.ident+400+serial

    def add(s, ordinal, kind, role, code, ident, attrs, items):
        rule = kind == 'ConstraintDYS'
        tick = base.stamp+sketch._tick(s)
        ids = compact(ordinal)+integer(ident)+integer(base.group)*2
        rows[s] = obj(base, kind, role, s, tick, ids, 129+code, 8 if rule else 12, attrs, tick+1)
        rel[s] = sketch._link(base, code, (15, 2 if rule else 15), items)

    edges = [*range(21, 25), *range(53, 53+n-4)]
    points = [*range(37, 45), *range(edges[-1]+1, edges[-1]+1+2*n-8)]
    centers = list(range(points[-1]+1, points[-1]+1+n//2))
    ties = [*range(45, 49), *range(centers[-1]+1, centers[-1]+1+n-4)]
    xy = []
    for i, (serial, seg) in enumerate(zip(edges, path, strict=True)):
        arc = i % 2
        role = 'Circle' if arc else 'Line'
        items = [('StartPoint', points[2*i])]
        if arc:
            items.append(('Center', centers[i//2]))
        items.append(('EndPoint', points[2*i+1]))
        add(serial, i//2+1, '2D'+role, role, 16+arc, base.ident+i if i < 4 else oid(serial),
            sketch._curve(seg, i+1), items)
        xy.extend([seg.start, seg.end])
    xy.extend(seg.center for seg in path[1::2])
    for i, (s, (x, y)) in enumerate(zip(points+centers, xy, strict=True)):
        data = bytes.fromhex('d53de8e407378381')+scalar(x)+scalar(y)
        add(s, i+1, '2DPoint', 'Point', 27, base.ident+14+i if i < 8 else oid(s),
            [('DataBloc', data)], [])

    roster, children = [], []

    def rule(serial, typ, pair, value=None):
        targets = vector(*pair)
        ident = base.ident+30+len(roster) if serial < 49 else oid(serial)
        if value is None:
            code = CORNER_TYPE[:30]+u32(typ)+CORNER_TYPE[34:]
            items = [('ftype', code), ('elts', targets), ('blocs', targets), ('father', 15)]
            attrs = constraint_fields(key, bytes.fromhex)
        else:
            need(value > 1e-6 and typ == 33, 'support on an axis')
            length = serial-1
            header = (b'\0\0'+key('LENGTH')+key('Offset')+b'\xea'+u32(length)
                      +stamp(base.stamp+sketch._tick(length))+integer(oid(length))
                      +integer(base.group)+b'\x81\x03'+compact(22))
            tail = b'\x84\x96\x82'+key('LENGTH')+scalar(value)+b'\x81I'
            rows[length] = frame(5, b'\2'+frame(6, header)+frame(7, b'\xfe')+tail)
            rel[length] = frame(9, b'\x14\x01'+compact(22)+compact(serial)+frame(10, b'\xfe'))
            attrs = offset_fields(key, oid(length))
            items = offset_links(15, *pair, length, oid(length))
        add(serial, len(roster)+1, 'ConstraintDYS', 'ConstraintDYS', 28, ident, attrs, items)
        roster.append((serial, ident))
        children.extend(s for s in pair if s not in children)

    for i, s in enumerate(ties):
        rule(s, COINCIDENCE, (points[2*i+1], points[(2*i+2) % (2*n)]))
    objects = list(prefix(base, root).values())+[rows[s] for s in range(15, max(rows)+1)]
    links = [None]*14+[rel[s] for s in range(15, max(rel)+1)]
    for i in range(1, n, 2):
        length = len(objects)+1
        rounded_spec._dimension(base, objects, links, edges[i], path[i].radius,
                                len(roster)-8, oid(length), defaults=True)
        roster.append((length+1, oid(length+1)))
        children.append(edges[i])
    serial = len(objects)+1
    for i in range(1, n, 2):
        for j in (i-1, (i+1) % n):
            rule(serial, TANGENCY, (edges[i], edges[j]))
            serial += 1
    for i in range(0, n, 2):
        vertical = path[i].direction[0] == 0
        axis = 20 if vertical else 19
        rule(max(rows)+1, 50 if vertical else 49, (edges[i], axis))
        rule(max(rows)+2, 33, (points[2*i], axis), abs(path[i].start[0 if vertical else 1]))
    members = [16, 17, *range(21, 25), *range(37, 49), *range(53, ties[-1]+1),
               *(s for s, _ in roster[n:])]
    for label, old, size in (('_FtrList', 18, len(members)), ('bloc_children', 8, len(children))):
        objects[14] = _count(objects[14], key(label), old, size)
    # H-192. A reference-plane sketch updates both the field and its count.
    def last(size):
        return compact(619+size)+bytes.fromhex('e8c01c37')+compact(size)

    objects[14] = sketch._operand(objects[14], key('LastReportName'), last(4), last(n))
    objects[15] = sketch._operand(objects[15], key('Constraints'), integer(base.ident+33),
                                  integer(roster[-1][1]))
    links[14] = sketch._link(base, 10, (3, 2), [
        ('_FtrList', vector(*members)), ('SolveManager', 16), ('bloc_children', vector(*children)),
        ('AbsoluteAxis', 17), ('Geometries', b'\xfd'+compact(16)+key('OutputGeoms'))])
    links[15] = sketch._link(base, 11, (15, 15), [
        ('Constraints', indexed(roster)), ('OutputGeoms', indexed([(18+i, base.ident+36+i)
                                                                    for i in range(3)])), ('AbsoluteAxis', 17)])
    for s in range(len(objects)+1, max(rows)+1):
        objects.append(rows[s])
        links.append(rel[s])
    return rounded_spec._finish(block, groups, words, base, root, objects, links)
