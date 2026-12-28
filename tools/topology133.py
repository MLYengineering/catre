"""Stored geometry of a blind R21 circular pocket, independent of the driving value."""
from collections import defaultdict
from math import pi, tau
from struct import pack, unpack

from catre.cgm_check import check_solid, counted, decode_targets, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.circle_check import read_cylinder
from catre.construct import Block
from catre.k4 import shell_check
from catre.scope import allocations, count, need, read_graph
from tools import identity117
from tools.mixed55 import Experiment


def _trace(raw):
    """Compare by geometric face roles. A pending file still describes the old solid."""
    regions = read_regions(raw)
    cgm = regions[20].payload
    book = objects(cgm)
    scopes, cells, _ = read_graph(regions[23].payload)
    by = {s.feature: s for s in scopes.values()}
    e = Experiment(raw)
    pad, pocket = e.chain
    need(len(by) == len(scopes) and (pad.kind, pocket.kind) == ('Pad', 'Pocket')
         and pocket.prior == pad.result, 'expected Pad then Pocket')
    picks = [(p['operation'], p['sketch_pick']) for p in identity117.inspect(raw)]
    need(picks == [(s.operation, s.sketch) for s in e.chain], 'profile or wire reference')

    def tag(i):
        d = cells[i].details
        need(d[-9:-5] == b'\x01\0\x04\0' and d[-1] == 0, 'cell tag')
        return count(d, len(d)-5)

    def refs(t, kind):
        return counted(t, payload(book, t, kind))[0]

    def shell(scope):
        t = scope.body
        for kind in (91, 101, 96):
            t, = refs(t, kind)
        faces = refs(t, 97)
        need(len(faces) == len(set(faces)) and sorted(faces) == sorted(map(tag, scope.nodes)),
             'history to shell membership')
        return faces

    def wire(sk, kind):
        # The two coincident XY supports have distinct identities.
        axis = by[e.fields(sk.feature)['AbsoluteAxis']]
        patch, = refs(axis.body, 91)
        face, = refs(patch, 97)
        support = refs(face, 95)[0]
        payload(book, support, 39)
        curves, ends = {}, []
        for i in sk.nodes:
            edge = tag(i)
            (a, b, low, high), _ = decode_targets(edge, payload(book, edge, 94), 4)
            _, curve = refs(low, 6)
            _, other = refs(high, 6)
            need(other == curve and decode_targets(curve, payload(book, curve, kind), 1)[0]
                 == [support], 'wire support')
            curves[i] = curve
            ends.append((a, b))
        need(all(p[1] == q[0] for p, q in zip(ends, ends[1:]+ends[:1])), 'open wire')
        return curves

    outline, stock = by[pad.sketch], by[pad.result]
    sketch, tool, result = by[pocket.sketch], by[pocket.operation], by[pocket.result]
    need(result.flag == 1 and by[pad.operation].nodes == stock.nodes
         and shell(by[pad.operation]) == shell(stock), 'Pad result')
    lines, arcs = wire(outline, 24), wire(sketch, 25)
    need(len(lines) == len(set(lines.values())) == 4 and len(arcs) == 2, 'profile counts')

    # Name each rectangular face by its constant coordinate in the lifted Pad shell.
    polygons = check_solid(cgm, stock.body)
    bounds = [[min(v), max(v)] for v in zip(*(p for poly in polygons for p in poly))]
    need(bounds == [[-70, 70], [-40, 40], [0, 16]], 'unexpected stock')
    block = Block(*(hi-lo for lo, hi in bounds))
    labels = {}
    for f, poly in zip(shell(stock), polygons, strict=True):
        (axis, coordinate), = [(j, v[0]) for j, v in enumerate(zip(*poly)) if len(set(v)) == 1]
        labels[f] = 'xyz'[axis] + ('-' if coordinate == bounds[axis][0] else '+')
    shell_check(book, stock.body, block, {f: int(k == 'z-') for f, k in labels.items()}, 0, 0)
    old, = [i for i in stock.nodes if labels[tag(i)] == 'z-']
    (plane, perimeter), = face_cycles(book, tag(old))
    for i in stock.nodes:
        if labels[tag(i)][0] != 'z':
            parent, = cells[i].parents
            (_, side), = face_cycles(book, tag(i))
            shared = {edge for edge, *_ in side}
            curve, = [curve for edge, _, _, curve, _ in perimeter if edge in shared]
            need(lines[parent] == curve, 'Pad wall to sketch')

    # Follow the cutter's parents to each half of the sketch, then check the
    # cap charts, shared seams, four rim edges and their endpoint parameters.
    shell(tool)
    kept = set(result.nodes)
    trimmed, = kept - set(stock.nodes) - set(tool.nodes)
    cap, = set(tool.nodes) - kept
    floor, = [i for i in kept & set(tool.nodes) if not cells[i].parents]
    need(set(stock.nodes) - kept == {old} and cells[trimmed].parents == (old,)
         and cells[trimmed].owner == result.serial and not cells[cap].parents, 'entry ancestry')
    walls = {}
    for i in set(tool.nodes) - {cap, floor}:
        parent, = cells[i].parents
        walls[parent] = tag(i)
    first, second = sketch.nodes
    need(set(walls) == {first, second}, 'wall parents')
    shape = read_cylinder(cgm, sketch.body, tool.body, None, list(map(tag, sketch.nodes)),
                          [tag(floor), tag(cap), walls[second], walls[first]])
    center, radius, depth = shape['center'], shape['radius'], shape['height']
    need(all(abs(x)+radius < hi for x, (_, hi) in zip(center, bounds)) and 0 < depth < block.height,
         'cut outside stock')
    (base, rim), = face_cycles(book, tag(cap))
    outer, inner = face_cycles(book, tag(trimmed))
    need(outer == (plane, perimeter) and inner[0] == base == plane and
         inner[1] == [(edge, b, a, curve, 2) for edge, a, b, curve, _ in rim], 'entry trim')

    # The final shell changes order across producers. Pair edge uses by ID
    # first, then compare the incident face names with multiplicity.
    del labels[tag(old)]
    labels.update({tag(trimmed): 'entry', tag(floor): 'floor',
                   walls[first]: 'wall0', walls[second]: 'wall1'})
    flipped = {'entry', 'floor', 'wall0', 'wall1'}
    topology = shell_check(book, result.body, block, {f: int(k in flipped) for f, k in labels.items()},
                           0, 1)
    uses = defaultdict(list)
    for f in shell(result):
        for _, cycle in face_cycles(book, f):
            for edge, *_ in cycle:
                uses[edge].append(labels[f])
    need(all(len(v) == len(set(v)) == 2 for v in uses.values()), 'shared edge incidence')
    facts = dict(bounds_mm=bounds, center_mm=list(center), radius_mm=radius, depth_mm=depth,
                roof_mm=block.height-depth, rim_z_mm=[0, depth], wire_edges=[len(lines), len(arcs)],
                topology=topology, adjacency=sorted(sorted(v) for v in uses.values()))
    return facts, labels, cgm, book, by, e.rows


