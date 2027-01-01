"""H-238. Build a four-edge Pocket sketch with tangent semicircles.

Each curve keeps its own start and end handles. Four coincidence rows tie
them at the junctions. The two radii are separate CATIA dimensions. The
offline width driver updates both. Each arc centre has two coordinates,
with a point-on-axis coincidence in place of a zero offset.
"""
from dataclasses import replace

from . import rounded_sketch as sketch, rounded_spec
from .construct import constraint_fields, frame, integer, offset_fields, scalar, specification, u32
from .foundation import compact, obj, stamp
from .links import CORNER_TYPE, indexed, offset_links, profile_links, vector
from .scope import need
from .slot_cgm import edges


def names(number):
    return f'Sketch_Slot_{number}', f'Pocket_Slot_{number}'


def append(block, ctx, slot, plane, previous, number, objects, links):
    """Reuse the R21 Pocket limits, replace its four edges and extend the solver.

    As in rounded_sketch, reserve the first 38 slots of a rectangular
    profile. The two additional centre points start at sketch + 38.
    The caller assigns final type numbers and document ordinals.
    """
    s = ctx.serial-6
    need(s == len(objects)+1 == len(links)+1, 'slot group offset')
    predecessor = replace(ctx, ident=previous[1]-48)
    ordinary = specification(block, ctx, *names(number), ctx.stamp-13, ctx.group,
                             plane_id=plane, previous=predecessor, ordinal=number)
    objects.extend(ordinary.values())
    links.extend(profile_links(ctx, previous=previous[0]))
    path = edges(slot)
    points = {}
    key = ctx.ref

    def put(serial, row, link):
        need(s <= serial <= len(objects)+1, 'slot row offset')
        objects[serial-1:serial] = [row]
        links[serial-1:serial] = [link]

    def tick(serial):
        return ctx.stamp+sketch._tick(serial-s+15)

    def extra_id(serial):
        # The operation, solid and final document roots reserve 48..52.
        return ctx.ident+54+(serial-s-38)

    def add(serial, kind, role, ordinal, ident, attrs, fields):
        rule = kind == 'ConstraintDYS'
        ids = compact(ordinal)+integer(ident)+integer(ctx.group)*2
        row = obj(ctx, kind, role, serial, tick(serial), ids, 0x82,
                  8 if rule else 12, attrs, tick(serial)+1)
        put(serial, row, sketch._link(ctx, 1, (s, 2 if rule else s), fields))

    for i, segment in enumerate(path):
        start = s+22+2*i
        points[start], points[start+1] = segment.start, segment.end
        fields = [('StartPoint', start)]
        role, numbers = 'Line', None
        if segment.center is not None:
            center = s+38+i//2
            points[center] = segment.center
            fields.append(('Center', center))
            # Sketch parameters are radians. The CGM chart uses mm of arc.
            r = segment.radius
            numbers = (*segment.center, 0, r, segment.lo/r, segment.hi/r, 1)
            role = 'Circle'
        fields.append(('EndPoint', start+1))
        add(s+6+i, '2D'+role, role, i//2+1, ctx.ident+i,
            sketch._curve(segment, i+1, numbers=numbers), fields)
    for i, (serial, (x, y)) in enumerate(sorted(points.items())):
        packet = bytes.fromhex('d53de8e407378381')+scalar(x)+scalar(y)
        ident = ctx.ident+14+i if i < 8 else extra_id(serial)
        add(serial, '2DPoint', 'Point', i+1, ident, [('DataBloc', packet)], [])

    roster, children = [], []

    def register(serial, ident, targets):
        roster.append((serial, ident))
        children.extend(t for t in targets if t not in children)

    def relation(kind, pair, value=None):
        n = len(roster)
        serial = s+30+n if n < 4 else len(objects)+1
        if value is None:
            desc = CORNER_TYPE[:30]+u32(kind)+CORNER_TYPE[34:]
            targets = vector(*pair)
            items = [('ftype', desc), ('elts', targets), ('blocs', targets), ('father', s)]
            attrs = constraint_fields(key, bytes.fromhex)
        else:
            length, serial = serial, serial+1
            oid = extra_id(length)
            header = (b'\0\0'+key('LENGTH')+key('Offset')+b'\xea'+u32(length)
                      +stamp(tick(length))+integer(oid)+integer(ctx.group)+b'\x81\x03\x82')
            tail = b'\x84\x96\x82'+key('LENGTH')+scalar(value)+b'\x81I'
            put(length, frame(5, b'\2'+frame(6, header)+frame(7, b'\xfe')+tail),
                frame(9, b'\x14\x01\x82'+compact(serial)+frame(10, b'\xfe')))
            attrs = offset_fields(key, oid)
            items = offset_links(s, *pair, length, oid)
        ident = ctx.ident+30+n if n < 4 else extra_id(serial)
        add(serial, 'ConstraintDYS', 'ConstraintDYS', n+1, ident, attrs, items)
        register(serial, ident, pair)

    for i in range(4):
        relation(34, (s+23+2*i, s+22+2*((i+1) % 4)))
    for arc, line in ((7, 6), (7, 8), (9, 8), (9, 6)):
        relation(36, (s+arc, s+line))
    for i, arc in enumerate((s+7, s+9)):
        length = len(objects)+1
        base = replace(ctx, stamp=ctx.stamp-2*(s-15))
        rounded_spec._dimension(base, objects, links, arc, slot.width/2, i, extra_id(length),
                                defaults=True, sketch=s)
        register(length+1, extra_id(length+1), (arc,))
    for point in (s+38, s+39):
        for axis, value in zip((s+5, s+4), points[point], strict=True):
            if value:
                relation(33, (axis, point), abs(value))
            else:
                relation(34, (point, axis))

    members = [s+1, s+2, *range(s+6, s+10), *range(s+22, s+34), s+38, s+39,
               *(k for k, _ in roster[4:])]
    for label, old, size in (('_FtrList', 18, len(members)), ('bloc_children', 8, len(children))):
        objects[s-1] = sketch._operand(objects[s-1], key(label), compact(old), compact(size))
    objects[s] = sketch._operand(objects[s], key('Constraints'), integer(ctx.ident+33),
                                 integer(roster[-1][1]))
    links[s-1] = sketch._link(ctx, 10, (3, 2), [
        ('_FtrList', vector(*members)), ('SolveManager', s+1), ('bloc_children', vector(*children)),
        ('AbsoluteAxis', s+2), ('Geometries', b'\xfd'+compact(s+1)+key('OutputGeoms'))])
    links[s] = sketch._link(ctx, 11, (s, s), [
        ('Constraints', indexed(roster)),
        ('OutputGeoms', indexed([(s+3+i, ctx.ident+36+i) for i in range(3)])), ('AbsoluteAxis', s+2)])
    return (s, ctx.ident+39), (s+10, ctx.ident+48)
