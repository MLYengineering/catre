"""H-245. Inspect one document locally or reproduce aggregate counts offline."""
import argparse
from collections import Counter, defaultdict
from copy import copy
import json
from pathlib import Path

from tools import impact245 as m, shared245 as shared, writer244 as w
from tools.faces215 import Open, dev209, need


def sources(x, index):
    refs, kinds = index.forward, index.kind
    for v, _ in w.r.selected(x):
        for region in refs[v]:
            for shell in refs[region]:
                for face in refs[shell]:
                    carrier = refs[face][0]
                    if kinds[carrier] == 0x2e:
                        yield v, face, refs[carrier][0]


def verify(index, x, patches, adapter):
    """Check reference decoding and walk from every face, volume and group to the seeds."""
    book = w.r.geometry_book(x, adapter)
    forward = {}
    for t, k in index.kind.items():
        rec = x.records[t]
        if x.family == 'AB':
            ids, _ = adapter.names(x.cgm[rec.payload:rec.end])
        else:
            count = 0 if k in m.LEAVES else 1 if k in m.ONE else None
            if k == 0x5e:
                data = book.get(t).data
                ids, i = [], 0
                while i < len(data)-1:
                    target, i = adapter.b.token(t, data, i)
                    ids.append(target)
                need(i == len(data)-1, 'edge_end')
            else:
                ids, _ = adapter.b.refs(book.get(t), count)
        need(tuple(ids) == index.forward[t], 'decode')
        forward[t] = ids
    expected = defaultdict(set)
    for t, k in index.kind.items():
        if k not in m.OBJECTS:
            continue
        seen, todo = set(), [t]
        while todo:
            child = todo.pop()
            if child not in seen:
                seen.add(child)
                todo.extend(forward[child])
        for patch in patches.intersection(seen):
            expected[patch].add(t)
    faces, volumes = w.direct_owners(x, adapter)
    for patch in patches:
        trace = index.trace(patch)
        need(expected[patch] == {t for t in trace['contact'] if index.kind[t] in m.OBJECTS}, 'forward')
        for k, wanted in [(0x5f, faces[patch]), (0x65, set().union(*(volumes[f] for f in faces[patch])))]:
            need(wanted == {t for t in trace['direct'] if index.kind[t] == k}, 'direct')


def controls(x, idx, v, p, adapter):
    """Two independent corruptions of copies, including the other volume's report tag."""
    _, loop, _, groups = shared.plan(idx, p)
    bad = copy(x)
    at = x.records[loop].end-24
    bad.cgm = x.cgm[:at]+bytes([x.cgm[at] ^ 1])+x.cgm[at+1:]
    missing = copy(x)
    t = next(t for t in groups if v not in idx.forward[t])
    at = idx.results[t][0]['offset']
    missing.report = x.report[:at]+bytes(4)+x.report[at+4:]
    missing.tags = w.r.o.f.tags(missing.report, missing.past)
    for altered, reason in [(bad, 'baseline_mismatch'), (missing, 'result_owner')]:
        try:
            shared.trial(altered, v, p, adapter)
        except Open as exc:
            need(str(exc) == reason, 'unexpected_refusal')
        else:
            need(False, 'corruption_accepted')


def measure(x, out, adapter):
    idx = m.Index(x)
    seeds = list(sources(x, idx))
    patches = {p for _, _, p in seeds}
    verify(idx, x, patches, adapter)
    totals = out['counts']
    totals.update(files=1, occurrences=len(seeds), patches=len(patches), records=len(idx.kind),
                  references=sum(map(len, idx.forward.values())))
    out['classes'].update(f'{k:02x}' for k in idx.kind.values())
    distinct, tested = set(), False
    trial_volumes, trial_groups = set(), set()
    for v, face, p in seeds:
        trace = idx.trace(p)
        need(face in trace['direct'] and v in trace['direct'], 'source')
        for name, toward in trace.items():
            n = Counter(idx.kind[t] for t in toward)
            for k, label in m.OBJECTS.items():
                out[name][label] += n[k]
            out[name]['shared'] += n[0x65] > 1
        for k, label in m.OBJECTS.items():
            extras = trace['contact'].keys()-trace['direct'].keys()
            totals['extra_'+label] += any(idx.kind[t] == k for t in extras)
        totals['fillet_inputs'] += any(idx.kind[t] == 0x37 for t in trace['construction'])
        for t in trace['contact']:
            if idx.kind[t] != 0x5b:
                continue
            rows = idx.results.get(t, [])
            need(len(rows) == 1 and rows[0]['owners']
                 and rows[0]['owners'][-1]['kind'] == 'MechanicalPart', 'owner')
            out['features'][rows[0]['owners'][0]['kind']] += 1
            distinct.add(t)
        if sum(idx.kind[t] == 0x65 for t in trace['direct']) == 1:
            continue
        try:
            _, _, volumes, groups = shared.plan(idx, p)
        except Open as exc:
            out['refused'][str(exc)] += 1
            continue
        if not tested:
            controls(x, idx, v, p, adapter)
            totals['negative_controls'] += 2
            totals['trial_files'] += 1
            tested = True
        trial_volumes.update(volumes)
        trial_groups.update(groups)
        totals['trial_targets'] += 1
        for name, stress in [('one_mm', False), ('stress', True)]:
            stream, stats = shared.trial(x, v, p, adapter, stress=stress)
            need(len(stream) == len(x.cgm) and stream != x.cgm, 'stream')
            out[name].update(stats)
    totals['distinct_groups'] += len(distinct)
    totals['trial_volumes'] += len(trial_volumes)
    totals['trial_groups'] += len(trial_groups)
    totals['trial_features'] += len({idx.results[t][0]['serial'] for t in trial_groups})


def survey(inputs, adapter):
    out = defaultdict(Counter)
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            out['counts']['selected'] += 1
            if w.r.o.f.release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                out['counts']['outside'] += 1
                continue
            x = w.r.o.Document(raw)
            if any(w.r.selected(x)):
                measure(x, out, adapter)
    return dict(hypothesis='H-245', selections=[dev209.fingerprint(g) for g in inputs], **out)


def inspect(x):
    idx = m.Index(x)
    return [dict(volume=v, face=f, patch=p, destinations=idx.report(p)) for v, f, p in sources(x, idx)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    survey_cmd = commands.add_parser('survey')
    survey_cmd.add_argument('manifest')
    survey_cmd.add_argument('directories', nargs='+')
    commands.add_parser('inspect').add_argument('part', type=Path)
    trial = commands.add_parser('trial')
    trial.add_argument('part', type=Path)
    trial.add_argument('volume', type=int)
    trial.add_argument('patch', type=int)
    changes = trial.add_mutually_exclusive_group()
    changes.add_argument('--stress', action='store_true')
    changes.add_argument('--move', nargs=5, metavar=('I', 'J', 'DX', 'DY', 'DZ'))
    args = parser.parse_args()
    if args.command == 'inspect':
        result = inspect(w.r.o.Document(args.part.read_bytes()))
    else:
        from tools import older233
        if args.command == 'survey':
            result = survey(dev209.selection(args.manifest, *args.directories), older233)
        else:
            x = w.r.o.Document(args.part.read_bytes())
            move = None
            if args.move:
                i, j, *delta = args.move
                move = int(i), int(j), tuple(map(float, delta))
            _, result = shared.trial(x, args.volume, args.patch, older233, move, args.stress)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
