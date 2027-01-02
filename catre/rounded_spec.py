"""H-184. Bind the eight-edge Pad, four driving radii and positioned through Holes."""
from dataclasses import replace

from . import feature_groups, radius, section_ids, section_profile
from .construct import constraint_fields, frame, integer, offset_fields, radius_fields, scalar, u32, vocabulary
from .foundation import PREFIX, compact, fields, obj, prefix, stamp
from .hole_fields import WORDS
from .hole_spec import hide_sketches
from .links import CORNER_TYPE, indexed, offset_links, references, vector
from .scope import need
from .spec_stream import assemble, dictionary
from .through63 import Through


def _dimension(base, objects, links, arc, value, index, length_id, *, defaults=False, sketch=15):
    """Emit the K5.9 radius layout with this sketch's own type numbers and references."""
    word = base.ref
    length = len(objects)+1
    key = length+1
    tick = base.stamp+80+2*(length-53)
    # First appearance in the profile is Line, Circle, Pad, ... LENGTH.
    types = {'LENGTH': 22, 'ConstraintDYS': 28, radius.DIM: 30, radius.AXIS: 31}

    def append(kind, role, ids, flags, attrs, tail, owner, data=b''):
        tag = compact(types[kind])
        serial = len(objects)+1
        header = (bytes((0, flags))+word(kind)+word(role)+b'\xea'+u32(serial)
                  +stamp(tick+2*(serial-length))+ids+b'\x03'+tag)
        objects.append(frame(5, (b'\0' if flags else b'\2')+frame(6, header)+frame(7, attrs)+tail))
        links.append(frame(9, bytes((owner[0], 1))+tag+b''.join(map(compact, owner[1:]))
                           +frame(10, data+b'\xfe')))

    def owned(i):
        return integer(length_id+i)+integer(base.group)+b'\x81'

    attrs = fields(base, [('Tolerance', '81e8e00737fe'), ('Range', '81e8e007378581e8e8e8e8')]) if defaults else b'\xfe'
    append('LENGTH', 'Radius', owned(0), 0, attrs,
           b'\x84\x96\x82'+word('LENGTH')+scalar(value)+b'\x81I', (20, key))
    items = (('_FtrList', vector(key+1, key+2, length)), ('ftype', radius.TYPE44),
             ('elts', vector(arc)), ('blocs', vector(arc)), ('values', indexed([(length, length_id)])),
             ('father', compact(arc)), (radius.DIM, compact(key+1)), (radius.AXIS, compact(key+2)))
    append('ConstraintDYS', 'ConstraintDYS', compact(9+index)+integer(length_id+1)+integer(base.group)*2,
           8, fields(base, radius_fields(word, length_id)), stamp(tick+3), (84, sketch, 2),
           b''.join(word(k)+v for k, v in items))
    append(radius.DIM, radius.DIM, owned(2), 0, b'\xfe', b'\x81\x92\x82'+word(radius.DIM)+b'\x82\x81I',
           (28, 0xffffffff, key))
    append(radius.AXIS, radius.AXIS, b'\x81'*3, 0, b'\xfe', b'\x81\x92\x81'+word(radius.AXIS)+b'\x81\x81I',
           (28, 0xffffffff, key))


def _outline(base, objects, links, drivers):
    """Append four axis relations and four scalar/constraint pairs.

    The first Hole reserves offsets 93..131 and 140..141. Keep its IDs
    stable. Use gaps 8..11 for Offset and 132..139 for ConstraintDYS.
    """
    from .rounded_sketch import _link, _tick

    for i, (serial, kind, pair, value) in enumerate(drivers):
        tick = base.stamp+_tick(serial)
        if value is None:
            descriptor = CORNER_TYPE[:30]+u32(kind)+CORNER_TYPE[34:]
            targets = vector(*pair)
            items = [('ftype', descriptor), ('elts', targets), ('blocs', targets), ('father', 15)]
            attrs = constraint_fields(base.ref, bytes.fromhex)
        else:
            length, oid = serial-1, base.ident+8+(i-4)
            header = (b'\0\0'+base.ref('LENGTH')+base.ref('Offset')+b'\xea'+u32(length)
                      +stamp(tick-2)+integer(oid)+integer(base.group)+b'\x81\x03'+compact(22))
            tail = b'\x84\x96\x82'+base.ref('LENGTH')+scalar(value)+b'\x81I'
            objects.append(frame(5, b'\2'+frame(6, header)+frame(7, b'\xfe')+tail))
            links.append(frame(9, b'\x14\x01'+compact(22)+compact(serial)+frame(10, b'\xfe')))
            attrs = offset_fields(base.ref, oid)
            items = offset_links(15, *pair, length, oid)
        need(serial == len(objects)+1, 'outline group offset')
        ids = compact(21+i)+integer(base.ident+132+i)+integer(base.group)*2
        objects.append(obj(base, 'ConstraintDYS', 'ConstraintDYS', serial, tick, ids,
                           129+28, 8, attrs, tick+1))
        links.append(_link(base, 28, (15, 2), items))


