"""Compare SDK links alone to H-165's full marker and stale-object sets."""
from collections import Counter
import json
from pathlib import Path

from catre import sdk
from tools import audit165, crosscheck165


def compare(raw, requests):
    counts = Counter(files=1)
    source = crosscheck165.Source(raw)
    try:
        g = sdk.decode(raw)
    except ValueError:
        return Counter(files=1, refused_files=1, unavailable=len(requests))
    counts['read_files'] = 1
    recovered = {n.serial for n in g.nodes if n.recovered}
    old_links = source.opaque | source.indirect
    flags_by_site = {v: i for i, v in source.flags.items()}
    for serial, _, _ in requests:
        expected = source.predict(serial)
        prior = source.predict(serial, omit=old_links)
        observed = g.impact(serial)
        markers = {r.offset for r in observed.fields}
        flags = {source.flags[i] for i in observed.objects}
        match = markers == expected.markers and flags == expected.flags
        counts['compared'] += 1
        counts['prior_exact'] += prior == expected
        counts['sdk_exact'] += match
        counts['gained'] += match and prior != expected
        counts['lost'] += not match and prior == expected
        counts['missing_markers'] += len(expected.markers - markers)
        counts['additional_markers'] += len(markers - expected.markers)
        counts['missing_flags'] += len(expected.flags - flags)
        counts['additional_flags'] += len(flags - expected.flags)
        counts['with_extra'] += bool(markers - expected.markers or flags - expected.flags)
        counts['with_missing'] += bool(expected.markers - markers or expected.flags - flags)
        counts['reaches_part'] += any(g.node(i).kind == 'MechanicalPart' for i in observed.objects)
        if not match:
            # A local witness for an extra chain. Look for an additional
            # input of a recovered record that points to a source already
            # present in both predictions, including the driver itself.
            common = {flags_by_site[site] for site in flags & expected.flags} | {serial}
            witness = [r for r in observed.fields if r.source in recovered and r.marker & 4
                       and r.offset not in expected.markers and common.intersection(r.targets)]
            counts['extra_via_recovered_input'] += bool(witness)
            counts['extra_via_recovered_list'] += any(r.resolution == 'list' for r in witness)
            counts['lost_with_extra'] += prior == expected and bool(markers - expected.markers)
            counts['missing_old_fallback'] += bool((expected.markers - markers) & old_links)
    counts['exact_files'] += counts['compared'] == counts['sdk_exact']
    return counts


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='local H-165 development inputs by digest')
    parser.add_argument('--selection', type=Path, help='local H-165 frozen [digest, requests] JSON lines')
    parser.add_argument('--cohort', type=Path, help=audit165.COHORT_HELP)
    args = parser.parse_args()
    digests = audit165.cohort_digests(args.cohort)
    counts = Counter()
    cached = None
    if args.selection:
        rows = [json.loads(line) for line in args.selection.read_text().splitlines()]
        cached = dict(rows)
        if len(cached) != len(rows) or set(cached) != set(digests):
            raise ValueError('unexpected selection')
    for digest in digests:
        raw = audit165.original(args.folder, digest)
        requests = cached[digest] if cached is not None else list(audit165.requests(raw))
        counts.update(compare(raw, requests))
    print(json.dumps(dict(counts), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
