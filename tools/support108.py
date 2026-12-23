"""H-108: which features do the surface references of native parts follow?

Every public R21 part with a Pocket holds BrpRsur objects, and the generated
plates hold none. This tool attributes each Brp object to the feature that
precedes it in row order and counts the pockets, pads and sketches that have
none of their own. It reads and never writes.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from tools.audit101 import rows_of
from tools.selector100 import ERRORS, stream

FLOOR = 5
SHOWN = ('Pocket', 'Pad', 'PRTSketch', 'EdgeFillet', 'Chamfer', 'Hole', 'Shaft', 'Groove', 'Mirror')


def kinds_of(raw):
    return [row.kind for row in rows_of(stream(raw))]


def anchors(parts):
    """Feature kinds: sketches, wireframe kinds and every kind that a Solid row usually follows."""
    count, follow = Counter(), Counter()
    for kinds in parts:
        for kind, after in zip(kinds, kinds[1:]):
            count[kind] += 1
            follow[kind] += after == 'Solid'
    found = {kind for kind, n in count.items() if n >= FLOOR and 2*follow[kind] >= n}
    found |= {kind for kind in count if kind.startswith('GSM')}
    return sorted((found | {'PRTSketch'}) - {'Solid'})


def attribute(kinds, features):
    """Return one (feature kind, Brp objects behind it) pair per feature row, and the Brp rows before any."""
    features = set(features)
    segments, loose = [], 0
    for kind in kinds:
        if kind in features:
            segments.append([kind, 0])
        elif kind.startswith('Brp'):
            if segments:
                segments[-1][1] += 1
            else:
                loose += 1
    return [tuple(segment) for segment in segments], loose


def survey(folder, release='R21'):
    folder = Path(folder)
    listed = json.loads((folder/'index.json').read_text())
    parts = []
    for sha, meta in sorted(listed.items()):
        if meta.get('release') != release:
            continue
        try:
            parts.append(kinds_of((folder/(sha+'.CATPart')).read_bytes()))
        except ERRORS + (OSError,):
            continue
    features = anchors(parts)
    behind, own = Counter(), {}
    file_level = Counter()
    with_pocket = Counter()
    for kinds in parts:
        segments, loose = attribute(kinds, features)
        behind['before any feature'] += loose
        seen = Counter()
        for kind, n in segments:
            behind[kind] += n
            slot = own.setdefault(kind, [0, 0])
            slot[0 if n else 1] += 1
            seen[kind] += n
        has = any(kind.startswith('Brp') for kind in kinds)
        file_level[('Pad' in kinds, 'Pocket' in kinds, has)] += 1
        if 'Pocket' in kinds:
            with_pocket[('after a pocket' if seen['Pocket'] else 'none after a pocket')
                        + (', after a sketch' if seen['PRTSketch'] else ', none after a sketch')] += 1
    return dict(
        release=release, parts=len(parts), feature_kinds=len(features),
        parts_by_pad_pocket_and_reference=[dict(pad=pad, pocket=pocket, any_reference=has, parts=n)
                                           for (pad, pocket, has), n in sorted(file_level.items())],
        references=sum(behind.values()),
        references_by_preceding_feature=dict(behind.most_common(12)),
        features_with_and_without_own_references={
            kind: dict(with_references=own[kind][0], without=own[kind][1]) for kind in SHOWN if kind in own},
        parts_with_a_pocket=dict(sorted(with_pocket.items())),
        features=features)


def candidate(raw, features):
    kinds = kinds_of(raw)
    segments, loose = attribute(kinds, features)
    return dict(reference_objects=sum(kind.startswith('Brp') for kind in kinds),
                features={kind: sum(1 for k, _ in segments if k == kind) for kind in ('Pad', 'Pocket', 'PRTSketch')},
                features_with_references=sum(1 for _, n in segments if n), before_any_feature=loose)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path, help='fetched public population of H-098')
    args = cli.parse_args(argv)
    counted = survey(args.folder)
    features = counted.pop('features')
    shipped = Path(__file__).resolve().parents[1]/'examples/native/K5_11.CATPart'
    print(json.dumps(dict(hypothesis='H-108', status='candidate', catia_tested=False, public_r21=counted,
                          feature_kinds=features, k511=candidate(shipped.read_bytes(), features)),
                     indent=1, sort_keys=True))


if __name__ == '__main__':
    main()
