"""H-154: for how many scalar parameters can the pending mark be planned and written?

For one part: every LENGTH and ANGLE whose header and value are found, whether the propagation of H-149
reaches the part from it, and, for a sample, whether the written mark passes its own check and is undone
exactly by setting the old bytes again. For a folder: the counts, by release and by reason of refusal.

It reads parts and writes none. It never starts CATIA.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import time

from tools import pending149
from tools.pending149 import Part, Refused, apply, plan

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h154.json'
RELEASE = re.compile(rb'V5R(\d+)SP(\d+)')
ROOTS = ('MechanicalPart',)
LIMIT = 24*1024*1024


def release(spec):
    found = RELEASE.search(spec[:256])
    return f'R{int(found[1])}' if found else 'unknown'


def reason(exc):
    """A refusal as a short class: the message without numbers."""
    text = str(exc) or type(exc).__name__
    return re.sub(r'\d+', 'N', text)[:60]


def survey_part(raw, sample=2):
    """Counts for one part. Never raises for a part it cannot read: the reason is the result."""
    try:
        part = Part(raw)
    except (Refused, ValueError, IndexError, KeyError, RecursionError, OverflowError) as exc:
        return dict(readable=False, reason=reason(exc))
    out = dict(readable=True, release=release(part.spec), objects=len(part.rows), opaque=len(part.state.opaque),
               scalars=0, unset=0, located=0, planned=0, reaches_part=0, written=0, tried=0, refusals=Counter())
    stale_already = part.pending
    out['pending_already'] = stale_already
    out['product_node'] = part.product_flag_at is not None
    for i, row in part.rows.items():
        if row.kind not in pending149.SCALARS:
            continue
        out['scalars'] += 1
        if part.unset(i):
            out['unset'] += 1
            continue
        try:
            part.header(i)
            value = part.value(i)
        except (Refused, ValueError, IndexError) as exc:
            out['refusals']['header: '+reason(exc)] += 1
            continue
        out['located'] += 1
        try:
            cleared, stale = plan(part, {i})
        except (Refused, ValueError, IndexError, KeyError, RecursionError) as exc:
            out['refusals']['plan: '+reason(exc)] += 1
            continue
        if not cleared:
            out['refusals']['nothing depends on it'] += 1
            continue
        out['planned'] += 1
        if not any(part.rows[j].kind in ROOTS for j in stale):
            out['refusals']['does not reach the part'] += 1
            continue
        out['reaches_part'] += 1
        if out['tried'] >= sample or stale_already or not out['product_node']:
            continue
        out['tried'] += 1
        try:
            made = apply(raw, {i: value+1.0 if abs(value) < 1e6 else value/2})
        except (Refused, ValueError, IndexError, KeyError) as exc:
            out['refusals']['write: '+reason(exc)] += 1
            continue
        out['written'] += 1
    out['refusals'] = dict(out['refusals'])
    return out


def survey(folder, sample=2, limit=None):
    folder = Path(folder)
    paths = sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() == '.catpart')
    if limit:
        paths = paths[:limit]
    total = Counter()
    by_release, unreadable, refusals = {}, Counter(), Counter()
    full = 0
    started = time.time()
    for path in paths:
        if path.stat().st_size > LIMIT:
            unreadable['larger than 24 MB'] += 1
            continue
        row = survey_part(path.read_bytes(), sample)
        total['parts'] += 1
        if not row['readable']:
            unreadable[row['reason']] += 1
            continue
        total['readable'] += 1
        group = by_release.setdefault(row['release'], Counter())
        group['parts'] += 1
        for key in ('scalars', 'unset', 'located', 'planned', 'reaches_part', 'tried', 'written', 'objects', 'opaque'):
            total[key] += row[key]
            group[key] += row[key]
        total['pending_already'] += row['pending_already']
        total['product_node'] += row['product_node']
        group['product_node'] += row['product_node']
        full += bool(row['located']) and row['reaches_part'] == row['scalars']-row['unset']
        refusals.update(row['refusals'])
    return dict(parts=len(paths), read=dict(total), parts_with_every_scalar_reaching=full,
                by_release={k: dict(v) for k, v in sorted(by_release.items())},
                unreadable=dict(unreadable.most_common(12)), refusals=dict(refusals.most_common(12)),
                seconds=round(time.time()-started, 1))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    cli.add_argument('--sample', type=int, default=2)
    cli.add_argument('--limit', type=int)
    args = cli.parse_args(argv)
    print(json.dumps(survey(args.folder, args.sample, args.limit), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
