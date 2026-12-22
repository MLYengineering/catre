"""Rebuild three R21 version-pair payloads. Save order and clocks are separate inputs."""
import argparse
from collections import Counter
from dataclasses import dataclass, replace
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from catre.body_modes import modes
from catre.cgm_check import counted, objects, payload
from catre.check_document import read_regions
from catre.lineage import confirmed
from catre.scope import allocations, count, need, read_graph
from tools import revisions85, shape88
from tools.audit83 import inputs
from tools.audit84 import vectors
from tools.mixed55 import Experiment, UNSUPPORTED
from tools.renewal87 import PAIRS


@dataclass(frozen=True)
class Layout:
    """Permutation indices within changed records only, then stamps in allocation order."""
    scope_order: tuple[int, ...]
    cell_order: tuple[int, ...]
    stamps: tuple[tuple[int, int], ...]


def _first(scopes, cells):
    return max(max(scopes), max(cells)) + len(cells) + 1


def _tag(cell):
    tail = cell.details
    need(len(tail) >= 9 and tail[-9:-5] == b'\1\0\4\0' and tail[-1] == 0,
         'unsupported cell target')
    return count(tail, len(tail)-5)


def _faces(book, body):
    """Take all branches, including the final Pocket with two disconnected cutters."""
    tags = [body]
    for kind in (91, 101, 96, 97):
        tags = [n for tag in tags for n in counted(tag, payload(book, tag, kind))[0]]
    need(tags and all(book.get(t, (None,))[0] == 95 for t in tags), 'empty or invalid shell')
    return tags


def _node_lists(cgm, scopes, cells, features, ids, tags):
    book = objects(cgm)
    by_tag = {_tag(c): i for i, c in cells.items()}
    need(len(by_tag) == len(cells) and all(book.get(t, (None,))[0] in (93, 94, 95)
                                         for t in by_tag), 'unknown or duplicate cell tag')
    result = {}
    for s in scopes.values():
        payload(book, s.body, 91)
        if s.feature in features:
            faces = set(_faces(book, s.body))
            need(faces <= by_tag.keys() and tuple(by_tag[t] for t in sorted(faces, reverse=True))
                 == s.nodes, 'shell face order')
            result[s.feature] = tuple(ids[by_tag[t]] for t in sorted(faces, key=tags.get, reverse=True))
    return result


def _owned(scope, cells):
    return [i for i in scope.nodes if cells[i].owner == scope.serial]


def _adjacent(scope, owned):
    return owned == list(range(scope.serial+1, scope.serial+1+len(owned)))


def _serial_map(scopes, cells, features):
    """Issue a scope then its freshly owned cells. References may reuse older cells."""
    by_feature = {s.feature: s for s in scopes.values()}
    need(len(scopes) == len(by_feature) and set(features) <= by_feature.keys(),
         'missing or duplicate scope')
    changed = []
    for feature in features:
        s = by_feature[feature]
        owned = _owned(s, cells)
        need(_adjacent(s, owned), 'ambiguous cell order')
        changed.extend((s.serial, *owned))
    first = _first(scopes, cells)
    ids = {i: i for i in (*scopes, *cells)}
    ids.update({key: first+n for n, key in enumerate(changed)})
    return ids


def _serialize(root, scopes, cells, tail):
    """The graph's first two counted tables. Offsets and record lengths are derived."""
    def nums(values):
        return pack(f'<{len(values)}I', *values)

    def record(kind, key, body):
        return pack('<HII', kind, key, len(body)) + body

    out = bytearray(pack('<HBII', 13, 1, root, len(scopes)))
    for s in scopes:
        body = pack('<BIIHIBI', s.marker, *s.stamp, 4, s.feature, s.flag, len(s.nodes))
        body += nums(s.nodes) + pack('<HHHIH', 0, 1, 4, s.body, len(s.inputs))
        out += record(2, s.serial, body + nums(s.inputs) + s.extra)
    out += pack('<I', len(cells))
    for c in cells:
        body = pack('<IH', c.owner, len(c.parents)) + nums(c.parents) + c.details
        out += record(3, c.serial, body)
    return bytes(out) + tail


def _roster(scopes, result):
    visible = [s for s in scopes if s.flag]
    need([s.feature for s in visible] == [9, 11, 13, result], 'visible history')
    body = visible[-1].body
    return pack('<11I', len(visible), *(s.body for s in visible), 0, 0, 1, body, 1, body)


