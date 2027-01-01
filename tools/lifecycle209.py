"""H-209. Compare the ID, both post-ID numbers, visibility stamp and object tail."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from itertools import pairwise
import json
from pathlib import Path
import struct

from catre import synchro
from catre.graph import compact_at
from tools import dev209, pending149, rows187, scalar165
from tools.reach154 import release


def adjacent(manifest, revisions, known):
    """H-203 adjacency. Missing entries block both neighbors on the same path."""
    with manifest.open(encoding='utf8', newline='') as stream:
        allowed = {(r['repo'], r['sha256']) for r in csv.DictReader(stream)
                   if r['split'] == 'dev' and r['kind'] == 'part' and r['magic_ok'] == 'yes'}
    paths = defaultdict(list)
    with revisions.open(encoding='utf8', newline='') as stream:
        for r in csv.DictReader(stream):
            h = r['blob_sha256']
            ok = r['split'] == 'dev' and (r['repo'], h) in allowed and h in known
            paths[r['repo'], r['path']].append((r['commit_date'], h if ok else ''))
    for entries in paths.values():
        try:
            dates = {datetime.strptime(d, '%Y-%m-%dT%H:%M:%SZ') for d, _ in entries}
        except ValueError:
            continue
        if len(dates) != len(entries):
            continue
        for (_, a), (_, b) in pairwise(sorted(entries)):
            if a and b and a != b:
                yield a, b


def numbers(data, row):
    m = scalar165._header(data, row)
    return tuple(compact_at(data, p)[0] for p in (m.start('ident'), m.start('clock'), m.end('clock')))


def stamp(data, row, words):
    found = None
    for f in synchro.fields(data, row, words):
        if f.name != 'ShowNoShowStamp':
            continue
        p = f.offset-1
        _, _, end = synchro.parts(data, row)
        if (found is not None or p+10 > end or data[p:p+5] != bytes.fromhex('e8c01c3780')
                or data[p+9] != 0xfe):
            raise ValueError('unsupported visibility field')
        found = struct.unpack_from('<I', data, p+5)[0]
    return found


def analyze(spec):
    rows, words = pending149.objects(spec)
    counts, clocks, stamps = Counter(), Counter(), []
    for r in rows.values():
        if not synchro.ordinary(spec, r) or r.kind == 'CATCatalogManager':
            continue
        s = stamp(spec, r, words)
        try:
            ident, x, y = numbers(spec, r)
        except (ValueError, KeyError, IndexError, struct.error):
            if s is not None:
                raise
            counts['unread_headers'] += 1
            continue
        clocks.update([x, y])
        counts['headers'] += 1
        counts['y_above_x'] += y > x
        if s is not None:
            stamps.append((s, x, y))
            counts['stamp_zero_id'] += ident == 0
    for s, x, y in stamps:
        counts['stamps'] += 1
        counts['above_x'] += s > x
        counts['below_y'] += s < y
        counts['equal_x'] += s == x
        if s < x:
            counts['lag'] += 1
            counts['lag_equal_y'] += s == y
            counts['lag_in_another_header'] += clocks[s] > int(y == s)
            counts['lag_no_header_match'] += clocks[s] == 0
    return counts


def observe(part, i):
    row = part.rows[i]
    ident, x, y = numbers(part.spec, row)
    if ident != part.ids[i]:
        raise ValueError('header ID mismatch')
    _, start, end = synchro.parts(part.spec, row)
    return (ident, x, y, part.spec[start:end], part.spec[end:row.end],
            stamp(part.spec, row, part.words))


def compare(a, b):
    ver = release(a.spec)
    if ver != release(b.spec):
        raise ValueError('different releases')
    counts = Counter(pairs=1)
    for part in (a, b):
        doc = rows187.Spec(part.spec)
        decoded = {}
        for index in range(len(doc.spans)):
            row = doc.row(index)[0]
            if 'ident' in row:
                decoded[row['serial']] = (row['ident'], row['second'], row['third'])
        for i in part.ids:
            if numbers(part.spec, part.rows[i]) != decoded.get(i):
                raise ValueError('H-187 post-ID disagreement')
            counts['headers_checked_187'] += 1
    for i in a.ids.keys() & b.ids.keys():
        r, s = a.rows[i], b.rows[i]
        if (r.kind, r.role) != (s.kind, s.role):
            counts['role_or_kind_change'] += 1
            continue
        ident, x, y, value, tail, stamp_a = observe(a, i)
        other, u, v, body, rest, stamp_b = observe(b, i)
        counts['rows'] += 1
        counts['zero_both'] += ident == other == 0
        counts['changed_id'] += ident != other
        counts['changed_x'] += x != u
        counts['changed_y'] += y != v
        counts['changed_tail'] += tail != rest
        changed_stamp = (tail != rest and len(tail) == len(rest) == 6
                         and tail[0] == rest[0] == 0x80)
        counts['six_byte_stamp_changed'] += changed_stamp
        counts['y_stamp_disagreement'] += (y != v) != changed_stamp
        counts['changed_value'] += value != body
        counts['x_only'] += x != u and y == v
        counts['same_id_changed_x'] += ident == other and x != u
        counts['same_id_same_value_changed_x'] += ident == other and value == body and x != u
        counts['changed_y_same_tail'] += y != v and tail == rest
        counts['same_y_changed_tail'] += y == v and tail != rest
        counts['x_predicts_tail'] += (x != u) == (tail != rest)
        counts['y_predicts_tail'] += (y != v) == (tail != rest)
        if stamp_a is not None and stamp_b is not None:
            counts['paired_stamps'] += 1
            counts['delta_x'] += stamp_b-stamp_a == u-x
            counts['delta_y'] += stamp_b-stamp_a == v-y
    return ver+('_same' if a.words == b.words else '_different'), counts


def survey(group, paired):
    totals = Counter()
    for h, path in group.items():
        raw = dev209.read(path)
        if h in paired:
            totals['paired_files'] += 1
            continue
        try:
            counts = analyze(dev209.stream(raw, 'CATPrtCont'))
        except (ValueError, IndexError, KeyError, struct.error):
            totals['unsupported'] += 1
            continue
        totals['read'] += 1
        totals.update(counts)
    return dict(digest_set=dev209.fingerprint(group), **totals)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('manifest', 'revisions', 'initial', 'additional'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    a, b = dev209.selection(args.manifest, args.initial, args.additional)
    all_files = a | b
    paired, table = set(), defaultdict(Counter)
    for pair in adjacent(args.manifest, args.revisions, all_files):
        key, counts = compare(*(pending149.Part(dev209.read(all_files[h])) for h in pair))
        table[key].update(counts)
        paired.update(pair)
    result = dict(hypothesis='H-209', catia_tested=False, transitions=table,
                  initial=survey(a, paired), additional=survey(b, paired))
    print(json.dumps(result, indent=2, sort_keys=True))
