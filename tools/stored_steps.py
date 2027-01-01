"""The volume of every solid a CATPart keeps, in stored order: the tools of its features and the body after each.

    python3 -m tools.stored_steps PART          one line of JSON: [volume in mm3, or null where it does not read]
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('part', type=Path)
    print(json.dumps([v if v is None else round(v, 3) for v in volumes(parser.parse_args(argv).part)]))


if __name__ == '__main__':
    main()
