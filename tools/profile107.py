"""Bounded read-only R21 profile identity across the specification, history and CGM."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
from struct import pack

from catre.assembly import indexed
from catre.centering import attrs
from catre.cgm_check import objects, counted, payload
from catre.check_document import read_regions
from catre.graph import compact_at, header_id, word
from catre.lineage import attribute, serial_fields
from catre.scope import count, need, read_graph
from catre.sections import end_of
from tools import audit83, di54, mixed55, revisions85, solver77

ROOT = Path(__file__).resolve().parents[1]
OPERATIONS = ('Pad', 'Pocket')


def _profile_key(row, words):
    """Locate the actual direct selector, never a tag byte inside another operand."""
    data, pos, found = row.data, 0, []
    while pos < len(data):
        start = pos
        name, pos = word(data, pos, words)
        if name == '_FtrList':
            pairs, pos = solver77.vector(data, pos)
            need(all(oid == 0 for _, oid in pairs), 'feature list separators')
        elif data[pos] == 253:
            need(name != 'Profile', 'indirect profile')
            _, pos = compact_at(data, pos+1)
            _, pos = word(data, pos, words)
        else:
            if name == 'Profile':
                found.append((start, pos))
            _, pos = compact_at(data, pos)
    need(len(found) == 1, 'single direct Profile')
    return found[0]


def _member(data, words):
    """Consume one complete ProfileList body. Return relative field boundaries."""
    members, tail = indexed(data, words, 'ProfileList')
    need(len(members) == 1 and not tail, 'single complete ProfileList')
    _, key_end = word(data, 0, words)
    _, sep = compact_at(data, key_end)
    _, oid = compact_at(data, sep+1)
    return members[0], key_end, sep+1, oid


def _profile_value(data, profile, words):
    """A pending Profile has an open input marker and the stale header bit."""
    packet = attrs(data, profile)
    key, pos = word(packet, 0, words)
    repeated, stop = compact_at(packet, pos)
    marker = b'\xe8\xe4' if data[profile.offset+14] & 4 else b'\xe8\xf4'
    need(key == 'ProfileList' and packet[stop:] == marker + bytes.fromhex('1737fefefe'),
         'ProfileList value layout')
    start = end_of(data, profile.offset+7, profile.end, 6)+6
    return repeated, [start+pos, start+stop]


def _selection(data, words, op, profile):
    """Return serial, ID and half-open CATPrtCont ranges for the three fields."""
    a, b = _profile_key(op, words)
    op_base = op.link_end-1-len(op.data)
    base = profile.link_end-1-len(profile.data)
    (ea, oid), end, target, identifier = _member(profile.data, words)
    repeated, span = _profile_value(data, profile, words)
    need(repeated == oid, 'ProfileList value ID')
    return ea, oid, dict(profile_key=[op_base+a, op_base+b], list_key=[base, base+end],
                         ea=[base+target, base+identifier], oid=[base+identifier, base+len(profile.data)],
                         repeated=span)


def _nested_sketch(rows, words, owners, body, roster, op, sk, fields):
    """HybridBody lists operations. Each operation owns its single sketch."""
    if rows[body].kind == 'HybridBody':
        need(serial_fields(rows[body], words) == {'_FtrList': list(roster)}
             and all(rows[k].kind in OPERATIONS for k in roster)
             and rows[sk].kind == 'PRTSketch' and owners[sk] == op and sk not in roster
             and [k for k in fields['_FtrList'] if rows[k].kind == 'PRTSketch'] == [sk],
             'operation sketch ownership')
        return True
    need(rows[body].kind == 'MechanicalTool' and rows[sk].kind == 'PRTSketch'
         and owners[sk] == body and sk in roster, 'sketch outside operation body')
    return False


def specification(data):
    """Only describe whole-sketch references. No history or display is used here."""
    need(data[83:88] == b'V5R21', 'expected R21 specification')
    rows, words, groups, owners, _, _ = di54.graph(data)
    ids = {}
    for i, row in rows.items():
        if row.kind == 'CATCatalogManager':
            continue
        end = end_of(data, row.offset+7, row.end, 6)
        ids[i] = header_id(data[row.offset+13:end], words, extended=True)
    positive = [n for n in ids.values() if n]
    need(len(set(positive)) == len(positive), 'duplicate positive header ID')

    bodies = {}
    for i, row in rows.items():
        if row.kind == 'HybridBody':
            if not any(rows[k].kind in OPERATIONS for k in groups[i]):
                continue
        elif row.kind != 'MechanicalTool' or (not row.data and not groups[i]):
            continue
        roster, _ = indexed(row.data, words, '_FtrList')
        members = dict(roster)
        need(len(members) == len(roster) and set(members) == set(groups[i])
             and all(ids[k] == v for k, v in roster), 'body roster or ID disagreement')
        bodies[i] = members

    paths, selected = [], set()
    for i, op in rows.items():
        if op.kind not in OPERATIONS:
            continue
        body = owners[i]
        need(body in bodies and i in bodies[body], 'operation body')
        roster = bodies[body]
        fields = serial_fields(op, words)
        p = fields['Profile']
        need(rows[p].kind == 'Profile' and owners[p] == i and not groups[p]
             and sorted(fields['_FtrList']) == sorted(groups[i])
             and fields['_FtrList'].count(p) == 1, 'Profile owner')
        need(attribute(data, op, words, 'Profile')[0] == ids[p] > 0, 'feature Profile ID')
        sk, oid, spans = _selection(data, words, op, rows[p])
        nested = _nested_sketch(rows, words, owners, body, roster, i, sk, fields)
        need(oid == ids[sk] and (nested or oid == roster[sk]), 'sketch header or roster ID')
        need(sk not in selected, 'sketch reused by another Pad or Pocket')
        selected.add(sk)
        result = fields['ResultOUT']
        need(rows[result].kind == 'Solid' and owners[result] == i, 'result owner')
        prior = fields.get('ResultIN')
        if prior is not None:
            need(isinstance(prior, tuple) and prior[1] == 'ResultOUT', 'prior result link')
        order = list(roster)
        before = None if nested else order.index(sk) < order.index(i)
        paths.append(dict(operation=i, kind=op.kind, body=body, profile=p, sketch=sk, sketch_id=oid,
                          before=before, result=result, spans=spans))
    private = sum(row.kind == 'PRTSketch' and rows[owners[i]].kind == 'Hole'
                  for i, row in rows.items())
    return dict(paths=paths, private_hole_sketches=private), rows, words, owners


def _history(history, rows, words, owners, paths):
    scopes, cells, _ = read_graph(history)
    by = defaultdict(list)
    uses = Counter()
    for s in scopes.values():
        by[s.feature].append(s)
        uses.update(s.inputs)
    for path in paths:
        i = path['operation']
        need(len(by[i]) == 1, 'operation history')
        op, = by[i]
        sk, = by[path['sketch']]
        result, = by[path['result']]
        fields = serial_fields(rows[i], words)
        prior = fields.get('ResultIN')
        need(len(op.inputs) == 1+int(prior is not None) and op.inputs[-1] == sk.serial
             and uses[sk.serial] == 1 and not sk.inputs, 'history sketch input')
        if prior is not None:
            base = scopes[op.inputs[0]].feature
            need(rows[base].kind == 'Solid' and owners[base] == prior[0], 'history prior solid')
        need(result.inputs == (op.serial, *op.inputs[:-1]), 'history result inputs')
        end = op.offset + 42 + 4*(len(op.nodes)+len(op.inputs))
        need(history[end-4:end] == pack('<I', sk.serial), 'history input range')
        path.update(input_span=[end-4, end], scope=op.serial, sketch_scope=sk.serial)
    return scopes, cells


def _wire(cgm, rows, scopes, cells, paths):
    """Require exact coverage of the sketch cells, allowing repeated or other parents."""
    book = objects(cgm)
    for path in paths:
        op, sk = scopes[path['scope']], scopes[path['sketch_scope']]
        for scope in (op, sk):
            need(scope.nodes and len(set(scope.nodes)) == len(scope.nodes)
                 and all(cells[k].owner == scope.serial for k in scope.nodes), 'scope cell owner')
        parents = [p for k in op.nodes for p in cells[k].parents]
        picks = [p for p in parents if rows[scopes[cells[p].owner].feature].kind == 'PRTSketch']
        need(set(picks) == set(sk.nodes), 'sketch cell ancestry')
        tags = []
        for k in sk.nodes:
            details = cells[k].details
            need(details[-9:-5] == b'\1\0\4\0' and details[-1] == 0, 'edge tag layout')
            tags.append(count(details, len(details)-5))
        wires, _ = counted(sk.body, payload(book, sk.body, 91))
        edges = [e for w in wires for e in counted(w, payload(book, w, 92))[0]]
        for edge in edges:
            payload(book, edge, 94)
        need(tags == edges and len(set(tags)) == len(tags), 'CGM sketch wire')
        path.update(edges=len(edges), repeated=len(picks)-len(tags), other=len(parents)-len(picks))


def inspect(raw, *, stage='wire'):
    """A diagnostic stage stops early. Only wire requires all three checks."""
    need(stage in ('spec', 'history', 'wire'), 'unknown stage')
    try:
        regions = read_regions(raw)
        result, rows, words, owners = specification(regions[16].payload)
        paths = result['paths']
        if paths and stage != 'spec':
            scopes, cells = _history(regions[23].payload, rows, words, owners, paths)
            if stage == 'wire':
                _wire(regions[20].payload, rows, scopes, cells, paths)
        return dict(stage=stage, **result)
    except mixed55.UNSUPPORTED as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError('unsupported R21 profile layout') from exc


def _reject(raw, stage, reason):
    try:
        inspect(raw, stage=stage)
    except ValueError as exc:
        if str(exc) == reason:
            return
        raise
    raise AssertionError(f'{stage} accepted control for {reason}')


def _exchange(data, base, first, second):
    a, b = first
    c, d = second
    need(b-a == d-c > 0 and (b <= c or d <= a), 'incompatible exchange')
    left, right = slice(base+a, base+b), slice(base+c, base+d)
    need(data[left] != data[right], 'identical control fields')
    data[left], data[right] = data[right], data[left]


def _edge_span(cell):
    start = cell.offset + 16 + 4*len(cell.parents) + len(cell.details) - 5
    return start, start+4


def controls(raw, paths):
    """Return counts only. Damaged documents never leave this function."""
    counts = Counter()
    if not paths:
        return counts
    regions = read_regions(raw)
    base = regions[16].offset
    history = regions[23]
    scopes, cells, _ = read_graph(history.payload)
    for path in paths:
        data = bytearray(raw)
        for field, reason in [('oid', 'ProfileList value ID'), ('repeated', 'sketch header or roster ID')]:
            a, b = path['spans'][field]
            data[base+a+int(b-a > 1)] ^= 1
            _reject(bytes(data), 'spec', reason)
            counts['both_ids_rejected' if field == 'repeated' else 'member_id_rejected'] += 1

        # The input, cell ancestry and unordered tag set all survive this control.
        nodes = scopes[path['sketch_scope']].nodes
        if len(nodes) >= 2:
            data = bytearray(raw)
            _exchange(data, history.offset, _edge_span(cells[nodes[0]]), _edge_span(cells[nodes[1]]))
            _reject(bytes(data), 'wire', 'CGM sketch wire')
            counts['tag_order_rejected'] += 1

    for x, y in combinations(paths, 2):
        fields = ('ea', 'oid', 'repeated')
        spans = [(x['spans'][k], y['spans'][k]) for k in fields]
        same = x['body'] == y['body']
        if any(b-a != d-c for (a, b), (c, d) in spans):
            counts['same_body_incompatible_width' if same else 'cross_body_incompatible_width'] += 1
            continue
        data = bytearray(raw)
        for a, b in spans:
            _exchange(data, base, a, b)
        if not same:
            _reject(bytes(data), 'spec', 'sketch outside operation body')
            counts['cross_body_rejected'] += 1
            continue
        if x['before'] is None:
            _reject(bytes(data), 'spec', 'operation sketch ownership')
            counts['nested_exchange_rejected'] += 1
            continue
        exchanged = inspect(bytes(data), stage='spec')['paths']
        targets = {p['operation']: p['sketch'] for p in exchanged}
        need(targets[x['operation']] == y['sketch'] and targets[y['operation']] == x['sketch'],
             'exchange did not change both targets')
        _reject(bytes(data), 'history', 'history sketch input')
        counts['same_body_rejected_by_history'] += 1
        _exchange(data, regions[23].offset, x['input_span'], y['input_span'])
        inspect(bytes(data), stage='history')
        _reject(bytes(data), 'wire', 'sketch cell ancestry')
        counts['joint_rejected_by_ancestry'] += 1
    return counts


def measure(raw, result):
    paths = result['paths']
    bodies = {p['body'] for p in paths}
    baseline = mixed55.observe(raw).get('paths', 0)
    summary = Counter(p['kind'] for p in paths)
    summary.update(paths=len(paths), bodies=len(bodies), multi_body_documents=int(len(bodies) > 1),
                   documents=int(bool(paths)), private_hole_sketches=result['private_hole_sketches'],
                   multi_body_paths=len(paths) if len(bodies) > 1 else 0,
                   h055_paths=baseline, h055_documents=int(baseline > 0))
    for p in paths:
        summary.update(edges=p['edges'], sketch_first=int(p['before'] is True),
                       sketch_ea_first=int(p['sketch'] < p['operation']),
                       repeated_parents=int(p['repeated'] > 0),
                       extra_parents=int(p['repeated'] + p['other'] > 0))
        for field in ('profile_key', 'list_key'):
            a, b = p['spans'][field]
            summary['compact_'+field] += int(b-a == 1)
    return summary, controls(raw, paths)


def audit(folder):
    summary, controls_total, excluded, version = Counter(), Counter(), {}, {}
    for digest, _, raw in audit83.inputs(folder):
        try:
            read_regions(raw)
        except ValueError as exc:
            if str(exc) != 'sequence':
                raise
            excluded[digest] = 'sequence'
            continue
        result = inspect(raw)
        counts, checks = measure(raw, result)
        summary.update(counts)
        summary['readable'] += 1
        controls_total.update(checks)
        if digest in revisions85.PAIRS['version']:
            regions = read_regions(raw)
            version[digest] = dict(spec_base=regions[16].offset, history_base=regions[23].offset,
                                   paths=result['paths'], controls=checks)
    examples = {}
    for name in ('K5_7', 'K5_9', 'K5_11'):
        raw = (ROOT/'examples/native'/f'{name}.CATPart').read_bytes()
        counts, checks = measure(raw, inspect(raw))
        examples[name] = dict(summary=counts, controls=checks)
    return dict(source=audit83.SOURCE, summary=summary, controls=controls_total,
                excluded=excluded, version=version, synthetic=examples)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--audit', action='store_true', help='use the frozen H-083 development directory')
    cli.add_argument('path', type=Path)
    args = cli.parse_args()
    report = audit(args.path) if args.audit else inspect(args.path.read_bytes())
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
