"""Compose fresh R21 specification groups for one Pad, a Pocket and up to three Holes.

The rectangular and circular sketch constructors already accept contexts.
The Hole program has local object numbers, including a placeholder for its
predecessor. Relocate those numbers after the preceding groups are known.
"""
from collections import Counter
from dataclasses import replace

from .assembly import indexed
from .bore56 import SECTION, data_packet
from .centering import attrs, local_point
from .construct import Block, frame, specification, vocabulary
from .foundation import PREFIX, prefix
from .graph import decode, word
from .hole_fields import WORDS
from .hole_links import remap
from .hole_spec import _append, hide_sketches
from .links import references, vector
from .pocket import Pair, Plate, pocket_rows
from .position import distance, owner
from .scope import need
from .spec_stream import assemble, dictionary, parse, ref
from .synchro import links as targets
from .through63 import Through, through_programs


_CIRCLE = ('Sketch_Circle', '2DCircle', 'Circle', 'Pocket', 'Pocket_Circle', 'Depth',
           'Center', 'Radius', 'CstAttr_Dimension', 'CstAttr_DimensionAxis')


def _through(objects, links, words, base, root, block, section, previous, ident, positioned, index):
    """Relocate one through group, including its private sketches and dimensions."""
    # The Hole program starts at 53, and its incoming operation and solid
    # are represented by 25 and 26 in both serial and identifier operands.
    shift = len(objects)+1-53
    need(len(objects) == len(links), 'Hole group offset')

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
            return ident+i-64
        return ident-100+i

    def key(name):
        if name == 'Bore_Blind':
            name = 'Bore_Through'
        if index and name in ('Bore_Through', 'Position_Bore'):
            name += f'_{index+1}'
        return ref(words, name)

    packets = {k:v[:-1] for k, v in section.packets().items()}
    rows, fields, edges = through_programs(key, oid, packets, bind_mode=positioned)
    if positioned:
        from .position20 import bind
        bind(key, oid, rows, fields, edges)
    if shift:
        edges = {i:(remap(b''.join(items), words, serial),) for i, items in edges.items()}
    # Type indices follow first occurrence. Read each preceding 7C06 kind
    # after its 7C05 prefix and flags. The catalog itself takes no type slot.
    kinds = [word(obj, 15, words)[0] for obj in objects[1:]]
    # Allocate document ordinals from the groups actually present. The
    # detached HoleLimit default has no ordinal in the active sequence.
    counts = Counter(kinds)
    counts['HoleLimit'] = counts['Hole']
    document_kinds = ('PRTSketch', 'Hole', 'HoleLimit', 'SimpleLimit', 'MFparameter', 'ConstraintDYS')
    for i, row in rows.items():
        kind = row[0]
        if kind in document_kinds and row[3] != 0xffffffff:
            counts[kind] += 1
            rows[i] = (*row[:3], counts[kind], *row[4:])
    kinds.extend(row[0] for row in rows.values())
    types = {kind:i for i, kind in enumerate(dict.fromkeys(kinds), 1)}
    _append(objects, links, base, types, key, oid, block, section, rows, fields,
            edges, through=True, translate=serial)
    return (serial(64), ident), (serial(53), serial(77))


def validate_groups(groups):
    """Require immutable, ordered (original number, through Hole) pairs."""
    need(type(groups) is tuple and 1 <= len(groups) <= 3, 'expected one to three Hole groups')
    previous = 0
    for pair in groups:
        need(type(pair) is tuple and len(pair) == 2 and type(pair[1]) is Through,
             'expected a numbered through Hole')
        number = pair[0]
        need(type(number) is int and previous < number <= 3, 'Hole numbers must increase within 1..3')
        previous = number


