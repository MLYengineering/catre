"""H-184 · Generate a Pad with the line/arc sketch layout of H-182.

The first four edges precede the Pad. The next four follow the Pad group
so the operation, output, plane and limit serials retain their usual slots.
The ordered sketch roster also determines the order of the mode vector.
"""
from math import pi

from .construct import byte, constraint_fields, frame, integer, scalar, specification
from .foundation import compact, obj
from .links import CORNER_TYPE, indexed, profile_links, vector
from .scope import need
from .section_profile import indexed_ring
from .section_wire import segments
from .sections import end_of


_EDGES = (21, 22, 23, 24, 53, 54, 55, 56)
ARC_SERIALS = _EDGES[1::2]
_TIES = (45, 46, 47, 48, 69, 70, 71, 72)
_TIE_IDS = (30, 31, 32, 33, 66, 67, 68, 69)
_X = bytes.fromhex


def _link(base, code, owners, fields):
    prefix = b'\x54\x01'+compact(code)+b''.join(map(compact, owners))
    data = b''.join(base.ref(k)+(compact(v) if isinstance(v, int) else v) for k, v in fields)
    return frame(9, prefix+frame(10, data+b'\xfe'))


def _operand(row, field, before, after):
    """Change one fixed-width operand only inside our own generated 7C07."""
    start = end_of(row, 7, len(row), 6)
    stop = end_of(row, start, len(row), 7)
    body = row[start+6:stop]
    need(len(before) == len(after) and body.count(field+before) == 1, 'unexpected sketch operand')
    return row[:start+6]+body.replace(field+before, field+after)+row[stop:]


def _base(block, base):
    """Reuse the ordinary R21 Pad rows. Arc type 17 shifts Pad through MFparameter by one."""
    plain = specification(block, base, 'Sketch_Block', 'Pad_Block', base.stamp-13, base.group)
    objects = dict(enumerate(plain.values(), 15))
    links = dict(enumerate(profile_links(base), 15))
    for serial in range(25, 53):
        row, rel = objects[serial], links[serial]
        pos = end_of(row, 7, len(row), 6)-1
        need(0x92 <= row[pos] <= 0x9d and rel[8] == row[pos], 'unexpected Pad type')
        code = byte(row[pos]+1)
        objects[serial] = row[:pos]+code+row[pos+1:]
        links[serial] = rel[:8]+code+rel[9:]
    return objects, links


def _tick(serial):
    """Keep the original creation intervals for existing lines and endpoints."""
    if serial < 25:
        return 2*(serial-21)
    if serial < 45:
        return 28+2*(serial-37)
    return 80+2*(serial-53)


def _numbers(segment):
    """Seven DataBloc numbers. Parameters on a sketch arc are angles in radians."""
    if segment.center is None:
        x, y = segment.start
        dx, dy = segment.direction
        return x-segment.lo*dx, y-segment.lo*dy, dx, dy, segment.lo, segment.hi, 1
    # Snap to quadrant boundaries only after the H-181 tangent and via checks.
    q = round(2*segment.lo/(pi*segment.radius))
    if segment.reverse:
        return *segment.center, 0, segment.radius, (q+1)*pi/2, q*pi/2, -1
    return *segment.center, 0, segment.radius, q*pi/2, (q+1)*pi/2, 1


def _curve(segment, rank, *, numbers=None):
    if numbers is None:
        numbers = _numbers(segment)
    values = b''.join(byte(232-int(x)) if x in (-1, 0, 1) else scalar(x) for x in numbers)
    attrs = [('_FtrList', '81e8e01a37fe'), ('StartPoint', 'd543e8c01737fe')]
    if segment.center is not None:
        attrs.append(('Center', 'd547e8c01737fe'))
    return attrs + [('DataBloc', _X('d53de8e407378881')+values),
                    ('EndPoint', 'd545e8c01737fe'), ('Sense', 'd368e8c01c3782'),
                    ('ReportName', _X('d593e8e01c378281')+compact(rank))]


def tangent_rows(spec, base):
    """Adapt H-186's dimension-aware traversal to a newly built, synchronized Pad.

    The pending transplant calls loop() in ties-only mode. Here the four
    radii already exist. Keep them and use the same smooth-pair selection.
    """
    from tools import graft172, outline182

    sketch = outline182.Sketch(graft172.Doc(spec), 15)
    order, ties = outline182.loop(sketch, only_ties=False)
    pairs = outline182.smooth(sketch, order)
    need(tuple(order) == _EDGES and len(ties) == 16 and len(set(pairs)) == len(pairs) == 8,
         'expected eight smooth junctions')
    kind = outline182.KIND_AT
    descriptor = CORNER_TYPE[:kind]+byte(outline182.TANGENCY)+CORNER_TYPE[kind+1:]
    attrs = constraint_fields(base.ref, _X)
    for i, pair in enumerate(pairs):
        # The four radius groups end at serial 88 and ID base+84.
        # The first private Hole sketch starts at ID base+93.
        serial, oid = 89+i, base.ident+85+i
        tick = base.stamp+_tick(serial)
        ids = compact(13+i)+integer(oid)+integer(base.group)*2
        row = obj(base, 'ConstraintDYS', 'ConstraintDYS', serial, tick, ids,
                  129+28, 8, attrs, tick+1)
        targets = vector(*pair)
        link = _link(base, 28, (15, 2), [('ftype', descriptor), ('elts', targets),
                                        ('blocs', targets), ('father', 15)])
        yield (serial, oid), pair, row, link


