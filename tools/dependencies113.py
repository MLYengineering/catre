"""Read-only comparison of reported edges and solver targets on two pinned parts."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import dist, fsum
from pathlib import Path
from struct import pack_into

from catre.centering import attrs, local_point
from catre.cgm_check import counted, decode_targets, objects, payload
from catre.graph import compact_at, header_id, word
from catre.lineage import serial_fields
from catre.position import distance
from catre.scope import count, named_stream, need, read_graph, unpack
from catre.sections import end_of
from catre.spec_stream import ref
from tools import audit84, lines56, solver77, state102

TOL = 1e-8
WEIGHTS = {'#1_ ': (1,), '#1_ / 2': (.5,), '((2 * #1_) + #2_) / 6': (1/3, 1/6)}


def streams(raw):
    """FTC-07 has a second history and CGM pair. Stay in the specification's GUID group."""
    from catpart.containers import parse_container_table
    table = parse_container_table(raw)
    spec, = [c for c in table if c.name == 'CATPrtCont']
    out = {}
    for name in ('CATPrtCont', 'CATBRepModeContainer', 'CATMFBRP', 'CGMGeom'):
        entry, = [c for c in table if c.name == name and c.guid[:24] == spec.guid[:24]]
        out[name], _ = named_stream(raw, bytes.fromhex(entry.guid))
    return out


def _id(book, ea):
    row = book.rows[ea]
    stop = end_of(book.data, row.offset+7, row.end, 6)
    return header_id(book.data[row.offset+13:stop], book.w, extended=True)


def _field(book, ea, name, descriptor):
    """The operand ahead of the typed payload varies even within one sketch."""
    row = book.rows[ea]
    data = attrs(book.data, row)
    key = ref(book.w, name)
    found = []
    pos = 0
    while (at := data.find(key, pos)) >= 0:
        pos = at+len(key)
        if at and data[at-1] != 254:
            continue
        _, tail = compact_at(data, pos)
        need(data.startswith(descriptor, tail), 'unexpected '+name+' descriptor')
        start = tail + len(descriptor)
        need(data[start+1] == 254, 'field end')
        offset = end_of(book.data, row.offset+7, row.end, 6)+6+start
        found.append((data[start], offset))
    need(len(found) <= 1, 'ambiguous '+name)
    return found[0] if found else (None, None)


def _wire(history, cgm, sketch):
    """Use only the two observed history headers. Preserve logical offsets."""
    skip = 0
    if history.startswith(b'\x10\0\1'+bytes(8)):
        # R29 tables start at 11 instead of 7. Reuse the bounded table walk.
        skip = 4
        history = b'\x0d\0\1'+history[7:]
    scopes, cells, _ = read_graph(history)
    scope, = [s for s in scopes.values() if s.feature == sketch]
    objects_by_tag = objects(cgm)
    wires, _ = counted(scope.body, payload(objects_by_tag, scope.body, 91))
    groups = [counted(w, payload(objects_by_tag, w, 92))[0] for w in wires]
    edges = [edge for group in groups for edge in group]
    labels = {}
    for i in scope.nodes:
        cell = cells[i]
        data = cell.details
        need(cell.owner == scope.serial and data[:1] == b'\0' and data[-9:-5] == b'\1\0\4\0'
             and data[-1] == 0, 'edge cell layout')
        target = count(data, len(data)-5)
        if objects_by_tag[target][0] == 93:
            continue
        payload(objects_by_tag, target, 94)
        digits = data[7:7+data[3]]
        need(digits.isdigit() and int(digits) not in labels, 'edge label')
        start = skip + cell.offset + 16 + 4*len(cell.parents) + 7
        labels[int(digits)] = (target, [start, start+len(digits)])
    need([v[0] for v in labels.values()] == edges and len(set(edges)) == len(edges),
         'history wire order')
    return groups, labels


