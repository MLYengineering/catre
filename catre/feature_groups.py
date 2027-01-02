"""Compose fresh R21 specification groups for one Pad, a Pocket and numbered Holes.

The rectangular and circular sketch constructors already accept contexts.
The Hole program has local object numbers, including a placeholder for its
predecessor. Relocate those numbers after the preceding groups are known.
"""
from collections import Counter
from dataclasses import replace
from struct import error as StructError

from .assembly import indexed
from .bore56 import Blind, LINE, PLANE, SECTION, data_packet
from .centering import attrs, local_point
from .construct import Block, frame, specification, vocabulary
from .foundation import PREFIX, prefix
from .graph import compact_at, decode, word
from .hole_fields import ROWS, WORDS, programs
from .hole_links import remap
from .hole_spec import _append, hide_sketches
from .links import profile_links, references, vector
from .pocket import Pair, Plate, Window, _clear_of_window, _inside_window, pocket_rows
from .position import distance, owner
from .scope import need
from .spec_stream import assemble, dictionary, parse, ref
from .synchro import links as targets, parts
from .through63 import Through, through_programs


# One byte per display index, eight stock corners and at least 32 points per bore.
MAX_THROUGH = 7

_RECT = ('Sketch_Rect', 'Pocket', 'Pocket_Rect', 'Depth')
_CIRCLE = ('Sketch_Circle', '2DCircle', 'Circle', 'Pocket', 'Pocket_Circle', 'Depth',
           'Center', 'Radius', 'CstAttr_Dimension', 'CstAttr_DimensionAxis')


def _bore_name(bore):
    return 'Bore_Through' if type(bore) is Through else 'Bore_Blind'


def _hole(objects, links, words, base, root, block, bore, previous, ident, positioned, index, *, free=False):
    """Relocate one Hole group, including its private sketches and dimensions."""
    # The Hole program starts at 53, and its incoming operation and solid
    # are represented by 25 and 26 in both serial and identifier operands.
    shift = len(objects)+1-53
    skipped = ()
    need(len(objects) == len(links), 'Hole group offset')

    def serial(i):
        if i >= 53:
            return i+shift-sum(j < i for j in skipped)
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
            name = _bore_name(bore)
        if index and name in ('Bore_Through', 'Bore_Blind', 'Position_Bore'):
            name += f'_{index+1}'
        return ref(words, name)

    through = type(bore) is Through
    section = bore.section() if through else bore
    packets = {k:v[:-1] for k, v in section.packets().items()}
    if through:
        rows, fields, edges = through_programs(key, oid, packets, bind_mode=positioned)
    else:
        rows = dict(ROWS)  # position and ordinal binding mutate this group's rows
        fields, edges = programs(key, oid, packets, bind_mode=positioned)
    # The dictionary mode belongs to the whole document. Bind only this centre.
    if positioned and not free:
        from .position20 import bind
        xy = (bore.x, bore.y)
        first = max(rows)+1
        skipped = tuple(first+2*j for j,v in enumerate(xy) if not v)
        bind(key, oid, rows, fields, edges, xy)
    if shift or skipped:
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
            edges, through=through, translate=serial)
    return (serial(64), ident), (serial(53), serial(77))


def validate_groups(groups, *, max_through=MAX_THROUGH):
    """Require immutable, ordered Hole pairs with independently chosen extents."""
    bound = 'seven' if max_through == MAX_THROUGH else str(max_through)
    need(type(groups) is tuple and 1 <= len(groups) <= max_through, f'expected one to {bound} Hole groups')
    previous = 0
    for pair in groups:
        need(type(pair) is tuple and len(pair) == 2, 'expected a numbered Hole')
        number, bore = pair
        if len(groups) > 3:
            need(type(bore) is Through and number == previous+1, 'expected consecutive through Holes')
        need(type(number) is int and previous < number <= max(3, len(groups)), 'invalid Hole number')
        need(type(bore) in (Through, Blind), 'expected a through or blind Hole')
        previous = number


