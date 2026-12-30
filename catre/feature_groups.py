"""Compose fresh R21 specification groups for one Pad and up to two cuts.

The rectangular and circular sketch constructors already accept contexts.
The Hole program has local object numbers, including a placeholder for its
predecessor. Relocate those numbers after the preceding groups are known.
"""
from dataclasses import replace

from .assembly import indexed
from .construct import Block, frame, specification, vocabulary
from .foundation import PREFIX, prefix
from .graph import decode, word
from .hole_fields import WORDS
from .hole_links import remap
from .hole_spec import _append, hide_sketches
from .links import references
from .pocket import Pair, Plate, pocket_rows
from .scope import need
from .spec_stream import assemble, dictionary, parse, ref
from .synchro import links as targets
from .through63 import Through, through_programs


_CIRCLE = ('Sketch_Circle', '2DCircle', 'Circle', 'Pocket', 'Pocket_Circle', 'Depth',
           'Center', 'Radius', 'CstAttr_Dimension', 'CstAttr_DimensionAxis')


def _through(objects, links, words, base, root, block, section, previous, operation, positioned):
    """Place a through group after either a Pad or a Pocket."""
    # The Hole program starts at 53, and its incoming operation and solid
    # are represented by 25 and 26 in both serial and identifier operands.
    shift = len(objects)+1-53
    need(len(objects) == len(links) and operation[0] == 64+shift, 'Hole group offset')

    def serial(i):
        if i >= 53:
            return i+shift
        return previous[0]+i-25 if i in (25, 26) else i

    def oid(i):
        if i == 9:
            return root.plane_base
        if i in (25, 26):
            return previous[1]+i-25
        if i in (64, 65):
            return operation[1]+i-64
        return operation[1]-100+i

    def key(name):
        return ref(words, 'Bore_Through' if name == 'Bore_Blind' else name)

    packets = {k:v[:-1] for k, v in section.packets().items()}
    rows, fields, edges = through_programs(key, oid, packets, bind_mode=positioned)
    if positioned:
        from .position20 import bind
        bind(key, oid, rows, fields, edges)
    if shift:
        edges = {i:(remap(b''.join(items), words, serial),) for i, items in edges.items()}
        # One more sketch and two more MFparameters from the preceding Pocket.
        for i, extra in ((53, 1), (77, 1), (86, 2), (87, 2)):
            row = rows[i]
            rows[i] = (*row[:3], row[3]+extra, *row[4:])
    # Type indices follow first occurrence. Read each preceding 7C06 kind
    # after its 7C05 prefix and flags. The catalog itself takes no type slot.
    kinds = [word(obj, 15, words)[0] for obj in objects[1:]]
    kinds.extend(row[0] for row in rows.values())
    types = {kind:i for i, kind in enumerate(dict.fromkeys(kinds), 1)}
    _append(objects, links, base, types, key, oid, block, section, rows, fields,
            edges, through=True, translate=serial)
    return serial(53), serial(77)


