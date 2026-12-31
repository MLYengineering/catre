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

from tools import older162, profile98
from tools.older162 import LIST, STALE, Reader, Stop


ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h164.json'
LABELLED = 0x0b    # the type of a list whose entries carry a label, the inputs of a relation

# The first version with the newer shape.
SHIFT_FROM = 15    # the head of a record holds the kind above four flag bits, before that above three
LABEL_FROM = 16    # the entries of a labelled list carry their label
PATH_FROM = 18     # and FB before the serial


def target(r):
    """What a field points to: a serial, a field of another object, a document, or a description."""
    v = r.peek()
    if v == 0xfd:
        r.p += 1
        via = target(r)
        return dict(indirect=via, field=r.word())
    if v == 0x7f:
        r.p += 1
        return dict(document=[r.compact() for _ in range(5)])
    if v == 0xe5:
        r.p += 1
        size = r.uint()
        r.need(r.p+size <= len(r.b), 'end')
        r.p += size
        return dict(described=size, number=r.compact())
    return r.compact()


def serial_of(found):
    """The serial a target names, or None."""
    while isinstance(found, dict) and 'indirect' in found:
        found = found['indirect']
    return found if isinstance(found, int) else None


def entries(r, o, name, lists, types, record):
    if not lists.get(name) or r.peek() == 0xfd:
        return target(r)
    count = r.compact()
    if count:
        record.setdefault('positions', {})[name] = r.compact()
    labelled = types.get(name) == LABELLED and r.version >= LABEL_FROM
    out = []
    while len(out) < count:
        if labelled and r.version >= PATH_FROM:
            if r.peek() not in (0xfb, 0xfd):
                record.setdefault('labels', {}).setdefault(name, []).append(r.word())
            r.need(r.peek() in (0xfb, 0xfd), 'path')
            r.p += r.peek() == 0xfb
            out.append(target(r))
        elif labelled:
            record.setdefault('labels', {}).setdefault(name, []).append(r.word())
            out.append(r.compact())
        else:
            out.append(target(r))
    return out


def links(r):
    """One record per object of a reader that has read its objects. Leaves the reader behind the records."""
    r.need(r.b[r.p:r.p+1] == older162.END[:1], 'links')
    r.p += 1
    shift = 4 if r.version >= SHIFT_FROM else 3
    out = []
    for o in r.objects:
        record = dict(serial=o['serial'], at=r.p, owner=None, links={})
        out.append(record)
        if o['lead'] == 3:
            r.need(r.byte() == 0xfe, 'plain record')
            numbers = [r.compact() for _ in range(3)]
            if r.peek() == 0xfe:
                r.p += 1
                numbers.append(None)
            else:
                numbers.append(r.compact())
            numbers.append(r.compact())
            record.update(numbers=numbers, items=[r.compact() for _ in range(r.compact())])
            continue
        head = r.byte()
        flags, index = head & ((1 << shift)-1), head >> shift
        if index == 0 and r.peek() == 0xfd:
            r.p += 1
            index = r.compact()
        r.need(index == o['kind_index'], 'kind of the record')
        if index == 0:
            # An object without a kind of its own names it here.
            r.need(r.byte() == 0xfe, 'named kind')
            if r.peek() == 0xfe:
                r.p += 1
            else:
                r.need(r.byte() == 0xe5 and r.uint() == 46 and r.p+46 <= len(r.b), 'named kind')
                r.p += 46
                r.compact()
            record['kind_name'] = r.word()
        if flags & 1:
            r.need(r.peek() == 0xe5, 'described record')
            record['described'] = target(r)
        if flags & 2:
            record['extra'] = r.compact()
        if flags & 4:
            if r.peek() == 0xfe:
                r.p += 1
            else:
                record['owner'] = r.compact()
        if r.peek() == 0xfe:
            r.p += 1
        else:
            record['position'] = r.compact()
        lists = {f['name']: bool(f['marker'] & LIST) for f in o['fields']}
        types = {f['name']: f['type'] for f in o['fields']}
        while r.peek() != 0xfe:
            name = r.word()
            record['links'][name] = entries(r, o, name, lists, types, record)
        r.p += 1
    return out


class Model:
    """The objects of one stream with their links."""
    def __init__(self, data):
        self.reader = Reader(data).read()
        self.records = links(self.reader)
        self.objects = {o['serial']: o for o in self.reader.objects}
        self.record = {x['serial']: x for x in self.records}
        self.owner = {x['serial']: x['owner'] for x in self.records}
        self.users = {}
        for x in self.records:
            for name, found in x['links'].items():
                for one in found if isinstance(found, list) else [found]:
                    serial = serial_of(one)
                    if serial is not None:
                        self.users.setdefault(serial, []).append((x['serial'], name))

    def chain(self, serial):
        """The object and its owners, from the object upwards."""
        out, seen = [], set()
        while serial is not None and serial in self.objects and serial not in seen:
            seen.add(serial)
            out.append(serial)
            serial = self.owner[serial]
        return out

    def roots(self):
        """Objects of the first kind without an owner: the part in a specification, the product node in a product."""
        return [s for s, o in self.objects.items() if o.get('kind_index') == 1 and self.owner[s] is None]

    def part(self):
        found = [s for s, o in self.objects.items() if any(f['name'] == 'CurrentFeature' for f in o['fields'])]
        return found[0] if len(found) == 1 else None

    def alias(self, serial):
        for f in self.objects[serial]['fields']:
            if f['name'] == 'MMAlias' and isinstance(f['value'], str) and f['value']:
                return f['value']
        return None

    def name(self, serial):
        """The path of names from the part down. Not compared with CATIA: no list of names exists for this form."""
        return '\\'.join(self.alias(s) or self.objects[s]['role'] for s in reversed(self.chain(serial)))

    def stale(self, serial):
        return bool(self.objects[serial]['flag'] & STALE)

    def parameters(self):
        part = self.part()
        out = []
        for item in older162.scalars(self.reader):
            serial = item['serial']
            chain = self.chain(serial)
            users = [(s, n) for s, n in self.users.get(serial, []) if s not in chain[1:2] or n != '_FtrList']
            out.append(dict(item, name=self.name(serial), under_the_part=part is not None and chain[-1] == part,
                            used_by=users))
        return out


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
