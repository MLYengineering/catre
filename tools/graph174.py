"""H-174. Offline, digest-checked survey of authorized development inputs only."""
import argparse
from collections import Counter, defaultdict
from gzip import open as gzopen
from hashlib import sha256
import json
from pathlib import Path
from struct import error as StructError

from catre import sdk, _framed_graph
from tools import audit165, profile98, verify_graph174

ERRORS = (ValueError, KeyError, IndexError, StructError, RecursionError, OverflowError)


def measure(raw):
    try:
        spec = sdk._specification(raw)
    except ValueError:
        return 'container', Counter(refused=1)
    framed = spec[:4] == b'OSMX'
    counts = Counter()
    try:
        graph = _framed_graph.decode(spec, audit=counts) if framed else sdk.decode_spec(spec)
    except ERRORS:
        code = spec[:4].decode('ascii') if spec[:4] in (b'SPEC', b'OSMN', b'OSMB', b'OSMX') else 'other'
        return code, Counter(refused=1)
    summary = graph.summary()
    counts.update({k: v for k, v in summary.items() if k not in ('dialect', 'version')})
    counts['read'] += 1
    counts['with_value'] += int(bool(summary['values']))
    counts['with_recovery'] += int(bool(summary['recovered']))
    counts['with_conflict'] += int(bool(summary['conflicts']))
    counts['with_opaque'] += int(bool(summary['opaque']))
    counts['with_recovered_active'] += int(counts['recovered_active_fields'] > 0)
    counts['with_owned_value'] += int(any(n.owner is not None for n in graph.dimensions(include_compact=True)))
    for ref in graph.references:
        if ref.resolution == 'unresolved':
            category = ('stored' if ref.stored_only else 'input' if ref.marker & 4 else
                        'output' if ref.marker & 8 else 'other')
            counts['unresolved_'+category] += 1
            if ref.field == 'ftype':
                counts['unresolved_type_descriptions'] += 1
    for kind in ('Pad', 'Pocket', 'Hole', 'PRTSketch', 'ConstraintDYS'):
        values = graph.dimensions(under=kind, include_compact=True)
        counts['parts_with_value_under_'+kind] += int(bool(values))
    if framed:
        try:
            counts.update(verify_graph174.check_spec(spec, graph))
        except ERRORS:
            counts['unverified_graphs'] += 1
    else:
        for node in graph.nodes:
            if node.scalar and node.kind is not None:
                counts['legacy_magnitude_checked'] += 1
                counts['legacy_magnitude_disagreed'] += node.kind != node.scalar.kind
    return graph.dialect, counts


def inputs(manifest, cohort_path=None):
    known = audit165.cohort_digests(cohort_path)
    ranks = {d: i for i, d in enumerate(sorted(known))}
    rows = profile98.manifest_rows(Path(manifest).read_text(encoding='utf-8'))
    if len(rows) != len({r['sha256'] for r in rows}):
        raise ValueError('duplicate digest')
    if not ranks.keys() <= {r['sha256'] for r in rows}:
        raise ValueError('cohort missing from development manifest')
    for row in sorted(rows, key=lambda x: x['sha256']):
        d = row['sha256']
        if len(d) != 64 or any(c not in '0123456789abcdef' for c in d):
            raise ValueError('invalid digest')
        if d in ranks:
            yield 'discovery' if ranks[d] < 60 else 'transfer', row
        elif row['bytes'] <= 250_000:
            yield 'additional', row


def survey(manifest, folders, cohort_path=None):
    result = {}
    groups, sources, successful = defaultdict(Counter), defaultdict(set), defaultdict(set)
    releases = defaultdict(Counter)
    for cohort, row in inputs(manifest, cohort_path):
        groups[cohort]['selected'] += 1
        sources[cohort].add(row['repo'])
        d = row['sha256']
        paths = (base/(d+suffix) for base in folders for suffix in ('.CATPart', '.gz'))
        path = next((p for p in paths if p.is_file()), None)
        if path is None:
            groups[cohort]['missing'] += 1
            continue
        with (gzopen if path.suffix == '.gz' else open)(path, 'rb') as f:
            raw = f.read(sdk.LIMIT+1)
        if len(raw) != row['bytes'] or len(raw) > sdk.LIMIT or sha256(raw).hexdigest() != d:
            groups[cohort]['rejected'] += 1
            continue
        dialect, row_counts = measure(raw)
        groups[cohort]['verified'] += 1
        releases[row['release']]['verified'] += 1
        releases[row['release']]['read'] += row_counts['read']
        if row_counts['read']:
            successful[cohort].add(row['repo'])
        for key in (cohort, 'all'):
            block = result.setdefault(key, {})
            block.setdefault(dialect, Counter()).update(row_counts)
    for name, count in groups.items():
        count.update(repositories=len(sources[name]), repositories_read=len(successful[name]))
    return dict(schema='catre.graph-survey/1', hypothesis='H-174', native_edit_verified=False,
                manifest_commit='231d15444908726dcb8db1e288e9b5adbe409f4b',
                development_only=True, population=groups, manifest_releases=releases,
                repositories_read=len(set().union(*successful.values())), results=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('folders', type=Path, nargs='+', help='local digest-named development files')
    parser.add_argument('--cohort', type=Path, help=audit165.COHORT_HELP)
    args = parser.parse_args()
    print(json.dumps(survey(args.manifest, args.folders, args.cohort), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