def compose(block, *, identity, pocket=None, hole=None, positioned=False):
    """Build CATPrtCont from a Block, optional centered Plate and optional Through.

    Pass Identity.sketch as identity. Only the Pocket plus Hole sequence has
    a positioned variant in the current document and geometry writers.
    """
    need(type(block) is Block, 'rectangular Pad required')
    need(type(positioned) is bool and (not positioned or (pocket is not None and hole is not None)),
         'positioned Hole requires Pocket and Hole')
    centered = pocket is not None
    if centered:
        need(type(pocket) is Plate and pocket.base == block and not pocket.through
             and pocket.x == pocket.y == 0, 'centered blind Pocket on this Pad required')
    if hole is not None:
        need(type(hole) is Through, 'through Hole required')
        section = hole.section()
        need(type(hole.diameter) in (float, int), 'Hole diameter')
        opening = Plate(block, hole.diameter/2, None, hole.x, hole.y)
        if centered:
            Pair((pocket, opening))  # require separated cuts

    names = PREFIX+vocabulary(False)+('Sketch_Block', 'Pad_Block')
    if centered:
        names += _CIRCLE
    if positioned:
        names += ('Offset',)
    if hole is not None:
        names += tuple('Bore_Through' if w == 'Bore_Blind' else w for w in WORDS)
    words = tuple(dict.fromkeys(names))
    base, root = identity({w:52+i for i, w in enumerate(words)})
    lead = (300 if centered else 100) if hole is not None else (90 if centered else 0)
    base = replace(base, stamp=base.stamp-lead)
    objects = list(specification(block, base, 'Sketch_Block', 'Pad_Block',
                                 base.stamp-13, base.group, shared=centered,
                                 axis_constraints=centered, dimensions=centered,
                                 centered=centered).values())
    # Reserve body slots as (serial, identifier) pairs. The generated
    # MechanicalTool lists public sketches too, unlike a native HybridBody.
    previous = (25, base.ident+48)
    members = [(15, base.ident+39), previous]
    count = 1
    extra_links = []
    if centered:
        first = 14+len(objects)+1  # prefix, then Pad group
        circle = replace(base, serial=first+6, ident=base.ident+34, stamp=base.stamp+90)
        sketch = (first, circle.ident+39)
        objects.extend(specification(pocket.tool(), circle, 'Sketch_Circle', 'Pocket_Circle',
                                     circle.stamp-13, circle.group, previous=base,
                                     plane_id=root.plane_base, radial=True,
                                     radial_ordinal=9 if positioned else 5).values())
        extra_links = pocket_rows(circle, previous=previous[0], radial=True)
        previous = (circle.serial+1, circle.ident+48)
        members.extend((sketch, previous) if hole is not None else (previous, sketch))
        count += 1
    current = previous
    if hole is not None:
        # Keep the new operation/result pair above the group's private IDs.
        current = (14+len(objects)+1+(64-53), base.ident+(140 if centered else 100))
        members.append(current)
        count += 1
    root = replace(root, feature_count=count, current_index=members.index(current),
                   result=current[1]+1)
    objects = list(prefix(base, root).values())+objects
    links = references(base, root, members, centered_base=centered)+extra_links
    private = ()
    if hole is not None:
        context = circle if centered else base
        private = _through(objects, links, words, context, root, block, section,
                           previous, current, positioned)
    need(len(objects) == len(links), 'object count')
    payload = assemble(frame(4, b''.join(objects)+b'\xde')+
                       frame(8, b''.join(links))+dictionary(words))
    if private:
        payload = hide_sketches(payload, private)
    _check_bindings(payload, members)
    return payload


def _check_bindings(payload, members):
    """Check serial links and the separate object-ID operands on each group boundary."""
    stream = parse(payload)
    rows = {r.serial:r for r in stream.rows}

    def node(i):
        row = rows[i]
        n = decode(payload, row.offset, row.end, stream.words)
        need(n is not None, 'unreadable group member')
        return n

    def links(i):
        return targets(rows[i], stream.words)

    roster, _ = indexed(rows[3].data, stream.words, '_FtrList')
    need(roster == members and all(node(i).ident == oid for i, oid in roster), 'body roster')
    prior = solid = None
    for i, _ in roster:
        if rows[i].kind == 'PRTSketch':
            continue
        op, fields = node(i), links(i)
        need(fields.get('ResultIN') == (None if prior is None else (prior, 'ResultOUT'))
             and op.refs.get('ResultIN') == solid, 'operation predecessor')
        if op.kind == 'Hole':
            limit = fields['EndLimit']
            need(links(limit)['Init'] == (i, 'ResultIN') and node(limit).refs['Init'] == solid,
                 'Hole limit predecessor')
            sketch = fields['Sketch']
            need(op.refs['Sketch'] == node(sketch).ident, 'position sketch')
        else:
            profile = fields['Profile']
            entries, tail = indexed(rows[profile].data, stream.words, 'ProfileList')
            (sketch, uid), = entries
            need(not tail and op.refs['Profile'] == node(profile).ident
                 and uid == node(profile).refs['ProfileList'] == node(sketch).ident
                 and (sketch, uid) in roster, 'profile sketch')
        support = links(sketch)['AbsoluteAxis']
        need(links(support)['GenerElts'] == 9 and node(support).refs['GenerElts'] == node(9).ident,
             'sketch plane')
        prior, solid = i, node(fields['ResultOUT']).ident
        need(op.refs['ResultOUT'] == solid, 'operation result')
    need(links(2)['CurrentFeature'] == prior and links(3)['ResultOUT'] == (prior, 'ResultOUT')
         and node(3).refs['ResultOUT'] == node(5).refs['ResultIN'] == solid, 'final result')
