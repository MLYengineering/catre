"""M4. Separate the H-154 survey from reversible edits on explicitly named inputs."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from struct import error as StructError

from catre.scope import need
from tools import pending149, reach154, transfer152


def baseline():
    """Scalar trials cannot establish how many distinct files were edited."""
    public = json.loads(reach154.RECORD.read_text(encoding='ascii'))['public_parts']
    excluded = public['unreadable']['larger than 24 MB']
    groups = public['by_release']
    for metric, field in [('readable', 'parts'), ('product_node_read', 'product_node'),
                          ('tried', 'tried'), ('written_and_self_checked', 'written')]:
        need(sum(row[field] for row in groups.values()) == public[metric], 'release totals')
    return dict(source='H-154', files=public['parts'], excluded_size=excluded,
                surveyed=public['parts']-excluded, objects_read=public['readable'],
                products_read=public['product_node_read'],
                scalar_trials=public['tried'], scalar_self_checks=public['written_and_self_checked'],
                distinct_reversible_inputs=None, native_edit_verified=False)


def _read(path, limit):
    need(path.is_file() and not path.is_symlink(), 'ordinary file required')
    with path.open('rb') as src:
        data = src.read(limit+1)
    need(0 < len(data) <= limit, 'size')
    return data


def trials(manifest):
    """Count each input digest once per stage. A refusal is counted per request."""
    requests = json.loads(_read(manifest, 1024*1024))
    need(isinstance(requests, list) and 1 <= len(requests) <= 1500, 'request list')
    inputs, failures = set(), Counter()
    groups = defaultdict(lambda: defaultdict(set))
    for request in requests:
        stage = 'input'
        try:
            name = request['file']
            need(Path(name).name == name and name.lower().endswith('.catpart'), 'sibling file')
            raw = _read(manifest.parent/name, transfer152.session2.LIMIT)
            digest = sha256(raw).digest()
            inputs.add(digest)

            stage = 'objects'
            part = pending149.Part(raw)
            seen = groups[reach154.release(part.spec)]
            seen['objects_read'].add(digest)
            stage = 'product'
            need(part.product_flag_at is not None, 'missing product node')
            seen['products_read'].add(digest)

            stage = 'driver'
            plan = transfer152.select(raw, request['access'])
            need(plan.target != part.value(plan.driver), 'identity')
            _, flags, _ = part.state.spread(plan.driver)
            need(any(part.rows[i].kind == 'MechanicalPart' for i in flags), 'unconnected')
            seen['driver_selected'].add(digest)
            stage = 'value'
            value = plan.trial(raw)
            stage = 'pending'
            marked = plan.trial(raw, pending=True)
            need(value != marked and pending149.Part(marked).pending, 'missing mark')
            seen['reversible'].add(digest)
        except (OSError, ValueError, TypeError, LookupError, OverflowError, RecursionError, StructError):
            failures[stage] += 1
    counts = {release: {key: len(rows[key]) for key in
                        ('objects_read', 'products_read', 'driver_selected', 'reversible')}
              for release, rows in groups.items()}
    return dict(source='local requests', requests=len(requests), distinct_inputs=len(inputs),
                refusals_by_stage=dict(failures), by_release=counts,
                distinct_reversible_inputs=sum(r['reversible'] for r in counts.values()),
                native_edit_verified=False)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--requests', type=Path, help='local JSON list of file and access objects')
    args = cli.parse_args(argv)
    try:
        report = trials(args.requests) if args.requests else baseline()
    except (OSError, ValueError, RecursionError):
        cli.exit(2, 'Cannot read the M4 input. No result.\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(bool(report.get('refusals_by_stage')))


if __name__ == '__main__':
    raise SystemExit(main())
