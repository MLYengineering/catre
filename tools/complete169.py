"""H-169: are the marks of a pending edit complete?

The rule of H-102 has a consequence that can be read from one saved part,
with no pair and no plan. An object with an input reference that is not
synchronized counts as changed. So in a complete state

  no synchronized input points at such an object, and
  no output of such an object is synchronized.

Where a reference points is asked in three ways: by the links alone, by the
identifier the field holds alone, and the way the writer of H-149 asks. The
first two share no decision with the writer. A state CATIA saved should show
no gap in any of them. An edit of ours should add none to its original.

This tool counts. It reads parts and writes none.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from catre.synchro import INPUT, OUTPUT, SYNCED
from tools import pending149
from tools.pending149 import Part, Refused

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h169.json'
LIMIT = 24*1024*1024
ERRORS = (Refused, ValueError, IndexError, KeyError, RecursionError, OverflowError)


def by_links(part, i, field):
    """Where the links of the object say the field points. Nothing where they cannot be read."""
    links = part.state.links.get(i, {})
    if i in part.state.opaque or field.name not in links:
        return set()
    try:
        return {j for j in part.state.targets(links[field.name]) if j in part.rows}
    except ValueError:
        return set()


def by_identifier(part, i, field):
    """The one other object whose identifier the field holds. Nothing where several share it."""
    found = part.by_ident.get(field.operand, ())
    return set(found) - {i} if len(found) == 1 else set()


def by_writer(part, i, field):
    try:
        return part.target(i, field)
    except ERRORS:
        return set()


WAYS = dict(links=by_links, identifier=by_identifier, writer=by_writer)


def gaps(part, way):
    """Counts for one part and one way of asking where a reference points."""
    refs = {}
    for i, items in part.state.fields.items():
        for f in items:
            if f.type in pending149.REFERENCES and not f.empty and f.marker & (INPUT | OUTPUT):
                refs[i, f.name] = f, way(part, i, f)
    changed = {i for (i, _), (f, _) in refs.items() if f.marker & INPUT and not f.marker & SYNCED}
    found = Counter(objects_with_an_open_input=len(changed))
    for (i, _), (f, targets) in refs.items():
        if f.marker & INPUT and f.marker & SYNCED:
            found['synchronized_inputs'] += 1
            found['resolved'] += bool(targets)
            found['at_an_object_with_an_open_input'] += bool(targets & changed)
        if f.marker & OUTPUT and i in changed:
            found['outputs_of_objects_with_an_open_input'] += 1
            found['of_them_synchronized'] += bool(f.marker & SYNCED)
    return found


def measure(part):
    """way -> (inputs left, outputs left)"""
    return {name: gaps(part, way) for name, way in WAYS.items()}


def left(found):
    return found['at_an_object_with_an_open_input'], found['of_them_synchronized']


def add(table, group, found):
    for name, c in found.items():
        row = table.setdefault(group, {}).setdefault(name, Counter())
        row['parts'] += 1
        row['parts_with_a_gap'] += left(c) != (0, 0)
        row.update(c)


def paths(folder):
    seen = set()
    for path in sorted(p for p in Path(folder).rglob('*') if p.is_file() and p.suffix.lower() == '.catpart'):
        if path.stat().st_size > LIMIT:
            continue
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest not in seen:
            seen.add(digest)
            yield raw


def saved(folder):
    """The states found in a folder, pending and not, each way."""
    table = {}
    for raw in paths(folder):
        try:
            part = Part(raw)
        except ERRORS:
            continue
        if part.product_flag_at is not None:
            add(table, 'pending' if part.pending else 'not_pending', measure(part))
    return plain(table)


def edits(folder, count=3):
    """Our own edits of the parts in a folder, the selection of H-156, against their originals."""
    from tools import editor156
    table, more = {}, Counter()
    for raw in paths(folder):
        try:
            base = measure(Part(raw))
            items = editor156.parameters(raw)
        except ERRORS:
            continue
        for item in editor156.pick(items, count):
            value = editor156.new_value(item['value'])
            try:
                made = editor156.edit(raw, item['serial'], value)
                if not editor156.verify(raw, made, item['serial'], value)['ok']:
                    continue
                found = measure(Part(made))
            except ERRORS:
                continue
            add(table, 'edits', found)
            for name in WAYS:
                a, b = left(base[name]), left(found[name])
                more[name] += b[0] > a[0] or b[1] > a[1]
                table['edits'][name]['inputs_left_beyond_the_original'] += max(0, b[0]-a[0])
                table['edits'][name]['outputs_left_beyond_the_original'] += max(0, b[1]-a[1])
    out = plain(table)
    out['edits_with_more_left_than_their_original'] = {name: more[name] for name in WAYS}
    return out


def plain(table):
    return {group: {name: dict(row) for name, row in rows.items()} for group, rows in table.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    one = sub.add_parser('part', help='the counts for one part')
    one.add_argument('part', type=Path)
    s = sub.add_parser('saved', help='the states in a folder')
    s.add_argument('folder', type=Path)
    e = sub.add_parser('edits', help='our edits of the parts in a folder against their originals')
    e.add_argument('folder', type=Path)
    args = parser.parse_args(argv)
    if args.command == 'part':
        try:
            found = measure(Part(args.part.read_bytes()))
        except ERRORS as exc:
            parser.exit(2, f'not read: {exc}\n')
        print(json.dumps({name: dict(c) for name, c in found.items()}, indent=1))
    elif args.command == 'saved':
        print(json.dumps(saved(args.folder), indent=1))
    else:
        print(json.dumps(edits(args.folder), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
