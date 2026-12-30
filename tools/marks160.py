"""H-160: do the pending marks mean the same in other releases?

Two properties that follow from the rule of H-102 and can be read from any single part, without a pair of
saves and without CATIA:

  root      the product node carries the stale bit exactly when the MechanicalPart object does
  inputs    every object with a filled input reference that is not synchronized carries the stale bit

A part saved with an edit pending shows both in action. A part saved up to date has to satisfy them as
well. This tool counts both over a folder, by release. It reads parts and writes none.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from catre.synchro import INPUT, SYNCED
from tools import pending149
from tools.pending149 import Part, Refused
from tools.reach154 import LIMIT, release

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h160.json'


def marks(part):
    """Counts for one part. `root` is None where the product node or the part object is not found."""
    roots = [i for i, row in part.rows.items() if row.kind == 'MechanicalPart']
    root = None
    if part.product_flag_at is not None and len(roots) == 1:
        root = part.state.stale(roots[0]) == part.pending
    open_inputs = stale = 0
    for i, items in part.state.fields.items():
        if any(f.type in pending149.REFERENCES and not f.empty and f.marker & INPUT and not f.marker & SYNCED
               for f in items):
            open_inputs += 1
            stale += part.state.stale(i)
    return dict(pending=part.pending if part.product_flag_at is not None else None, root_agrees=root,
                objects_with_an_open_input=open_inputs, of_them_stale=stale)


def survey(folder):
    folder = Path(folder)
    out = {}
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() == '.catpart'):
        if path.stat().st_size > LIMIT:
            continue
        try:
            part = Part(path.read_bytes())
        except (Refused, ValueError, IndexError, KeyError, RecursionError, OverflowError):
            continue
        row = marks(part)
        group = out.setdefault(release(part.spec), Counter())
        group['parts'] += 1
        if row['root_agrees'] is not None:
            group['parts_with_product_node'] += 1
            group['root_agrees'] += row['root_agrees']
            group['pending'] += bool(row['pending'])
        group['objects_with_an_open_input'] += row['objects_with_an_open_input']
        group['of_them_stale'] += row['of_them_stale']
    total = Counter()
    for group in out.values():
        total.update(group)
    return dict(by_release={k: dict(v) for k, v in sorted(out.items())}, all=dict(total))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    args = cli.parse_args(argv)
    print(json.dumps(survey(args.folder), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
