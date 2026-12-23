"""H-116. Predict line paths from sketch links before checking stored wires."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import dist
from pathlib import Path

from catre.centering import attrs, local_point
from catre.cgm_check import counted, decode_targets, objects, payload
from catre.check_document import read_regions
from catre.graph import compact_at
from catre.lineage import serial_fields
from catre.scope import need, unpack
from catre.spec_stream import ref
from tools import audit83, dependencies113 as wires, lines56, solver77, state102


def paths(ends, directed=False):
    """Walk disjoint paths and rings. Never split a branch or close by proximity."""
    adjacent = defaultdict(set)
    seen = set()
    for i, (a, b) in ends.items():
        pair = frozenset((a, b))
        need(a != b and pair not in seen, 'collapsed or repeated edge')
        seen.add(pair)
        for v in pair:
            adjacent[v].add(i)
            need(len(adjacent[v]) <= 2, 'branch')
    if directed:
        for index in (0, 1):
            need(len({p[index] for p in ends.values()}) == len(ends), 'inconsistent direction')
    remaining = set(ends)
    starts = [v for v, edges in adjacent.items() if len(edges) == 1
              and (not directed or ends[next(iter(edges))][0] == v)]
    groups = []
    while remaining:
        while starts and not adjacent[starts[-1]] & remaining:
            starts.pop()
        v = starts.pop() if starts else ends[min(remaining)][0]
        vertices, lines = [v], []
        while options := adjacent[v] & remaining:
            i = min(options)
            a, b = ends[i]
            need(not directed or v == a, 'inconsistent direction')
            remaining.remove(i)
            v = b if v == a else a
            lines.append(i)
            vertices.append(v)
        groups.append(dict(lines=lines, points=vertices, closed=v == vertices[0]))
    return groups


def sense(book, i):
    """Read the typed direction field, allowing either width of its operand."""
    if 'Sense' not in book.w:
        return None
    data = b'\xfe' + attrs(book.data, book.rows[i])
    key = b'\xfe' + ref(book.w, 'Sense')
    if key not in data:
        return None
    _, p = compact_at(data, data.index(key)+len(key))
    need(data.count(key) == 1 and data[p:p+4] == bytes.fromhex('e8c01c37'), 'Sense descriptor')
    if data[p+4:p+6] == b'\x82\xfe':
        return 1
    need(data[p+4:p+10] == bytes.fromhex('80fffffffffe'), 'Sense value')
    return -1


def coincidences(book, ea):
    """Only point-to-point type 34 joins identify two endpoint handles."""
    joins = {}
    for i in book.groups[ea]:
        if book.rows[i].kind != 'ConstraintDYS':
            continue
        con = solver77.constraint(book.rows[i].data, book.w)
        if con['ftype'] != 34:
            continue
        a, b = [v for v, _ in con['elts']]
        if not all(book.rows[v].kind == '2DPoint' for v in (a, b)):
            continue
        need(con['father'] == ea == book.owners[a] == book.owners[b] and a != b,
             'point coincidence')
        joins[i] = (a, b)
    return joins


def predict(book, ea):
    """No ReportName, mode ranks, history labels, CGM tags or coordinate matching."""
    fields = serial_fields(book.rows[ea], book.w)
    need(fields['_FtrList'] == book.groups[ea], 'sketch roster')
    center = fields.get('CurrentCenterLine')
    owner = book.rows[book.owners[ea]].kind
    r29 = book.data[83:88] == b'V5R29'
    need((r29 and owner == 'GSMTool') or (book.data[83:88] == b'V5R21'
         and owner in ('MechanicalTool', 'Hole')), 'unsupported sketch role')
    rows = [i for i in book.groups[ea] if book.rows[i].kind == '2DLine']
    need(rows and (center is None or center in rows) and
         not any(book.rows[i].kind == '2DCircle' for i in book.groups[ea]), 'line sketch')
    ends = {}
    for i in rows:
        links = serial_fields(book.rows[i], book.w)
        if i == center and not links:
            continue
        need(set(links) == {'StartPoint', 'EndPoint'}, 'line endpoints')
        ends[i] = (links['StartPoint'], links['EndPoint'])
        for v in ends[i]:
            point = book.rows[v]
            parent = book.owners[v]
            local = (point.kind == '2DPoint' and parent == ea)
            origin = (point.kind == '2DAxis_Origin' and parent == fields['AbsoluteAxis'])
            projected = (r29 and point.kind == 'R7Imported3DGeometry'
                         and book.rows[parent].kind == 'R7ProjectedGeometrySet'
                         and book.owners[parent] == ea)
            need(local or origin or projected, 'foreign endpoint')
    raw = paths(ends)
    ring = {i for p in raw if p['closed'] for i in p['lines']}
    # On FTC-07 test the two ID cycles first. R29 solver descriptors stay opaque.
    joins = {} if r29 else coincidences(book, ea)
    aliases = {}
    for a, b in joins.values():
        need(a not in aliases and b not in aliases, 'overlapping coincidence pairs')
        aliases[a] = aliases[b] = min(a, b)
    need(aliases.keys() <= {v for pair in ends.values() for v in pair}, 'unbound coincidence')
    oriented, signs = {}, {}
    for i in rows:
        sign = sense(book, i)
        if i == center or (r29 and i not in ring):
            need(sign is None, 'direction on excluded line')
            continue
        if owner == 'Hole':
            need(sign is None and serial_fields(book.rows[book.owners[ea]], book.w)['Profile'] == ea,
                 'private section')
            sign = 1
        need(sign is not None, 'missing direction')
        signs[i] = sign
        oriented[i] = tuple(aliases.get(v, v) for v in ends[i][::sign])
    need(oriented, 'no directed paths')
    return dict(sketch=ea, owner=owner, raw=raw, omitted=sorted(set(rows)-oriented.keys()),
                joins=sorted(joins), signs=signs, routes=paths(oriented, directed=True))


def match(book, plan, history, cgm):
    """Compare oriented topology with type 92 wires, down to each vertex use list."""
    groups, labels = wires._wire(history, cgm, plan['sketch'])
    tags = objects(cgm)
    edges = {}
    for line in [*plan['signs'], *plan['omitted']]:
        code, _ = wires._field(book, line, 'ReportName', bytes.fromhex('e8e01c378281'))
        if line in plan['omitted']:
            need(code is None, 'reported omission')
            continue
        need(code is not None and code-129 in labels, 'missing line rank')
        tag, _ = labels[code-129]
        need(tag not in edges, 'duplicate line rank')
        edges[tag] = (line, code-129)
    need(len(edges) == len(labels), 'extra edge')
    paths_by_line = {i: p for p in plan['routes'] for i in p['lines']}
    vertices, uses, results = {}, defaultdict(list), []
    seen_uses = set()
    for group in groups:
        need(group, 'empty wire')
        lines, ranks = zip(*(edges[tag] for tag in group), strict=True)
        route = paths_by_line[lines[0]]
        order, points = route['lines'], route['points']
        j = order.index(lines[0]) if route['closed'] else 0
        need(list(lines) == order[j:]+order[:j], 'wire order')
        if j:
            points = points[j:] + points[1:j+1]
        for tag, i, start, end in zip(group, lines, points[:-1], points[1:], strict=True):
            n = 5 if book.data[83:88] == b'V5R29' else 4
            refs, tail = decode_targets(tag, payload(tags, tag, 94), n)
            a, b, first, last = refs[-4:]
            need(len(tail) == 1 and tail[0] in (1, 2, 33, 34)
                 and tail[0] & 3 == (1 if plan['signs'][i] == 1 else 2), 'edge sense')
            for pt, v, use in ((start, a, first), (end, b, last)):
                need(vertices.setdefault(pt, v) == v, 'vertex mismatch')
                need(use not in seen_uses, 'repeated incidence')
                seen_uses.add(use)
                payload(tags, use, 6)
                uses[v].append(use)
        results.append(dict(lines=list(lines), labels=list(ranks), edges=group, points=points,
                            vertices=[vertices[v] for v in points], closed=route['closed']))
    need(len(set(vertices.values())) == len(vertices), 'merged vertices')
    for v, expected in uses.items():
        (node,), tail = decode_targets(v, payload(tags, v, 93), 1)
        need(tail == b'\0', 'vertex layout')
        actual, rest = counted(node, payload(tags, node, 5))
        need(not rest and sorted(actual) == sorted(expected), 'vertex incidence')
    return results


def line_sketches(book):
    for ea, row in book.rows.items():
        if row.kind == 'PRTSketch' and any(book.rows[i].kind == '2DLine' for i in book.groups[ea]):
            yield ea


def point_check(raw, plan):
    """Compare FTC-07 programs with the supplied endpoint assignments after prediction."""
    sketch, = [s for s in lines56.probe(raw)['sketches'] if s['ea'] == plan['sketch']]
    points = {}
    evaluated = {}
    for row in sketch['lines']:
        for p in row['endpoints']:
            points[p['ea']] = p['xy']
        if row['ea'] in plan['signs']:
            sign = plan['signs'][row['ea']]
            need(row['sense'] == sign, 'line sense')
            evaluated[row['ea']] = [p['evaluated'] for p in row['endpoints'][::sign]]
    # A consistent renaming of a triangle preserves its topology and the CGM curves.
    gaps = {}
    for path in plan['routes']:
        need(path['closed'], 'expected FTC-07 rings')
        lines = path['lines']
        for j, i in enumerate(lines):
            v = path['points'][j]
            a, b = evaluated[lines[j-1]][1], evaluated[i][0]
            for xy in (a, b):
                need(all(dist(xy, points[v]) < dist(xy, q) for k, q in points.items() if k != v),
                     'point assignment')
            gaps[str(v)] = float(f'{dist(a, b):.9g}')
    return gaps


def special(raw, digest):
    need(sha256(raw).hexdigest() == digest, 'development digest')
    st = wires.streams(raw)
    book = solver77.Sketches(st['CATPrtCont'], 0)
    ea, = line_sketches(book)
    plan = predict(book, ea)
    checked = match(book, plan, st['CATMFBRP'], st['CGMGeom'])
    sample = dict(sha256=digest, sketch=ea, raw=plan['raw'], omitted=plan['omitted'],
                  links={str(i): book.link(i) for i in sorted([*plan['signs'], *plan['omitted']])},
                  wires=checked)
    # Reuse the independent line-to-curve geometry assignment and solver checks.
    if digest == state102.FTC07:
        sample['join_gaps_mm'] = point_check(raw, plan)
        other = wires.projected(raw)
        sample['solver_uses'] = other['solver_uses']
    else:
        other = wires.shaft(raw)
        sample['center_lengths'] = other['center_lengths']
    need(plan['omitted'] == [other['excluded']['line']], 'excluded line')
    return sample


def check_curves(book, groups, tags):
    """Anchor a cycle to the directed type 24 segments in the CAAclean layout."""
    errors = []
    for group in groups:
        for i, edge in zip(group['lines'], group['edges'], strict=True):
            (_, _, first, last), tail = decode_targets(edge, payload(tags, edge, 94), 4)
            (mapping, curve), _ = counted(first, payload(tags, first, 6))
            need(tail in (b'\x01', b'\x21') and
                 counted(last, payload(tags, last, 6))[0] == [mapping, curve] and
                 counted(mapping, payload(tags, mapping, 36))[0] == [curve], 'line mapping')
            (_,), data = decode_targets(curve, payload(tags, curve, 24), 1)
            mode, = unpack(data, 0, 'H')
            if mode == 0 and len(data) == 50:
                x, y, u, v, lo, hi = unpack(data, 2, '6d')
            else:
                need(mode in (1, 2) and len(data) == 26, 'line layout')
                value, lo, hi = unpack(data, 2, '3d')
                x, y, u, v = (value, 0, 0, 1) if mode == 1 else (0, value, 1, 0)
            need(lo < hi and abs(u*u+v*v-1) < 1e-8, 'line domain')
            links = serial_fields(book.rows[i], book.w)
            for key, t in (('StartPoint', lo), ('EndPoint', hi)):
                xy = local_point(book.data, book.rows[links[key]])
                error = dist(xy, (x+t*u, y+t*v))
                need(error < 1e-8, 'curve endpoint')
                errors.append(error)
    return errors


def cohort(folder):
    """Count all readable H-083 sketches with lines, holding the mixed slot aside."""
    counts = Counter()
    worst = 0.0
    for _, _, raw in audit83.inputs(folder):
        try:
            regions = read_regions(raw)
        except ValueError as exc:
            if str(exc) != 'sequence':
                raise
            counts['unsupported_files'] += 1
            continue
        counts['readable_files'] += 1
        book = solver77.Sketches(regions[16].payload, 0)
        for ea in line_sketches(book):
            if any(book.rows[i].kind == '2DCircle' for i in book.groups[ea]):
                counts['mixed_sketches'] += 1
                continue
            plan = predict(book, ea)
            actual = match(book, plan, regions[23].payload, regions[20].payload)
            residuals = check_curves(book, actual, objects(regions[20].payload))
            counts['curve_endpoints'] += len(residuals)
            worst = max(worst, max(residuals))
            counts['line_sketches'] += 1
            counts['raw_cycles'] += sum(p['closed'] for p in plan['raw'])
            counts['coincidences'] += len(plan['joins'])
            counts['omitted_center_lines'] += len(plan['omitted'])
            for group in actual:
                counts['closed_wires' if group['closed'] else 'open_wires'] += 1
                counts['edges'] += len(group['lines'])
                counts['vertices'] += len(set(group['vertices']))
                if plan['owner'] == 'Hole':
                    counts['section_wires'] += 1
                    counts['section_edges'] += len(group['lines'])
    return dict(counts, max_endpoint_error_mm=float(f'{worst:.9g}'))


def audit(dev, ftc, caa):
    shaft = solver77.DEV[1][0]
    return dict(catia_tested=False, ftc07=special(ftc.read_bytes(), state102.FTC07),
                shaft=special((dev/shaft).read_bytes(), shaft), caaclean=cohort(caa))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dev', type=Path)
    cli.add_argument('ftc07', type=Path)
    cli.add_argument('caaclean', type=Path)
    args = cli.parse_args()
    print(json.dumps(audit(args.dev, args.ftc07, args.caaclean), indent=1, allow_nan=False))
