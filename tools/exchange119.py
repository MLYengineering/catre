"""Read-only comparison of related R21 saves. Controlled exchanges stay in memory."""
import argparse
from collections import Counter
from itertools import combinations, permutations
import json
from math import isfinite
from pathlib import Path
from struct import pack, pack_into

from catre.cgm_check import counted, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.lineage import serial_fields
from catre.scope import count, need, read_graph, unpack
from tools import (ancestry105, audit83, contours110, di54, floors109, identity117,
                   mixed55, profile107, renewal87, sketch_links94)


def _support(axis, scopes, cells, book):
    """Compare the support face and ordered boundary with five history cells."""
    scope, = [s for s in scopes.values() if s.feature == axis]
    need(not scope.inputs and len(scope.nodes) == 5, 'support scope')
    (shell,), _ = counted(scope.body, payload(book, scope.body, 91))
    (face,), _ = counted(shell, payload(book, shell, 97))
    (plane, cycle), = face_cycles(book, face)
    payload(book, plane, 39)
    expected = [face, *(edge for edge, *_ in cycle)]
    need(len(expected) == len(set(expected)) == 5, 'support boundary')
    actual = []
    for key in scope.nodes:
        cell = cells[key]
        need(cell.owner == scope.serial and cell.details[-9:-5] == b'\1\0\4\0'
             and cell.details[-1] == 0, 'support cell layout')
        actual.append(count(cell.details, len(cell.details)-5))
    need(actual == expected, 'support face or ordered boundary')
    return scope, plane


def _axis(sketch, rows, words, owners):
    axis = serial_fields(rows[sketch], words)['AbsoluteAxis']
    need(rows[axis].kind == 'SketchSupport' and owners[axis] == sketch, 'support owner')
    return axis


def _placed(raw, sketch, plane, book):
    """Only compare full circles in an aligned unit XY frame."""
    wire = sketch_links94.wire_support(raw, sketch)
    need(wire['support'] == plane and wire['matched'], 'wire support identity')
    if sketch['lines'] or not sketch['circles']:
        return None
    x, y, z, kind, u, v = unpack(payload(book, plane, 39), 0, '3dB2d')
    need((kind, u, v) == (238, 1, 1), 'unsupported sketch frame')
    circles = [[x+c['xy'][0], y+c['xy'][1], z, c['radius']] for c in sketch['circles']]
    need(all(isfinite(v) for circle in circles for v in circle), 'nonfinite placement')
    return sorted(circles)


def snapshot(raw):
    """Report only validated single-member selections. Abstain on other shapes."""
    regions = read_regions(raw)
    scopes, cells, _ = read_graph(regions[23].payload)
    book = objects(regions[20].payload)
    e = mixed55.Experiment(raw)
    picks = {x['operation']: x for x in identity117.inspect(raw)}
    result = {}
    for p in profile107.inspect(raw)['paths']:
        op, sk = p['operation'], p['sketch']
        item = picks[op]
        need(item['sketch_pick'] == sk and item['mode_owner'] == p['body'], 'unconfirmed pick')
        axis = _axis(sk, e.rows, e.w, e.owners)
        _, plane = _support(axis, scopes, cells, book)
        sketch = sketch_links94.extract_one(raw, sk)
        result[op] = dict(kind=p['kind'], body=p['body'], profile=p['profile'],
                          op_stamp=renewal87.stamp(e, op).hex(), sketch=sk,
                          stamp=renewal87.stamp(e, sk).hex(), ids=item['ids'],
                          input=p['sketch_scope'], support=axis, plane=plane,
                          circles=_placed(raw, sketch, plane, book))
    return result


def compare(before, after):
    """Compare snapshots of known siblings. A changed serial alone is ambiguous."""
    need(before and before.keys() == after.keys(), 'different operation sets')
    changes = []
    for op, a in before.items():
        b = after[op]
        need(all(a[k] == b[k] for k in ('kind', 'body', 'profile', 'op_stamp')),
             'operation anchor changed')
        different = [a[k] != b[k] for k in ('sketch', 'stamp', 'input', 'support')]
        if all(different):
            change = 'target changed'
        elif any(different):
            change = 'ambiguous'
        else:
            change = 'same target' if a['ids'] == b['ids'] else 'ID changed'
        same = None if None in (a['circles'], b['circles']) else a['circles'] == b['circles']
        changes.append(dict(operation=op, selection=change, equal_circles=same))
    return changes


def _permutations(history, scope, cells, book):
    spans = [profile107._edge_span(cells[k]) for k in scope.nodes[1:]]
    values = [history[a:b] for a, b in spans]
    rejected = 0
    for order in permutations(values):
        if list(order) == values:
            continue
        data = bytearray(history)
        for (a, b), value in zip(spans, order, strict=True):
            data[a:b] = value
        scopes, changed, _ = read_graph(bytes(data))
        try:
            _support(scope.feature, scopes, changed, book)
        except ValueError as exc:
            if str(exc) != 'support face or ordered boundary':
                raise
            rejected += 1
        else:
            raise AssertionError('unordered support boundary accepted')
    return rejected