def compose(block, *, identity, pocket=None, hole=None, positioned=False, second=None, slot=1,
            groups=None):
    """Build CATPrtCont from a Block, optional centered Plate and up to three through Holes.

    Pass Identity.sketch as identity. For positioned groups, each pair
    supplies the original Hole number and its dimensions. The number
    selects aliases and IDs. Physical order determines serials and owners.
    The older hole/second/slot interface remains limited to slots 1 and 2.
    """
    need(type(block) is Block, 'rectangular Pad required')
    need(type(positioned) is bool and type(slot) is int, 'invalid Hole binding')
    if groups is None:
        need(not positioned or hole is not None, 'expected a Hole to position')
        need(second is None or positioned, 'second Hole requires two positioned Holes')
        need(slot == 1 or (slot == 2 and positioned and second is None),
             'slot 2 requires one positioned Hole')
        groups = tuple(enumerate((h for h in (hole, second) if h is not None), slot))
    else:
        need(positioned and hole is None and second is None and slot == 1,
             'expected positioned groups without legacy Hole arguments')
        validate_groups(groups)
    centered = pocket is not None or positioned
    if pocket is not None:
        need(type(pocket) is Plate and pocket.base == block and not pocket.through
             and pocket.x == pocket.y == 0, 'centered blind Pocket on this Pad required')
    cuts = [pocket] if pocket is not None else []
    for _, bore in groups:
        need(type(bore) is Through, 'through Hole required')
        need(type(bore.diameter) in (float, int), 'Hole diameter')
        opening = Plate(block, bore.diameter/2, None, bore.x, bore.y)
        for existing in cuts:
            Pair((existing, opening))  # require separated cuts
        cuts.append(opening)

    names = PREFIX+vocabulary(False)+('Sketch_Block', 'Pad_Block')
    if pocket is not None:
        names += _CIRCLE
    if positioned:
        names += ('Offset',)
    if groups:
        names += tuple('Bore_Through' if w == 'Bore_Blind' else w for w in WORDS)
    for number, _ in groups:
        if number > 1:
            names += (f'Bore_Through_{number}', f'Position_Bore_{number}')
    words = tuple(dict.fromkeys(names))
    base, root = identity({w:52+i for i, w in enumerate(words)})
    lead = 90 if centered else 0
    if groups:
        lead = (300 if centered else 100) + 100*(len(groups)-1)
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
    if pocket is not None:
        first = 14+len(objects)+1  # prefix, then Pad group
        circle = replace(base, serial=first+6, ident=base.ident+34, stamp=base.stamp+90)
        sketch = (first, circle.ident+39)
        objects.extend(specification(pocket.tool(), circle, 'Sketch_Circle', 'Pocket_Circle',
                                     circle.stamp-13, circle.group, previous=base,
                                     plane_id=root.plane_base, radial=True,
                                     radial_ordinal=9 if positioned else 5).values())
        extra_links = pocket_rows(circle, previous=previous[0], radial=True)
        previous = (circle.serial+1, circle.ident+48)
        members.extend((sketch, previous) if groups else (previous, sketch))
        count += 1
    # Reserve the prefix for type allocation. The final roster and references
    # depend on the serials returned by the completed groups.
    objects = list(prefix(base, root).values())+objects
    start = len(objects)
    links = [None]*start
    private = []
    for number, bore in groups:
        # Each span leaves room for local IDs 53 through 91 below the operation.
        index = number-1
        ident = base.ident+(140 if centered else 100)+60*index
        previous, hidden = _through(objects, links, words, circle if pocket is not None else base,
                                    root, block, bore.section(), previous, ident, positioned, index)
        members.append(previous)
        private.extend(hidden)
    root = replace(root, feature_count=count+len(groups), current_index=members.index(previous),
                   result=previous[1]+1)
    objects[:14] = prefix(base, root).values()
    links[:start] = references(base, root, members, centered_base=centered)+extra_links
    need(len(objects) == len(links), 'object count')
    payload = assemble(frame(4, b''.join(objects)+b'\xde')+
                       frame(8, b''.join(links))+dictionary(words))
    if private:
        payload = hide_sketches(payload, private)
    recovered = _check_bindings(payload, members, positioned=positioned)
    need(not positioned or recovered == groups, 'positioned Hole group disagreement')
    return payload


