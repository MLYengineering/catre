"""H-238 and H-242. Centered Pad, positioned through Holes and independent slot Pockets."""
from collections import Counter
from dataclasses import replace

from . import feature_groups, polygon_spec, rounded_sketch, rounded_spec, section_profile
from . import section_ids, slot_cgm, slot_sketch
from .assembly import indexed
from .construct import frame, specification
from .foundation import compact, prefix
from .graph import compact_at, decode, word
from .hole_spec import hide_sketches
from .links import profile_links, references
from .mixed_geometry import MAX_POLYGON_HOLES
from .scope import need
from .sections import end_of
from .spec_stream import assemble, dictionary, parse


def _number(objects, links, words, start):
    """Retag appended objects and links in order of first use.

    Hole groups add private sketches and constraints. The next public sketch
    must continue the document counters, even when an ordinal grows to two bytes.
    """
    counts, types = Counter(), {}
    for i, row in enumerate(objects[1:], 1):
        kind, pos = word(row, 15, words)
        tag = compact(types.setdefault(kind, len(types)+1))
        counts[kind] += 1
        if i < start:
            continue
        end = end_of(row, 7, len(row), 6)
        need(row[end-2] == 3 and row[end-1] == links[i][8], 'slot type field')
        header = row[13:end-1]+tag
        if kind in ('PRTSketch', 'ConstraintDYS', 'MFparameter'):
            _, pos = word(row, pos, words)
            need(row[pos] == 0xea and row[pos+5] == 0x80, 'slot object header')
            _, stop = compact_at(row, pos+11)
            header = row[13:pos+11]+compact(counts[kind])+row[stop:end-1]+tag
        objects[i] = frame(5, row[6:7]+frame(6, header)+row[end:])
        links[i] = links[i][:8]+tag+links[i][9:]


def _rectangle(block, earlier, plan, extra, groups, words, base, root, allocation):
    """Retain the H-238 Pad and Hole layout, including its legacy ID intervals."""
    if any(c.radius for c in plan.section):
        need(all(c.radius > 0 for c in plan.section), 'expected four rounds')
        draft = rounded_spec.compose(block, identity=earlier, plan=plan, tangencies=True,
                                     constrain_outline=True, extra=extra, allow_empty=True,
                                     allocation=allocation)
    else:
        options = dict(shared=True, axis_constraints=True, dimensions=True, centered=True)
        profile = specification(block, base, 'Sketch_Block', 'Pad_Block', base.stamp-13, base.group,
                                **options)
        rows = [*prefix(base, root).values(), *profile.values()]
        draft = rounded_spec._finish(block, groups, words, base, root, rows,
                                     [None]*14+profile_links(base, **options), allocation)

    stream = parse(draft)
    members, _ = indexed(stream.rows[2].data, words, '_FtrList')
    objects = [draft[r.offset:r.end] for r in stream.rows]
    # H-192. The original rounded Pad changes the last rank to eight,
    # but retains the four-edge count. Keep the old family's bytes intact.
    if any(c.radius for c in plan.section):
        objects[14] = rounded_sketch._operand(objects[14], base.ref('LastReportName'),
                                               compact(619+4), compact(619+8))
    links = [draft[r.link:r.link_end] for r in stream.rows]
    private = [r.serial for r in stream.rows if r.kind == 'PRTSketch' and r.serial != 15]
    return objects, links, members, private


