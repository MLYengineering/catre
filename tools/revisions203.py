"""H-203. Compare aligned 7C07 and 7C0A bodies on consecutive dev saves."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import re
import struct

from catre import synchro
from catre.graph import compact_at
from tools import pending149, profile98, scalar165
from tools.reach154 import release


def original(folder, digest):
    with (folder / (digest+'.CATPart')).open('rb') as stream:
        raw = stream.read(40_000_001)
    if len(raw) > 40_000_000 or sha256(raw).hexdigest() != digest:
        raise ValueError('input size or digest')
    return raw


def selection(folder, corpus, revisions):
    """Select by repo and digest. An inaccessible save still interrupts a run."""
    with corpus.open(encoding='utf8', newline='') as stream:
        allowed = {(r['repo'], r['sha256']) for r in csv.DictReader(stream)
                   if r['split'] == 'dev' and r['kind'] == 'part' and r['magic_ok'] == 'yes'
                   and re.fullmatch('[a-f0-9]{64}', r['sha256'])}
    local = {h for _, h in allowed if (folder / (h+'.CATPart')).is_file()}
    groups = defaultdict(list)
    tally = Counter(local=len(local))
    with revisions.open(encoding='utf8', newline='') as stream:
        for r in csv.DictReader(stream):
            key = r['repo'], r['blob_sha256']
            ok = r['split'] == 'dev' and key in allowed
            tally['eligible'] += ok
            tally['available'] += ok and key[1] in local
            groups[r['repo'], r['path']].append((r['commit_date'], key[1] if ok else ''))
    pairs, excluded = [], set()
    for group in groups.values():
        hits = 0
        dates = [d for d, _ in group]
        if len(set(dates)) != len(dates):
            continue
        try:
            for d in dates:
                datetime.strptime(d, '%Y-%m-%dT%H:%M:%SZ')
        except ValueError:
            continue
        for (_, a), (_, b) in pairwise(sorted(group)):
            if a and b and a != b:
                tally['eligible_transitions'] += 1
                if a in local and b in local:
                    pairs.append((a, b))
                    hits += 1
        if hits:
            excluded.update(h for _, h in group)
            tally['paths'] += 1
    tally['pairs'] = len(pairs)
    return tally, pairs, local - excluded


def stamps(spec, rows, words):
    """Return one value location and one independently parsed clock per stamped row."""
    out = {}
    for i, row in rows.items():
        if not synchro.ordinary(spec, row) or row.kind == 'CATCatalogManager':
            continue
        for field in synchro.fields(spec, row, words):
            if field.name != 'ShowNoShowStamp':
                continue
            at = field.offset + 4
            _, start, stop = synchro.parts(spec, row)
            if (i in out or at+5 > stop or spec[at-5:at] != b'\xe8\xc0\x1c\x37\x80'
                    or spec[at+4] != 0xfe):
                raise ValueError('ambiguous stamp')
            header = scalar165._header(spec, row)
            out[i] = (at-start, int.from_bytes(spec[at:at+4], 'little'),
                      compact_at(header['clock'], 0)[0])
    return out


def only_stamp(left, right, before, after):
    """Test the 4-byte span alone. A header clock is not a substitute for this field."""
    if not before or not after or before[0] != after[0]:
        return False
    k = before[0]
    return (left[:k] == right[:k] and left[k+4:] == right[k+4:]
            and left[k:k+4] != right[k:k+4])


def compare(a, b):
    """Return counters only. A matching serial is a candidate correspondence."""
    ra, rb = release(a.spec), release(b.spec)
    if ra == 'unknown' or ra != rb:
        raise ValueError('unmatched release')
    for p in (a, b):
        if scalar165.identifiers(p.spec, p.rows, p.words) != p.ids:
            raise ValueError('identifier disagreement')
    sa, sb = [stamps(p.spec, p.rows, p.words) for p in (a, b)]
    out = Counter(pairs=1, added=len(b.rows.keys()-a.rows.keys()),
                  removed=len(a.rows.keys()-b.rows.keys()))
    for fields in (sa, sb):
        out['stamps'] += len(fields)
        out['equal_clock'] += sum(v == t for _, v, t in fields.values())
    for i in a.rows.keys() & b.rows.keys():
        r, s = a.rows[i], b.rows[i]
        out['common'] += 1
        if (r.kind, r.role) != (s.kind, s.role):
            out['different_kind_or_role'] += 1
            continue
        if i not in a.ids or i not in b.ids:
            out['without_id'] += 1
            continue
        _, u, v = synchro.parts(a.spec, r)
        _, x, y = synchro.parts(b.spec, s)
        left, right = a.spec[u:v], b.spec[x:y]
        prefix = 'same_' if a.ids[i] == b.ids[i] else 'new_'
        out[prefix+'id'] += 1
        if a.ids[i] == b.ids[i] == 0:
            out['same_zero_id'] += 1
            out['zero_both_exact'] += left == right and r.data == s.data
            out['zero_value_changed'] += left != right
            out['zero_link_changed'] += r.data != s.data
        out[prefix+'value_changed'] += left != right
        out[prefix+'link_changed'] += r.data != s.data
        out[prefix+'both_exact'] += left == right and r.data == s.data
        out[prefix+'only_stamp_in_value'] += only_stamp(left, right, sa.get(i), sb.get(i))
        out[prefix+'value_moved'] += u != x
        out[prefix+'link_moved'] += r.link_end-1-len(r.data) != s.link_end-1-len(s.data)
        out[prefix+'tail_changed'] += a.spec[v:r.end] != b.spec[y:s.end]
    key = ra + ('_same_dictionary' if a.words == b.words else '_different_dictionary')
    return key, out


def survey(folder, corpus, revisions):
    tally, pairs, rest = selection(folder, corpus, revisions)
    paired, control = defaultdict(Counter), defaultdict(Counter)
    for pair in pairs:
        key, counts = compare(*(pending149.Part(original(folder, h)) for h in pair))
        paired[key].update(counts)
    for digest in sorted(rest):
        raw = original(folder, digest)
        try:
            spec, = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATPrtCont']
            rows, words = pending149.objects(spec)
            fields = stamps(spec, rows, words)
        except (ValueError, KeyError, IndexError, struct.error):
            tally['other_unreadable'] += 1
            continue
        group = control[release(spec)]
        group['parts'] += 1
        group['with_stamp'] += bool(fields)
        for _, v, t in fields.values():
            group['stamps'] += 1
            group['equal_clock'] += v == t
            group['below_clock'] += v < t
            group['above_clock'] += v > t
    return dict(selection=tally, pairs=paired, other_saves=control,
                other_digest_set=sha256('\n'.join(sorted(rest)).encode()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('folder', 'corpus', 'revisions'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--additional', type=Path)
    args = parser.parse_args()
    report = dict(hypothesis='H-203', catia_tested=False,
                  initial=survey(args.folder, args.corpus, args.revisions))
    if args.additional:
        if ({p.name for p in args.folder.glob('*.CATPart')} &
                {p.name for p in args.additional.glob('*.CATPart')}):
            parser.error('overlapping cohorts')
        report['additional'] = survey(args.additional, args.corpus, args.revisions)
    print(json.dumps(report, indent=2, sort_keys=True))
