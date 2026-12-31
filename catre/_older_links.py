"""Read the link records of the unframed specification (H-164).

The records follow all objects in stream order. Targets may be local
serials, lists, fields of another object, documents or descriptions.
"""
from ._older_records import END, LIST, STALE, Reader, scalars


LABELLED = 0x0b    # the type of a list whose entries carry a label, the inputs of a relation

# The first version with the newer shape.
SHIFT_FROM = 15    # the head of a record holds the kind above four flag bits, before that above three
LABEL_FROM = 16    # the entries of a labelled list carry their label
PATH_FROM = 18     # and FB before the serial


def target(r, depth=0):
    """What a field points to: a serial, a field of another object, a document, or a description."""
    v = r.peek()
    if v == 0xfd:
        r.need(depth < 32, 'target depth')
        r.p += 1
        via = target(r, depth+1)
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
    r.need(r.b[r.p:r.p+1] == END[:1], 'links')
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
            r.need(name not in record['links'], 'duplicate link')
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
        for item in scalars(self.reader):
            serial = item['serial']
            chain = self.chain(serial)
            users = [(s, n) for s, n in self.users.get(serial, []) if s not in chain[1:2] or n != '_FtrList']
            out.append(dict(item, name=self.name(serial), under_the_part=part is not None and chain[-1] == part,
                            used_by=users))
        return out
