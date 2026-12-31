"""H-155: what does the group of objects of one feature touch outside itself?

In the parts that CATIA built in the second native session a feature is one contiguous group of objects
appended to the objects of the part before it. This tool measures the interface of such a group: which
earlier objects it refers to, which earlier objects refer to it, and which earlier objects differ from the
part without the feature. A graft would have to serve exactly that interface.

It reads parts and writes none.
"""
import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import sys

from tools import pending149
from tools.pending149 import Part

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h155.json'


def shape(part, i):
    """What a graft would have to reproduce of an object, without identifiers, times and values: its kind
    and role, and per reference field its name, how many objects it leads to and whether it is filled."""
    row = part.rows[i]
    fields = []
    readable = i not in part.state.opaque
    for f in part.state.fields.get(i, ()):
        if f.type in pending149.REFERENCES:
            # Where the links of an object are not read, a target is found by a number that two parts can
            # share by chance. Its count says nothing about the shape.
            fields.append((f.name, f.empty, len(part.target(i, f)) if readable else None))
    return row.kind, row.role, tuple(sorted(fields, key=str))


def split(base, donor):
    """The objects of the donor that the base does not have, and whether they form one group at the end."""
    a = [(r.kind, r.role) for r in base.rows.values()]
    b = [(r.kind, r.role) for r in donor.rows.values()]
    names = list(donor.rows)
    kept, added = {}, []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal':
            kept.update(zip(names[j1:j2], list(base.rows)[i1:i2]))
        else:
            added += names[j1:j2]
            if i2 > i1:
                return None
    appended = bool(added) and added == names[len(names)-len(added):]
    return kept, added, appended


def interface(base_raw, donor_raw):
    base, donor = Part(base_raw), Part(donor_raw)
    found = split(base, donor)
    if found is None:
        return dict(comparable=False)
    kept, group, appended = found
    inside = set(group)
    inward, outward = Counter(), Counter()
    for i, items in donor.state.fields.items():
        for f in items:
            if f.type not in pending149.REFERENCES or f.empty:
                continue
            for t in donor.target(i, f):
                if i in inside and t not in inside:
                    inward[f'{donor.rows[i].kind}.{f.name} -> {donor.rows[t].kind}'] += 1
                elif i not in inside and t in inside:
                    outward[f'{donor.rows[i].kind}.{f.name} -> {donor.rows[t].kind}'] += 1
    changed = [f'{donor.rows[i].kind}' for i, j in kept.items() if shape(donor, i) != shape(base, j)]
    return dict(comparable=True, base_objects=len(base.rows), group_objects=len(group), appended_as_one_group=appended,
                group_kinds=dict(Counter(donor.rows[i].kind for i in group).most_common()),
                group_refers_to_earlier=dict(inward.most_common()), earlier_refer_to_group=dict(outward.most_common()),
                earlier_objects_of_other_shape=dict(Counter(changed).most_common()),
                opaque_in_group=sum(i in donor.state.opaque for i in group))


def harvest(folder, base='pad_len'):
    from tools import harvest130, session2
    folder = Path(folder)
    base_raw = (folder/session2.saved('h_'+base, 'built')).read_bytes()
    out = {}
    for specimen in harvest130.SPECIMENS:
        path = folder/session2.saved('h_'+specimen.key, 'built')
        if specimen.key == base or not path.is_file():
            continue
        try:
            out[specimen.key] = dict(family=specimen.family, **interface(base_raw, path.read_bytes()))
        except (pending149.Refused, ValueError) as exc:
            out[specimen.key] = dict(family=specimen.family, refused=str(exc))
    return out


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    h = sub.add_parser('harvest')
    h.add_argument('folder', type=Path)
    c = sub.add_parser('compare')
    c.add_argument('base', type=Path)
    c.add_argument('donor', type=Path)
    args = cli.parse_args(argv)
    found = harvest(args.folder) if args.command == 'harvest' else \
        interface(args.base.read_bytes(), args.donor.read_bytes())
    print(json.dumps(found, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
