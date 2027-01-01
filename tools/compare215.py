"""Optional R21 comparison. Put the reviewed H-206 tools directory on PYTHONPATH."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from tools import faces215 as f


def compare(part, geometry):
    book = geometry.walk(part.cgm)
    out = Counter(files=1)
    for i in part.part.rows:
        if part.part.kind(i) not in f.KINDS:
            continue
        try:
            stage = part.output(i)
        except f.Open:
            out['open_215'] += 1
            continue
        out['verified_215'] += 1
        faces = Counter()
        try:
            root = book.get(stage['group'], geometry.BODY)
            for tag in geometry.refs(root)[0]:
                volume = geometry.solid(book, tag)
                for shell, rows in volume.shells.items():
                    faces.update((tag, shell, face.tag) for face in rows)
        except (ValueError, KeyError, IndexError, struct.error):
            out['open_206'] += 1
            continue
        expected = Counter((p[1], p[3], p[4]) for p in (v['path'] for v in stage['faces']))
        out['matched'] += expected == faces
        out['mismatched'] += expected != faces
        out['matched_faces'] += sum((expected & faces).values())
    return out


def survey(group, geometry):
    total = Counter()
    for path in group.values():
        raw = f.dev209.read(path)
        if f.release(f.dev209.stream(raw, 'CATPrtCont')) != 'R21':
            continue
        total['selected'] += 1
        try:
            part = f.Part(raw)
        except (ValueError, KeyError, IndexError, struct.error):
            total['unsupported'] += 1
            continue
        total.update(compare(part, geometry))
    return dict(hypothesis='H-215', catia_tested=False, **total)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('initial', type=Path)
    args = parser.parse_args()
    import brep206
    group, = f.dev209.selection(args.manifest, args.initial)
    print(json.dumps(survey(group, brep206), indent=2, sort_keys=True))