def _validate_cuts(block, pocket, groups):
    cuts = [pocket] if pocket is not None else []
    for number, bore in groups:
        need(type(bore.diameter) in (float, int), 'Hole diameter')
        depth = bore.depth if type(bore) is Blind else None
        opening = Plate(block, bore.diameter/2, depth, bore.x, bore.y)
        need(type(bore) is Through or not opening.through, 'blind Hole depth')
        for existing in cuts:
            if type(existing) is Window:
                need(_clear_of_window(opening, existing) or
                     (number == groups[-1][0] and _inside_window(opening, existing)),
                     'Hole intersects rectangular Pocket boundary or has an unsupported termination')
            else:
                Pair((existing, opening))  # require separated cuts
        cuts.append(opening)


def compose(block, *, identity, pocket=None, hole=None, positioned=False, second=None, slot=1,
            groups=None, free_slots=()):
    """Build CATPrtCont from a Block, optional centered Pocket and numbered Holes.

    Pass Identity.sketch as identity. For positioned groups, each pair
    supplies the original Hole number and its dimensions. The number
    selects aliases and IDs. Physical order determines serials and owners.
    free_slots lists group numbers whose centres have no solver constraints.
    The older hole/second/slot interface remains limited to through Holes 1 and 2.
    """
    need(type(block) is Block, 'rectangular Pad required')
    need(type(positioned) is bool and type(slot) is int, 'invalid Hole binding')
    if groups is None:
        need(not positioned or hole is not None, 'expected a Hole to position')
        need(second is None or positioned, 'second Hole requires two positioned Holes')
        need(slot == 1 or (slot == 2 and positioned and second is None),
             'slot 2 requires one positioned Hole')
        groups = tuple(enumerate((h for h in (hole, second) if h is not None), slot))
        need(all(type(h) is Through for _, h in groups), 'through Hole required')
    else:
        need(positioned and hole is None and second is None and slot == 1,
             'expected positioned groups without legacy Hole arguments')
        validate_groups(groups)
        need(len(groups) <= 3 or pocket is None, 'extended drilling requires a plain Pad')
    need(type(free_slots) is tuple and all(type(n) is int for n in free_slots)
         and len(set(free_slots)) == len(free_slots)
         and (not free_slots or positioned and set(free_slots) <= dict(groups).keys()),
         'a free centre must name a present Hole')
    centered = pocket is not None or positioned
    rectangular = type(pocket) is Window
    if pocket is not None:
        need((rectangular and positioned or type(pocket) is Plate and pocket.x == pocket.y == 0)
             and pocket.base == block and not pocket.through, 'centered blind Pocket on this Pad required')
    _validate_cuts(block, pocket, groups)
    if positioned and any(not h.x or not h.y for _, h in groups):
        need(pocket is None and all(type(h) is Through for _, h in groups),
             'axis coincidences require through Holes on a plain Pad')

    names = PREFIX+vocabulary(False)+('Sketch_Block', 'Pad_Block')
    if pocket is not None:
        names += _RECT if rectangular else _CIRCLE
    if positioned:
        names += ('Offset',)
    if groups:
        # Only Hole 1 has an unsuffixed alias. Preserve the through dictionary
        # slot on sparse layouts where Hole 1 is absent.
        first = _bore_name(groups[0][1]) if groups[0][0] == 1 else 'Bore_Through'
        names += tuple(first if w == 'Bore_Blind' else w for w in WORDS)
    for number, bore in groups:
        if number > 1:
            names += (f'{_bore_name(bore)}_{number}', f'Position_Bore_{number}')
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
    context = base
    if rectangular:
        # Keep the Pad and numbered Holes at their existing IDs. The 50-slot
        # rectangle interval ends before the plane IDs, which start at -16.
        context = replace(base, serial=14+len(objects)+7, ident=base.ident-70,
                          stamp=base.stamp+90)
        options = dict(shared=True, axis_constraints=True, dimensions=True, centered=True)
        objects.extend(specification(pocket.cutter, context, 'Sketch_Rect', 'Pocket_Rect',
                                     context.stamp-13, context.group, previous=base,
                                     plane_id=root.plane_base, **options).values())
        extra_links = profile_links(context, previous=previous[0], **options)
        previous = (context.serial+4, context.ident+48)
        members.extend(((context.serial-6, context.ident+39), previous))
        count += 1
    elif pocket is not None:
        first = 14+len(objects)+1  # prefix, then Pad group
        context = replace(base, serial=first+6, ident=base.ident+34, stamp=base.stamp+90)
        sketch = (first, context.ident+39)
        objects.extend(specification(pocket.tool(), context, 'Sketch_Circle', 'Pocket_Circle',
                                     context.stamp-13, context.group, previous=base,
                                     plane_id=root.plane_base, radial=True,
                                     radial_ordinal=9 if positioned else 5).values())
        extra_links = pocket_rows(context, previous=previous[0], radial=True)
        previous = (context.serial+1, context.ident+48)
        members.extend((sketch, previous) if groups else (previous, sketch))
        count += 1
    # Reserve the prefix for type allocation. The final roster and references
    # depend on the serials returned by the completed groups.
    objects = list(prefix(base, root).values())+objects
    start = len(objects)
    links = [None]*start
    private = []
    for number, bore in groups:
        # Each span leaves room for local IDs 53 through 93 below the operation.
        index = number-1
        ident = base.ident+(140 if centered else 100)+60*index
        previous, hidden = _hole(objects, links, words, context,
                                 root, block, bore, previous, ident, positioned, index, free=number in free_slots)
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
    recovered, window = _check_bindings(payload, members, positioned=positioned, free_slots=free_slots)
    need(not positioned or recovered == groups, 'positioned Hole group disagreement')
    need(not rectangular or window == pocket, 'rectangular Pocket disagreement')
    return payload


