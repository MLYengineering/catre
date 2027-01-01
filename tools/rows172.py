"""H-172: every row of the framed specification, token by token.

The framed form of the specification (OSMX) keeps one row per object in a
section of objects and one in a section of links, a type table in front and
a dictionary behind. The other readers of this repository take from a row
what they need. This one reads a row completely: every name, number, serial
and identifier is a token with its place, and a row counts as read only if
its last token ends where its frame ends.

That is what a row needs before it can be written again with other serials,
identifiers and dictionary indices. The grammar of a field is the one of the
older form (tools.older162), with the dictionary in place of written-out
names.
"""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import struct

from tools import older162, profile98
from tools.older162 import LIST, Stop

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h172.json'
LIMIT = 24*1024*1024
VISUAL = {'VPGlobal': 6, 'VPLine': 9, 'VPPoint': 8, 'FromArtToShape': 2}
LABELLED = 0x0b


@dataclass
class Token:
    kind: str       # word, serial, ident, tag, number
    start: int
    end: int
    value: object
    role: str = ''  # where it stands: kind, role, name, tag, text, operand, owner, target, seen, ...


class Row(older162.Reader):
    """A reader over one span of the specification that notes every word and number it passes."""
    def __init__(self, data, start, stop, words):
        self.b, self.p, self.stop = data, start, stop
        self.words = words
        self.tokens = []
        self.frames = []         # (where a frame starts, where it ends)
        self.closed = True
        self.version = 35        # the framed form has every later shape of the older one
        self.role = 'number'

    def peek(self):
        if self.p >= self.stop:
            raise Stop('end', self.p)
        return self.b[self.p]

    def word(self, role='word'):
        start = self.p
        v = self.byte()
        if v == 0x32:
            k = self.uint()-1
        elif 0x34 <= v <= 0xfd:
            k = v-0x34
        else:
            self.p = start
            raise Stop('name', start)
        if not 0 <= k < len(self.words):
            self.p = start
            raise Stop('name index', start)
        self.tokens.append(Token('word', start, self.p, k, role))
        return self.words[k]

    def compact(self, kind='number', role=''):
        start = self.p
        value = older162.Reader.compact(self)
        self.tokens.append(Token(kind, start, self.p, value, role))
        return value

    def frame(self, code):
        """Enter a frame 7C code: returns where it ends."""
        if self.b[self.p:self.p+2] != bytes((0x7c, code)) or self.p+6 > self.stop:
            raise Stop(f'frame {code:02x}', self.p)
        end = self.p+struct.unpack_from('<I', self.b, self.p+2)[0]
        if not self.p+6 <= end <= self.stop:
            raise Stop('frame length', self.p)
        self.frames.append((self.p, end))
        self.p += 6
        return end

    # the pieces of an object row

    def header(self, o):
        end = self.frame(6)
        o['first'] = self.byte()
        self.need(o['first'] in (0, 1), 'header')
        o['flag_at'] = self.p
        o['flag'] = self.byte()
        o['kind'] = self.word('kind')
        o['role'] = self.word('role')
        self.need(self.byte() == 0xea, 'serial')
        start = self.p
        o['serial'] = self.uint()
        self.tokens.append(Token('serial', start, self.p, o['serial'], 'own'))
        if self.b[self.p:self.p+2] == b'\xfe\xf6':
            self.p += 18
        else:
            self.need(self.peek() == 0x80, 'stamp')
            start = self.p
            self.p += 1
            self.tokens.append(Token('stamp', start, self.p+4, self.uint(), 'head'))
            self.p += 1
        if o['flag'] & 8:
            o['extra'] = self.compact()
        o['ident'] = self.compact('ident', 'own')
        o['second'] = self.compact()
        o['third'] = self.compact()
        self.need(self.byte() == 3, 'type mark')
        o['tag'] = self.compact('tag', 'header')
        self.need(self.p == end, 'header end')

    def field(self):
        at = self.p
        name = self.word('name')
        operand = self.compact('ident', 'operand')
        state = self.byte()
        self.need(state in (0xe8, 0xe9), 'field')
        marker_at = self.p
        marker, kind = self.byte(), self.byte()
        mode = self.byte() if state == 0xe9 else None
        tag = self.word('tag')
        value = description = None
        places = []
        if mode is not None and mode & 1:
            value, description = self.described(kind)
        elif self.peek() == 0xfe:
            self.p += 1
        elif marker & LIST:
            n = self.compact()
            if n:
                self.need(self.byte() == 0x81, 'list')
            if kind == older162.BYTES:
                self.need(self.p+n <= self.stop, 'end')
                value = self.b[self.p:self.p+n]
                self.p += n
            else:
                value = []
                for _ in range(n):
                    places.append(self.p)       # where each entry stands, for a caller that needs its bytes
                    value.append(self.item(kind))
        else:
            places.append(self.p)
            value = self.item(kind)
        if self.closed:
            self.need(self.byte() == 0xfe, 'field end')
        return dict(at=at, name=name, operand=operand, marker=marker, marker_at=marker_at, type=kind, mode=mode,
                    tag=tag, value=value, description=description, places=places)

    def item(self, kind):
        if kind in older162.STRINGS:
            return self.word('text')
        if kind == older162.REAL:
            start = self.p
            value = self.real()
            self.tokens.append(Token('real', start, self.p, value, 'value'))
            return value
        if kind == older162.LINK:
            number = self.compact()
            if self.peek() == 0xe5:
                self.p += 1
                size = self.uint()
                self.need(self.p+size <= self.stop, 'end')
                self.p += size
                return number, None
            # An entry of the catalogue list: three fixed bytes and a number.
            self.need(self.b[self.p:self.p+3] == b'\xe8\x01\x6f', 'catalogue link')
            self.p += 3
            return number, self.compact()
        return older162.Reader.item(self, kind)

    def tail(self, o, end):
        """Behind the fields: the closing stamp of an object, or the value of a parameter."""
        if self.p == end:
            return
        if self.b[self.p:self.p+2] == b'\xfe\xf6' and self.p+18 == end:
            self.p += 18
            return
        if self.peek() == 0x80 and self.p+6 == end:
            start = self.p
            self.p += 1
            self.tokens.append(Token('stamp', start, self.p+4, self.uint(), 'tail'))
            o['closing'] = self.byte()
            return
        o['value_flag'] = self.compact()
        o['value_type'] = self.byte()
        self.need(o['value_type'] in older162.VALUE_REAL+older162.VALUE_NUMBER+older162.VALUE_STRING, 'value type')
        o['value_number'] = self.compact()
        if self.peek() == 0xfe:
            self.p += 1
            o['magnitude'] = None
        else:
            o['magnitude'] = self.word('magnitude')
        o['value_at'] = self.p
        if o['value_type'] in older162.VALUE_REAL:
            o['value_at'] = self.p                 # where the number of a parameter stands
            o['value'] = self.real()
        elif o['value_type'] in older162.VALUE_NUMBER:
            o['value'] = self.compact()
        else:
            o['value'] = self.word('text')
        # What closes a value differs: nothing, a long stamp, or a number and one byte. The byte is
        # 49 in R21 whatever the dictionary holds at that index: it is no name.
        if self.b[self.p:self.p+2] == b'\xfe\xf6' and self.p+18 == end:
            self.p += 18
        elif self.p < end:
            self.compact()
            if self.p < end:
                o['closing_byte'] = self.byte()

    def object(self):
        o = dict(at=self.p, fields=[])
        end = self.frame(5)
        self.need(end == self.stop, 'row end')
        o['lead'] = self.byte()
        if o['lead'] == 3:
            # A short row without frames of its own. Its start is read, the rest is kept as it is.
            o['kind'] = self.word('kind')
            o['role'] = self.word('role')
            self.need(self.byte() == 0xea, 'serial')
            start = self.p
            o['serial'] = self.uint()
            self.tokens.append(Token('serial', start, self.p, o['serial'], 'own'))
            o['opaque'] = True
            self.p = end
            return o
        self.header(o)
        # The fields of the first row, the catalogue manager, are not closed one by one.
        self.closed = o['first'] == 0
        inner = self.frame(7)
        while self.peek() != 0xfe:
            o['fields'].append(self.field())
        self.p += 1
        self.need(self.p == inner, 'fields end')
        self.tail(o, end)
        self.need(self.p == end, 'row not read to its end')
        return o

    def link(self, o):
        """The link row of an object that was read with object()."""
        out = dict(at=self.p, owner=None, links={}, spans={})
        end = self.frame(9)
        self.need(end == self.stop, 'row end')
        if o.get('opaque'):
            out['opaque'] = True
            self.p = end
            return out
        head = out['head'] = self.byte()
        if head == 1:
            # An object without a type of its own names its kind here: the catalogue manager.
            out['kind_name'] = self.word('kind')
        else:
            self.need(self.byte() == 1, 'link head')
            out['tag'] = self.compact('tag', 'link')
            if head & 8:
                out['extra'] = self.compact()
            if head & 0x10:
                out['owner'] = self.compact('serial', 'owner')
            if head & 0x40:
                out['position'] = self.compact()
            self.need(not head & ~0x5c and head & 4, 'link head bits')
        inner = self.frame(10)
        self.need(inner == end, 'link frame')
        lists = {f['name']: bool(f['marker'] & LIST) for f in o['fields']}
        types = {f['name']: f['type'] for f in o['fields']}
        while self.peek() != 0xfe:
            name = self.word('name')
            start = self.p
            out['links'][name] = self.targets(lists.get(name), types.get(name))
            out['spans'][name] = (start, self.p)
        self.p += 1
        self.need(self.p == end, 'link row not read to its end')
        return out

    def target(self):
        v = self.peek()
        if v == 0xfd:
            self.p += 1
            serial = self.target()
            return serial, self.word('via')
        if v == 0xe5:
            # A description of 46 bytes and a number in place of a serial.
            self.p += 1
            size = self.uint()
            self.need(self.p+size <= self.stop, 'end')
            self.p += size
            return dict(described=size, number=self.compact())
        if v == 0x7f:
            self.p += 1
            return dict(document=[self.compact() for _ in range(5)])
        return self.compact('serial', 'target')

    def targets(self, is_list, kind):
        if not is_list or self.peek() == 0xfd:
            return self.target()
        count = self.compact()
        if not count:
            return []
        self.compact()
        out = []
        for _ in range(count):
            if kind == LABELLED and self.peek() < 0x34:
                self.p += 1     # a mark in front of an input or output of a relation
            if self.peek() == 0xfb:
                self.p += 1
            out.append(self.target())
            # Behind each entry: the identifier its target had when the list was last brought up to date.
            self.compact('ident', 'seen')
        return out


