"""H-162: read the specification of parts written before the framed form.

The specification stream of a CATPart starts with four letters and a version
number. `OSMX`, version 28 and later, is the framed form the other readers
of this repository handle. `SPEC` (versions 8 to 21), `OSMN` (22 to 24) and
`OSMB` (24 to 26) are one older form: the same objects, fields and markers,
written one after the other without frames and without a dictionary. A name
stands in the text where it is first used and is a one-byte index after that.

This module reads the objects of that older form in sequence. It reads only.
The section of links that follows the objects is not read yet.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from tools import profile98


ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h162.json'
MAGICS = (b'SPEC', b'OSMN', b'OSMB')
LIMIT = 24*1024*1024

# The form changed with the version. Each line is the first version with the newer shape.
NAMES_FROM = 10    # a count of names follows the serial
CLOSED_FROM = 12   # every field ends with FE
UNIT_FROM = 13     # a number stands between the type of a value and its magnitude
THREE_FROM = 14    # three numbers precede the stamp of an object, before that two
RAW_FROM = 16      # a list of bytes is written raw, before that as compact numbers
WIDE_FROM = 19     # the flag of an object has a second byte

# Shared with the framed form.
INPUT, SYNCED, LIST = 0x04, 0x10, 0x20
STALE = 0x04
EXTRA = 0x01
REFERENCES = (0x17, 0x1a)
REAL, LINK, BYTES = 0x07, 0x18, 0x0a
STRINGS = (0x12, 0x1d)
NUMBERS = (0x1c, 0x0a, 0x0b, 0x17, 0x1a, 0x08)
VALUE_REAL, VALUE_NUMBER, VALUE_STRING = (0x96, 0x88), (0x92, 0x9d), (0x93,)
SCALARS = ('LENGTH', 'ANGLE')
END = b'\xde\x04'


class Stop(ValueError):
    def __init__(self, why, at):
        super().__init__(f'{why} at {at}')
        self.why, self.at = why, at


class Reader:
    def __init__(self, data):
        self.b, self.p = bytes(data), 4
        self.words, self.objects, self.kinds, self.head = [], [], [None], []
        self.version = self.count = None
        self.complete = False

    def need(self, ok, why):
        if not ok:
            raise Stop(why, self.p)

    def peek(self):
        self.need(self.p < len(self.b), 'end')
        return self.b[self.p]

    def byte(self):
        value = self.peek()
        self.p += 1
        return value

    def uint(self):
        self.need(self.p+4 <= len(self.b), 'end')
        value = struct.unpack_from('<I', self.b, self.p)[0]
        self.p += 4
        return value

    def compact(self):
        v = self.byte()
        if v == 0x80:
            return self.uint()
        if 0x81 <= v <= 0xd0:
            return v-0x81
        if 0xd1 <= v <= 0xe4:
            return (v-0xd1)*256+self.byte()
        self.p -= 1
        raise Stop('number', self.p)

    def word(self):
        """A name: empty, written out here for the first time, or the index of an earlier one."""
        v = self.byte()
        if v == 1:
            return ''
        if v == 0 or 2 <= v < 0x32:
            n = self.uint() if v == 0 else v-1
            self.need(self.p+n <= len(self.b), 'end')
            text = self.b[self.p:self.p+n]
            self.p += n
            self.words.append(text)
            return text.decode('latin1')
        if v == 0x32:
            k = self.uint()-1
        elif 0x34 <= v <= 0xfd:
            k = v-0x34
        else:
            self.p -= 1
            raise Stop('name', self.p)
        self.need(0 <= k < len(self.words), 'name index')
        return self.words[k].decode('latin1')

    def real(self):
        v = self.byte()
        if v == 0xe6:
            self.need(self.p+8 <= len(self.b), 'end')
            value = struct.unpack_from('<d', self.b, self.p)[0]
            self.p += 8
            return value
        self.p -= v not in (0xe7, 0xe8, 0xe9)
        self.need(v in (0xe7, 0xe8, 0xe9), 'real')
        return None

    def item(self, kind):
        if kind == REAL:
            return self.real()
        if kind in NUMBERS:
            return self.compact()
        if kind in STRINGS:
            return self.word()
        if kind == LINK:
            number = self.compact()
            if self.peek() == 0xe5:
                self.p += 1
                size = self.uint()
                self.need(self.p+size <= len(self.b), 'end')
                self.p += size
                return number, None
            self.need(self.byte() == 0xe8, 'link')
            name = self.word()
            self.p += 1
            return number, name
        raise Stop(f'type {kind:02x}', self.p)

    def described(self, kind):
        """A field that carries the description of its own values behind its value. Kept as bytes."""
        value = None
        if self.peek() == 0xfe:
            self.p += 1
        else:
            value = self.item(kind)
        start = self.p
        self.need(self.byte() == 0x88, 'description')
        for _ in range(4):
            self.compact()
        names = self.compact()
        if names >= 0xfffffff0:
            for _ in range(0x100000000-names):
                self.word()
        for _ in range(self.compact()):
            self.real()
        self.compact()
        return value, self.b[start:self.p]

    def field(self, closed):
        at = self.p
        name, operand, state = self.word(), self.compact(), self.byte()
        self.need(state in (0xe8, 0xe9), 'field')
        marker_at = self.p
        marker, kind = self.byte(), self.byte()
        mode = self.byte() if state == 0xe9 else None
        tag = self.word()
        description = value = None
        if mode is not None and mode & 1:
            value, description = self.described(kind)
            if not closed:
                self.need(self.byte() == 0xfe, 'field')
        elif self.peek() == 0xfe:
            self.p += 1
        elif marker & LIST:
            n = self.compact()
            if n:
                self.need(self.byte() == 0x81, 'list')
            if kind == BYTES and self.version >= RAW_FROM:
                self.need(self.p+n <= len(self.b), 'end')
                value = self.b[self.p:self.p+n]
                self.p += n
            else:
                value = [self.item(kind) for _ in range(n)]
        else:
            value = self.item(kind)
        if closed:
            self.need(self.byte() == 0xfe, 'field end')
        return dict(at=at, name=name, operand=operand, marker=marker, marker_at=marker_at, type=kind,
                    mode=mode, tag=tag, value=value, description=description)

    def header(self, o):
        o['numbers'] = [self.compact() for _ in range(3 if self.version >= THREE_FROM else 2)]
        if self.b[self.p:self.p+2] == b'\xfe\xf6':
            self.need(self.p+18 <= len(self.b), 'end')
            o['long_stamp'] = self.b[self.p:self.p+18]
            self.p += 18
        else:
            self.need(self.peek() == 0x80, 'stamp')
            o['stamp_at'] = self.p
            o['stamp'] = self.compact()
            o['closing'] = self.byte()
        o['flag_at'] = self.p
        o['flag'] = self.byte()
        if self.version >= WIDE_FROM:
            o['flag2'] = self.byte()
        if o['flag'] & EXTRA:
            o['extra'] = self.compact()
        self.need(self.byte() == 0xea, 'serial')
        o['serial'] = self.uint()

    def starts(self):
        """Does an object begin here? Tried without keeping anything."""
        if self.p >= len(self.b) or self.b[self.p] not in (0, 2, 3):
            return False
        p, n = self.p, len(self.words)
        try:
            lead = self.byte()
            self.word()
            if lead == 3:
                self.word()
                ok = self.byte() == 0xea
            else:
                self.header({})
                ok = True
        except (Stop, struct.error):
            ok = False
        self.p = p
        del self.words[n:]
        return ok

    def plain(self, o):
        """An object that names its kind and holds numbers and names, not fields."""
        o['kind_name'] = self.word()
        self.need(self.byte() == 0xea, 'serial')
        o['serial'] = self.uint()
        start = self.p
        while not self.starts() and self.b[self.p:self.p+2] != END:
            v = self.peek()
            if v < 0x80 or 0xe5 <= v <= 0xfd:
                self.word()
            else:
                self.compact()
        o.update(body=self.b[start:self.p], fields=[], flag=None, end=self.p)
        return o

    def object(self):
        o = dict(at=self.p, lead=self.byte())
        o['role'] = self.word()
        if o['lead'] == 3:
            return self.plain(o)
        self.header(o)
        o['names'] = [self.word() for _ in range(self.compact())] if self.version >= NAMES_FROM else []
        v = self.peek()
        if v == 0xe5:
            self.p += 1
            self.need(self.uint() == 46 and self.p+46 <= len(self.b), 'kind')
            o['kind'] = self.b[self.p:self.p+46]
            self.p += 46
            self.kinds.append(o['kind'])
            o['kind_index'] = len(self.kinds)-1
            o['kind_number'] = self.compact()
        elif v == 0xfd:
            self.p += 1
            o['kind_index'] = self.compact()
            self.need(1 <= o['kind_index'] < len(self.kinds), 'kind index')
            o['kind'] = self.kinds[o['kind_index']]
        else:
            o['kind'], o['kind_index'] = None, 0
            self.p += v == 0x81
        # The fields of the first object, the catalogue manager, are never closed.
        closed = self.version >= CLOSED_FROM and bool(self.objects)
        o['fields'] = []
        while self.peek() != 0xfe:
            o['fields'].append(self.field(closed))
        self.p += 1
        self.value(o)
        o['end'] = self.p
        return o

    def value(self, o):
        """A parameter keeps its value behind its fields: type, magnitude, number."""
        back = self.p
        ok = False
        if self.p < len(self.b) and 0x80 <= self.b[self.p] <= 0xe4:
            try:
                self.compact()
                ok = self.byte() in VALUE_REAL+VALUE_NUMBER+VALUE_STRING
            except Stop:
                pass
        self.p = back
        if not ok:
            return
        o['value_flag'], o['value_type'] = self.compact(), self.byte()
        if self.version >= UNIT_FROM:
            o['value_number'] = self.compact()
        if self.peek() == 0xfe:
            self.p += 1
            o['magnitude'] = None
        else:
            o['magnitude'] = self.word()
        o['value_at'] = self.p
        if o['value_type'] in VALUE_REAL:
            o['value'] = self.real()
        elif o['value_type'] in VALUE_NUMBER:
            o['value'] = self.compact()
        else:
            o['value'] = self.word()

    def read(self):
        self.need(self.b[:4] in MAGICS, 'not the older form')
        while self.peek() not in (0, 2):
            v = self.peek()
            if v == 0xfe:
                self.p += 1
                self.head.append(None)
            elif v == 0xe5:
                self.p += 1
                size = self.uint()
                self.need(self.p+size <= len(self.b), 'end')
                self.head.append(self.b[self.p:self.p+size])
                self.p += size
            elif v < 0x32:
                self.head.append(self.word())
            else:
                self.head.append(self.compact())
        numbers = [v for v in self.head if isinstance(v, int)]
        self.need(len(numbers) >= 2, 'head')
        self.version, self.count = numbers[0], numbers[-1]
        while self.p < len(self.b) and self.b[self.p] in (0, 2, 3):
            self.objects.append(self.object())
        self.complete = self.b[self.p:self.p+2] == END
        self.need(self.complete, 'no end of the objects')
        return self


def specification(raw):
    """The specification stream of a CATPart."""
    streams = {entry['type']: entry['payload'] for entry in profile98.catalog(raw)[0]}
    return streams.get('CATPrtCont')


def open_inputs(o):
    """Names of the filled reference fields of an object that are inputs and not synchronized."""
    return [f['name'] for f in o['fields'] if f['type'] in REFERENCES and f['marker'] & INPUT
            and not f['marker'] & SYNCED and f['operand']]


def scalars(reader):
    """Every length and angle: serial, role, magnitude, value or None, and where the value stands."""
    return [dict(serial=o['serial'], role=o['role'], magnitude=o['magnitude'], value=o['value'],
                 value_at=o['value_at'], stale=bool(o['flag'] & STALE))
            for o in reader.objects if o.get('magnitude') in SCALARS]


def marks(reader):
    """The property of H-160 that needs no links: an object with an open input is stale."""
    found = Counter()
    for o in reader.objects:
        if o['lead'] == 3:
            continue
        names = open_inputs(o)
        if not names:
            continue
        found['objects_with_an_open_input'] += 1
        if o['flag'] & STALE:
            found['of_them_stale'] += 1
        elif set(names) == {'_FtrList'}:
            found['not_stale_with_only_a_feature_list_open'] += 1
        else:
            found['not_stale_otherwise'] += 1
    return dict(found)


def survey(folder):
    by_version, reasons, seen = {}, Counter(), set()
    for path in sorted(Path(folder).glob('*.CATPart')):
        if path.stat().st_size > LIMIT:
            continue
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            spec = specification(raw)
        except Exception:
            continue
        if spec is None or spec[:4] not in MAGICS:
            continue
        reader = Reader(spec)
        try:
            reader.read()
        except Stop as stop:
            row = by_version.setdefault(str(reader.version), Counter())
            row['parts'] += 1
            reasons[stop.why] += 1
            continue
        row = by_version.setdefault(str(reader.version), Counter())
        row['parts'] += 1
        row['read'] += 1
        row[spec[:4].decode()] += 1
        row['objects'] += len(reader.objects)
        for item in scalars(reader):
            row['lengths_and_angles_set' if item['value'] is not None else 'lengths_and_angles_unset'] += 1
        row['parts_with_a_set_length_or_angle'] += any(i['value'] is not None for i in scalars(reader))
        row.update(marks(reader))
    total = Counter()
    for row in by_version.values():
        total.update(row)
    return dict(by_version={k: dict(v) for k, v in sorted(by_version.items(), key=lambda kv: (kv[0] == 'None', kv[0].zfill(3)))},
                all=dict(total), not_read=dict(reasons.most_common()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    lst = sub.add_parser('list', help='the lengths and angles of one part in the older form')
    lst.add_argument('part', type=Path)
    srv = sub.add_parser('survey', help='read every part of the older form in a folder')
    srv.add_argument('folder', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'list':
            spec = specification(args.part.read_bytes())
            if spec is None or spec[:4] not in MAGICS:
                parser.exit(2, 'not a part in the older form\n')
            reader = Reader(spec).read()
            print(json.dumps(dict(form=spec[:4].decode(), version=reader.version, objects=len(reader.objects),
                                  parameters=scalars(reader)), indent=1))
        else:
            print(json.dumps(survey(args.folder), indent=1))
    except Stop as stop:
        parser.exit(2, f'not read: {stop.why}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
