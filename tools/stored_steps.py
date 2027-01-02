"""The volume of every solid a CATPart keeps, in stored order: the tools of its features and the body after each.

    python3 -m tools.stored_steps PART          one line of JSON: [volume in mm3, or null where it does not read]
    python3 -m tools.stored_steps PART --chain  the main body alone, behind each of its features
    node tools/cad/stages.mjs PART              the same beside what the program has after each operation

CATIA keeps the solid behind every feature, not only the last one. So the first operation after which the program has a
volume that the part does not keep is where the two part ways. Compact streams and the older ones (H-206, H-233, H-240).
Parts store a feature once more when something before it changed, so a volume may stand there more than once.
"""
import argparse
import json
from pathlib import Path

from tools import brep206, older233


def volumes(raw):
    if not isinstance(raw, (bytes, bytearray)):
        raw = Path(raw).read_bytes()
    cgm = brep206.extents(raw)[0]
    try:
        book = brep206.walk(cgm)
    except brep206.Open:
        book = older233.book(cgm)[0]
    out = []
    for tag in brep206.solids(book):
        try:
            out.append(brep206.shape(book, brep206.solid(book, tag)).integrate()['volume'])
        except (brep206.Open, KeyError, IndexError, ValueError, ZeroDivisionError):
            out.append(None)
    return out


def chain(raw):
    """[volume behind each feature of the main body, first to last], None where one does not read. [] for older forms.

    `volumes` holds the tools and the other bodies too. A program that loses a body can hit one of them by chance: a
    union that gave back the second body alone had the volume of that body."""
    from tools import built226, recipes194, rows172
    if not isinstance(raw, (bytes, bytearray)):
        raw = Path(raw).read_bytes()
    try:
        book = brep206.walk(brep206.extents(raw)[0])
        made, rows = built226.results(built226.streams(raw)['CATMFBRP'][0])[0], recipes194.rows_of(rows172.specification(raw))[0]
    except (ValueError, LookupError):
        return []
    known = set(brep206.solids(book))
    one = lambda s, name: next(iter(recipes194.many(rows[s].links.get(name))), None) if s in rows else None
    part = next((s for s, q in rows.items() if q.kind == 'MechanicalPart'), None)
    main_ = one(part, 'MainTool')
    at, out, seen = one(main_, 'ResultOUT'), [], set()
    if at is None and main_ in rows:            # a HybridBody names no result. Its last feature is the newest
        last = [x for x in recipes194.many(rows[main_].links.get('_FtrList')) if x in rows and 'ResultOUT' in rows[x].links and rows[x].kind != 'PRTSketch']
        at = (last[-1], 'ResultOUT') if last else None
    while isinstance(at, tuple) and at[0] in rows and at[0] not in seen:
        feature = at[0]
        seen.add(feature)
        volume = None
        try:
            group = book.records[made[one(feature, 'ResultOUT')][-1]['body']]
            lumps = set(brep206.refs(group)[0]) & known
            volume = sum(brep206.shape(book, brep206.solid(book, t)).integrate()['volume'] for t in lumps) if lumps else None
        except (ValueError, LookupError, TypeError, ZeroDivisionError):
            pass
        out.append(volume)
        at = one(feature, 'ResultIN')
    return out[::-1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('part', type=Path)
    parser.add_argument('--chain', action='store_true')
    args = parser.parse_args(argv)
    print(json.dumps([v if v is None else round(v, 3) for v in (chain if args.chain else volumes)(args.part)]))


if __name__ == '__main__':
    main()
