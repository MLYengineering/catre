"""H-173: what CATIA writes for each kind of object, learned from rows, and where a part differs.

Writing a native part means writing rows that CATIA accepts. What CATIA
itself writes for a Pad, a Limit or a LENGTH can be learned from the rows
it wrote: which fields with which type, marker and tag, what stands behind
the fields, which links lead to which kinds, what owns what, and under
which type record of the catalogue.

    learn       a schema from a folder of parts that CATIA wrote
    conform     the rows of one part against a schema: what it holds that
                CATIA was never seen to write for that kind

A deviation is a lead for the writer, not a verdict. Only CATIA decides.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from catre.synchro import STALE, SYNCED
from tools import rows172
from tools.older162 import LIST, Stop

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h173.json'
LIMIT = 24*1024*1024
ERRORS = (Stop, struct.error, IndexError, KeyError, ValueError)


def tail_of(o):
    if 'value_type' in o:
        return f'value {o["value_type"]:02x} {o.get("magnitude")}'
    return 'stamp' if 'closing' in o else 'plain'


def target_kind(found, kinds):
    if isinstance(found, tuple):
        return f'field {found[1]} of another object'
    if isinstance(found, dict):
        return 'described' if 'described' in found else 'document'
    return kinds.get(found, 'no object')


def rows_of(spec):
    """(object, link row, type record) for every row of a specification that reads. Others are skipped."""
    doc = rows172.Spec(spec)
    out, skipped = [], 0
    for i in range(len(doc.spans)):
        try:
            o, link, _, _ = doc.row(i)
        except ERRORS:
            skipped += 1
            continue
        if o.get('opaque'):
            continue
        record = doc.types[o['tag']-1].hex() if 'tag' in o and 1 <= o['tag'] <= len(doc.types) else None
        out.append((o, link, record))
    return out, skipped


class Schema:
    """What was seen for each kind of object."""
    def __init__(self):
        self.kinds = {}
        self.parts = 0

    def add(self, spec):
        rows, _ = rows_of(spec)
        kinds = {o['serial']: o['kind'] for o, _, _ in rows}
        self.parts += 1
        seen = set()
        for o, link, record in rows:
            k = self.kinds.setdefault(o['kind'], dict(
                rows=0, parts=0, fields={}, shapes=Counter(), tails=Counter(), flags=Counter(), heads=Counter(),
                records=Counter(), links={}, owners=Counter(), roles=Counter()))
            k['rows'] += 1
            if o['kind'] not in seen:
                seen.add(o['kind'])
                k['parts'] += 1
            k['shapes'][tuple(f['name'] for f in o['fields'])] += 1
            k['tails'][tail_of(o)] += 1
            k['flags'][o['flag'] & ~STALE] += 1
            k['heads'][link.get('head')] += 1
            k['records'][record] += 1
            k['roles'][o['role']] += 1
            k['owners'][kinds.get(link['owner'], 'no owner')] += 1
            for f in o['fields']:
                e = k['fields'].setdefault(f['name'], dict(rows=0, types=Counter(), markers=Counter(), tags=Counter(),
                                                           modes=Counter(), set=0))
                e['rows'] += 1
                e['types'][f['type']] += 1
                e['markers'][f['marker'] & ~SYNCED] += 1
                e['tags'][f['tag']] += 1
                e['modes'][f['mode']] += 1
                e['set'] += f['value'] is not None
            for name, found in link['links'].items():
                e = k['links'].setdefault(name, dict(rows=0, targets=Counter()))
                e['rows'] += 1
                for one in found if isinstance(found, list) else [found]:
                    e['targets'][target_kind(one, kinds)] += 1
        return self

    def always(self, kind, part='fields'):
        k = self.kinds[kind]
        return {name for name, e in k[part].items() if e['rows'] == k['rows']}

    def summary(self, least=1):
        """The schema as plain data: per kind what is always there and what was seen."""
        out = {}
        for kind, k in sorted(self.kinds.items()):
            if k['rows'] < least:
                continue
            out[kind] = dict(
                rows=k['rows'], parts=k['parts'], type_records=len(k['records']), field_sets=len(k['shapes']),
                behind_the_fields=dict(k['tails'].most_common()),
                owned_by=dict(k['owners'].most_common(4)),
                fields={name: dict(always=e['rows'] == k['rows'], type=[f'{t:02x}' for t in sorted(e['types'])],
                                   marker=[f'{m:02x}' for m in sorted(e['markers'])], list=bool(max(e['markers']) & LIST),
                                   with_a_value=e['set'])
                        for name, e in k['fields'].items()},
                links={name: dict(always=e['rows'] == k['rows'], leads_to=dict(e['targets'].most_common(4)))
                       for name, e in k['links'].items()})
        return out


def learn(specs):
    schema = Schema()
    for spec in specs:
        try:
            schema.add(spec)
        except ERRORS:
            continue
    return schema


def conform(spec, schema):
    """Deviations of one part: (check, kind, detail) -> rows. Empty where everything was seen before."""
    found = Counter()
    rows, _ = rows_of(spec)
    kinds = {o['serial']: o['kind'] for o, _, _ in rows}
    for o, link, record in rows:
        kind = o['kind']
        k = schema.kinds.get(kind)
        if k is None:
            found['kind never seen', kind, ''] += 1
            continue
        if record not in k['records']:
            found['type record never seen for this kind', kind, ''] += 1
        if tail_of(o) not in k['tails']:
            found['what stands behind the fields was never seen', kind, tail_of(o)] += 1
        if o['flag'] & ~STALE not in k['flags']:
            found['flag never seen', kind, f'{o["flag"] & ~STALE:02x}'] += 1
        if link.get('head') not in k['heads']:
            found['head of the link row never seen', kind, f'{link.get("head") or 0:02x}'] += 1
        if kinds.get(link['owner'], 'no owner') not in k['owners']:
            found['owner of a kind never seen', kind, kinds.get(link['owner'], 'no owner')] += 1
        names = [f['name'] for f in o['fields']]
        for name in schema.always(kind)-set(names):
            found['a field that is always there is missing', kind, name] += 1
        if tuple(names) not in k['shapes'] and set(names) <= set(k['fields']):
            found['this set or order of fields was never seen', kind, ''] += 1
        for f in o['fields']:
            e = k['fields'].get(f['name'])
            if e is None:
                found['field never seen', kind, f['name']] += 1
                continue
            if f['type'] not in e['types']:
                found['type of a field never seen', kind, f'{f["name"]} {f["type"]:02x}'] += 1
            if f['marker'] & ~SYNCED not in e['markers']:
                found['marker of a field never seen', kind, f'{f["name"]} {f["marker"] & ~SYNCED:02x}'] += 1
            if f['tag'] not in e['tags']:
                found['tag of a field never seen', kind, f'{f["name"]} {f["tag"]!r}'] += 1
        for name in schema.always(kind, 'links')-set(link['links']):
            found['a link that is always there is missing', kind, name] += 1
        for name, target in link['links'].items():
            e = k['links'].get(name)
            if e is None:
                found['link never seen', kind, name] += 1
                continue
            for one in target if isinstance(target, list) else [target]:
                if target_kind(one, kinds) not in e['targets']:
                    found['a link leads to a kind it never led to', kind, f'{name} -> {target_kind(one, kinds)}'] += 1
    return found, len(rows)


def specs_in(folder, pattern='*.CATPart'):
    seen = set()
    for path in sorted(Path(folder).rglob(pattern)):
        if not path.is_file() or path.stat().st_size > LIMIT:
            continue
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            spec = rows172.specification(raw)
        except Exception:
            continue
        if spec is not None and spec[:4] == b'OSMX':
            yield path, spec


def report(found, rows):
    by_check = Counter()
    for (check, _, _), n in found.items():
        by_check[check] += n
    return dict(rows=rows, rows_with_a_deviation=None, deviations=sum(found.values()), by_check=dict(by_check.most_common()),
                detail=[dict(check=c, kind=k, what=d, rows=n) for (c, k, d), n in found.most_common()])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    a = sub.add_parser('learn', help='the schema of the parts in a folder, as plain data')
    a.add_argument('folder', type=Path)
    a.add_argument('--pattern', default='*.CATPart')
    b = sub.add_parser('conform', help='one part against the schema of a folder')
    b.add_argument('folder', type=Path)
    b.add_argument('part', type=Path)
    b.add_argument('--pattern', default='*.CATPart')
    args = parser.parse_args(argv)
    schema = learn(spec for _, spec in specs_in(args.folder, args.pattern))
    if args.command == 'learn':
        print(json.dumps(dict(parts=schema.parts, kinds=schema.summary()), indent=1))
    else:
        found, rows = conform(rows172.specification(args.part.read_bytes()), schema)
        print(json.dumps(report(found, rows), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