def _read_depth(payload, stream, rows, nodes, operation, limit, height, ordinal):
    """Distinguish the active limit from the detached default preceding this Hole."""
    words = stream.words
    tag = ref(words, 'HoleLimitType')
    default_type = b'\x81\x92\x81'+tag+b'\x81\x81\x49'
    through_type = b'\x81\x92\x82'+tag+b'\x84\x81\x49'

    def check_ordinal(key, expected):
        # Skip the EA tag, four-byte serial and six-byte generated R21 stamp.
        _, p = word(payload, rows[key].offset+15, words)
        _, p = word(payload, p, words)
        need(payload[rows[key].offset+14] == (12 if expected == 0xffffffff else 8)
             and payload[p+5] == 0x80 and compact_at(payload, p+11)[0] == expected,
             'Hole or limit ordinal')

    check_ordinal(operation, ordinal)
    check_ordinal(limit, ordinal)
    check_ordinal(operation-4, 0xffffffff)

    def read(key):
        fields = targets(rows[key], words)
        mode, length, angle = (fields[k] for k in ('Type', 'Length', 'BottomAngle'))
        need(rows[key].kind == 'HoleLimit' and
             fields['_FtrList'] == [mode, length, angle] == [key+1, key+2, key+3] and
             rows[key].data.startswith(ref(words, '_FtrList')+vector(mode, length, angle)),
             'Hole depth roster')
        for i, kind in ((mode, 'HoleLimitType'), (length, 'LENGTH'), (angle, 'ANGLE')):
            need(rows[i].kind == kind, 'Hole depth member')
            owner(payload, stream, rows[i], (key,))
        if key == limit:
            need(nodes[key].refs['BottomAngle'] == nodes[angle].ident, 'Hole bottom angle owner')
        row = rows[mode]
        tail = payload[parts(payload, row)[2]:row.end]
        need(tail == default_type or (key == limit and tail == through_type), 'Hole limit type')
        depth = nodes[length]
        need(depth.role == 'Depth' and depth.value is not None, 'Hole depth value')
        return depth, mode, tail

    # Only the blind form has a live Length ID. Up To Last stores the Pad
    # height in both depth rows and binds the limit to its type instead.
    default, _, _ = read(operation-4)
    depth, mode, tail = read(limit)
    need(default.value == depth.value, 'Hole depth default')
    refs = nodes[limit].refs
    if tail == through_type:
        need(refs['Type'] == nodes[mode].ident and 'Length' not in refs and
             depth.value == height, 'through Hole depth')
        return None
    need(refs['Type'] == 1 and refs['Length'] == depth.ident and
         .01 <= depth.value < height, 'blind Hole depth')
    return depth.value