def _start(block, identity, plan, extra=(), *, long_series=False, allow_empty=False,
           max_through=feature_groups.MAX_THROUGH):
    groups = tuple((i, Through(*b.center, b.diameter)) for i, b in enumerate(plan.bores, 1))
    if groups or not allow_empty:
        feature_groups.validate_groups(groups, max_through=max_through)
    # The signed re-entrant outline reserves IDs for only four Hole groups.
    need(long_series or len(groups) <= 4, 'expected one to four through Holes')
    feature_groups._validate_cuts(block, None, groups)
    names = (PREFIX+vocabulary(False)+('Sketch_Block', 'Pad_Block', '2DCircle', 'Circle',
             'Center', 'Radius', radius.DIM, radius.AXIS, 'Offset') + extra
             +tuple('Bore_Through' if w == 'Bore_Blind' else w for w in WORDS))
    for number, _ in groups[1:]:
        names += (f'Bore_Through_{number}', f'Position_Bore_{number}')
    words = tuple(dict.fromkeys(names))
    base, root = identity({w:52+i for i, w in enumerate(words)})
    base = replace(base, stamp=base.stamp-300-100*len(groups))

    return groups, words, base, root


def compose(block, *, identity, plan, tangencies=False, constrain_outline=False,
            extra=(), allow_empty=False, allocation=None):
    from . import rounded_sketch

    limit = feature_groups.MAX_THROUGH
    if allocation is not None:
        limit = len(plan.bores)
        need(allocation == section_ids.allocate(limit, len(allocation.slots)), 'wrong rounded allocation')
    groups, words, base, root = _start(block, identity, plan, extra, long_series=True,
                                      allow_empty=allow_empty, max_through=limit)
    dimensions = [(74+4*i, base.ident+71+4*i) for i in range(4)]
    tangents = ()
    if tangencies:
        # Resolve the actual point ties and line/arc operands before adding
        # the new rows. Only the specification is built twice.
        draft = compose(block, identity=identity, plan=plan, extra=extra, allow_empty=allow_empty,
                        allocation=allocation)
        tangents = tuple(rounded_sketch.tangent_rows(draft, base))
    drivers = rounded_sketch.outline_drivers(block, plan.section) if constrain_outline else ()
    profile, relations = rounded_sketch.rows(block, base, plan.section, constraints=dimensions,
                                             tangents=tangents, drivers=drivers)
    objects = list(prefix(base, root).values())+profile
    links = [None]*14+relations
    arcs = [e for e in section_profile.indexed_ring(plan.section)['edges'] if e['kind'] == 'arc']
    for i, (arc, edge, (key, oid)) in enumerate(zip(rounded_sketch.ARC_SERIALS, arcs, dimensions, strict=True)):
        need(len(objects)+2 == key, 'radius group offset')
        _dimension(base, objects, links, arc, edge['radius'], i, oid-1,
                   defaults={'Tolerance', 'Range'}.issubset(extra))
    for (serial, _), _, row, link in tangents:
        need(serial == len(objects)+1, 'tangent group offset')
        objects.append(row)
        links.append(link)

    _outline(base, objects, links, drivers)
    return _finish(block, groups, words, base, root, objects, links, allocation)


def _through(block, groups, words, base, root, objects, links, allocation):
    """Append positioned Holes. Further operations may follow before binding the body."""
    previous = (25, base.ident+48)
    members = [(15, base.ident+39), previous]
    private = []
    for (number, bore), ident in zip(groups, allocation.holes, strict=True):
        index = number-1
        previous, hidden = feature_groups._hole(objects, links, words, base, root, block, bore,
                                                previous, base.ident+ident, True, index)
        members.append(previous)
        private.extend(hidden)
    return members, private


def _finish(block, groups, words, base, root, objects, links, allocation=None):
    if allocation is None:
        allocation = section_ids.allocate(len(groups))
    members, private = _through(block, groups, words, base, root, objects, links, allocation)
    root = replace(root, feature_count=1+len(groups), current_index=len(members)-1, result=members[-1][1]+1)
    objects[:14] = prefix(base, root).values()
    links[:14] = references(base, root, members)[:14]
    need(len(objects) == len(links), 'incomplete sketch or Hole group')
    payload = assemble(frame(4, b''.join(objects)+b'\xde')+frame(8, b''.join(links))+dictionary(words))
    payload = hide_sketches(payload, private)
    if len(groups) > 4:
        recovered, window = feature_groups._check_bindings(
            payload, members, positioned=True, max_through=len(allocation.holes))
        need(recovered == groups and window is None, 'long Hole series binding')
    return payload
