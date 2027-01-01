"""Read the unframed specification objects (H-162, SPEC / OSMN / OSMB).

Names are inline on first use and indexed thereafter. The reader stops at
the end of the objects. The record table follows in _older_links.
"""
from math import isfinite
import struct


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
# H-178. Only in a typed real slot. E8/E9 also occur as field states.
SHORT_REAL = {0xe7: 1.0, 0xe8: 0.0, 0xe9: -1.0}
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
        self.p -= v not in SHORT_REAL
        self.need(v in SHORT_REAL, 'real')
        return SHORT_REAL[v]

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
        if o['magnitude'] in SCALARS:
            self.need(o['value_type'] in VALUE_REAL, 'unsupported scalar encoding')
            self.need(isfinite(o['value']), 'nonfinite scalar')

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


def scalars(reader):
    """Every length and angle, with its numeric value and the position of its tag."""
    return [dict(serial=o['serial'], role=o['role'], magnitude=o['magnitude'], value=o['value'],
                 value_at=o['value_at'], stale=bool(o['flag'] & STALE))
            for o in reader.objects if o.get('magnitude') in SCALARS]