def _segment(cgm, edge, r29):
    """Two observed line encodings. Return native curve direction before edge reversal."""
    links, tail = decode_targets(edge, payload(cgm, edge, 94), 5 if r29 else 4)
    a, b, left, right = links[-4:]
    need(a != b and tail in ((b'\x21', b'\x22') if r29 else (b'\x02',)), 'edge form')
    refs, first = counted(left, payload(cgm, left, 6))
    other, last = counted(right, payload(cgm, right, 6))
    mapping, curve = refs
    need(refs == other and (not r29 or mapping == links[0]), 'incidence disagreement')
    need(counted(mapping, payload(cgm, mapping, 36))[0] == [curve], 'mapping curve')
    _, data = decode_targets(curve, payload(cgm, curve, 24), 1)
    if r29:
        need(len(data) == 41 and data[0] == 8, 'R29 line')
        lo, x, y, u, v = unpack(data, 1, '5d')
        hi = -lo
        need(first+last == (b'\x88\x84' if tail == bytes([0x21]) else b'\x84\x88'), 'R29 limits')
    else:
        if data[0] == 1 and len(data) == 49:
            x, y, u, v, lo, hi = unpack(data, 1, '6d')
        else:
            need(data[0] in (5, 9) and len(data) == 25, 'R21 line')
            value, lo, hi = unpack(data, 1, '3d')
            x, y, u, v = (value, 0, 0, 1) if data[0] == 5 else (0, value, 1, 0)
        for limit, t in [(first, hi), (last, lo)]:
            need(len(limit) == 18 and limit[:9] == limit[9:] and unpack(limit, 0, 'd')[0] == t,
                 'R21 limits')
    need(lo < hi and abs(u*u+v*v-1) < TOL, 'line domain')
    return [(x+u*t, y+v*t) for t in (lo, hi)]


def compare_geometry(st, report, endpoints):
    """Resolve each edge by coordinates alone, without ranks or solver metadata."""
    cgm = objects(st['CGMGeom'])
    errors = []
    for row in report['reported']:
        points = _segment(cgm, row['edge'], st['CATPrtCont'][83:88] == b'V5R29')
        matches = {i: max(dist(a, b) for a, b in zip(points, pair, strict=True))
                   for i, pair in endpoints.items()}
        need([i for i, error in matches.items() if error < TOL] == [row['line']],
             'wire geometry assignment')
        errors.append(matches[row['line']])
    return max(errors)


def membership(book, st, ea):
    fields = serial_fields(book.rows[ea], book.w)
    need(fields['_FtrList'] == book.groups[ea], 'sketch roster')
    center = fields.get('CurrentCenterLine')
    modes = audit84.vectors(st['CATBRepModeContainer'])
    j = modes['sketches'].index(ea)
    first = sum(modes['counts'][:j])
    section = slice(first, first+modes['counts'][j])
    ids = modes['geometry_ids'][section]
    geometry = modes['geometry'][section]
    ranks = modes['ordinals'][section]
    need(len(set(geometry)) == len(geometry) and len(set(ranks)) == len(ranks)
         and all(_id(book, k) == oid & 0xffffffff for k, oid in zip(geometry, ids, strict=True)),
         'mode identity')
    groups, labels = _wire(st['CATMFBRP'], st['CGMGeom'], ea)
    reported, omitted = [], []
    for line in fields['_FtrList']:
        row = book.rows[line]
        if row.kind != '2DLine':
            continue
        links = serial_fields(row, book.w)
        need(set(links) == {'StartPoint', 'EndPoint'}, 'line endpoints')
        code, at = _field(book, line, 'ReportName', bytes.fromhex('e8e01c378281'))
        flag, pos = _field(book, line, 'MngFlgs', bytes.fromhex('e8e00a378281'))
        if code is None:
            need(line not in geometry and flag in (1, 2), 'unreported mode member')
            omitted.append(dict(line=line, center=line == center, flag=flag, flag_span=[pos, pos+1],
                                endpoints=[links['StartPoint'], links['EndPoint']]))
            continue
        need(130 <= code <= 208 and line in geometry and ranks[geometry.index(line)] == code-129,
             'report rank')
        rank = code-129
        need(rank in labels and flag is None, 'reported wire edge')
        edge, span = labels[rank]
        reported.append(dict(line=line, rank=rank, rank_span=[at, at+1], edge=edge, label_span=span))
    need({r['rank'] for r in reported} == labels.keys() and
         [r['line'] for r in reported] == [i for i in geometry if book.rows[i].kind == '2DLine'],
         'wire coverage')
    excluded, = omitted
    return dict(sketch=ea, excluded=excluded, reported=reported, wires=groups)


