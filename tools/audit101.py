"""H-101: graphic attributes of sketch elements in native parts and in K5.13.

Reads the value block of every public R21 part group by group, with the walker of
H-100. Reports which attribute pairs native sketch elements carry, which
constraints carry label offsets, and what K5.13 changes against K5.12.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from catre.check_document import read_regions
from catre.graph import tables
from catre.sections import section
from tools.profile98 import ROOT, checked, novel, signature, violations
from tools.selector100 import ERRORS, groups, split, stream

ELEMENTS = ('2DLine', '2DCircle', '2DPoint')
OFFSETS = ('center_offset', 'vertical_offset', 'vertical_callout_offset')
DESCRIPTOR = b'\xe5\x2e\x00\x00\x00'
# Constraint type numbers as stored. Names only where a shipped file fixes them.
NAMED = {34: 'coincidence', 44: 'radius'}


def rows_of(payload):
    """Object rows of the specification stream, in the order of the value block."""
    (low, stop, words), = list(tables(payload))
    best = None
    at = payload.find(b'\x7c\x04', low, stop)
    while at >= 0:
        if payload[at + 6:at + 8] == b'\x7c\x05':
            try:
                rows, _ = section(payload, at, stop, words)
            except ERRORS:
                rows = None
            if rows and (best is None or len(rows) > len(best)):
                best = rows
        at = payload.find(b'\x7c\x04', at + 1, stop)
    return best


def walk(raw):
    """Yield (row, ((attribute, value hex), ...)) for every object row of one part."""
    payload = stream(raw)
    words, _, body, count = split(payload)
    found, _ = groups(body, count)
    rows = rows_of(payload)
    if len(rows) != len(found):
        raise ValueError('rows and groups differ')
    for row, keys in zip(rows, found):
        yield row, tuple((words[number] if kind == 'compact' else words[number - 1], packet.hex())
                         for _, kind, number, packet in keys)


def constraint_type(row):
    at = row.data.find(DESCRIPTOR)
    return int.from_bytes(row.data[at + 30:at + 34], 'little') if at >= 0 else None


def elements(raw):
    """Attribute pairs of the sketch elements of one part."""
    found = Counter()
    for row, pairs in walk(raw):
        if row.kind in ELEMENTS:
            found[(row.kind, pairs)] += 1
    return found


def survey(folder, release='R21'):
    """Counts over the public parts of one release. Producers are named by rank of size."""
    folder = Path(folder)
    listed = json.loads((folder / 'index.json').read_text())
    cohort = {sha: meta for sha, meta in listed.items() if meta.get('release') == release}
    size = Counter(meta['repo'] for meta in cohort.values())
    alias = {repo: f'producer_{i}' for i, (repo, _) in
             enumerate(sorted(size.items(), key=lambda item: (-item[1], item[0])), 1)}
    forms = {kind: Counter() for kind in ELEMENTS}
    producers = {kind: {} for kind in ELEMENTS}
    names = {kind: Counter() for kind in ELEMENTS}
    sketches = Counter()
    constraints = {}
    bare = dict(parts=set(), producers=set())
    parts = 0
    for sha, meta in sorted(cohort.items()):
        try:
            rows = list(walk((folder / (sha + '.CATPart')).read_bytes()))
        except ERRORS + (OSError,):
            continue
        parts += 1
        order = None
        for row, pairs in rows:
            if row.kind == 'PRTSketch':
                if order:
                    sketches['one order' if len(order) == 1 else 'both orders'] += 1
                order = set()
            if row.kind in ELEMENTS:
                attributes = tuple(name for name, _ in pairs)
                forms[row.kind][pairs] += 1
                names[row.kind][attributes] += 1
                producers[row.kind].setdefault(pairs, set()).add(alias[meta['repo']])
                if order is not None and len(attributes) == 2 and 'VPGlobal' in attributes:
                    order.add(attributes.index('VPGlobal'))
            if row.kind == 'ConstraintDYS':
                kind = constraint_type(row)
                if kind is not None:
                    has = any(name in OFFSETS for name, _ in pairs)
                    slot = constraints.setdefault(kind, [0, 0])
                    slot[0 if has else 1] += 1
                    if kind == 44 and not has:
                        bare['parts'].add(sha)
                        bare['producers'].add(alias[meta['repo']])
        if order:
            sketches['one order' if len(order) == 1 else 'both orders'] += 1

    def table(kind):
        total = sum(forms[kind].values())
        return dict(
            elements=total,
            general_attribute_alone=names[kind][('VPGlobal',)],
            attribute_names=[dict(names=list(key), elements=n) for key, n in names[kind].most_common(6)],
            pairs=[dict(pairs=[list(pair) for pair in key], elements=n, producers=len(producers[kind][key]))
                   for key, n in forms[kind].most_common(8)])

    return dict(release=release, parts=parts, producers=len(alias),
                elements={kind: table(kind) for kind in ELEMENTS},
                sketches_by_attribute_order=dict(sketches),
                constraints_with_and_without_label_offsets={
                    str(kind): dict(name=NAMED.get(kind), with_offsets=slot[0], without=slot[1])
                    for kind, slot in sorted(constraints.items())},
                radius_constraints_without_label_offsets=dict(parts=len(bare['parts']),
                                                              producers=len(bare['producers'])),
                _forms=forms, _producers=producers)


def matches(raw, counted):
    """How many native elements carry exactly the pairs of each element of a candidate."""
    out = []
    for (kind, pairs), n in sorted(elements(raw).items()):
        out.append(dict(kind=kind, elements=n, pairs=[list(pair) for pair in pairs],
                        native_elements_with_the_same_pairs=counted['_forms'][kind][pairs],
                        producers=len(counted['_producers'][kind].get(pairs, ()))))
    return out


def changed_streams(before, after):
    """Streams of the second build that differ from the first, by index and size."""
    old, new = read_regions(before), read_regions(after)
    if len(old) != len(new):
        raise ValueError('stream count changed')
    return [dict(stream=i, bytes=[len(old[i].payload), len(r.payload)])
            for i, r in new.items() if r.kind == 2 and old[i].payload != r.payload]


def against_rules(candidates):
    rules = json.loads((ROOT / 'state/h098_rules.json').read_text(encoding='utf8'))
    out, statements = {}, {}
    for name, raw in candidates:
        sig = signature(raw)
        found = violations(rules, sig)
        statements[name] = {v[1] for v in found}
        out[name] = dict(checks=sum(checked(rules, sig).values()), left=len(found),
                         by_family=dict(Counter(v[0] for v in found)), novel=novel(rules, sig))
    (first, _), (second, _) = candidates
    out['resolved'] = sorted(statements[first] - statements[second])
    out['introduced'] = sorted(statements[second] - statements[first])
    out['left'] = sorted(statements[second])
    return out


def dictionary_tail(raw, count=4):
    return split(stream(raw))[0][-count:]


def report(folder=None):
    from tools import k512, k513
    old = k512.build()[0]
    raw, summary = k513.build()
    same = k513.build(uid=k512.IDENTITY)[0]
    out = dict(hypothesis='H-101', status='candidate', catia_tested=False,
               k513=dict(bytes=summary['bytes'], sha256=summary['sha256'], streams=len(read_regions(raw)),
                         dictionary_tail=dictionary_tail(raw)),
               controls=dict(
                   graphics_off_equals_k512=k513.build(uid=k512.IDENTITY, visual=False)[0] == old,
                   changed_streams_on_the_k512_identity=changed_streams(old, same)),
               population_rules=against_rules((('K5.12', old), ('K5.13', raw))))
    if folder is not None:
        counted = survey(folder)
        out['candidates_against_native_elements'] = {'K5.12': matches(old, counted), 'K5.13': matches(raw, counted)}
        out['public_r21'] = {key: item for key, item in counted.items() if not key.startswith('_')}
    return out


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', nargs='?', type=Path, help='fetched public population of H-098')
    print(json.dumps(report(cli.parse_args().folder), indent=1, sort_keys=True))
