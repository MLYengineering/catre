"""Test the H-102 synchronization model on native files. Read only."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from catre.check_document import read_regions
from catre.scope import need
from catre.synchro import State
from tools import renewal87, revisions85
from tools.audit83 import inputs
from tools.di54 import graph
from tools.mixed55 import Experiment, UNSUPPORTED

FTC07 = 'ee49a27b5f3ad414eb088d94375b1f324ec91124a31ffc361af6f50cbc2492a4'


def cohort(folder):
    """Header flag 0x04 against the inputs of every ordinary object."""
    total, bare, files, opaque = Counter(), Counter(), 0, Counter()
    for _, _, raw in inputs(folder):
        try:
            data = read_regions(raw)[16].payload
            rows, words, *_ = graph(data)
        except UNSUPPORTED:
            continue
        files += 1
        state = State(data, rows, words)
        for i in state.fields:
            role, stale = state.role(i), state.stale(i)
            total[role+('_flagged' if stale else '_clear')] += 1
            if role=='none' and stale:
                bare[rows[i].kind] += 1
        opaque.update(rows[i].kind for i in state.opaque)
    need(not total['synced_flagged'] and not total['open_clear'], 'flag rule')
    return dict(files=files, objects=dict(sorted(total.items())), flagged_without_input=dict(sorted(bare.items())),
                unread_links=dict(sorted(opaque.items())))


def independent(raw):
    """The R29 file from NIST has another producer and release. It has no Pad or Pocket."""
    from catpart.containers import parse_container_table
    from catre.scope import named_stream
    digest = sha256(raw).hexdigest()
    need(digest==FTC07, 'not the pinned FTC-07 file')
    entry, = [c for c in parse_container_table(raw) if c.name=='CATPrtCont']
    data, _ = named_stream(raw, bytes.fromhex(entry.guid))
    rows, words, *_ = graph(data)
    state = State(data, rows, words)
    total = Counter(state.role(i)+('_flagged' if state.stale(i) else '_clear') for i in state.fields)
    need(not total['synced_flagged'] and not total['open_clear'], 'flag rule')
    release = data[data.index(b'V5R'):data.index(b'\xe7\x04')].decode('ascii')
    return dict(sha256=digest, release=release, objects=dict(sorted(total.items())),
                flagged_without_input=dict(sorted(Counter(
                    rows[i].kind for i in state.fields if state.role(i)=='none' and state.stale(i)).items())))


def observed(a, b):
    """Markers and header flags that differ between two saves of one design."""
    markers = set()
    for i, items in a.fields.items():
        after = {(f.name, f.type): f for f in b.fields[i]}
        for f in items:
            g = after.get((f.name, f.type))
            need(g is not None, 'field missing in the second save')
            if f.marker!=g.marker:
                need(f.marker & ~g.marker==0x10 and not g.marker & ~f.marker, 'unexpected marker change')
                markers.add((i, f.name))
    return markers, {i for i in a.fields if a.stale(i)!=b.stale(i)}


def pairs(folder):
    report = {}
    for name, (first, second) in renewal87.PAIRS.items():
        one, two = (Experiment((folder/d).read_bytes()) for d in (first, second))
        a, b = (State(e.s, e.rows, e.w) for e in (one, two))
        markers, flags = observed(a, b)
        item = dict(sha256=[first, second], changed_markers=len(markers), changed_flags=len(flags))
        if name=='plate':
            _, length, _ = revisions85.height(one)
            cleared, stale, _ = a.spread(length)
            need(set(cleared)==markers and stale==flags, 'spread prediction')
            # A different start must not explain the same save.
            other = max(i for i in one.group('LENGTH') if one.owners[i] in one.group('Limit'))
            wrong, _, _ = a.spread(other)
            need(set(wrong)!=markers, 'control')
            item.update(start=length, predicted_markers=len(cleared), predicted_flags=len(stale),
                        kinds=dict(sorted(Counter(one.rows[i].kind for i in stale).items())),
                        control=dict(start=other, markers=len(wrong), missing=len(markers-set(wrong)),
                                     surplus=len(set(wrong)-markers)))
        else:
            need(not markers and not flags, 'state changed after Update')
        report[name] = item
    return report


def audit(folder, other):
    return dict(source='https://github.com/huanhuan233/CAAclean at 1df402e',
                cohort=cohort(folder), independent=independent(other), pairs=pairs(folder))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local development files named by SHA-256')
    cli.add_argument('ftc07', type=Path, help='the pinned NIST FTC-07 CATPart')
    args = cli.parse_args()
    print(json.dumps(audit(args.directory, args.ftc07.read_bytes()), indent=1))