def survey(raw):
    regions = read_regions(raw)
    rows, words, groups, owners, *_ = di54.graph(regions[16].payload)
    history = regions[23].payload
    scopes, cells, _ = read_graph(history)
    book = objects(regions[20].payload)
    paths = profile107.inspect(raw)['paths']
    chosen = {p['sketch']: p['kind'] for p in paths}
    counts = Counter()
    for sk, row in rows.items():
        if row.kind != 'PRTSketch':
            continue
        axis = _axis(sk, rows, words, owners)
        scope, _ = _support(axis, scopes, cells, book)
        role = chosen.get(sk, rows[owners[sk]].kind)
        counts[role] += 1
        counts['edge_orders_rejected'] += _permutations(history, scope, cells, book)
    # Pick candidates by structure, without consulting the operation numbers.
    candidates = []
    for path in paths:
        members = Counter(rows[i].kind for i in groups[path['sketch']])
        if path['kind'] == 'Pocket' and members == {'SolveManager': 1, 'SketchSupport': 1, '2DCircle': 2}:
            candidates.append(path)
    pairs = [(a['operation'], b['operation']) for a, b in combinations(candidates, 2)
             if a['body'] == b['body']]
    return counts, pairs


def _geometry_span(e, circle):
    """Only the observed inline, noncompact X, Y, radius layout."""
    packet, base = e.value(circle['ea'])
    x, y = circle['xy']
    need(circle['center'] is None and packet[17:45] ==
         pack('<BdBdBBd', 230, x, 230, y, 232, 230, circle['radius']), 'inline XYR layout')
    return base+18, base+45


def _body_span(history, scope):
    start = scope.offset + 36 + 4*len(scope.nodes)
    need(count(history, start) == scope.body, 'scope body slot')
    return start, start+4


def _stages(raw, first, second):
    """Trade two free two-circle profiles, preserving each operation's result."""
    e = mixed55.Experiment(raw)
    regions = read_regions(raw)
    h = regions[23]
    scopes, cells, _ = read_graph(h.payload)
    book = objects(regions[20].payload)
    paths = {p['operation']: p for p in profile107.inspect(raw)['paths']}
    a, b = paths[first], paths[second]
    need(a['body'] == b['body'] and a['kind'] == b['kind'] == 'Pocket', 'Pocket pair')
    sketches = [sketch_links94.extract_one(raw, p['sketch']) for p in (a, b)]
    need(all(len(s['circles']) == 2 and not s['lines'] and not s['constraints']
             for s in sketches), 'two free circles')
    data = bytearray(raw)
    swap = profile107._exchange
    for key in ('ea', 'oid', 'repeated'):
        swap(data, e.base, a['spans'][key], b['spans'][key])
    yield 'selection', bytes(data)
    swap(data, h.offset, a['input_span'], b['input_span'])
    left, right = (scopes[p['sketch_scope']] for p in (a, b))
    parents = dict(zip(left.nodes, right.nodes, strict=True))
    parents.update({v: k for k, v in parents.items()})
    used = []
    for p in (a, b):
        for k in scopes[p['scope']].nodes:
            cell = cells[k]
            for j, parent in enumerate(cell.parents):
                if parent in parents:
                    offset = cell.offset+16+4*j
                    need(count(h.payload, offset) == parent, 'parent slot')
                    pack_into('<I', data, h.offset+offset, parents[parent])
                    used.append(parent)
    need(sorted(used) == sorted(parents), 'one wall per arc')
    yield 'parents', bytes(data)

    x, y = sketches
    for c, d in zip(x['circles'], y['circles'], strict=True):
        swap(data, 0, _geometry_span(e, c), _geometry_span(e, d))
    supports = [_support(s['axis'], scopes, cells, book)[0] for s in sketches]
    for name, u, v in [('wire', left, right), ('complete', *supports)]:
        swap(data, h.offset, _body_span(h.payload, u), _body_span(h.payload, v))
        if name == 'complete':
            yield 'support_body', bytes(data)
        for i, j in zip(u.nodes, v.nodes, strict=True):
            swap(data, h.offset, profile107._edge_span(cells[i]), profile107._edge_span(cells[j]))
        yield name, bytes(data)

    # Keep the five ID values seen from each operation exactly as before.
    items = {i['operation']: i for i in identity117.inspect(bytes(data))}
    for key in identity117.ALL:
        swap(data, 0, items[first]['spans'][key], items[second]['spans'][key])
    yield 'same_ids', bytes(data)


def _locations(raw, targets):
    regions = read_regions(raw)
    h = regions[23]
    scopes, cells, _ = read_graph(h.payload)
    book = objects(regions[20].payload)
    locations = []
    for p in profile107.inspect(raw)['paths']:
        if p['operation'] not in targets:
            continue
        axis = sketch_links94.extract_one(raw, p['sketch'])['axis']
        scope, _ = _support(axis, scopes, cells, book)

        def absolute(span, base=h.offset):
            return [base+n for n in span]

        locations.append(dict(member=absolute(p['spans']['ea'], regions[16].offset),
                              input=absolute(p['input_span']),
                              support_body=absolute(_body_span(h.payload, scope)),
                              face=absolute(profile107._edge_span(cells[scope.nodes[0]])),
                              last_edge=absolute(profile107._edge_span(cells[scope.nodes[-1]]))))
    return locations