def _modes(data, before, after):
    """Reproject the object vector from the roots and parallel serials."""
    groups = vectors(data)

    def project(ids):
        keys = groups['roots'] + groups['serials']
        need(all(i == -1 or i in ids for i in keys), 'unknown mode serial')
        return [ids[i] if i != -1 else -1 for i in keys]

    need(groups['objects'] == project(before), 'source mode IDs')
    groups['objects'] = project(after)
    out = bytearray()
    for name, values in groups.items():
        if name == 'sketches':
            out += pack('<I', 7)
        out += pack(f'<I{len(values)}i', len(values), *values)
    return bytes(out)


def _reorder(rows, indices, first):
    """Only renewed slots can move, all unchanged rows stay in place."""
    changed = [r for r in rows if r.serial >= first]
    need(sorted(indices) == list(range(len(changed))), 'invalid slot permutation')
    replacements = iter(changed[i] for i in indices)
    return [next(replacements) if r.serial >= first else r for r in rows]


def predict(source: bytes, *, layout=None, epoch=None) -> dict[int, bytes]:
    """The declared edit is Pad 25 to 31 mm, add the H-085 string and update.

    With no save inputs, retain the source record order and timestamps. An
    optional Unix epoch supplies only whole seconds on newly allocated scopes.
    """
    regions = read_regions(source)
    e = Experiment(source)
    revised = revisions85.predict(e, False)[0]
    features = [i for step in e.chain for i in (step.operation, step.result)]
    root = e.chain[-1].result
    original = regions[23].payload
    scopes, cells, end = read_graph(original)
    final = count(original, 3)
    need(final in scopes and scopes[final].feature == root, 'history root')
    need(_serialize(final, scopes.values(), cells.values(), original[end:]) == original,
         'history round trip')
    need(_roster(scopes.values(), root) == regions[26].payload, 'source visible bodies')
    need(modes(e.s) == regions[30].payload, 'source mode vectors')
    ids = _serial_map(scopes, cells, features)
    tags = shape88.renew(source)
    nodes = _node_lists(regions[20].payload, scopes, cells, features, ids, tags)
    stamps = {}
    if layout is not None:
        need(len(layout.stamps) == len(features) and
             all(0 <= t <= 0xffffffff and 0 <= tick < 1_000_000 and tick % 1000 == 0
                 and (epoch is None or t == epoch) for t, tick in layout.stamps)
             and tuple(sorted(layout.stamps)) == layout.stamps, 'invalid save timestamps')
        stamps = dict(zip(features, layout.stamps, strict=True))
    elif epoch is not None:
        need(0 <= epoch <= 0xffffffff, 'epoch')
        stamps = {s.feature: (epoch, s.stamp[1]) for s in scopes.values() if s.feature in features}

    def remap(keys):
        return tuple(ids[i] for i in keys)

    new_scopes, new_cells = [], []
    for s in scopes.values():
        need((tags[s.body] != s.body) == (s.feature in features), 'body renewal')
        new_scopes.append(replace(s, serial=ids[s.serial], stamp=stamps.get(s.feature, s.stamp),
                                  nodes=nodes.get(s.feature, remap(s.nodes)),
                                  body=tags[s.body], inputs=remap(s.inputs)))
    for c in cells.values():
        tag = _tag(c)
        need((tags[tag] != tag) == (ids[c.serial] != c.serial), 'cell renewal')
        details = c.details[:-5] + pack('<IB', tags[tag], 0)
        new_cells.append(replace(c, serial=ids[c.serial], owner=ids[c.owner],
                                 parents=remap(c.parents), details=details))
    if layout is not None:
        first = _first(scopes, cells)
        new_scopes = _reorder(new_scopes, layout.scope_order, first)
        new_cells = _reorder(new_cells, layout.cell_order, first)

    history = _serialize(ids[final], new_scopes, new_cells, original[end:])
    need(confirmed(e.s, history) == e.chain, 'rewritten feature history')
    return {23: history, 26: _roster(new_scopes, root),
            30: _modes(regions[30].payload, revisions85.headers(e), revised)}


def measured_layout(source: bytes, target: bytes) -> Layout:
    """Extract order and clocks only. Reject any other unexplained graph difference."""
    source_scopes, source_cells, _ = read_graph(read_regions(source)[23].payload)
    first = _first(source_scopes, source_cells)
    predicted = predict(source)[23]
    observed = read_regions(target)[23].payload
    old_s, old_c, _ = read_graph(predicted)
    new_s, new_c, _ = read_graph(observed)

    def order(before, after):
        need(before.keys() == after.keys(), 'different history serials')
        changed = [k for k in before if k >= first]
        return tuple(changed.index(k) for k in after if k >= first)

    layout = Layout(order(old_s, new_s), order(old_c, new_c),
                    tuple(new_s[i].stamp for i in sorted(new_s) if i >= first))
    need(predict(source, layout=layout)[23] == observed, 'unexplained history difference')
    return layout