def _read_hole(payload, stream, rows, nodes, operation, height, ordinal, *, free=False):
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
    depth = _read_depth(payload, stream, rows, nodes, operation, fields['StartLimit'], height, ordinal)
    child(driver, 'LENGTH', operation)
    dim = nodes[driver]
    need(dim.role == 'Diameter' and dim.value is not None and dim.value > 0 and
         op.refs['Diameter'] == dim.ident, 'Hole diameter driver')
    parameters = children[-2:]
    need(links(parameters[0])['MAvalue'] == driver and
         links(parameters[1])['MAvalue'] == links(fields['StartLimit'])['Length'],
         'Hole parameter links')
    for j in parameters:
        child(j, 'MFparameter', operation, 2)

    def read_sketch(sk):
        child(sk, 'PRTSketch', operation, 2)
        solver, axis, *members = private_members(sk)
        child(solver, 'SolveManager', sk, sk)
        child(axis, 'SketchSupport', sk, sk)
        need(links(sk)['SolveManager'] == solver and links(sk)['AbsoluteAxis'] == axis and
             nodes[sk].refs['SolveManager'] == nodes[solver].ident and
             links(solver)['AbsoluteAxis'] == axis and
             nodes[solver].refs['AbsoluteAxis'] == nodes[axis].ident, 'Hole sketch support')
        axes = private_members(axis)
        kinds = ('2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection')
        for i, kind in zip(axes, kinds, strict=True):
            child(i, kind, axis, axis)
            need(links(i)['PlanarSupport'] == axis and
                 nodes[i].refs['PlanarSupport'] == nodes[axis].ident, 'Hole axis support')
        output = rows[solver].data
        if sk == sketch and free:
            need(len(members) == 1 and 'Constraints' not in nodes[solver].refs
                 and 'bloc_children' not in links(sk), 'free Hole has position constraints')
        elif sk == sketch:
            pairs, output = indexed(output, stream.words, 'Constraints')
            need(len(members) == 3 and pairs == [(c, nodes[c].ident) for c in members[1:]]
                 and nodes[solver].refs['Constraints'] == pairs[-1][1], 'Hole solver constraints')
        geometry, _ = indexed(output, stream.words, 'OutputGeoms')
        need(geometry == [(i, nodes[i].ident) for i in axes] and
             links(sk)['Geometries'] == (solver, 'OutputGeoms') and
             nodes[sk].refs['Geometries'] == geometry[-1][1], 'Hole solver axes')
        return axis, members

    support, members = read_sketch(sketch)
    point, *constraints = members
    child(point, '2DPoint', sketch, sketch)
    xy = local_point(payload, rows[point])
    _, horizontal, vertical = links(support)['_FtrList']
    expected_order = [vertical, point, horizontal] if xy[0] else [point, vertical, horizontal]
    if not free:
        need(links(sketch)['bloc_children'] == expected_order, 'Hole axes')
    label = ref(stream.words, 'DataBloc')
    plane, _, _ = data_packet(attrs(payload, rows[support]), label+b'\xd5\x40', PLANE, 9)
    need(plane == (1, 0, 0, 0, 1, 0, 0, 0, 0), 'Hole position plane')
    bindings = () if free else zip(constraints, (vertical, horizontal), xy, strict=True)
    for key, axis, coord in bindings:
        child(key, 'ConstraintDYS', sketch, 2)
        d = distance(payload, rows, stream.words, nodes, key)
        need((d['sketch'], d['point'], d['reference']) == (sketch, point, axis)
             and d['descriptor_tail'] == 133 and d['matches'] and d['stored_mm'] == abs(coord),
             'Hole axis binding')
        if coord:
            need(d['kind'] == 33 and abs(coord) >= .01 and d['length'] == key-1, 'Hole offset')
            child(d['length'], 'LENGTH', key)
        else:
            need(d['kind'] == 34 and 'length' not in d, 'Hole axis coincidence')

    # The blind section has an extra radial line from the foot to the corner.
    support, geometry = read_sketch(section)
    label += b'\xd5\x3d'
    plane, _, _ = data_packet(attrs(payload, rows[support]), label, SECTION, 9)
    need(plane == (0, 0, 1, 1, 0, 0, *xy, 0), 'Hole section position')
    mode = b'\x83' if depth is None else b'\x81'
    need(ref(stream.words, 'HoleLimitType')+b'\x82\xe8\xc0\x1c\x37'+mode+b'\xfe'
         in attrs(payload, rows[section]), 'Hole section limit type')

    def line(i, a, b, values):
        child(i, '2DLine', section, section)
        actual, _, _ = data_packet(attrs(payload, rows[i]), label, LINE, 7)
        need(links(i) == dict(StartPoint=a, EndPoint=b) and actual == values, 'Hole section line')

    radius = dim.value/2
    if depth is None:
        wall, corner, entry = geometry
        bore = Through(*xy, dim.value)
        span = 12  # stored section extent, independent of the through cut's height
    else:
        floor, corner, foot, wall, entry = geometry
        child(foot, '2DPoint', section, section)
        need(local_point(payload, rows[foot]) == (depth, 0), 'Hole floor section')
        line(floor, foot, corner, (depth, 0, 0, 1, 0, radius, 1))
        bore = Blind(*xy, dim.value, depth)
        span = depth
    for j in (corner, entry):
        child(j, '2DPoint', section, section)
    line(wall, corner, entry, (0, radius, -1, 0, -span, 0, 1))
    need(local_point(payload, rows[corner]) == (span, radius) and
         local_point(payload, rows[entry]) == (0, radius), 'Hole wall section')

    # Physical serials compact across removals. Each member keeps its local
    # ID, except the catalog literals (no object ID) and operation/result.
    last = 91 if depth is None else 93
    exceptions = {61: None, 64: op.ident, 65: op.ident+1, 76: None}
    if depth is not None:
        exceptions[67] = None
    shift = operation-64
    omitted = set(range(last-3, last+1)) if free else {last-3+2*j for j,v in enumerate(xy) if not v}
    compacted = [k for k in range(53,last+1) if k not in omitted]
    for physical, k in enumerate(compacted, 53):
        member = nodes[shift+physical]
        need((member and member.ident) == exceptions.get(k, op.ident-100+k),
             'Hole group identifiers')
    tracked = [sketch, section, driver, *constraints]
    drivers = [] if free else [53+compacted.index(last-2), 53+compacted.index(last)]
    need([i-shift for i in tracked] == [53, 77, 72, *drivers],
         'Hole group members')
    return bore


