"""H-219. Compare first-feature groups with Solid groups, preserving absent rows."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import struct

from tools import lifecycle209, unbuilt193
from tools.faces215 import (CHAINS, Part, cgm_check, dev209, journal210,
                            need, release)

KINDS = ('Pad', 'Rib', 'Shaft')


def index(x):
    """Invert every group's counted direct references before reading the naming rows."""
    incoming = defaultdict(set)
    for tag, record in x.records.items():
        if record.kind != CHAINS[x.family][0]:
            continue
        data = x.cgm[record.payload:record.end]
        n, k = journal210.token(data, 0)
        need(n <= len(data)-k, 'group_count')
        if x.family == 'compact':
            children, _ = cgm_check.decode_targets(tag, data[k:], n)
        else:
            children = []
            for _ in range(n):
                child, k = journal210.token(data, k)
                children.append(child)
        for child in children:
            incoming[child].add(tag)
    return incoming


def signature(stage):
    """Keep the cell and every ID below the group, independent of walk order."""
    return Counter((r['cell'], *r['path'][1:]) for r in stage['faces'])


def checked_scope(history, stage):
    rows = [r for r in history.get(stage['serial'], ()) if r['key'] == stage['result']]
    need(len(rows) == 1, 'scope_count')
    r, = rows
    need(r['body'] == stage['group'] and
         Counter(r['nodes']) == Counter(f['cell'] for f in stage['faces']), 'scope_difference')
    return r


def examine(x, i, incoming, history):
    p = x.part
    kind = p.kind(i)
    need(kind in KINDS and p.link(i, 'ResultIN') is None, 'not_initial')
    s = p.link(i, 'ResultOUT')
    need(p.kind(s) == 'Solid', 'no_direct_solid')
    tool = x.stage(i)
    volumes = {f['path'][1] for f in tool['faces']}
    roots = set().union(*(incoming.get(v, ()) for v in volumes))
    need(tool['group'] in roots, 'missing_root')
    missing = not p.results_of.get(s)
    output = None if missing else x.output(i)
    row = dict(kind=kind, release=x.release, owner=p.kind(p.rows[i][1]['owner']),
               missing=missing, roots=len(roots), volumes=len(volumes), cells=len(tool['faces']),
               keep=p.value(i, 'FeatureKeep') is not None, checked193=history is not None)
    if output:
        row['distinct'] = output['group'] != tool['group']
        row['same_below'] = signature(tool) == signature(output)
    if history is not None:
        need(bool(history.get(s)) != missing, 'scope_presence')
        feature = checked_scope(history, tool)
        row['shown'] = feature['shown']
        row['stamp_matches'] = feature['second'] == p.rows[i][0]['second']
        if output:
            row['solid_shown'] = checked_scope(history, output)['shown']
    if x.listed is not None:
        row['listed'] = tool['group'] in x.listed
        if output:
            row['solid_listed'] = output['group'] in x.listed
    if missing:
        row.update(gap_checks(x, i, s, tool, roots, history))
    return row


def gap_checks(x, i, s, tool, roots, history):
    p = x.part
    pad, solid = p.rows[i][0], p.rows[s][0]
    fields = [f for f in pad['fields'] if f['name'] == 'ResultOUT']
    linked = (len(fields) == 1 and fields[0]['operand'] == solid['ident'] != 0
              and fields[0]['marker'] == 0xd8 and fields[0]['type'] == 0x17)
    clean = all(not o['flag'] & 4 and not any(f['name'] == '__UpdateError' for f in o['fields'])
                for o in (pad, solid))
    owned = p.rows[s][1]['owner'] == i
    claims = [(key, tag) for key in x.past['results'] for _, tag in x.tags[key] if tag in roots]
    single = roots == {tool['group']} and claims == [(tool['result'], tool['group'])]
    next_key = tool['result'] + len(tool['faces']) + 1
    contiguous = x.members[tool['result']] == set(range(tool['result']+1, next_key))
    occupied = next_key in x.past['results'] or next_key in x.past['cells']
    eligible = (linked and clean and owned and single and history is not None
                and p.kind(p.rows[i][1]['owner']) == 'MechanicalTool'
                and p.value(i, 'NewActivity') != 0 and len(p.results_of[i]) == 1)
    consumers = [j for j in p.rows if p.link(j, 'ResultIN') == (i, 'ResultOUT')
                 and p.kind(p.link(j, 'ResultOUT')) == 'Solid']
    matched = [j for j in consumers if p.results_of.get(p.link(j, 'ResultOUT'))]
    return dict(linked=linked, clean=clean, owned=owned, single_claim=single,
                next_solid=bool(matched),
                same_stamp_next=any(p.rows[j][0]['second'] == pad['second'] for j in matched),
                contiguous=contiguous, next_occupied=occupied, candidate=eligible)


def trace(raw, pad):
    """Local inspection only. Never assign a result key or group to a missing Solid."""
    x = Part(raw)
    need(x.part.kind(pad) == 'Pad', 'not_pad')
    history = unbuilt193.history(dev209.stream(raw, 'CATMFBRP'))
    row = examine(x, pad, index(x), history)
    out = dict(observation=row, solid_serial=x.part.link(pad, 'ResultOUT'))
    if row['missing']:
        out['solid'] = dict(open='no_result')
        if row['candidate']:
            out['pad_evidence'] = x.stage(pad)
    else:
        out['solid'] = x.output(pad)
    return out