def project_order(source: bytes, *, renumber=True) -> bytes:
    """In-memory K5 control. Return the history payload alone, preserving all face sets."""
    regions = read_regions(source)
    raw = regions[23].payload
    scopes, cells, end = read_graph(raw)
    book = objects(regions[20].payload)
    spec = regions[16].payload
    steps = confirmed(spec, raw)
    need([s.kind for s in steps] == ['Pad', 'Pocket'], 'expected K5 chain')
    features = {k for s in steps for k in (s.operation, s.result)}
    need(len(scopes) == len({s.feature for s in scopes.values()}) and
         features <= {s.feature for s in scopes.values()}, 'ambiguous K5 history')
    ids = {i: i for i in cells}
    ordered = {}
    for s in scopes.values():
        if s.feature not in features:
            continue
        by_tag = {_tag(cells[i]): i for i in s.nodes}
        faces = set(_faces(book, s.body))
        need(faces == by_tag.keys() and len(faces) == len(s.nodes), 'wrong face set')
        ordered[s.serial] = [by_tag[t] for t in sorted(faces, reverse=True)]
        if renumber:
            owned = [i for i in ordered[s.serial] if cells[i].owner == s.serial]
            ids.update(zip(owned, sorted(owned), strict=True))

    def remap(keys):
        return tuple(ids[i] for i in keys)

    changed = [replace(s, nodes=remap(ordered.get(k, s.nodes))) for k, s in scopes.items()]
    updated = {ids[i]: replace(c, serial=ids[i], parents=remap(c.parents)) for i, c in cells.items()}
    out = _serialize(count(raw, 3), changed, [updated[i] for i in cells], raw[end:])
    need(len(out) == len(raw) and confirmed(spec, out) == steps, 'K5 lineage change')
    return out


def controls():
    result = {}
    native = Path(__file__).resolve().parents[1]/'examples/native'
    for name in ('K5_7', 'K5_9', 'K5_11'):
        raw = (native/(name+'.CATPart')).read_bytes()
        r = read_regions(raw)
        book = objects(r[20].payload)
        g = r[23].payload
        scopes, cells, _ = read_graph(g)
        features = [i for s in confirmed(r[16].payload, g) for i in (s.operation, s.result)]
        differences = []
        for s in scopes.values():
            if s.feature not in features:
                continue
            observed = [_tag(cells[i]) for i in s.nodes]
            expected = sorted(set(_faces(book, s.body)), reverse=True)
            if observed != expected:
                differences.append(dict(feature=s.feature, nodes=[s.offset+30, s.offset+30+4*len(s.nodes)],
                                        stored=observed, distinct_descending=expected))
        reports = {}
        for renumber, label in ((False, 'order_only'), (True, 'renumber_owned')):
            changed = project_order(raw, renumber=renumber)
            sc, cl, _ = read_graph(changed)
            checked = [s for s in sc.values() if s.feature in features]
            reports[label] = dict(changed_bytes=sum(a != b for a, b in zip(g, changed, strict=True)),
                                  order_agrees=sum([_tag(cl[i]) for i in s.nodes] ==
                                                   sorted(set(_faces(book, s.body)), reverse=True)
                                                   for s in checked),
                                  ownership_agrees=sum(_adjacent(s, _owned(s, cl)) for s in checked))
        result[name] = dict(scopes=len(features), differences=differences, **reports)
    return result


def _slot_evidence(before, after):
    """Disprove collision-free sorting by any (a * serial + b) modulo m.

    Varying b rotates the order. The circular ranking changes only where
    (a/m) times a pairwise serial difference is an integer. Those exact
    fractions are ties, so a midpoint per open interval suffices.
    """
    keys = [k for k in after if k not in before]
    spans = {j-i for i in keys for j in keys if i < j}
    boundaries = sorted({Fraction(p, q) for q in spans for p in range(q+1)})
    matches = 0
    for lo, hi in zip(boundaries, boundaries[1:]):
        rate = (lo + hi) / 2
        ranks = [((k-keys[0])*rate.numerator) % rate.denominator for k in keys]
        matches += ranks == sorted(ranks)
    return dict(renewed=len(keys), slots_moved=sum(a != b for a, b in zip(keys, sorted(keys))),
                affine_intervals=len(boundaries)-1, affine_matches=matches)


