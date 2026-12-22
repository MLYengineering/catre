"""Measurements behind K5.12. The matrix needs SciPy. The surveys need the local public corpus.

See formats/h099.md. No file of the corpus is written or committed.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import struct

from catre.check_document import read_regions
from catre.graph import compact_at, tables
from catre.sections import end_of, section
from catre.spec_stream import ref
from tools.profile98 import ROOT, catalog, checked, entries, novel, signature, tokens, violations

PRISM = ('Prism_EndLimit_Length', 'Prism_ThickThin1', 'Prism_ThickThin2')
# The names that H-001 and catre.indexed treat as dimensions of a part.
DIMS = ('Prism_EndLimit_Length', 'EdgeFillet_Radius', 'Hole_Diameter', 'Chamfer_Length1', 'Chamfer_Length2')
SCALAR = bytes.fromhex('e8c00737')
ERRORS = (ValueError, IndexError, KeyError, struct.error)


def matrix():
    """The four combinations on the K5.11 identity. Only the named streams may change."""
    from tools import k511, k512
    base = k511.build()[0]
    before = read_regions(base)
    out = {}
    for name, options in (('neither', dict(bag=False, picture=False)), ('bag', dict(bag=True, picture=False)),
                          ('picture', dict(bag=False, picture=True)), ('both', dict())):
        raw = k512.build(uid=k511.IDENTITY, **options)[0]
        after = read_regions(raw)
        old = {i: r for i, r in before.items() if r.kind == 2}
        changed = []
        for i, r in after.items():
            if r.kind != 2:
                continue
            if r.name == 'CATPreview':
                changed.append(dict(stream=i, name=r.name, new_bytes=len(r.payload)))
                continue
            source = old[i if len(after) == len(before) or i < len(before)+1 else i-1]
            if source.payload != r.payload:
                changed.append(dict(stream=i, kind='CATPrtCont' if i == 16 else r.name,
                                    bytes=[len(source.payload), len(r.payload)]))
        out[name] = dict(bytes=len(raw), equals_k511=raw == base, changed=changed)
    return out


def against_rules():
    from tools import k511, k512
    rules = json.loads((ROOT/'state/h098_rules.json').read_text(encoding='utf8'))
    out = {}
    for name, raw in (('K5.11', k511.build()[0]), ('K5.12', k512.build()[0])):
        sig = signature(raw)
        found = violations(rules, sig)
        out[name] = dict(checks=sum(checked(rules, sig).values()), left=len(found),
                         by_family=dict(Counter(v[0] for v in found)), novel=novel(rules, sig),
                         statements=sorted(v[1] for v in found))
    out['resolved'] = sorted(set(out['K5.11']['statements'])-set(out['K5.12']['statements']))
    out['introduced'] = sorted(set(out['K5.12']['statements'])-set(out['K5.11']['statements']))
    for name in ('K5.11', 'K5.12'):
        del out[name]['statements']
    return out


def part_rows(raw):
    payload = [c['payload'] for c in catalog(raw)[0] if c['type'] == 'CATPrtCont'][0]
    (lo, stop, words), = list(tables(payload))
    rows, seen = [], set()
    for mark in re.finditer(rb'\x7c\x04....\x7c\x05', payload[lo:stop], re.S):
        try:
            found, _ = section(payload, lo+mark.start(), stop, words)
        except ERRORS:
            continue
        rows += [r for r in found if r.offset not in seen]
        seen.update(r.offset for r in found)
    return payload, rows, words


RELEASE = bytes.fromhex('e8c01c37')


def bag_entries(payload, rows, words, names, kind=SCALAR):
    """Entries of the default values bag: name -> (position, counter, tagged value, long counter)."""
    bag = [r for r in rows if r.kind == 'DefaultValuesBag'][0]
    head = end_of(payload, bag.offset+7, bag.end, 6)
    body = payload[head+6:end_of(payload, head, bag.end, 7)]
    out = {}
    for name in names:
        if name not in words:
            continue
        token = ref(words, name)
        at = body.find(token)
        while at >= 0:
            try:
                counter, k = compact_at(body, at+len(token))
                if body[k:k+4] == kind:
                    tag = body[k+4]
                    value = (round(struct.unpack_from('<d', body, k+5)[0], 6) if tag == 0xe6 else
                             232-tag if tag in (0xe7, 0xe8, 0xe9) else None)
                    out[name] = (at, counter, value, body[at+len(token)] == 0x80)
                    break
            except ERRORS:
                pass
            at = body.find(token, at+1)
    return out


def surveys(folder, release='R21'):
    """Counts over the local public cohort. Needs the folder that tools.profile98 fetched."""
    index = json.loads((folder/'index.json').read_text(encoding='utf8'))
    preview = Counter()
    sizes = []
    bag = Counter()
    order, counters, thin = Counter(), Counter(), Counter()
    dims = {name: [0, 0, 0] for name in DIMS}
    equal = Counter()
    files = pads = 0
    for digest, meta in sorted(index.items()):
        if meta['release'] != release:
            continue
        raw = (folder/(digest+'.CATPart')).read_bytes()
        try:
            listed = entries(raw)
            payload, rows, words = part_rows(raw)
        except ERRORS:
            continue
        files += 1
        names = [e[0] for e in listed]
        for i, entry in enumerate(listed):
            if entry[0] != 'CATPreview':
                continue
            body = entry[2]
            preview['streams'] += 1
            preview['four_zero_bytes_then_jfif'] += body[:4] == bytes(4) and body[4:15] == b'\xff\xd8\xff\xe0\x00\x10JFIF\0'
            preview['jfif_1_00_91_dpi'] += body[15:24] == bytes.fromhex('010001005b005b0000')
            frame = body.find(b'\xff\xc0')
            preview['baseline_130x110_420'] += (frame > 0 and body[frame+4:frame+19] ==
                                                bytes.fromhex('08006e008203012200021101031101'))
            preview['last_child_of_CATIA1'] += (i == len(listed)-2 and names[i-1] == 'CATPropertySets'
                                                and names[i+1] == 'CATStorageProperty')
            preview['name_marker_5'] += b'\x05\x00'+'CATPreview'.encode('utf-16le')+b'\0\0' in raw
            sizes.append(len(body))
        kinds = {r.kind for r in rows}
        found = bag_entries(payload, rows, words, PRISM+DIMS[1:]+('CreationRelease',))
        for name in DIMS:
            if name in words:
                dims[name][0] += 1
                dims[name][1] += name in found
                dims[name][2] += any(r.role == name for r in rows)
        if 'Pad' not in kinds:
            continue
        pads += 1
        for name in PRISM:
            bag[name] += name in found
        if all(name in found for name in PRISM):
            found.update(bag_entries(payload, rows, words, ('CreationRelease',), RELEASE))
            order[' '.join(n.replace('Prism_', '') for n in sorted(
                (*PRISM, 'CreationRelease'), key=lambda n: found.get(n, (1 << 30,))[0]) if n in found)] += 1
            bag['one_counter_for_all_three'] += len({found[n][1] for n in PRISM}) == 1
            bag['short_counter'] += not found[PRISM[0]][3]
            if not found[PRISM[0]][3]:
                counters[found[PRISM[0]][1]] += 1
            thin[f'{found[PRISM[1]][2]} {found[PRISM[2]][2]}'] += 1
        if PRISM[0] in found:
            lengths = set()
            for row in rows:
                if row.kind == 'LENGTH' and row.role in ('Length', 'Depth'):
                    try:
                        a = end_of(payload, row.offset+7, row.end, 6)
                        b = end_of(payload, a, row.end, 7)
                        k = b+3+(5 if payload[b+3] == 0x32 else 1)
                        tag = payload[k]
                        lengths.add(round(struct.unpack_from('<d', payload, k+1)[0], 6) if tag == 0xe6 else 232-tag)
                    except ERRORS:
                        pass
            equal['compared'] += bool(lengths)
            equal['equals_a_prism_length'] += found[PRISM[0]][2] in lengths
    sizes.sort()
    low = sorted(counters.items())[:12]
    return dict(release=release, files=files, with_pad=pads,
                preview=dict(preview, bytes=[sizes[0], sizes[len(sizes)//2], sizes[-1]]),
                bag=dict(bag, order=dict(order.most_common(3)), thin_defaults=dict(thin.most_common(3)),
                         smallest_counters={str(k): v for k, v in low}, length=dict(equal)),
                early_parameter_names={name: dict(files_with_word=a, scalar_in_bag=b, object_role=c)
                                       for name, (a, b, c) in dims.items()})


def simple_parts(folder):
    """Natives of any release with Pad, Pocket and sketch that carry no BrpRsur record."""
    data = json.loads((folder/'signatures.json').read_text(encoding='utf8'))
    words = ('Prism_EndLimit_Length', 'VPLine', 'VPPoint', 'center_offset', 'Label', '_Algo', '_Limits',
             '_Strategy', '_Support', 'Support', 'SuperBRep', 'BRepType', 'None', 'IntersectionBRepShape1',
             'IntersectionBRepShape2', 'CurrentResolveScopeInfo')
    chosen = []
    for v in data.values():
        if 'unreadable' in v['signature']:
            continue
        ts = tokens(v['signature'])
        if {'part.kind:Pad', 'part.kind:Pocket', 'part.kind:PRTSketch'} <= ts and 'part.kind:BrpRsur' not in ts:
            chosen.append((v['release'], ts))
    return dict(files=len(chosen), releases=dict(Counter(r for r, _ in chosen)),
                words={w: sum('part.word:'+w in ts for _, ts in chosen) for w in words})


def report(folder=None):
    from tools import k512
    raw, summary = k512.build()
    out = dict(hypothesis='H-099', status='candidate', catia_tested=False,
               k512=dict(bytes=summary['bytes'], sha256=summary['sha256'], streams=len(read_regions(raw))),
               matrix=matrix(), population_rules=against_rules())
    if folder is not None:
        out['public_r21'] = surveys(folder)
        out['simple_parts_all_releases'] = simple_parts(folder)
    return out


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', nargs='?', type=Path, help='fetched and extracted public corpus')
    print(json.dumps(report(cli.parse_args().folder), indent=1, sort_keys=True))