def describe_pair(left, right, i):
    a, b = left.part, right.part
    ids = a.rows.keys() & b.rows.keys()

    def fields(p, serial):
        return [(f['name'], f['value'], f['marker'], f['type']) for f in p.rows[serial][0]['fields']]

    def relative(x):
        stage = x.stage(i)
        base = stage['result']
        return sorted((f['cell']-base, f['path'][-1]-stage['group'],
                       x.past['cells'][f['cell']]['key'], [s-base for s in f['sources']])
                      for f in stage['faces'])

    def size(x):
        return dict(spec=len(x.part.rows), results=len(x.past['results']),
                    cells=len(x.past['cells']), records=len(x.records),
                    groups=sum(r.kind == CHAINS[x.family][0] for r in x.records.values()))

    before, after = fields(a, i), fields(b, i)
    names = {f[0] for f in before}
    unique = len(before) == len(after) == len(names) and names == {f[0] for f in after}
    return dict(gap=size(left), control=size(right), shared=len(ids),
                same_kind_role_third=sum(all(a.rows[j][0][k] == b.rows[j][0][k]
                                             for k in ('kind', 'role', 'third')) for j in ids),
                same_links=sum(a.rows[j][1]['links'] == b.rows[j][1]['links'] for j in ids),
                pad_fields=len(before), same_order=before == after,
                same_named_fields=unique and sorted(before) == sorted(after),
                same_solid_fields=fields(a, a.link(i, 'ResultOUT')) == fields(b, b.link(i, 'ResultOUT')),
                same_relative_members=relative(left) == relative(right))


def summarize(rows):
    groups = defaultdict(Counter)
    stamps = defaultdict(list)
    for r in rows:
        mode = 'missing' if r['missing'] else 'present'
        group = r['kind']+'.'+mode
        c = groups[group]
        c['features'] += 1
        for field in ('release', 'owner', 'roots', 'volumes'):
            c[field+'.'+str(r[field])] += 1
        for key, value in r.items():
            if isinstance(value, bool) and key != 'missing':
                c[key] += value
        stamps[group].append(r['second'])
    for group, values in stamps.items():
        groups[group].update(dict(min_second=min(values), max_second=max(values)))
    return groups


def survey(manifest, revisions, inputs):
    paths = {h: p for group in inputs for h, p in group.items()}
    adjacent = list(lifecycle209.adjacent(manifest, revisions, paths))
    with revisions.open(encoding='utf8', newline='') as stream:
        known = {r['blob_sha256'] for r in csv.DictReader(stream) if r['split'] == 'dev'}
    counts = Counter(selected=len(paths), adjacent=len(adjacent))
    rows = []
    for digest, path in paths.items():
        raw = dev209.read(path)
        if release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
            counts['outside'] += 1
            continue
        try:
            x = Part(raw)
        except (ValueError, KeyError, IndexError, struct.error):
            counts['unsupported'] += 1
            continue
        counts['read'] += 1
        p = x.part
        head = [i for i in p.rows if p.kind(i) in KINDS and p.link(i, 'ResultIN') is None
                and p.kind(p.link(i, 'ResultOUT')) == 'Solid']
        if not head:
            continue
        incoming = index(x)
        history = unbuilt193.history(dev209.stream(raw, 'CATMFBRP'))
        for i in head:
            row = examine(x, i, incoming, history)
            row.update(file=digest, serial=i, third=p.rows[i][0]['third'], second=p.rows[i][0]['second'],
                       config=p.value(i, '_AlgorithmConfiguration'))
            rows.append(row)
    pads = [r for r in rows if r['kind'] == 'Pad']
    gaps = [r for r in pads if r['missing']]
    controls = [r for r in pads if not r['missing']]
    gap_files = {r['file'] for r in gaps}
    counts.update(dict(gap_files=len(gap_files), in_revisions=len(gap_files & known),
                       adjacent_to_gap=sum(bool({a, b} & gap_files) for a, b in adjacent),
                       matching_config=sum(bool(r['config']) and any(r['config'] == c['config']
                                                                     for c in controls) for r in gaps)))
    counts['all_gap_files'] = len({r['file'] for r in rows if r['missing']})
    counts['gap_pads_with_same_config_and_owner'] = sum(
        bool(r['config']) and any(r['config'] == c['config'] and r['owner'] == c['owner']
                                  for c in controls) for r in gaps)
    pairs = []
    for r in gaps:
        for c in controls:
            if r['file'] == c['file'] or (r['serial'], r['third']) != (c['serial'], c['third']):
                continue
            pair = describe_pair(Part(dev209.read(paths[r['file']])), Part(dev209.read(paths[c['file']])),
                                 r['serial'])
            pairs.append(dict(pair, first=r['release'], second=c['release'], pad_shown=r.get('shown'),
                              pad_listed=r.get('listed'), control_pad_shown=c.get('shown'),
                              control_pad_listed=c.get('listed'), control_solid_shown=c.get('solid_shown'),
                              control_solid_listed=c.get('solid_listed')))
    return dict(hypothesis='H-219', catia_tested=False, counts=counts, groups=summarize(rows),
                related=pairs, digest_sets=[dev209.fingerprint(g) for g in inputs])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    one = sub.add_parser('trace')
    one.add_argument('part', type=Path)
    one.add_argument('pad', type=int)
    batch = sub.add_parser('survey')
    for key in ('manifest', 'revisions', 'initial', 'additional'):
        batch.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.operation == 'survey':
        result = survey(args.manifest, args.revisions,
                        dev209.selection(args.manifest, args.initial, args.additional))
    else:
        result = trace(args.part.read_bytes(), args.pad)
    print(json.dumps(result, indent=2, sort_keys=True))
