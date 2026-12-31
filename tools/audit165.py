"""Replay exactly the public H-156 cohort. Only aggregate counts leave this process."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import struct
import zlib

from tools import editor156
from tools.crosscheck165 import Source
from tools.reach154 import LIMIT, release

ERRORS = (ValueError, KeyError, IndexError, TypeError, OverflowError, RecursionError, struct.error)


def original(folder, digest):
    """Only H-098 digest names, with optional local gzip storage."""
    plain = folder / (digest + '.CATPart')
    if plain.exists():
        with plain.open('rb') as f:
            raw = f.read(LIMIT+1)
    else:
        with gzip.open(folder / (digest + '.gz'), 'rb') as f:
            raw = f.read(LIMIT+1)
    if len(raw) > LIMIT or sha256(raw).hexdigest() != digest:
        raise ValueError('input size or digest')
    return raw


def requests(raw):
    """Use H-156's selection and values, never its predicted bytes."""
    for p in editor156.pick(editor156.parameters(raw), 3):
        yield p['serial'], editor156.new_value(p['value']), p['by_identifier']


def replay(raw, selected):
    source = Source(raw)
    group = release(source.spec)
    counts = Counter(parts=1, selected=len(selected))
    rows = []
    for serial, value, reported in selected:
        try:
            made = editor156.edit(raw, serial, value)
        except ERRORS:
            counts['writer_refused'] += 1
            continue
        try:
            result = source.check(made, serial, value)
        except ERRORS:
            counts['unconfirmed'] += 1
            continue
        rows.append(result)
        counts.update(result)
        counts['reported_indirect'] += int(reported)
        counts['verified'] += 1
    if rows and len(rows) == len(selected):
        counts['complete'] = 1
        counts['all_need_indirect'] = int(all(r['indirect_needed'] for r in rows))
        counts['all_need_fallback'] = int(not any(r['explicit_links_suffice'] for r in rows))
        counts['none_reach_root_without_fallback'] = int(not any(r['explicit_root'] for r in rows))
        counts['all_reported_indirect'] = int(all(p[2] for p in selected))
        counts['reported_and_needed_by_all'] = counts['all_reported_indirect'] * counts['all_need_indirect']
    return group, counts


def survey(folder, cohort):
    wanted = cohort['sha256_of_the_originals_with_a_verified_edit']
    if not wanted or len(wanted) != len(set(wanted)):
        raise ValueError('empty or repeated digest')
    total, releases = Counter(), defaultdict(Counter)
    for digest in wanted:
        try:
            raw = original(folder, digest)
        except FileNotFoundError:
            total['missing'] += 1
            continue
        except (OSError, EOFError, ValueError, zlib.error):
            total['invalid'] += 1
            continue
        try:
            group, counts = replay(raw, list(requests(raw)))
        except ERRORS:
            total['unreadable'] += 1
            continue
        total.update(counts)
        releases[group].update(counts)
    expected = {k: v['verified_parts'] for k, v in cohort['by_release'].items() if v.get('verified_parts')}
    ok = (total['complete'] == len(wanted) == cohort['parts_with_a_verified_edit']
          and total['verified'] == cohort['edits_verified']
          and {k: v['complete'] for k, v in releases.items()} == expected)
    return dict(hypothesis='H-165', status='candidate' if ok else 'incomplete', catia_tested=False,
                matches_cohort=ok, requested=len(wanted), edits_expected=cohort['edits_verified'],
                totals=dict(total), by_release={k: dict(v) for k, v in sorted(releases.items())})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='local digest-named development parts from tools.profile98')
    args = parser.parse_args()
    cohort = json.loads(editor156.RECORD.read_text(encoding='ascii'))['survey']
    result = survey(args.folder, cohort)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['matches_cohort'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