def outline_drivers(block, section):
    """Return (solver serial, type, ordered operands, mm) for the centered Pad.

    The loop can start at any corner. Classify sides by traversal direction.
    A point on one support measured against the opposite line fixes the span
    without making the trimmed length or the parallelism a second driver.
    """
    path = segments(indexed_ring(section))
    sides = {edge.direction: (s, 37+2*i)
             for i, (s, edge) in enumerate(zip(_EDGES[::2], path[::2], strict=True))}
    left, x = sides[0, -1]
    bottom, y = sides[1, 0]
    right, opposite_x = sides[0, 1]
    top, opposite_y = sides[-1, 0]
    return ((97, 50, (left, 20), None), (98, 49, (bottom, 19), None),
            (99, 50, (right, 20), None), (100, 49, (top, 19), None),
            (102, 33, (opposite_x, left), block.width),
            (104, 33, (opposite_y, bottom), block.depth),
            (106, 33, (x, 20), block.width/2),
            (108, 33, (y, 19), block.depth/2))


def rows(block, base, section, *, constraints=(), tangents=(), drivers=()):
    """Return object and link lists for rows 15–72, without prefix or dimensions.

    Each optional radius constraint contributes its (serial, identifier) in
    corner order. Its owner is this sketch. Its target is the corresponding
    ARC_SERIALS entry. The caller appends the constraint and parameter rows.
    """
    need(base.serial == 21 and len(constraints) in (0, 4), 'expected a first sketch and four or no radii')
    need(len(section) == 4 and {c.xy for c in section} == {a for a, _ in block.edges()},
         'rounded section differs from stock')
    path = segments(indexed_ring(section))
    objects, links = _base(block, base)
    W = base.ref

    def add(serial, kind, role, code, ordinal, delta, attrs, fields, *, tie=False):
        tick = base.stamp+_tick(serial)
        ids = compact(ordinal)+integer(base.ident+delta)+integer(base.group)*2
        objects[serial] = obj(base, kind, role, serial, tick, ids, 129+code,
                              8 if tie else 12, attrs, tick+1)
        links[serial] = _link(base, code, (15, 2 if tie else 15), fields)

    points = {}
    endpoints = []
    for i, (serial, segment) in enumerate(zip(_EDGES, path, strict=True)):
        j, arc = divmod(i, 2)
        start = (57 if arc else 37)+2*j
        endpoints.append((start, start+1))
        points[start], points[start+1] = segment.start, segment.end
        fields = [('StartPoint', start)]
        if arc:
            points[65+j] = segment.center
            fields.append(('Center', 65+j))
        fields.append(('EndPoint', start+1))
        role = 'Circle' if arc else 'Line'
        add(serial, '2D'+role, role, 16+arc, j+1, 4*arc+j, _curve(segment, i+1), fields)

    for i, (serial, p) in enumerate(sorted(points.items())):
        attrs = [('DataBloc', _X('d53de8e407378381')+scalar(p[0])+scalar(p[1]))]
        # Keep the original eight line-point IDs. Arc points use offsets 54..65.
        delta = 14+i if i < 8 else 54+(i-8)
        add(serial, '2DPoint', 'Point', 27, i+1, delta, attrs, [])

    # Every edge has two distinct points. Even the last-to-first join is
    # explicit. bloc_children lists constraint targets in first-use order.
    children = []
    entries = []
    common = constraint_fields(W, _X)
    for i, (serial, delta) in enumerate(zip(_TIES, _TIE_IDS, strict=True)):
        pair = endpoints[i][1], endpoints[(i+1) % 8][0]
        children.extend(pair)
        entries.append((serial, base.ident+delta))
        binding = [('ftype', CORNER_TYPE), ('elts', vector(*pair)),
                   ('blocs', vector(*pair)), ('father', 15)]
        if i < 4:
            links[serial] = _link(base, 28, (15, 2), binding)
        else:
            add(serial, 'ConstraintDYS', 'ConstraintDYS', 28, i+1, delta, common, binding, tie=True)
    if constraints:
        indices = [s for s, _ in constraints]
        need(indices[0] > 72 and indices == sorted(set(indices)) and
             len({oid for _, oid in constraints}) == 4, 'ambiguous radius bindings')
        entries.extend(constraints)
        children.extend(ARC_SERIALS)
    if tangents:
        need(constraints and len(tangents) == 8, 'incomplete tangent group')
        for entry, pair, _, _ in tangents:
            entries.append(entry)
            children.extend(s for s in pair if s not in children)
    if drivers:
        need(tangents and len(drivers) == 8, 'incomplete outline group')
        for i, (serial, _, pair, _) in enumerate(drivers):
            entries.append((serial, base.ident+132+i))
            children.extend(s for s in pair if s not in children)
    members = [16, 17, *range(21, 25), *range(37, 49), *range(53, 73), *(s for s, _ in entries[len(_TIES):])]
    for key, old, new in (('_FtrList', 18, len(members)), ('bloc_children', 8, len(children))):
        objects[15] = _operand(objects[15], W(key), compact(old), compact(new))
    objects[15] = _operand(objects[15], W('LastReportName')+_X('d36fe8c01c37'), compact(4), compact(8))
    objects[16] = _operand(objects[16], W('Constraints'), integer(base.ident+33), integer(max(i for _, i in entries)))
    links[15] = _link(base, 10, (3, 2), [
        ('_FtrList', vector(*members)), ('SolveManager', 16), ('bloc_children', vector(*children)),
        ('AbsoluteAxis', 17), ('Geometries', b'\xfd'+compact(16)+W('OutputGeoms'))])
    links[16] = _link(base, 11, (15, 15), [
        ('Constraints', indexed(entries)),
        ('OutputGeoms', indexed([(18+i, base.ident+36+i) for i in range(3)])), ('AbsoluteAxis', 17)])
    return [objects[i] for i in range(15, 73)], [links[i] for i in range(15, 73)]
