"""H-241. Separate topology from names, check listed IDs, replay target-only Rib boxes."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import struct

from tools import boxes241, owners239 as o, roots227
from tools.faces215 import CHAINS, dev209, journal210, need


def trailer(x):
    """Counted list and inclusive upper bound immediately after the counted objects."""
    data = x.cgm
    p = max(r.end for r in x.records.values())
    n, p = journal210.token(data, p)
    need(n <= len(data)-p, 'tail_count')
    refs = []
    for _ in range(n):
        t, p = journal210.token(data, p)
        need(t in x.records, 'tail_reference')
        refs.append(t)
    upper, p = journal210.token(data, p)
    need(upper >= max(x.records) and upper >= max(x.listed, default=0), 'upper')
    return refs, upper


def result_tags(x):
    return {t for k in x.past['results'] for _, t in x.tags[k]}


def identifiers(x, streams):
    refs, upper = trailer(x)
    listed = set(x.listed)
    need(len(listed) == len(x.listed), 'duplicate')
    tagged = result_tags(x)
    live = {t for t, r in x.records.items() if r.kind == CHAINS[x.family][0]}
    absent = listed-x.records.keys()
    need(listed-tagged == absent == listed-live, 'listing')
    stats = Counter(files=1, listed=len(listed), groups=len(live), groups_without_result=len(live-tagged),
                    resolved=len(listed & live), absent=len(absent), affected=int(bool(absent)),
                    extra_lists=int(bool(refs)), extra_refs=len(refs), tight=int(upper == max(x.records)))
    for t in absent:
        stats['above_live'] += t > max(x.records)
        stats['absolute_hits'] += sum(s.count(roots227.absolute(t)) for s in streams)
        stats['word_hits'] += sum(s.count(struct.pack('<I', t)) for s in streams)
    return stats, absent, upper


def profile(x, face):
    support, *loops = o.children(x, face)
    curves, edges = set(), []
    for loop in loops:
        fields = o.children(x, loop)
        need(x.records[loop].kind == 0x62 and len(fields) % 2 and fields[-1] == support, 'loop')
        curves.update(fields[:-1:2])
        edges.append(set(fields[1:-1:2]))
    return support, loops, curves, edges


def trace(x, row, volume):
    """Join through earlier *groups*. A tool need not have a name for every face."""
    faces = row['volumes'][volume]
    missing = {f['face'] for f in faces if f['cell'] is None}
    if not missing:
        return []
    need(x.family == 'AB' and len(missing) == 4 and len(faces) == 8, 'cutout')
    need(missing.isdisjoint(t for fields in x.tags.values() for _, t in fields), 'other_tag')
    candidates = defaultdict(list)
    for key, result in x.past['results'].items():
        if len(x.tags[key]) != 1:
            continue
        group = x.tags[key][0][1]
        if group == row['group'] or group not in x.records:
            continue
        kind = x.part.kind(result['entity'])
        if kind not in ('ThickSurface', 'CATStrCutoutFeature'):
            continue
        for v in o.groups(x, [group]).get(group, ()):
            if v == volume:
                continue
            for region in o.children(x, v):
                for shell in o.children(x, region):
                    for tag in o.children(x, shell):
                        support, loops, curves, _ = profile(x, tag)
                        candidates[support].append((kind, key, group, v, tag, loops, curves))
    openings, walls, out = {}, {}, []
    for face in sorted(missing):
        support, loops, curves, edges = profile(x, face)
        matches = []
        for kind, key, group, v, tag, old, trims in candidates[support]:
            if kind == 'ThickSurface' and len(loops) == 2 and old == loops[:1]:
                openings[face] = edges[1]
                witness = old
            elif (kind == 'CATStrCutoutFeature' and len(loops) == len(old) == 1
                  and len(trims & curves) == 2):
                walls[face] = edges[0]
                witness = sorted(trims & curves)
            else:
                continue
            matches.append(dict(face=face, support=support, source=kind, result=key, group=group,
                                volume=v, predecessor=tag, reused=witness))
        need(len(matches) == 1, 'source')
        out.extend(matches)
    need(len({r['predecessor'] for r in out}) == 4 and len(openings) == len(walls) == 2, 'bijection')
    check_edges(list(openings.values()), list(walls.values()))
    return out


def check_edges(openings, walls):
    a, b = openings
    c, d = walls
    need(len(a) == len(b) == len(c & d) == 2 and len(c) == len(d) == 4
         and not a & b and not (a | b) & (c & d)
         and all(len(h & w) == 1 for h in openings for w in walls), 'incidence')


def ribs(x, adapter, stats):
    p = x.part
    for i in p.rows:
        if p.kind(i) != 'Rib' or p.link(i, 'ResultIN') is not None:
            continue
        j = p.link(i, 'ResultOUT')
        if p.kind(j) != 'Solid' or not p.results_of.get(j):
            continue
        a, b = x.stage(i), x.stage(j)
        need(a['group'] != b['group'] and roots227.s.signature(a) == roots227.s.signature(b), 'signature')
        volumes, _, src, _ = roots227.group_data(x, a['group'])
        target = roots227.group_data(x, b['group'])[2]
        if src is not None or target is None:
            continue
        if not any(x.records[o.children(x, face['path'][-1])[0]].kind == 0x2e for face in a['faces']):
            stats['non_patch'] += 1
            continue
        score(x, volumes, target, adapter, stats)


def score(x, volumes, target, adapter, stats):
    out, count, clipped = boxes241.predictions(x, volumes, adapter)
    stats.update(stages=1, patches=count, clipped=clipped)
    actual = boxes241.m.packed(target)
    for label, box in out.items():
        stats[label+'_boxes'] += box == actual
        stats[label+'_fields'] += sum(box[k:k+4] == actual[k:k+4] for k in range(0, 24, 4))


def wider(x, adapter, stats):
    """One boxed result per distinct volume in this document, regardless of feature."""
    seen = {}
    for key in x.past['results']:
        if len(x.tags[key]) != 1:
            continue
        tag = x.tags[key][0][1]
        if tag not in x.records or x.records[tag].kind != 0x5b:
            continue
        vs = o.children(x, tag)
        if len(vs) != 1 or x.records[vs[0]].kind != 0x65:
            continue
        kinds = Counter(x.records[o.children(x, face)[0]].kind
                        for r in o.children(x, vs[0]) for sh in o.children(x, r)
                        for face in o.children(x, sh))
        if set(kinds) != {0x27, 0x2e} or kinds[0x27] != 2:
            continue
        target = roots227.group_data(x, tag)[2]
        if target is None:
            continue
        if vs[0] in seen:
            need(seen[vs[0]] == target, 'conflicting_boxes')
            continue
        seen[vs[0]] = target
        score(x, vs, target, adapter, stats)


def snapshot(x):
    """Small in-memory index for comparison. Numeric identity alone is insufficient."""
    linked = defaultdict(list)
    for key, row in x.past['results'].items():
        for _, tag in x.tags[key]:
            linked[row['entity']].append((key, tag))
    return (set(x.listed), set(x.records) & set(x.listed), dict(linked),
            {(i, x.part.kind(i)) for i in x.part.rows})


def parallels(snapshots):
    counts = Counter()
    for listed, live, links, kinds in snapshots:
        if not listed-live:
            continue
        for other, active, candidates, rows in snapshots:
            overlap = (listed-live) & active
            if not overlap:
                continue
            counts['overlap_pairs'] += 1
            if not other <= listed or 2*len(kinds & rows) <= len(kinds | rows):
                continue
            counts['similar_pairs'] += 1
            counts['shared_serial_kind'] += len(kinds & rows)
            for i, kind in kinds & rows:
                if len(links.get(i, ())) != 1 or len(candidates.get(i, ())) != 1:
                    continue
                key, t = candidates[i][0]
                new, tag = links[i][0]
                if t in overlap and new != key and tag != t:
                    counts['other_'+kind] += 1
                    counts['replacement_listed'] += tag in live
    return counts


def survey(inputs, adapter):
    counts, ids, boxes = Counter(), defaultdict(Counter), defaultdict(Counter)
    snapshots = []
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            counts['selected'] += 1
            if o.f.release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                counts['outside'] += 1
                continue
            x = o.Document(raw)
            result = o.inspect(x)
            streams = []
            if set(x.listed)-x.records.keys():
                streams = [e['payload'] for e in o.f.profile98.catalog(raw)[0]]
            row, _, _ = identifiers(x, streams)
            ids[x.family].update(row)
            snapshots.append(snapshot(x))
            for stage in result['shown']:
                for v, faces in stage['volumes'].items():
                    counts['faces'] += len(faces)
                    counts['cells'] += sum(f['cell'] is not None for f in faces)
                    for match in trace(x, stage, v):
                        counts[match['source']] += 1
            if x.family != 'E5':
                ribs(x, adapter, boxes[x.family+'.first'])
                wider(x, adapter, boxes[x.family+'.all'])
    return dict(hypothesis='H-241', counts=counts, identifiers=ids, boxes=boxes,
                parallels=parallels(snapshots), selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    part = commands.add_parser('inspect')
    part.add_argument('part', type=Path)
    batch = commands.add_parser('survey')
    batch.add_argument('manifest')
    batch.add_argument('directories', nargs='+')
    args = parser.parse_args()
    if args.command == 'inspect':
        raw = args.part.read_bytes()
        x = o.Document(raw)
        row, missing, upper = identifiers(x, [e['payload'] for e in o.f.profile98.catalog(raw)[0]])
        out = dict(summary=row, preface_only=sorted(missing), upper=upper,
                   sources=[m for stage in o.inspect(x)['shown'] for v in stage['volumes']
                            for m in trace(x, stage, v)])
    else:
        from tools import older233
        out = survey(dev209.selection(args.manifest, *args.directories), older233)
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