def _support_failures(raw, mode):
    # Check each operation even if the first one fails.
    regions = read_regions(raw)
    scopes, cells, _ = read_graph(regions[23].payload)
    book = objects(regions[20].payload)
    failures = []
    for p in profile107.inspect(raw)['paths']:
        sketch = sketch_links94.extract_one(raw, p['sketch'])
        wire = sketch_links94.wire_support(raw, sketch)
        need(wire['matched'] or mode == 'wire', 'unexpected plane mismatch')
        try:
            _support(sketch['axis'], scopes, cells, book)
        except ValueError as exc:
            if mode != 'support_body' or str(exc) != 'support face or ordered boundary':
                raise
            failures.append(p['operation'])
        else:
            if not wire['matched']:
                failures.append(p['operation'])
    return failures


def trial(raw, first, second):
    before = snapshot(raw)
    baseline = floors109.inspect(raw)
    regions = read_regions(raw)
    targets = [first, second]
    report = dict(operations=targets, before=[before[i] for i in targets],
                  spans=_locations(raw, targets))
    for stage, changed in _stages(raw, first, second):
        r = read_regions(changed)
        need(all(r[k].payload == regions[k].payload for k in (20, 36)), 'CGM or display changed')
        failed = {p['operation']: p['problems'] for p in identity117.inspect(changed) if p['problems']}
        if stage == 'selection':
            need(failed == {k: ['history sketch input'] for k in targets}, 'stale input')
            report['stale_inputs'] = sorted(failed)
            continue
        need(not failed, 'unexpected pick failure')
        if stage == 'parents':
            trace = ancestry105.trace(r[23].payload, objects(r[20].payload))
            bad = ancestry105.errors(trace, 4)
            need(bad == [w['cell'] for w in trace if w['operation'] in targets], 'wall isolation')
            rows = compare(before, snapshot(changed))
            need(len(bad) == 8 and [x['operation'] for x in rows if x['equal_circles'] is False]
                 == targets, 'different contour control')
            report['displaced_walls'] = bad
            continue
        need(floors109.inspect(changed) == baseline and
             not contours110.mismatch(contours110.compare(changed)), 'changed cut')
        if stage in ('wire', 'support_body'):
            report[stage] = _support_failures(changed, stage)
            need(report[stage] == targets, 'support mismatch isolation')
            continue
        after = snapshot(changed)
        changes = compare(before, after)
        need([x['operation'] for x in changes if x['selection'] != 'same target'] == targets,
             'collateral change')
        for i, j in ((first, second), (second, first)):
            need(after[i]['sketch'] == before[j]['sketch'] and after[i]['input'] == before[j]['input']
                 and (after[i]['ids'] == before[i]['ids']) == (stage == 'same_ids'), 'wrong target')
        report[stage] = [x for x in changes if x['operation'] in targets]
        need(all(x['selection'] == 'target changed' and x['equal_circles'] is True
                 for x in report[stage]), 'missed exchange')
    return report


def audit(folder):
    total, siblings, trials = Counter(), {}, {}
    wanted = {d for pair in renewal87.PAIRS.values() for d in pair}
    for digest, _, raw in audit83.inputs(folder):
        try:
            read_regions(raw)
        except ValueError as exc:
            if str(exc) != 'sequence':
                raise
            total['unsupported_files'] += 1
            continue
        total['readable_files'] += 1
        counts, pairs = survey(raw)
        total.update(counts)
        if digest in wanted:
            siblings[digest] = snapshot(raw)
        if pairs:
            trials[digest] = [trial(raw, *pair) for pair in pairs]
    pairs = {key: compare(siblings[a], siblings[b]) for key, (a, b) in renewal87.PAIRS.items()}
    rejected = total.pop('edge_orders_rejected')
    return dict(catia_tested=False, native_supports=dict(total), native_pairs=pairs,
                in_memory_edge_orders_rejected=rejected, in_memory_exchanges=trials)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('target', type=Path, nargs='?')
    cli.add_argument('--audit', action='store_true', help='use the frozen H-083 directory')
    args = cli.parse_args()
    if args.audit != (args.target is None):
        cli.error('supply two related files or --audit DIRECTORY')
    try:
        if args.audit:
            result = audit(args.source)
        else:
            a, b = snapshot(args.source.read_bytes()), snapshot(args.target.read_bytes())
            result = dict(before=a, after=b, comparison=compare(a, b))
    except (OSError, *mixed55.UNSUPPORTED):
        cli.error('unreadable inputs, inconsistent references or unsupported R21 layout')
    print(json.dumps(result, indent=1, allow_nan=False))