def _projected_targets(book, ea, line):
    """Read R29 paired target lists. Keep the 59-byte constraint description opaque."""
    fields = serial_fields(book.rows[ea], book.w)
    manager = book.rows[fields['SolveManager']]
    need(manager.kind == 'SolveManager' and book.owners[manager.serial] == ea, 'solver owner')
    key, p = word(manager.data, 0, book.w)
    entries, _ = solver77.vector(manager.data, p)
    expected = [i for i in fields['_FtrList'] if book.rows[i].kind == 'ConstraintDYS']
    need(key == 'Constraints' and [(i, _id(book, i)) for i in expected] == entries, 'solver roster')
    uses, targets = [], []
    for i in expected:
        data, p = book.rows[i].data, 0
        key, p = word(data, p, book.w)
        if key == '_FtrList':
            _, p = solver77.vector(data, p)
            key, p = word(data, p, book.w)
        need(key == 'ftype' and data[p] == 229 and count(data, p+1) == 59, 'R29 descriptor')
        need(data[p+64] == 133, 'R29 constraint suffix')
        p += 5+59+1
        members = {}
        while p < len(data):
            key, p = word(data, p, book.w)
            need(key not in members, 'duplicate constraint field')
            if key in ('elts', 'blocs', 'values'):
                members[key], p = solver77.vector(data, p)
            else:
                need(key in ('father', 'CstAttr_Dimension', 'CstAttr_DimensionAxis'), 'constraint link')
                members[key], p = compact_at(data, p)
        need(members['elts'] == members['blocs'] and all(oid == 0 for _, oid in members['elts']),
             'paired constraint targets')
        current = [k for k, _ in members['elts']]
        targets.extend(current)
        if line in current:
            need(members['father'] == ea, 'constraint owner')
            uses.append(dict(constraint=i, targets=current))
    first_use = list(dict.fromkeys(targets))
    need(sorted(first_use) == sorted(fields['bloc_children']), 'solver target membership')
    return uses, first_use == fields['bloc_children']


def projected(raw):
    st = streams(raw)
    book = solver77.Sketches(st['CATPrtCont'], 0)
    item, = [s for s in lines56.probe(raw)['sketches'] if s['lines']]
    ea = item['ea']
    result = membership(book, st, ea)
    line = result['excluded']['line']
    special, = [r for r in item['lines'] if not r['direct_pair']]
    need(special['ea'] == line and not result['excluded']['center'], 'projected line assignment')
    endpoints = {r['ea']: [p['evaluated'] for p in r['endpoints']] for r in item['lines']}
    residual = compare_geometry(st, result, endpoints)
    uses, first_use = _projected_targets(book, ea, line)
    need(bool(uses), 'unreferenced projected line')
    return dict(**result, solver_uses=uses, first_use_order=first_use, max_error_mm=residual)


def _motions(origin, points, equations):
    """Propagate signed coordinate differences from a fixed origin on each axis."""
    graph = defaultdict(list)
    for a, b, k, shift in equations:
        graph[a, k].append((b, shift))
        graph[b, k].append((a, -shift))
    moves = {}
    todo = [(origin, k, 0.) for k in (0, 1)]
    while todo:
        a, k, dx = todo.pop()
        if (a, k) in moves:
            need(abs(moves[a, k]-dx) < TOL, 'inconsistent displacement')
            continue
        moves[a, k] = dx
        todo.extend((b, k, dx+d) for b, d in graph[a, k])
    need(len(moves) == 2*len(points) and all(i in points for i, _ in moves), 'free coordinate')
    return {i: [moves[i, 0], moves[i, 1]] for i in points}


def _solve(book, sketch, ends, delta):
    """Only axis-aligned lengths and a point-to-line distance on the original side."""
    origin, horizontal, vertical = sketch['axes']
    xy = {i: local_point(book.data, book.rows[i]) for pair in ends.values() for i in pair}
    along, equations = {}, []
    for key in sketch['constraints']:
        link = solver77.constraint(book.rows[key].data, book.w)
        code = link['ftype']
        if code in (49, 50):
            line, direction = [i for i, _ in link['elts']]
            along[line] = code-49
            need(direction == (horizontal, vertical)[code-49], 'axis binding')
            equations.append((*ends[line], 50-code, 0.))
        elif code == 34:
            point, axis = [i for i, _ in link['elts']]
            need(axis == horizontal, 'expected point on horizontal axis')
            equations.append((origin, point, 1, 0.))
        else:
            need(code in (33, 37), 'unsupported dimension')

    for d in sketch['dimensions']:
        line = d['targets'][0]
        a, b = ends[line]
        k = along[line]
        if d['type'] == 33:
            b, k = d['targets'][1], 1-k
        old = xy[b][k]-xy[a][k]
        change = delta[d['length']]
        need(abs(abs(old)-d['mm']) < TOL and d['mm']+change > TOL, 'original dimension or branch')
        equations.append((a, b, k, change if old > 0 else -change))
    moves = _motions(origin, xy, equations)
    new = {i: [a+b for a, b in zip(xy[i], moves[i])] for i in xy}
    for d in sketch['dimensions']:
        a, b = [new[i] for i in ends[d['targets'][0]]]
        measured = dist(a, b)
        if d['type'] == 33:
            p = new[d['targets'][1]]
            measured = abs((p[0]-a[0])*(b[1]-a[1])-(p[1]-a[1])*(b[0]-a[0]))/measured
        need(abs(measured-d['mm']-delta[d['length']]) < TOL, 'endpoint distance')
    return sorted(i for i, motion in moves.items() if dist(motion, (0, 0)) > TOL)


