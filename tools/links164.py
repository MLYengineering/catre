"""H-164: the links of the older specification form.

Behind the objects that tools.older162 reads stands one record per object, in
the same order: the kind of the object once more, its owner, and for each of
its reference fields the serials it points to. This module reads those
records, for the specification and for the product stream, and derives what
an editor needs: the owner of every object, the path of a parameter down
from the part, and what uses it. It reads only.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from catre._older_links import (
    LABELLED, LABEL_FROM, PATH_FROM, SHIFT_FROM, Model, entries, links, serial_of, target,
)
from tools import older162, profile98
from tools.older162 import LIST, STALE, Reader, Stop


ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h164.json'


def streams(raw):
    found = {entry['type']: entry['payload'] for entry in profile98.catalog(raw)[0]}
    return found.get('CATPrtCont'), found.get('CATProdCont')


def marks(specification, product):
    """The root property of H-160: the product node is stale exactly when the part object is."""
    part, roots = specification.part(), product.roots()
    if part is None or len(roots) != 1:
        return None
    a, b = specification.stale(part), product.stale(roots[0])
    return dict(pending=a and b, root_agrees=a == b, part_stale=a, product_stale=b)


def survey(folder):
    total, by_version, reasons, seen = Counter(), {}, Counter(), set()
    for path in sorted(Path(folder).glob('*.CATPart')):
        if path.stat().st_size > older162.LIMIT:
            continue
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            spec, product = streams(raw)
        except Exception:
            continue
        if spec is None or spec[:4] not in older162.MAGICS:
            continue
        total['parts'] += 1
        try:
            reader = Reader(spec).read()
        except Stop:
            continue
        total['objects_read'] += 1
        row = by_version.setdefault(str(reader.version), Counter())
        row['objects_read'] += 1
        try:
            model = Model(spec)
        except Stop as stop:
            reasons['links: '+stop.why] += 1
            continue
        found = Counter(links_read=1, records=len(model.records))
        for x in model.records:
            if x['owner'] is not None:
                found['owners'] += 1
                found['owners_that_exist'] += x['owner'] in model.objects
        for serial in model.users:
            found['targets'] += 1
            found['targets_that_exist'] += serial in model.objects
        parameters = model.parameters()
        found['lengths_and_angles'] += len(parameters)
        found['of_them_under_the_part'] += sum(p['under_the_part'] for p in parameters)
        found['set_and_used_by_another_object'] += sum(p['value'] is not None and bool(p['used_by']) for p in parameters)
        found['parts_with_a_set_and_used_length_or_angle'] += any(p['value'] is not None and p['used_by']
                                                                  for p in parameters)
        try:
            both = marks(model, Model(product)) if product is not None else None
            found['product_read'] += product is not None
        except Stop as stop:
            both = None
            reasons['product: '+stop.why] += 1
        if both is not None:
            found['parts_with_part_and_product_node'] += 1
            found['root_agrees'] += both['root_agrees']
            found['pending'] += both['pending']
            found['only_the_product_stale'] += both['product_stale'] and not both['part_stale']
            found['only_the_part_stale'] += both['part_stale'] and not both['product_stale']
        total.update(found)
        row.update(found)
    return dict(all=dict(total), by_version={k: dict(v) for k, v in sorted(by_version.items(), key=lambda kv: int(kv[0]))},
                not_read=dict(reasons.most_common()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    lst = sub.add_parser('list', help='the lengths and angles of one older part with owner path and users')
    lst.add_argument('part', type=Path)
    srv = sub.add_parser('survey', help='read the links of every older part in a folder')
    srv.add_argument('folder', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'list':
            spec, product = streams(args.part.read_bytes())
            if spec is None or spec[:4] not in older162.MAGICS:
                parser.exit(2, 'not a part in the older form\n')
            model = Model(spec)
            print(json.dumps(dict(version=model.reader.version, objects=len(model.records),
                                  parameters=model.parameters()), indent=1))
        else:
            print(json.dumps(survey(args.folder), indent=1))
    except Stop as stop:
        parser.exit(2, f'not read: {stop.why}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