@dataclass
class Spec:
    """The framed specification, cut into its sections. Rows are read on demand."""
    data: bytes
    words: list = field(default_factory=list)

    def __post_init__(self):
        b = self.data
        need = lambda ok, why: (_ for _ in ()).throw(Stop(why, 0)) if not ok else None
        need(b[:4] == b'OSMX', 'not the framed form')
        self.types_at = b.find(b'\x7c\x0c')
        need(self.types_at > 8, 'type table')
        self.directory = struct.unpack_from('<I', b, self.types_at-4)[0]
        need(b[self.directory:self.directory+2] == b'\x7c\x02', 'directory')
        self.dictionary_end = self.directory+struct.unpack_from('<I', b, self.directory+2)[0]
        self.words = self._words()
        types_end = self.types_at+struct.unpack_from('<I', b, self.types_at+2)[0]
        r = Row(b, self.types_at+6, types_end, self.words)
        n = r.compact()
        need(n and (types_end-r.p) % n == 0, 'type records')
        width = (types_end-r.p)//n
        self.types = [b[r.p+i*width:r.p+(i+1)*width] for i in range(n)]
        self.types_count_at = (self.types_at+6, r.p)
        r = Row(b, types_end, len(b), self.words)
        self.count = r.compact()
        self.count_at = (types_end, r.p)
        self.objects_at = r.p
        self.objects_end = r.frame(4)
        self.links_at = self.objects_end
        r.p = self.objects_end
        self.links_end = r.frame(8)
        self.visual_at = self.links_end
        r.p = self.links_end
        self.visual_end = r.frame(11)
        need(b[self.visual_end:self.directory] == b'\xfe', 'end of the sections')
        self.spans, self.link_spans = self._spans(self.objects_at, self.objects_end, 5, True), \
            self._spans(self.links_at, self.links_end, 9, False)
        need(len(self.spans) == len(self.link_spans), 'rows and link rows')

    def _words(self):
        b, p = self.data, self.directory+6
        r = Row(b, p, self.dictionary_end, [])
        out = []
        for _ in range(older162.Reader.compact(r)):
            v = r.byte()
            n = r.uint() if v == 0 else v-1
            out.append(b[r.p:r.p+n])
            r.p += n
        if r.p != self.dictionary_end:
            raise Stop('dictionary', r.p)
        return [w.decode('utf8', 'replace') for w in out]

    def _spans(self, start, end, code, closed):
        b, p, out = self.data, start+6, []
        stop = end-1 if closed else end
        while p < stop:
            if b[p:p+2] != bytes((0x7c, code)):
                raise Stop(f'frame {code:02x}', p)
            q = p+struct.unpack_from('<I', b, p+2)[0]
            if not p+6 <= q <= stop:
                raise Stop('frame length', p)
            out.append((p, q))
            p = q
        if closed and b[p:p+1] != b'\xde' or p != stop:
            raise Stop('end of a section', p)
        return out

    def row(self, index):
        """Object, link row and tokens of the row at this position. Raises Stop where a byte is left over."""
        a, b = self.spans[index]
        r = Row(self.data, a, b, self.words)
        o = r.object()
        c, d = self.link_spans[index]
        k = Row(self.data, c, d, self.words)
        link = k.link(o)
        o['frames'], link['frames'] = r.frames, k.frames
        return o, link, r.tokens, k.tokens

    def visual(self):
        """Per row the span of its display attributes and the words in it, or Stop."""
        r = Row(self.data, self.visual_at, len(self.data), self.words)
        end = r.frame(11)
        out = []
        for _ in self.spans:
            start, r.tokens = r.p, []
            for _ in range(r.compact()):
                label = r.word('label')
                if label not in VISUAL:
                    raise Stop('display attribute '+label, r.p)
                # A colour or a symbol says its own length: 8E, then E6 plus the bytes that follow (H-183).
                if r.p+1 < end and self.data[r.p] == 0x8e and 0xe7 <= self.data[r.p+1] <= 0xfd:
                    r.p += 2+self.data[r.p+1]-0xe6
                else:
                    r.p += VISUAL[label]
            out.append((start, r.p, r.tokens))
        if r.p != end:
            raise Stop('display attributes', r.p)
        return out