def inspect(raw):
    return _trace(raw)[0]


def _map_limits(data):
    """Two encodings of the same chart ranges. Bound the observed error estimates."""
    if data[:3] == b'\x0a\x01\0':
        a, b, error, c, d, again = unpack('<6d', data[3:])
        need(0 <= error == again < 1e-10, 'mapping error estimates')
    else:
        need(data[:3] == b'\x0b\x01\0', 'mapping descriptor')
        a, b, error, c, d = unpack('<5d', data[3:])
        need(error == 0, 'unexpected mapping remainder')
    return a, b, c, d


def projection(raw):
    """Number all reachable records by first visit, preserving shared targets.

    Seed in feature order. Only the final shell may shuffle its nine faces.
    Its mask was checked against the face roles before reordering.
    """
    facts, labels, cgm, book, by, rows = _trace(raw)
    features = sorted(by)
    tags = [by[i].body for i in features]
    roots = [(rows[i].kind, rows[i].role) for i in features]
    order = {tag: i for i, tag in enumerate(tags)}
    need(len(tags) == len(order), 'shared history root')
    flags = {f.tag: cgm[f.start+1] for f in allocations(cgm)}
    fixed = {2: 0, 14: 0, 24: 1, 25: 1, 39: 0, 40: 0, 93: 1, 94: 4, 100: 2}
    records = []
    for tag in tags:  # Extend the work list once for each newly referenced allocation.
        kind, data = book[tag]
        if kind in fixed:
            refs, tail = decode_targets(tag, data, fixed[kind])
        else:
            need(kind in (5, 6, 35, 36, 91, 92, 95, 96, 97, 98, 101), 'unsupported class')
            refs, tail = counted(tag, data)
        if kind == 97 and len(refs) == 9:
            need(set(refs) == labels.keys(), 'final shell')
            signs = int.from_bytes(tail[:2], 'little')
            directed = [(labels[f], signs >> (i+4) & 1, f) for i, f in enumerate(refs)]
            refs = [f for _, _, f in sorted(directed)]
            tail = tuple((name, sign) for name, sign, _ in sorted(directed))
        elif kind == 36 and len(refs) == 2 and book[refs[0]][0] == 24:
            (surface,), _ = decode_targets(refs[0], book[refs[0]][1], 1)
            if book[surface][0] == 40:
                tail = _map_limits(tail)
        for ref in refs:
            need(ref in book, 'unknown allocation')
            if ref not in order:
                order[ref] = len(tags)
                tags.append(ref)
        records.append((kind, flags[tag], tuple(order[q] for q in refs), tail))
    need(order.keys() == book.keys(), 'orphan allocation')
    return facts, roots, records