def _read_through(payload, stream, rows, nodes, operation):
    """Resolve the private sketches and their drivers through this Hole's links."""
    def links(i):
        return targets(rows[i], stream.words)

    def child(i, kind, *parents):
        need(rows[i].kind == kind and nodes[i] is not None, 'Hole child kind or identifier')
        owner(payload, stream, rows[i], parents)

    def private_members(i):
        serials = links(i)['_FtrList']
        # A private roster uses zero separators. The PartBody and the solver
        # use indexed pairs instead, checked independently against object IDs.
        need(rows[i].data.startswith(ref(stream.words, '_FtrList')+vector(*serials)),
             'Hole private roster')
        return serials

    fields = links(operation)
    op = nodes[operation]
    child(operation, 'Hole', 3, 2)
    children = private_members(operation)
    sketch, section, driver = (fields[k] for k in ('Sketch', 'Profile', 'Diameter'))
    roster = ('ResultOUT', 'StartLimit', 'EndLimit', 'Sketch', 'Diameter', 'ThreadDepth',
              'DiameterThread', 'Pas', 'ThreadDescription', 'Profile')
    need(len(set(children)) == len(children) == len(roster)+2, 'Hole roster')
    for key, member in zip(roster, children[:-2], strict=True):
        need(member == fields[key], f'Hole roster disagrees with {key}')
    child(fields['ResultOUT'], 'Solid', operation)
    for key, kind in (('StartLimit', 'HoleLimit'), ('EndLimit', 'SimpleLimit')):
        child(fields[key], kind, operation, 2)
        need(fields[key] in children and op.refs[key] == nodes[fields[key]].ident, 'Hole limit owner')
    child(driver, 'LENGTH', operation)
    dim = nodes[driver]
    need(dim.role == 'Diameter' and dim.value is not None and
         op.refs['Diameter'] == dim.ident, 'Hole diameter driver')
    parameters = children[-2:]
    need(links(parameters[0])['MAvalue'] == driver and
         links(parameters[1])['MAvalue'] == links(fields['StartLimit'])['Length'],
         'Hole parameter links')
    for j in parameters:
        child(j, 'MFparameter', operation, 2)

    for sk in (sketch, section):
        child(sk, 'PRTSketch', operation, 2)
        solver, axis = links(sk)['SolveManager'], links(sk)['AbsoluteAxis']
        child(solver, 'SolveManager', sk, sk)
        child(axis, 'SketchSupport', sk, sk)
        need(nodes[sk].refs['SolveManager'] == nodes[solver].ident and
             links(solver)['AbsoluteAxis'] == axis and
             nodes[solver].refs['AbsoluteAxis'] == nodes[axis].ident, 'Hole sketch support')
    solver, support, point, *constraints = private_members(sketch)
    child(point, '2DPoint', sketch, sketch)
    xy = local_point(payload, rows[point])
    need([solver, support] == [links(sketch)['SolveManager'], links(sketch)['AbsoluteAxis']]
         and len(constraints) == 2, 'Hole position sketch')
    pairs, _ = indexed(rows[solver].data, stream.words, 'Constraints')
    need(pairs == [(c, nodes[c].ident) for c in constraints] and
         nodes[solver].refs['Constraints'] == pairs[-1][1], 'Hole solver constraints')
    origin, horizontal, vertical = links(support)['_FtrList']
    need(links(solver)['OutputGeoms'] == [origin, horizontal, vertical] and
         links(sketch)['bloc_children'] == [vertical, point, horizontal], 'Hole axes')
    directions = ('2DAxis_VDirection', '2DAxis_HDirection')
    lengths = []
    for key, axis, direction, coord in zip(constraints, (vertical, horizontal), directions, xy,
                                           strict=True):
        child(axis, direction, support, support)
        child(key, 'ConstraintDYS', sketch, 2)
        d = distance(payload, rows, stream.words, nodes, key)
        need((d['kind'], d['sketch'], d['point'], d['reference']) == (33, sketch, point, axis)
             and d['matches'] and d['stored_mm'] == abs(coord), 'Hole axis binding')
        child(d['length'], 'LENGTH', key)
        lengths.append(d['length'])

    # The second sketch is a vertical wall section, not another XY position.
    solver, support, wall, start, end = private_members(section)
    need([solver, support] == [links(section)['SolveManager'], links(section)['AbsoluteAxis']],
         'Hole section support')
    label = ref(stream.words, 'DataBloc')+b'\xd5\x3d'
    plane, _, _ = data_packet(attrs(payload, rows[support]), label, SECTION, 9)
    need(plane[6:8] == xy, 'Hole section position')
    child(wall, '2DLine', section, section)
    for j in (start, end):
        child(j, '2DPoint', section, section)
    need(links(wall) == dict(StartPoint=start, EndPoint=end) and
         local_point(payload, rows[start]) == (12, dim.value/2) and
         local_point(payload, rows[end]) == (0, dim.value/2), 'Hole wall section')
    # Local IDs for the solid, sketches, diameter and two constraint/length pairs
    # remain relative to this operation when physical serials are compacted.
    tracked = [fields['ResultOUT'], sketch, section, driver, *constraints, *lengths]
    need([nodes[i].ident-op.ident for i in tracked] == [1, -47, -23, -28, -11, -9, -12, -10],
         'Hole group identifiers')
    return Through(*xy, dim.value)