def compose(block, *, identity, plan):
    """Keep the original Pad and Hole rows. Extend the result chain in slot order."""
    count = len(plan.slots)
    need(1 <= count <= 5 and not plan.recesses and all(b.axis == 2 and b.span is None for b in plan.bores),
         'expected slots and optional through Holes')
    polygon = len(plan.section) in section_profile.SHARP_SIDES
    if polygon:
        xs, ys = zip(*(c.xy for c in plan.section))
        need(max(xs) == -min(xs) == block.width/2 and max(ys) == -min(ys) == block.depth/2,
             'unexpected polygon stock')
    else:
        need(len(plan.section) == 4 and {c.xy for c in plan.section} == {a for a, _ in block.edges()},
             'unexpected Pad stock')
    need(block.height == plan.length, 'unexpected Pad thickness')
    # Place Pocket names among compact words, before the variable Hole vocabulary.
    extra = ('Pocket', 'Depth', 'Tolerance', 'Range')+tuple(w for i in range(1, count+1) for w in slot_sketch.names(i))

    def earlier(words):
        base, root = identity(words)
        return replace(base, stamp=base.stamp-160*count), root

    limit = MAX_POLYGON_HOLES if polygon else feature_groups.MAX_THROUGH
    groups, words, base, root = rounded_spec._start(block, earlier, plan, extra, long_series=True,
                                                   allow_empty=True, max_through=limit)
    allocation = section_ids.allocate(len(groups), count, polygon=polygon)
    if polygon:
        objects, links = polygon_spec._rows(block, plan, base, root, reserve=allocation.outline)
        members, private = rounded_spec._through(block, groups, words, base, root, objects, links, allocation)
    else:
        objects, links, members, private = _rectangle(block, earlier, plan, extra, groups, words, base, root, allocation)
    start = len(objects)
    for i, (slot, start_id) in enumerate(zip(plan.slots, allocation.slots, strict=True)):
        ctx = replace(base, serial=len(objects)+7, ident=base.ident+start_id,
                      stamp=base.stamp+300+100*len(groups)+160*i)
        members.extend(slot_sketch.append(block, ctx, slot, root.plane_base, members[-1],
                                          i+1, objects, links))
    _number(objects, links, words, start)
    root = replace(root, feature_count=1+len(groups)+count, current_index=len(members)-1,
                   result=members[-1][1]+1)
    objects[:14] = prefix(base, root).values()
    links[:14] = references(base, root, members)[:14]
    payload = assemble(frame(4, b''.join(objects)+b'\xde')+frame(8, b''.join(links))+dictionary(words))
    return hide_sketches(payload, private)


def matches(stream):
    """Dispatch only. A complete read and byte-exact replay must follow."""
    return 'Pocket' in stream.kinds and set(slot_sketch.names(1)).issubset(stream.words)


def _outline(part, sketch):
    """Traverse the profile's ordered roster, excluding axes, points and solver rows."""
    return [s for s in part.links(sketch, '_FtrList') if part.rows[s]['kind'] in ('2DLine', '2DCircle')]


def _stock(part, spec, checks, ranks):
    """Follow polygon starts, or recover rectangular supports and any rounds."""
    from . import history218, section_wire

    profile = _outline(part, 15)
    lines = [part.element(s) for s in profile if part.rows[s]['kind'] == '2DLine']
    if len(lines) in section_profile.SHARP_SIDES:
        need(len(lines) == len(profile), 'expected a straight polygon')
        points = [part.element(part.links(s, 'StartPoint')[0])[1:] for s in profile]
        # indexed_ring starts on the line arriving at the first corner.
        # Return the plan from its least corner, independent of edge serials.
        first = points.index(min(points))
        corners = tuple(section_profile.Corner(p) for p in points[first:]+points[:first])
        path = section_wire.segments(section_profile.indexed_ring(corners))
        polygon_spec._verify_outline(spec, path, part, checks, ranks)
        return corners
    xs = sorted(x for _, x, _, dx, _, _, _ in lines if dx == 0)
    ys = sorted(y for _, _, y, _, dy, _, _ in lines if dy == 0)
    need(len(lines) == 4 and len(xs) == len(ys) == 2 and xs[0] == -xs[1] < 0 and
         ys[0] == -ys[1] < 0, 'expected centered Pad')
    points = ((xs[0], ys[0]), (xs[1], ys[0]), (xs[1], ys[1]), (xs[0], ys[1]))
    arcs = [s for s in profile if part.rows[s]['kind'] == '2DCircle']
    need(len(arcs) in (0, 4), 'incomplete Pad rounds')
    corners = tuple(section_profile.Corner(p, part.element(arcs[i])[3] if arcs else 0.)
                    for i, p in enumerate(points))
    if arcs:
        wire = section_wire.segments(section_profile.indexed_ring(corners))
        history218._check_profile(spec, 15, wire)
    else:
        for i, edge in enumerate(profile):
            a, b = (part.links(edge, key)[0] for key in ('StartPoint', 'EndPoint'))
            need(part.element(a) == ('P', *points[i]) and part.element(b) == ('P', *points[(i+1) % 4]),
                 'sharp Pad corner')
    return corners


