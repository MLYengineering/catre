"""Locate a missing synchronized-bit transition using the original links and a saved delta."""
import argparse
from collections import Counter
import json
from pathlib import Path

from catre.synchro import SYNCED, INPUT, OUTPUT
from tools import complete169, pending149

ROOT = Path(__file__).resolve().parents[1]
Part = pending149.Part


def edges(part):
    """Only explicit links. Never infer a dependency from a numeric ID collision."""
    result = {}
    for i, fields in part.state.fields.items():
        for f in fields:
            if (f.empty or f.type not in pending149.REFERENCES or not f.marker & SYNCED
                    or not f.marker & (INPUT | OUTPUT)):
                continue
            key = i, f.name
            if key in result:
                raise ValueError('duplicate field')
            result[key] = (f, complete169.by_links(part, i, f))
    return result


def boundary(graph, drivers, flags, opened):
    """One step from the observed changes. No iterative writer plan."""
    changed = set(drivers) | flags
    for key in opened:
        f, targets = graph[key]
        if f.marker & OUTPUT:
            changed.update(targets)
    missing = {}
    for (i, name), (f, targets) in graph.items():
        if (i, name) in opened:
            continue
        if f.marker & INPUT and changed & targets:
            missing[f.offset] = 'input'
        elif f.marker & OUTPUT and i in flags:
            missing[f.offset] = 'output'
    return missing


def snapshot(before, after):
    a, b = Part(before), Part(after)
    if a.pending or len(before) != len(after) or a.spec_at != b.spec_at or a.words != b.words:
        raise ValueError('need aligned original and fixed-width change')
    delta = pending149.observe(before, after)
    drivers = delta['content']
    if (delta['other'] or not drivers or any(a.rows[i].kind not in pending149.SCALARS
            or a.value(i) == b.value(i) for i in drivers)):
        raise ValueError('need a changed scalar and ordinary marker transitions')
    if any((r.offset, r.end, r.data) != (b.rows[i].offset, b.rows[i].end, b.rows[i].data)
           for i, r in a.rows.items()):
        raise ValueError('row layout or links changed')
    graph = edges(a)
    if not delta['markers'] <= graph.keys():
        raise ValueError('unsupported marker')
    return graph, drivers, delta['flags'], delta['markers']


def locate(before, after):
    return boundary(*snapshot(before, after))


def controls():
    raw = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
    a6, a7 = [(ROOT/'examples/ablate'/name).read_bytes() for name in
              ('A6_pending.CATPart', 'A7_number_only.CATPart')]
    base = Part(raw).spec_at
    graph, drivers, flags, opened = snapshot(raw, a6)
    count = Counter()
    hidden = []
    for key in sorted(opened):
        f, _ = graph[key]
        changed = bytearray(a6)
        changed[base+f.offset] |= SYNCED
        made = bytes(changed)
        found = locate(raw, made)
        count['single_restorations'] += 1
        count['located_exactly'] += set(found) == {f.offset}
        if complete169.left(complete169.gaps(Part(made), complete169.by_links)) == (0, 0):
            hidden.append(base+f.offset)
    # Exhaust submasks as sets, holding the observed header flags fixed.
    keys = sorted(opened)
    if len(keys) > 18:
        raise ValueError('control too large')
    for mask in range(1 << len(keys)):
        retained = {k for n, k in enumerate(keys) if mask & (1 << n)}
        missing = boundary(graph, drivers, flags, retained)
        count['subsets'] += 1
        count['no_boundary'] += not missing
        count['proper_subset_detected'] += bool(missing) and retained != opened
    return dict(hypothesis='H-211', catia_tested=False, counts=count,
                hidden_from_single_state=sorted(hidden), held_flags=len(flags),
                a6_missing_file_bytes=sorted(base+p for p in locate(raw, a6)),
                a7_missing_file_bytes=sorted(base+p for p in locate(raw, a7)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', nargs='?', type=Path)
    parser.add_argument('edited', nargs='?', type=Path)
    args = parser.parse_args()
    if bool(args.original) != bool(args.edited):
        parser.error('supply both parts or neither')
    if args.original:
        out = dict(logical_CATPrtCont=locate(args.original.read_bytes(), args.edited.read_bytes()))
    else:
        out = controls()
    print(json.dumps(out, indent=2, sort_keys=True))
