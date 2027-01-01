"""Trace H-215 Pad gaps without inventing a Solid result or changing the part."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import struct

from tools.faces215 import (Open, Part, dev209, face_ids, journal210, need,
                            release, roster)


def follow(previous, faces):
    """Output cell -> all starting cells reached via an adjacent stage."""
    now = {}
    for face in faces:
        cell = face['cell']
        need(cell not in now, 'duplicate_member')
        origins = set(previous.get(cell, ()))
        for source in face['sources']:
            origins.update(previous.get(source, ()))
        now[cell] = origins
    return now


def classify(initial, now):
    by_origin = {c: set() for c in initial}
    for target, sources in now.items():
        for c in sources:
            by_origin[c].add(target)
    same = {c for c, targets in by_origin.items() if c in targets}
    absent = {c for c, targets in by_origin.items() if not targets}
    return dict(same=len(same), via_sources=len(initial)-len(same)-len(absent),
                absent=len(absent), split_origins=sum(len(t) > 1 for t in by_origin.values()),
                mixed_targets=sum(len(s) > 1 for s in now.values()),
                descendants=sum(bool(s) for s in now.values()))


def members(x, serial):
    key, _, group = x.group(serial)
    ids = x.past['results'][key]['cells']
    need(ids and len(set(ids)) == len(ids), 'members')
    cells = {}
    for cell in ids:
        need(cell in x.past['cells'] and len(x.tags[cell]) == 1, 'cell')
        tag = x.tags[cell][0][1]
        need(tag not in cells, 'duplicate_tag')
        cells[tag] = cell
    return group, cells


def tool_only(x, serial, missing, solid):
    """Look at a consumer's own group separately, retaining every path."""
    group, cells = members(x, serial)
    paths = roster(x.cgm, x.family, x.records, group)
    need({p[-1] for p in paths} == cells.keys(), 'tool_faces')
    evidence = []
    for origin in sorted(missing):
        tag = x.tags[origin][0][1]
        if tag not in cells or origin not in x.past['cells'][cells[tag]]['sources']:
            continue
        hits = [p for p in paths if p[-1] == tag]
        cell = cells[tag]
        evidence.append(dict(paths=len(hits), shells=len({p[3] for p in hits}),
                             in_solid=tag in face_ids(solid),
                             holding_results=sum(cell in ids for ids in x.members.values()),
                             citing_cells=sum(cell in c['sources'] for c in x.past['cells'].values())))
    return dict(paths=len(paths), distinct=len(cells), same_tag_sources=evidence)


def refs(x, tag, kind):
    """Leading counted absolute references on a single E5 record."""
    r = x.records[tag]
    need(x.family == 'E5' and r.kind == kind, 'selection_class')
    data = x.cgm[r.payload:r.end]
    count, at = journal210.token(data, 0)
    need(0 < count <= len(data)-at, 'selection_count')
    out = []
    for _ in range(count):
        ref, at = journal210.token(data, at)
        need(ref in x.records, 'selection_reference')
        out.append(ref)
    return out


def selections(x, pad, tool):
    """Compare reference members with the Pad's actual face-loop-edge incidence."""
    adjacent = defaultdict(set)
    boundary = defaultdict(list)
    by_tag = {f['path'][-1]: f['cell'] for f in tool['faces']}
    for f in tool['faces']:
        tag = f['path'][-1]
        for loop in refs(x, tag, 0x200):
            if x.records[loop].kind != 0x209:
                continue
            for edge in refs(x, loop, 0x209):
                if x.records[edge].kind == 0x1ff:
                    adjacent[edge].add(f['cell'])
                    boundary[tag].append(edge)
        need(boundary[tag], 'face_without_edges')
    counts = Counter(edges=len(adjacent), two_faces=sum(len(a) == 2 for a in adjacent.values()))
    seen = set()
    p = x.part
    for j in p.rows:
        if p.link(j, 'Support') != (pad, 'ResultOUT') or p.kind(j) not in ('FeatureRSUR', 'FeatureREDGE'):
            continue
        counts[p.kind(j)] += 1
        group, cells = members(x, j)
        child, = refs(x, group, 0x1f4)
        if p.kind(j) == 'FeatureRSUR':
            face, = refs(x, child, 0x208)
            need(face in boundary and cells.get(face) == by_tag[face], 'selection_face')
            seen.add(cells[face])
            edges = boundary[face]
            expected = [face] + edges
        else:
            edges = refs(x, child, 0x1f6)
            expected = edges
        need(Counter(expected) == Counter(cells.keys()), 'selection_members')
        for edge in edges:
            need(edge in adjacent, 'outside_pad')
            sources = set(x.past['cells'][cells[edge]]['sources'])
            counts['selected_edges'] += 1
            counts['exact'] += sources == adjacent[edge]
            counts['extra'] += sources > adjacent[edge]
            counts['missing_neighbor'] += not adjacent[edge] <= sources
            seen.update(adjacent[edge])
    return dict(counts, reached=len(seen))