def _window(payload, stream, rows, nodes, roster, groups, free_slots):
    """Check both active limits and owners as well as the shared K5 sketch checks."""
    from .k5 import read_hole_prefix

    sizes = [(41 if type(bore) is Blind else 39) - (4 if n in free_slots else 0) for n, bore in groups]
    window = read_hole_prefix(payload, sizes)
    need(not window.through and [i for i, _ in roster[:4]] == [15, 25, 55, 65],
         'expected centered blind rectangular Pocket')
    for sk, sketch, name in ((15, 'Sketch_Block', 'Pad_Block'), (55, 'Sketch_Rect', 'Pocket_Rect')):
        op = sk+10
        need(nodes[sk].alias == sketch and nodes[op].alias == name, 'rectangle aliases')
        # The K5 reader checks IDs. Also require the active serial reference
        # and its roster to select this Length, not the opposite limit.
        limit = targets(rows[op+2], stream.words)
        need(nodes[op+2].alias == 'FirstLimit'
             and limit == {'_FtrList': [op+3, op+4], 'Length': op+4, 'Type': op+3},
             'rectangle limit driver')
        need(nodes[op].refs['Direction'] == nodes[op+9].ident
             and targets(rows[op], stream.words)['Direction'] == op+9
             and nodes[op+9].refs['Direction'] == nodes[op+8].ident
             and targets(rows[op+9], stream.words)['Direction'] == op+8, 'rectangle direction')
        for i in (sk, op):
            owner(payload, stream, rows[i], (3, 2))
        for i in (op+2, op+5, op+8, op+9, sk+38, sk+39):
            owner(payload, stream, rows[i], (op, 2))
        for i in (op+1, op+10, sk+36, sk+37):
            owner(payload, stream, rows[i], (op,))
        owner(payload, stream, rows[op+11], (op+10,))
        for limit in (op+2, op+5):
            for i in (limit+1, limit+2):
                owner(payload, stream, rows[i], (limit,))
        for i in range(sk+3, sk+6):
            owner(payload, stream, rows[i], (sk+2, sk+2))
            need(targets(rows[i], stream.words)['PlanarSupport'] == sk+2 and
                 nodes[i].refs['PlanarSupport'] == nodes[sk+2].ident, 'rectangle axis support')
        for i in (sk+1, sk+2, *range(sk+6, sk+10), *range(sk+22, sk+26)):
            owner(payload, stream, rows[i], (sk, sk))
        for i in range(sk+26, sk+32):
            owner(payload, stream, rows[i], (sk, 2))
    _validate_cuts(window.base, window, groups)
    return window


