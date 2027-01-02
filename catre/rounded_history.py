"""One section Pad and its positioned axial cuts share a bounded history."""
from functools import partial

from . import k1, mixed_geometry
from .cgm_check import counted, decode_targets, face_cycles, objects, payload
from .circle_check import cylinder
from .lineage import confirmed
from .scope import need, read_graph, unpack


def history(cgm, spec, identity, j):
    """Use the directed sketch loop for labels 1..8 and retain each cut result."""
    return _history(cgm, spec, identity, j, 8)


def _history(cgm, spec, identity, j, profile_edges, *, polygon=False):
    need(f'outer{profile_edges-1}' in j.ids and 'base_result' in j.ids and 'section' in j.ids,
         'expected a rounded Pad with through Holes')
    # An octagon and a rounded rectangle both have eight sketch edges.
    carriers = [row.kind for row in j.items if row.name.startswith('skc')]
    expected = [0x18]*profile_edges if polygon else [0x18, 0x19]*(profile_edges//2)
    need(carriers == expected, 'wrong Pad profile carriers')
    holes = partial(mixed_geometry._holes, pocket=False, ids=j.ids, profile_edges=profile_edges,
                    rounded_stock=not polygon and profile_edges == 8)
    return k1.graph(cgm, spec, identity, j, after_pockets=holes, profile_edges=profile_edges)


def verify(cgm, spec, graph):
    """Trace ancestry through shell and curve references without the writer's journal."""
    report, _ = _verify(objects(cgm), spec, graph, (8,))
    return report


def _pad_parents(book, profile, stock, cells, tag, children, *, polygon):
    """Trace each Pad wall to the labelled sketch edge sharing its lower rim."""
    profile_edges = len(profile.nodes)
    root, = children(profile.body, 91)
    edges = children(root, 92)
    need(len(edges) == profile_edges and edges == list(map(tag, profile.nodes)), 'sketch edge order')
    # Each lower trim and its generating sketch edge share a 2D carrier.
    # An equal radius or matching coordinates cannot identify that carrier.
    _, lower, *walls = stock.nodes
    (_, rim), = face_cycles(book, tag(lower))
    need(len(rim) == profile_edges, 'stock rim')
    edge_parents = {}
    for label, (node, edge, trim) in enumerate(zip(profile.nodes, edges, rim, strict=True), 1):
        data = cells[node].details
        flag, size, width = unpack(data, 0, 'BHI')
        digits = data[7:7+width]
        # A three-byte header, the counted name and a 14-byte target record.
        need(flag == 0 and size == 4+width and width in (1, 2) and len(data) == 3+size+14
             and digits.isdigit() and digits[0] != 48 and int(digits) == label, 'profile label')
        (_, _, a, b), _ = decode_targets(edge, payload(book, edge, 94), 4)
        need(all(children(k, 6)[1:] == [trim[3]] for k in (a, b)), 'Pad rim carrier')
        need(book[trim[3]][0] == (0x18 if polygon or label % 2 else 0x19), 'wrong Pad profile carrier')
        edge_parents[trim[0]] = node
    parents = []
    for wall in walls:
        (_, cycle), = face_cycles(book, tag(wall))
        shared, = edge_parents.keys() & {e[0] for e in cycle}
        parents.append(edge_parents[shared])
        need(cells[wall].parents == (parents[-1],), 'wrong Pad wall parent')
    need(set(parents) == set(profile.nodes), 'incomplete Pad wall coverage')
    return parents


def _drill_walls(book, section, tool, cells, tag, children):
    """Check that the generator and wall belong to this particular drill."""
    root, = children(section.body, 91)
    axis, start, end = section.nodes
    (v0, v1, a, b), _ = decode_targets(tag(axis), payload(book, tag(axis), 94), 4)
    need(children(root, 92) == [tag(axis)] and (v0, v1) == (tag(start), tag(end))
         and children(a, 6) == children(b, 6),
         'Hole section edge')
    _, _, left, right = tool.nodes
    need(cells[left].parents == cells[right].parents == (axis,), 'Hole wall generator')
    # A section from a second Hole can have the same radius and depth.
    # Its ZX support must still be anchored at this wall's own axis.
    _, curve = children(a, 6)
    (plane,), line = decode_targets(curve, payload(book, curve, 24), 1)
    surface, = {children(tag(n), 95)[0] for n in (left, right)}
    x, y, _, radius, _, _ = cylinder(book, surface)
    mode, _, r, du, dv, _, _ = unpack(line, 0, 'H6d')
    need((mode, r, du, dv) == (0, radius, -1, 0) and
         unpack(payload(book, plane, 39), 0, '3dB') == (x, y, 0., 0xf3),
         'Hole section differs from wall')
    return x, y, radius


def _verify(book, spec, graph, allowed_sizes, *, polygon=False):
    chain = confirmed(spec, graph)
    limit = mixed_geometry.MAX_ROUNDED_HOLES if not polygon and 8 in allowed_sizes else len(mixed_geometry._WIRES)
    need(2 <= len(chain) <= 1+limit and chain[0].kind == 'Pad'
         and all(s.kind == 'Hole' for s in chain[1:]), 'rounded feature chain')
    scopes, cells, _ = read_graph(graph)
    by_feature = {s.feature: s for s in scopes.values()}
    need(len(scopes) == len(by_feature) and
         all(k in by_feature for step in chain for k in (step.sketch, step.operation, step.result)),
         'ambiguous feature scope')

    def tag(i):
        data = cells[i].details
        need(len(data) >= 9 and data[-9:-5] == b'\1\0\4\0' and data[-1] == 0, 'cell target')
        return int.from_bytes(data[-5:-1], 'little')

    def children(t, kind):
        return counted(t, payload(book, t, kind))[0]

    def shell(s):
        t = s.body
        for kind in (91, 101, 96):
            t, = children(t, kind)
        faces = children(t, 97)
        need(len(faces) == len(set(faces)) and sorted(faces) == sorted(map(tag, s.nodes)),
             'shell differs from history')

    first = chain[0]
    profile, pad, stock = (by_feature[k] for k in (first.sketch, first.operation, first.result))
    profile_edges = len(profile.nodes)
    need(profile_edges in allowed_sizes, 'unexpected rounded profile size')
    need(polygon or profile_edges == 8 or len(chain) <= 5, 'too many Holes on a stepped Pad')
    # Each through Hole adds two four-body supports, its section, tool
    # and result. Include the supports, which the solid chain alone skips.
    cuts = len(chain)-1
    need(len(scopes) == 10+11*cuts and len(cells) == 29+2*profile_edges+33*cuts
         and unpack(graph, 3, 'I')[0] == max(max(cells), max(scopes)), 'history allocation count')
    need([s.body for s in scopes.values()] == [t for t, (kind, _) in book.items() if kind == 91],
         'history body allocation order')
    shell(pad)
    shell(stock)
    need(pad.nodes == stock.nodes and len(stock.nodes) == profile_edges+2 and pad.inputs == (profile.serial,),
         'first Pad ownership')
    parents = _pad_parents(book, profile, stock, cells, tag, children, polygon=polygon)
    upper, lower = stock.nodes[:2]
    stages = [stock]
    for step in chain[1:]:
        section, tool, result = (by_feature[k] for k in (step.sketch, step.operation, step.result))
        previous = stages[-1]
        need(tool.inputs == (previous.serial, section.serial)
             and result.inputs == (tool.serial, previous.serial), 'wrong Hole predecessor')
        shell(tool)
        shell(result)
        _drill_walls(book, section, tool, cells, tag, children)
        top, bottom, left, right = tool.nodes
        exit_face, entrance, *retained = result.nodes
        for old, cap, new in ((upper, top, exit_face), (lower, bottom, entrance)):
            need(cells[cap].parents == cells[new].parents == (old,)
                 and len({children(tag(n), 95)[0] for n in (old, cap, new)}) == 1, 'Hole cap ancestry')
        need(set(retained) == set(previous.nodes[2:]) | {left, right}, 'inherited walls')
        upper, lower = exit_face, entrance
        stages.append(result)
    need([s.flag for s in stages] == [0]*(len(stages)-1)+[1], 'solid visibility')
    return dict(scope_count=len(scopes), cell_count=len(cells), sketch_body=profile.body,
                result_bodies=tuple(s.body for s in stages), face_counts=tuple(len(s.nodes) for s in stages),
                wall_parents=tuple(parents)), profile