def _check_bindings(payload, members=None, *, positioned=False):
    """Check serial links and the separate object-ID operands on each group boundary."""
    stream = parse(payload)
    rows = {r.serial:r for r in stream.rows}
    need(list(rows) == list(range(1, len(stream.rows)+1)), 'serials in specification')
    nodes = {i: decode(payload, r.offset, r.end, stream.words) for i, r in rows.items()}
    ids = [n.ident for n in nodes.values() if n is not None]
    need(len(ids) == len(set(ids)), 'duplicate object identifier')

    def node(i):
        n = nodes[i]
        need(n is not None, 'unreadable group member')
        return n

    def links(i):
        return targets(rows[i], stream.words)

    roster, _ = indexed(rows[3].data, stream.words, '_FtrList')
    need((members is None or roster == members) and
         all(node(i).ident == oid for i, oid in roster), 'body roster')
    groups = []
    if positioned:
        count = sum(row.kind == 'Hole' for row in stream.rows)
        middle = ['PRTSketch', 'Pocket'] if any(row.kind == 'Pocket' for row in stream.rows) else []
        expected = ['PRTSketch', 'Pad', *middle] + ['Hole']*count
        need(1 <= count <= 3 and [rows[i].kind for i, _ in roster] == expected, 'positioned Hole roster')
        # Relative to the Pad operation, identify the original Hole number
        # even when one or two of the original groups are absent.
        pad_id = roster[1][1]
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
            if positioned:
                index, remainder = divmod(op.ident-pad_id-92, 60)
                need(remainder == 0 and 0 <= index < 3, 'Hole operation identifiers')
                number = index+1
                suffix = f'_{number}' if index else ''
                need(op.alias == 'Bore_Through'+suffix and
                     node(sketch).alias == 'Position_Bore'+suffix, 'Hole aliases')
                groups.append((number, _read_through(payload, stream, rows, nodes, i)))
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
    result = tuple(groups)
    if positioned:
        validate_groups(result)
    return result


def read_groups(payload):
    """Read positioned Holes with their original numbers in body order."""
    try:
        return _check_bindings(payload, positioned=True)
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError('incomplete Hole binding') from exc


def read_positioned(payload):
    """Read the legacy layouts only. Never collapse a sparse selection to a pair."""
    groups = read_groups(payload)
    need(groups[-1][0] <= 2, 'expected original Hole numbers 1 or 2')
    return tuple(h for _, h in groups), groups[0][0]


def read_holes(payload):
    """Read the two independently positioned through Holes in body order."""
    holes, _ = read_positioned(payload)
    need(len(holes) == 2, 'expected two positioned through Holes')
    return holes