def reverse_check(x, pad, owner, steps):
    """Start at the owner end and recompute each relation from report rows alone."""
    p = x.part
    cursor = p.link(owner, 'ResultOUT')
    initial = x.members[x.group(pad)[0]]
    for index in reversed(range(len(steps))):
        serial, forward = steps[index]
        need(cursor == (serial, 'ResultOUT'), 'wrong_end')
        cursor = p.link(serial, 'ResultIN')
        level = x.members[x.group(p.link(serial, 'ResultOUT'))[0]]
        need(level == forward.keys(), 'reverse_members')
        sources = {c: {c} for c in level}
        for pos in reversed(range(index+1)):
            if pos:
                prev = steps[pos-1][0]
                members_before = x.members[x.group(p.link(prev, 'ResultOUT'))[0]]
            else:
                members_before = initial
            for candidates in sources.values():
                parents = {s for c in candidates for s in x.past['cells'][c]['sources']}
                candidates.update(parents)
                candidates.intersection_update(members_before)
        need(sources == forward, 'reverse_lineage')
    need(cursor == (pad, 'ResultOUT'), 'wrong_start')


def trace(x, pad):
    p = x.part
    need(p.kind(pad) == 'Pad' and p.link(pad, 'ResultIN') is None, 'start')
    a = x.trace(pad)
    need(a['output'] == {'open': 'no_result'}, 'not_gap')
    tool = x.stage(pad)
    owner = p.rows[pad][1]['owner']
    need(p.kind(owner) == 'MechanicalTool', 'owner')
    start = {f['cell']: {f['cell']} for f in tool['faces']}
    lineage = start
    out = dict(release=x.release, initial=len(start), stages=[])
    here = pad
    steps = []
    seen = {pad}
    while True:
        target = (here, 'ResultOUT')
        users = [j for j in p.rows if p.link(j, 'ResultIN') == target]
        if not users:
            need(p.link(owner, 'ResultOUT') == target, 'owner_end')
            break
        need(len(users) == 1 and p.link(owner, 'ResultOUT') != target, 'fork')
        j, = users
        need(j not in seen and p.rows[j][1]['owner'] == owner, 'cycle_or_owner')
        seen.add(j)
        solid = x.output(j)
        lineage = follow(lineage, solid['faces'])
        steps.append((j, lineage))
        stats = classify(start, lineage)
        if not out['stages'] and stats['absent']:
            missing = set(start).difference(*lineage.values())
            out['consumer_tool'] = tool_only(x, j, missing, solid)
        out['stages'].append(dict(kind=p.kind(j), faces=len(solid['faces']), **stats))
        here = j
    reverse_check(x, pad, owner, steps)
    if here == pad:
        out['listed'] = x.listed is not None and tool['group'] in x.listed
        out['selections'] = selections(x, pad, tool)
    return out


def survey(groups):
    counts = Counter()
    cases = []
    for group in groups:
        for path in group.values():
            raw = dev209.read(path)
            if release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                continue
            try:
                x = Part(raw)
            except (ValueError, KeyError, IndexError, struct.error):
                counts['unsupported'] += 1
                continue
            counts['read'] += 1
            for i in x.part.rows:
                if x.part.kind(i) != 'Pad':
                    continue
                counts['pads'] += 1
                if x.trace(i)['output'].get('open') == 'no_result':
                    cases.append(trace(x, i))
                    counts['cases'] += 1
    for row in cases:
        stages = row['stages']
        if not stages:
            counts['owner_only'] += 1
            continue
        counts['stages'] += len(stages)
        counts['with_consumer'] += 1
        counts['starting_cells'] += row['initial']
        for k, stage in [('next', stages[0]), ('last', stages[-1])]:
            for field in ('same', 'via_sources', 'absent', 'descendants', 'split_origins', 'mixed_targets'):
                counts[k+'.'+field] += stage[field]
    return dict(hypothesis='H-217', catia_tested=False, totals=counts, cases=cases,
                digest_sets=[dev209.fingerprint(g) for g in groups])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('initial', type=Path)
    parser.add_argument('additional', type=Path)
    args = parser.parse_args()
    print(json.dumps(survey(dev209.selection(args.manifest, args.initial, args.additional)),
                     sort_keys=True, indent=2))