def specification(raw):
    streams = {e['type']: e['payload'] for e in profile98.catalog(raw)[0]}
    return streams.get('CATPrtCont')


def measure(spec):
    """How many rows of one specification read completely, and why the others do not."""
    found = Counter()
    try:
        doc = Spec(spec)
    except (Stop, struct.error, IndexError) as exc:
        return Counter({'not cut: '+getattr(exc, 'why', type(exc).__name__): 1})
    found['cut'] = 1
    whole = True
    for i in range(len(doc.spans)):
        found['rows'] += 1
        try:
            o, link, _, _ = doc.row(i)
        except (Stop, struct.error, IndexError) as exc:
            found['row: '+getattr(exc, 'why', type(exc).__name__)] += 1
            whole = False
            continue
        found['rows_read'] += 1
        found['short_rows_kept_as_they_are'] += bool(o.get('opaque'))
    found['every_row_read'] = int(whole)
    return found


def survey(folder):
    total, seen = Counter(), set()
    for path in sorted(p for p in Path(folder).rglob('*') if p.is_file() and p.suffix.lower() == '.catpart'):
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
        if spec is None or spec[:4] != b'OSMX':
            continue
        total['parts'] += 1
        total.update(measure(spec))
    return dict(total)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('path', type=Path, help='a part, or a folder of parts')
    args = parser.parse_args(argv)
    if args.path.is_dir():
        print(json.dumps(survey(args.path), indent=1))
    else:
        print(json.dumps(dict(measure(specification(args.path.read_bytes()))), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