def cohort(folder):
    """Check all eligible operation and Solid node lists in the frozen H-083 selection."""
    groups = {'pairs': Counter(), 'other': Counter()}
    paired = {h for pair in PAIRS.values() for h in pair}
    for digest, _, raw in inputs(folder):
        group = groups['pairs' if digest in paired else 'other']
        group['files'] += 1
        try:
            r = read_regions(raw)
            steps = confirmed(r[16].payload, r[23].payload)
            scopes, cells, _ = read_graph(r[23].payload)
            book = objects(r[20].payload)
        except UNSUPPORTED:
            group['unsupported_files'] += 1
            continue
        group['confirmed_files'] += 1
        for step in steps:
            for feature in (step.operation, step.result):
                selected = [s for s in scopes.values() if s.feature == feature]
                if len(selected) != 1:
                    group['missing_or_ambiguous'] += 1
                    continue
                scope, = selected
                tags = _faces(book, scope.body)
                actual = [_tag(cells[i]) for i in scope.nodes]
                owned = _owned(scope, cells)
                if owned:
                    group['owns_cells'] += 1
                    group['owned_adjacent'] += _adjacent(scope, owned)
                if len(owned) > 1:
                    group['multiple_owned'] += 1
                    group['owned_ascending'] += owned == sorted(owned)
                group['lists'] += 1
                group['raw_descending_match'] += actual == sorted(tags, reverse=True)
                group['distinct_descending_match'] += actual == sorted(set(tags), reverse=True)
    return {name: dict(values) for name, values in groups.items()}


def audit(folder):
    def load(digest):
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest() == digest, 'development digest')
        return raw

    source = load(PAIRS['version'][0])
    rebuilt = predict(source)
    target = load(PAIRS['version'][1])
    expected = read_regions(target)
    layout = measured_layout(source, target)
    replayed = predict(source, layout=layout)
    report = {}
    for key, raw in rebuilt.items():
        observed = expected[key].payload
        diffs = [i for i, (a, b) in enumerate(zip(raw, observed, strict=True)) if a != b]
        report[str(key)] = dict(payload=[0, len(raw)], first_difference=diffs[0] if diffs else None,
                                different_bytes=len(diffs), with_save_layout=replayed[key] == observed)
    scopes, cells, end = read_graph(rebuilt[23])
    native, nodes, _ = read_graph(expected[23].payload)
    before, initial, _ = read_graph(read_regions(source)[23].payload)
    first = _first(before, initial)
    epoch, = {s[0] for s in layout.stamps}
    need(modes(expected[16].payload) == rebuilt[30], 'target mode disagreement')
    need(confirmed(expected[16].payload, rebuilt[23]) == Experiment(target).chain,
         'target history disagreement')
    cgm = expected[20].payload
    footer = list(allocations(cgm))[-1].end
    head = next(iter(cells.values())).offset
    report['history'] = dict(scopes=[11, head-4], cells=[head, end], retained_tail=[end, len(rebuilt[23])],
                             predicted_first=first, observed_first=min(native.keys()-before.keys()),
                             scope_slots=_slot_evidence(before, native),
                             cell_slots=_slot_evidence(initial, nodes),
                             scope_matches_except_time_and_offset=sum(
                                 replace(s, stamp=native[k].stamp, offset=native[k].offset) == native[k]
                                 for k, s in scopes.items()),
                             cell_matches_except_offset=sum(
                                 replace(c, offset=nodes[k].offset) == nodes[k] for k, c in cells.items()),
                             seconds_match_cgm=epoch == count(cgm, footer+4),
                             distinct_ticks=len(set(layout.stamps)))
    a, b = [read_graph(read_regions(load(h))[23].payload) for h in PAIRS['business']]
    report['business'] = dict(predicted_first=_first(*a[:2]), observed_first=min(b[0].keys()-a[0].keys()),
                              observed_cell=min(b[1].keys()-a[1].keys()))
    a, b = [read_regions(load(h)) for h in PAIRS['plate']]
    report['plate_unchanged'] = [i for i in rebuilt if a[i].payload == b[i].payload]
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local development files named by SHA-256')
    args = cli.parse_args()
    print(json.dumps(dict(pairs=PAIRS, streams=audit(args.directory), order=cohort(args.directory),
                          controls=controls()), indent=1))