def _coefficients(book, dimensions):
    """The H-077 grammar validates the complete formula and reciprocal links first."""
    terms = {}
    for d in dimensions:
        formula = d['formula']
        data = attrs(book.data, book.rows[formula['expression']])
        marker = ref(book.w, 'body') + b'\x80'
        token, _ = word(data, data.index(marker)+len(marker)+8, book.w)
        terms[d['length']] = list(zip(formula['inputs'], WEIGHTS[token], strict=True))
    return terms


def _trial(book, sketch, ends, terms, changes):
    delta = {i: fsum(w * changes.get(k, 0) for k, w in pairs) for i, pairs in terms.items()}
    reached = sorted(i for i, pairs in terms.items() if any(k in changes for k, _ in pairs))
    changed = {str(i): round(d, 9) for i, d in delta.items() if abs(d) > TOL}
    moved = _solve(book, sketch, ends, delta)
    data = bytearray(book.data)
    for i, dx in {**changes, **delta}.items():
        node = book.nodes[i]
        need(node.payload is not None and data[node.payload-1] == 230, 'input scalar')
        pack_into('<d', data, node.payload, node.value+dx)
    trial = solver77.Sketches(bytes(data), 0)
    for i in terms:
        # H-077 evaluates the literal expression again on the perturbed input bytes.
        trial.formula(i)
    offset, = [d for d in sketch['dimensions'] if d['type'] == 33]
    same = distance(trial.data, trial.rows, trial.w, trial.nodes, offset['constraint'])['matches']
    need(same == (abs(delta[offset['length']]) < TOL), 'stored offset disagreement')
    try:
        trial.inspect(sketch['sketch'])
    except ValueError as exc:
        reason = str(exc)
        need(reason in ('line length', 'offset disagreement'), 'unexpected stale failure')
    else:
        raise AssertionError('stale coordinates accepted')
    return dict(inputs_mm={str(i): v for i, v in changes.items()}, reached=reached,
                changes_mm=changed, moved_points=moved, old_offset_matches=same, stale_failure=reason)


def shaft(raw):
    st = streams(raw)
    book = solver77.Sketches(st['CATPrtCont'], 0)
    sketch, = book.all()
    ea = sketch['sketch']
    result = membership(book, st, ea)
    center = result['excluded']['line']
    need(result['excluded']['center'], 'expected an explicit center line')
    ends = {}
    for i in book.groups[ea]:
        if book.rows[i].kind == '2DLine':
            links = serial_fields(book.rows[i], book.w)
            ends[i] = (links['StartPoint'], links['EndPoint'])
    coords = {i: [local_point(book.data, book.rows[k]) for k in pair] for i, pair in ends.items()}
    residual = compare_geometry(st, result, coords)
    terms = _coefficients(book, sketch['dimensions'])
    sources = sorted({i for pairs in terms.values() for i, _ in pairs})
    cases = [{i: 1} for i in sources] + [{17: 6}, {17: 3, 19: -6}]
    trials = [_trial(book, sketch, ends, terms, changes) for changes in cases]
    inputs = {str(i): [book.nodes[i].payload, book.nodes[i].payload+8] for i in sources}
    dims = [dict(length=d['length'], constraint=d['constraint'], targets=d['targets'],
                 inputs=d['formula']['inputs'], span=d['span']) for d in sketch['dimensions']]
    return dict(**result, dimensions=dims, input_spans=inputs, max_error_mm=residual,
                center_lengths=[d['length'] for d in dims if center in d['targets']], trials=trials)


def audit(dev, ftc07):
    shaft_id = solver77.DEV[1][0]
    part, other = (dev/shaft_id).read_bytes(), ftc07.read_bytes()
    need(sha256(part).hexdigest() == shaft_id and sha256(other).hexdigest() == state102.FTC07,
         'wrong development digest')
    return dict(catia_tested=False, shaft=dict(sha256=shaft_id, **shaft(part)),
                ftc07=dict(sha256=state102.FTC07, **projected(other)))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dev', type=Path)
    cli.add_argument('ftc07', type=Path)
    args = cli.parse_args()
    print(json.dumps(audit(args.dev, args.ftc07), indent=1, allow_nan=False))