def resize(records, old, radius):
    """Regenerate the normalized CGM directly from the old chart definitions.

    This path never calls the writer. Arc parameters have units of length.
    Preserve allocation sharing and all fields unrelated to the radius.
    """
    def angle(value):
        multiples = {0.: 0., pi*old: pi, tau*old: tau}
        need(value in multiples, 'unexpected semicircle parameter')
        return multiples[value]*radius

    updated = []
    for kind, flags, refs, data in records:
        targets = [records[i][0] for i in refs]
        if kind == 91 and targets == [92] and len(records[refs[0]][2]) == 2:
            edge = radius + .001
            data = data[:5] + pack('<4f', -edge, edge, -edge, edge) + data[21:]
        elif kind == 6 and targets == [36, 25]:
            value, mark, other, end = unpack('<dIdI', data)
            need(value == other and mark == end == 1, 'arc incidence')
            data = pack('<dI', angle(value), mark)*2
        elif kind == 36 and targets == [25]:
            need(data == b'\x0f' + pack('<2d', 0., tau*old), 'wire mapping')
            data = data[:9] + pack('<d', tau*radius)
        elif kind == 25:
            data = data[:16] + pack('<3d', radius, 0., tau*radius) + data[40:]
        elif kind == 40:
            data = data[:41] + pack('<3d', radius, 0., tau*radius) + data[65:]
        elif kind == 24 and targets == [40]:
            mode, value, low, high = unpack('<H3d', data)
            need(mode in (1, 2), 'wall chart')
            if mode == 1:
                value = angle(value)
            else:
                high = angle(high)
            data = pack('<H3d', mode, value, low, high)
        elif kind == 36 and targets == [24, 25]:
            need(data == (0, tau*old, 0, tau*old), 'rim mapping')
            data = (0., tau*radius, 0., tau*radius)
        updated.append((kind, flags, refs, data))
    return updated
