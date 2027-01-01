"""H-184. Bind the eight-edge Pad, four driving radii and positioned through Holes."""
from dataclasses import replace

from . import feature_groups, radius, section_profile
from .construct import frame, integer, radius_fields, scalar, u32, vocabulary
from .foundation import PREFIX, compact, fields, prefix, stamp
from .hole_fields import WORDS
from .hole_spec import hide_sketches
from .links import indexed, references, vector
from .scope import need
from .spec_stream import assemble, dictionary
from .through63 import Through


def _dimension(base, objects, links, arc, value, index, length_id):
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

    append('LENGTH', 'Radius', owned(0), 0, b'\xfe',
           b'\x84\x96\x82'+word('LENGTH')+scalar(value)+b'\x81I', (20, key))
    items = (('_FtrList', vector(key+1, key+2, length)), ('ftype', radius.TYPE44),
             ('elts', vector(arc)), ('blocs', vector(arc)), ('values', indexed([(length, length_id)])),
             ('father', compact(arc)), (radius.DIM, compact(key+1)), (radius.AXIS, compact(key+2)))
    append('ConstraintDYS', 'ConstraintDYS', compact(9+index)+integer(length_id+1)+integer(base.group)*2,
           8, fields(base, radius_fields(word, length_id)), stamp(tick+3), (84, 15, 2),
           b''.join(word(k)+v for k, v in items))
    append(radius.DIM, radius.DIM, owned(2), 0, b'\xfe', b'\x81\x92\x82'+word(radius.DIM)+b'\x82\x81I',
           (28, 0xffffffff, key))
    append(radius.AXIS, radius.AXIS, b'\x81'*3, 0, b'\xfe', b'\x81\x92\x81'+word(radius.AXIS)+b'\x81\x81I',
           (28, 0xffffffff, key))


def compose(block, *, identity, plan, tangencies=False):
    from . import rounded_sketch

    groups = tuple((i, Through(*b.center, b.diameter)) for i, b in enumerate(plan.bores, 1))
    feature_groups.validate_groups(groups)
    need(1 <= len(groups) <= 4, 'expected one to four through Holes')
    feature_groups._validate_cuts(block, None, groups)
    names = (PREFIX+vocabulary(False)+('Sketch_Block', 'Pad_Block', '2DCircle', 'Circle',
             'Center', 'Radius', radius.DIM, radius.AXIS, 'Offset')
             +tuple('Bore_Through' if w == 'Bore_Blind' else w for w in WORDS))
    for number, _ in groups[1:]:
        names += (f'Bore_Through_{number}', f'Position_Bore_{number}')
    words = tuple(dict.fromkeys(names))
    base, root = identity({w:52+i for i, w in enumerate(words)})
    base = replace(base, stamp=base.stamp-300-100*len(groups))

    dimensions = [(74+4*i, base.ident+71+4*i) for i in range(4)]
    tangents = ()
    if tangencies:
        # Resolve the actual point ties and line/arc operands before adding
        # the new rows. Only the specification is built twice.
        draft = compose(block, identity=identity, plan=plan)
        tangents = tuple(rounded_sketch.tangent_rows(draft, base))
    profile, relations = rounded_sketch.rows(block, base, plan.section,
                                             constraints=dimensions, tangents=tangents)
    objects = list(prefix(base, root).values())+profile
    links = [None]*14+relations
    arcs = [e for e in section_profile.indexed_ring(plan.section)['edges'] if e['kind'] == 'arc']
    for i, (arc, edge, (key, oid)) in enumerate(zip(rounded_sketch.ARC_SERIALS, arcs, dimensions, strict=True)):
        need(len(objects)+2 == key, 'radius group offset')
        _dimension(base, objects, links, arc, edge['radius'], i, oid-1)
    for (serial, _), _, row, link in tangents:
        need(serial == len(objects)+1, 'tangent group offset')
        objects.append(row)
        links.append(link)

    previous = (25, base.ident+48)
    members = [(15, base.ident+39), previous]
    private = []
    for number, bore in groups:
        index = number-1
        previous, hidden = feature_groups._hole(objects, links, words, base, root, block, bore,
                                                previous, base.ident+140+60*index, True, index)
        members.append(previous)
        private.extend(hidden)
    root = replace(root, feature_count=1+len(groups), current_index=len(members)-1, result=previous[1]+1)
    objects[:14] = prefix(base, root).values()
    links[:14] = references(base, root, members)[:14]
    need(len(objects) == len(links), 'incomplete sketch or Hole group')
    payload = assemble(frame(4, b''.join(objects)+b'\xde')+frame(8, b''.join(links))+dictionary(words))
    return hide_sketches(payload, private)