def _check_bindings(payload, members=None, *, positioned=False, free_slots=(), max_through=MAX_THROUGH):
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
    groups, free_found = [], set()
    if positioned:
        count = sum(row.kind == 'Hole' for row in stream.rows)
        middle = ['PRTSketch', 'Pocket'] if any(row.kind == 'Pocket' for row in stream.rows) else []
        expected = ['PRTSketch', 'Pad', *middle] + ['Hole']*count
        need(1 <= count <= (3 if middle else max_through) and [rows[i].kind for i, _ in roster] == expected, 'positioned Hole roster')
        # Relative to the Pad operation, identify the original Hole number
        # even when one or two of the original groups are absent.
        pad_id = roster[1][1]
        limit = links(roster[1][0])['EndLimit']
        length = node(links(limit)['Length'])
        need(node(limit).refs['Length'] == length.ident and length.role == 'Length'
             and length.value is not None, 'Pad height')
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
                need(remainder == 0 and 0 <= index < max_through, 'Hole operation identifiers')
                number = index+1
                suffix = f'_{number}' if index else ''
                free = 'Constraints' not in links(links(sketch)['SolveManager'])
                if free:
                    free_found.add(number)
                bore = _read_hole(payload, stream, rows, nodes, i, length.value, len(groups)+1, free=free)
                need(op.alias == _bore_name(bore)+suffix and
                     node(sketch).alias == 'Position_Bore'+suffix, 'Hole aliases')
                groups.append((number, bore))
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
    window = None
    if positioned:
        need(free_slots is None or free_found == set(free_slots), 'unexpected free Hole centres')
        validate_groups(result, max_through=max_through)
        if middle and ('Pocket_Rect' in stream.words or rows[61].kind != '2DCircle'):
            window = _window(payload, stream, rows, nodes, roster, result, free_found)
    return result, window


def read_chain(payload, *, max_through=MAX_THROUGH):
    """Read numbered positioned Holes and, when present, their rectangular Pocket."""
    return _read_chain(payload, free_slots=(), max_through=max_through)


def _read_chain(payload, *, free_slots, max_through=MAX_THROUGH):
    """Match the requested free centres, or infer them for the Pocket floor check."""
    try:
        return _check_bindings(payload, positioned=True, free_slots=free_slots, max_through=max_through)
    except (KeyError, IndexError, TypeError, AttributeError, StructError) as exc:
        raise ValueError('incomplete Hole binding') from exc


def read_groups(payload):
    """Read positioned Holes with their original numbers in body order."""
    return read_chain(payload)[0]


def read_window(payload):
    """Read the Pocket for the floor check, regardless of which centres are held."""
    _, window = _read_chain(payload, free_slots=None)
    need(window is not None, 'expected rectangular Pocket with positioned Holes')
    return window


def read_positioned(payload):
    """Read the legacy layouts only. Never collapse a sparse selection to a pair."""
    groups = read_groups(payload)
    need(groups[-1][0] <= 2 and all(type(h) is Through for _, h in groups),
         'expected original through Hole numbers 1 or 2')
    return tuple(h for _, h in groups), groups[0][0]


def read_holes(payload):
    """Read the two independently positioned through Holes in body order."""
    holes, _ = read_positioned(payload)
    need(len(holes) == 2, 'expected two positioned through Holes')
    return holes