def _slot(spec, part, sketch):
    from .history218 import _check_profile
    from .machining import Slot

    path = _outline(part, sketch)
    need([part.rows[s]['kind'] for s in path] == ['2DLine', '2DCircle']*2, 'expected two tangent lines and caps')
    _, bx, by, r = part.element(path[1])
    _, ax, ay, other = part.element(path[3])
    need(r == other, 'unequal slot radii')
    result = Slot((ax, ay), (bx, by), r*2)
    _check_profile(spec, sketch, slot_cgm.edges(result))
    # Rank alone would not detect a change of driver semantics. In particular
    # a line constrained parallel to another need not be tangent at the join.
    constraints = part.constraints(sketch)
    expected = []
    for i, curve in enumerate(path):
        nxt = path[(i+1) % len(path)]
        expected.append((34, part.links(curve, 'EndPoint')+part.links(nxt, 'StartPoint'), []))
    expected.extend((36, [path[a], path[b]], []) for a, b in ((1, 0), (1, 2), (3, 2), (3, 0)))
    expected.extend((44, [arc], [r]) for arc in path[1::2])
    for arc in path[1::2]:
        point, = part.links(arc, 'Center')
        for axis, value in zip((sketch+5, sketch+4), part.element(point)[1:], strict=True):
            expected.append((33, [axis, point], [abs(value)]) if value else (34, [point, axis], []))
    actual = [(part.rows[s].get('number'), part.links(s, 'elts'),
               [part.rows[v]['value'] for v in part.links(s, 'values')]) for s in constraints]
    need(actual == expected, 'slot solver targets or dimensions')
    return result


def read_plan(spec):
    """Recover the local plan from CATPrtCont only. No CGM, display or design input."""
    from tools import constraints191
    from . import radius
    from .lineage import serial_fields
    from .machining import Bore, Plan
    from .section_result import _LOCAL
    from .through63 import Through

    stream = parse(spec)
    need(matches(stream), 'expected slot Pockets')
    feature_groups._check_bindings(spec)
    rows = {r.serial:r for r in stream.rows}
    nodes = {i: decode(spec, r.offset, r.end, stream.words) for i, r in rows.items()}
    roster, _ = indexed(rows[3].data, stream.words, '_FtrList')
    holes = [s for s, _ in roster if rows[s].kind == 'Hole']
    count = sum(r.kind == 'Pocket' for r in stream.rows)
    expected = ['PRTSketch', 'Pad']+['Hole']*len(holes)+['PRTSketch', 'Pocket']*count
    need([rows[s].kind for s, _ in roster] == expected and roster[0][0] == 15
         and holes == [r.serial for r in stream.rows if r.kind == 'Hole']
         and 1 <= count <= 5 and len(holes) <= MAX_POLYGON_HOLES, 'slot body roster')

    def end_limit(operation):
        fields = serial_fields(rows[operation], stream.words)
        limit = fields['EndLimit']
        length = serial_fields(rows[limit], stream.words)['Length']
        need(nodes[limit].ident == nodes[operation].refs['EndLimit'] and
             nodes[length].ident == nodes[limit].refs['Length'] and nodes[length].value > 0,
             'prism length binding')
        return nodes[length].value

    height = end_limit(roster[1][0])
    bores = []
    for i, op in enumerate(holes, 1):
        suffix = f'_{i}' if i > 1 else ''
        position = serial_fields(rows[op], stream.words)['Sketch']
        need(nodes[op].ident == roster[1][1]+92+60*(i-1) and
             nodes[op].alias == 'Bore_Through'+suffix and nodes[position].alias == 'Position_Bore'+suffix,
             'numbered Hole binding')
        h = feature_groups._read_hole(spec, stream, rows, nodes, op, height, i)
        need(type(h) is Through, 'expected through Hole')
        bores.append(Bore(2, (h.x, h.y), h.diameter))

    part = constraints191.Part(spec)
    checks, ranks = constraints191.check(part)
    need(not part.unread and all(not failures for _, _, failures in checks.values()), 'sketch constraints')
    radii = radius.observations(spec)
    need({r['circle'] for r in radii} == {s for s in rows if rows[s].kind == '2DCircle'}
         and all(r['radius'] == r['stored'] for r in radii), 'radius driver disagreement')
    corners = _stock(part, spec, checks, ranks)
    need(len(corners) != 4 or len(holes) <= feature_groups.MAX_THROUGH, 'too many rectangular Pad Holes')
    slots = []
    for i in range(count):
        (s, uid), (op, _) = roster[2+len(holes)+2*i:4+len(holes)+2*i]
        profile = serial_fields(rows[op], stream.words)['Profile']
        entries, _ = indexed(rows[profile].data, stream.words, 'ProfileList')
        need(entries == [(s, uid)] and end_limit(op) == height and
             (nodes[s].alias, nodes[op].alias) == slot_sketch.names(i+1), 'slot Pocket binding')
        need(ranks[s].get('rank') == ranks[s].get('unknowns') == 30 and
             all(part.value(c, 'mode_integer') == constraints191.DRIVING for c in part.constraints(s)),
             'underconstrained slot')
        slots.append(_slot(spec, part, s))
    return Plan(height, corners, (), tuple(bores), tuple(slots), _LOCAL)


def read(spec):
    return read_plan(spec).slots
