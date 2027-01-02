"""H-192: the empty part, its first sketch and its first pad, as CATIA writes them.

A framed specification (R19 and later) is read into plain rows and written
back from them: head, type table, rows, link rows, display rows, dictionary.
What is read and written again is the same bytes, so a list of rows is a
complete description of a specification. On that stands the template: the
rows of an empty part, of a sketch and of a pad, with placeholders for
serials, identifiers, stamps and names.

    python3 -m tools.empty192 rows PART                  the rows of a part, as data
    python3 -m tools.empty192 write OUTPUT [options]     a specification from the template
    python3 -m tools.empty192 survey                     the corpus measurement, needs work/spec
"""
import argparse
from collections import Counter, defaultdict
import json
from multiprocessing import Pool
from pathlib import Path
import re
import struct

from tools import early237, older162, profile98, rows172, rows187
from tools.older162 import LIST, Stop

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h192.json'
WORDS = 'NOTHING-CNEXTINFOS-UpdateVersion-StreamBlock-SafeEarlyBlock-StrongEarly'
NONE = 0xffffffff
ERRORS = (Stop, struct.error, IndexError, KeyError, ValueError)
pack = struct.pack
BLOCK = 13


class Refused(ValueError):
    """The rows cannot be written."""


# ---------------------------------------------------------------- bytes to rows

class Plain(rows187.Row):
    """One row, taken apart into plain values. Every byte ends up in one of them, unless it is read `loose`."""
    loose = False

    def stamp(self):
        """A count of events with one byte behind it, or the sixteen bytes of a unique name."""
        if self.b[self.p:self.p+2] == b'\xfe\xf6':
            self.p += 18
            return self.b[self.p-16:self.p].hex()
        return [self.compact(), self.byte()]

    def one(self, kind):
        v = self.peek()
        if kind == older162.REAL:
            value = self.real()
            return value if v == 0xe6 else {0xe7: 1, 0xe8: 0, 0xe9: -1}[v]
        if kind in older162.STRINGS:
            return self.word()
        if kind == older162.LINK:
            number = self.compact()
            if self.peek() == 0xe5:
                self.p += 1
                size = self.uint()
                self.need(self.p+size <= self.stop, 'end')
                self.p += size
                return [number, self.b[self.p-size:self.p].hex()]
            # A short block: E6 plus its length. The two bytes 01 6F carry one more number.
            n = self.byte()-0xe6
            self.need(0 < n < 24 and self.p+n <= self.stop, 'catalogue link')
            self.p += n
            short = self.b[self.p-n:self.p]
            return [number, self.compact()] if short == b'\x01\x6f' else [number, dict(short=short.hex())]
        return older162.Reader.item(self, kind)

    def plain_field(self, closed):
        f = dict(name=self.word(), seen=self.compact())
        state = self.byte()
        self.need(state in (0xe8, 0xe9), 'field')
        f['marker'], f['type'] = self.byte(), self.byte()
        if state == 0xe9:
            f['mode'] = self.byte()
        f['tag'] = self.word()
        if f.get('mode', 0) & 1:
            if self.peek() == 0xfe:
                self.p += 1
            else:
                f['value'] = self.one(f['type'])
            self.need(self.byte() == 0x88, 'description')
            f['about'] = [[self.compact() for _ in range(4)], self.some_names(),
                          [self.one(older162.REAL) for _ in range(self.compact())], self.some_names()]
        elif self.peek() == 0xfe:
            self.p += 1
        elif f['marker'] & LIST:
            n = self.compact()
            if n:
                self.need(self.byte() == 0x81, 'list')
            if f['type'] == older162.BYTES:
                self.need(self.p+n <= self.stop, 'end')
                f['value'] = dict(hex=self.b[self.p:self.p+n].hex())
                self.p += n
            else:
                f['value'] = [self.one(f['type']) for _ in range(n)]
        else:
            f['value'] = self.one(f['type'])
        if closed:
            if self.peek() == 0xfe:
                self.p += 1
            else:
                f['label'] = self.word()
        return f

    def some_names(self):
        count = self.compact()
        return [self.word() for _ in range(0x100000000-count)] if count >= 0xfffffff0 else count

    def plain_object(self):
        o = {}
        end = self.frame(5)
        self.need(end == self.stop, 'row end')
        o['lead'] = self.byte()
        if o['lead'] == 3 and self.loose:           # its start alone is known (H-172). What it holds stays unread
            o.update(kind=self.word(), role=self.word(), flag=0, opaque=True, stamp=None, ident=NONE, changed=NONE, tag=0, fields=[])
            self.need(self.byte() == 0xea, 'serial')
            o['serial'] = self.uint()
            return o
        self.need(o['lead'] in (0, 2), 'a short row')
        head = self.frame(6)
        if self.early:
            self.early_header(o, head)
            o.update(stamp=None, changed=o.pop('second'), made=o.pop('third'))
            return self.plain_fields(o, end)
        o['first'], o['flag'] = self.byte(), self.byte()
        self.need(o['first'] in (0, 1, 8), 'header')
        o['kind'], o['role'] = self.word(), self.word()
        self.need(self.byte() == 0xea, 'serial')
        o['serial'] = self.uint()
        o['stamp'] = self.stamp()
        if o['flag'] & 8:
            o['extra'] = self.compact()
        o['ident'], o['changed'], o['made'] = self.compact(), self.compact(), self.compact()
        o['mark'] = self.byte()
        if o['first'] == 8:
            o['key'] = [self.compact(), self.word()]
        known = len(self.types)
        self.type(o)
        o.pop('brings_type', None)
        if len(self.types) > known:
            o['brings'] = [self.types[-1][0], self.types[-1][1].hex()]
        self.need(self.p == head, 'header end')
        return self.plain_fields(o, end)

    def plain_fields(self, o, end):
        """The fields of the catalogue manager are mostly not closed one by one. In a few parts they are, and `closed` says so."""
        start = self.p
        try:
            return self._plain_fields(o, end, o['first'] != 1)
        except ERRORS:
            if o['first'] != 1:
                raise
            self.p = start
            out = self._plain_fields(o, end, True)
            out['closed'] = True
            return out

    def _plain_fields(self, o, end, closed):
        inner = self.frame(7)
        o['fields'] = []
        while self.peek() != 0xfe:
            o['fields'].append(self.plain_field(closed))
        self.p += 1
        self.need(self.p == inner, 'fields end')
        self.plain_tail(o, end)
        self.need(self.p == end, 'row not read to its end')
        return o

    def plain_tail(self, o, end):
        if self.p == end:
            return
        if self.b[self.p:self.p+2] == b'\xfe\xf6' and self.p+18 == end or self.peek() == 0x80 and self.p+6 == end:
            o['closing'] = self.stamp()
            return
        if end-self.p <= 3 and 0x81 <= self.peek() <= 0xe4:
            back = self.p
            number = self.compact()
            if self.p+1 == end:
                o['closing'] = [number, self.byte()]
                return
            self.p = back
        v = o['parameter'] = dict(flag=self.compact(), type=self.byte(), number=self.compact())
        self.need(v['type'] in older162.VALUE_REAL+older162.VALUE_NUMBER+older162.VALUE_STRING, 'value type')
        if self.peek() == 0xfe:
            self.p += 1
        else:
            v['magnitude'] = self.word()
        v['value'] = self.one(older162.REAL) if v['type'] in older162.VALUE_REAL else \
            self.compact() if v['type'] in older162.VALUE_NUMBER else self.word()
        if self.b[self.p:self.p+2] == b'\xfe\xf6' and self.p+18 == end:
            v['closing'] = self.stamp()
        elif self.p < end:
            # 81 alone, or a stamp: five bytes or one and its last byte.
            if self.p+1 == end:
                v['closing'] = [self.compact()]
            else:
                v['closing'] = [self.compact(), self.byte()]

    def plain_target(self):
        v = self.peek()
        if v == 0xfd:
            self.p += 1
            return [self.plain_target(), self.word()]
        if v == 0xe5:
            self.p += 1
            size = self.uint()
            self.need(self.p+size <= self.stop, 'end')
            self.p += size
            return dict(described=self.b[self.p-size:self.p].hex(), number=self.compact())
        if v == 0x7f:
            self.p += 1
            return dict(document=[self.compact() for _ in range(5)])
        return self.compact()

    def plain_link(self, o):
        out = {}
        end = self.frame(9)
        self.need(end == self.stop, 'row end')
        head = out['head'] = self.byte()
        if self.early == rows187.PACKED:
            self.packed_head(o, out, head)
        elif head in (1, 5):
            out['kind'] = self.word()
            if head == 5:
                out['model'] = self.plain_target()
        else:
            self.need(not head & ~0x5e, 'link head bits')
            if head & 2:
                out['tag'] = self.compact()
                if head & 4:
                    out['model'] = self.plain_target()
            elif head & 4:
                mark = self.byte()
                self.need(mark in (0, 1), 'link head')
                if mark:
                    out['tag'] = self.compact()
                else:
                    out['model'] = self.plain_target()
            if head & 8:
                out['extra'] = self.compact()
            if head & 0x10:
                # An object of another document owns it in a few parts. It is described and has no serial here.
                if self.peek() == 0xe5:
                    out['outside'] = self.plain_target()
                else:
                    out['owner'] = self.compact()
            if head & 0x40:
                out['position'] = self.compact()
        self.need(self.frame(10) == end, 'link frame')
        kinds = {f['name']: (bool(f['marker'] & LIST), f['type']) for f in o['fields']}
        out['links'] = []
        while self.peek() != 0xfe:
            name = self.word()
            is_list, kind = kinds.get(name, (False, None))
            if not is_list or self.peek() == 0xfd:
                out['links'].append([name, self.plain_target()])
                continue
            count, entries = self.compact(), []
            place = self.compact() if count else None
            for _ in range(count):
                if self.peek() == 0xfe:
                    self.p += 1
                    entries.append(None)
                    continue
                e = {}
                if kind == rows172.LABELLED and self.peek() < 0x34:
                    e['mark'] = self.byte()
                if self.peek() == 0xfb:
                    self.p += 1
                    e['fb'] = True
                e['to'] = self.plain_target()
                if e.get('mark') == 9:          # by name, also of an object that is only described
                    e['via'] = self.word()
                e['seen'] = self.compact()
                entries.append(e)
            out['links'].append([name, dict(place=place, entries=entries)])
        self.p += 1
        self.need(self.p == end, 'link row not read to its end')
        return out

    def packed_head(self, o, out, head):
        """The head of a link row of R17 and the first R18, as rows187.packed_link reads it (H-237)."""
        index = head >> 4
        if not index and self.peek() == 0xfd:
            self.p += 1
            index = self.compact()
        self.need(not head & 8 and index == o['tag'], 'link head bits')
        if index:
            out['tag'] = index
        elif self.peek() == 0xe5:
            out['type'] = rows187.record(self).hex()
            self.compact()
        else:
            self.need(self.byte() == 0xfe, 'named kind')
            if self.peek() == 0xfe:
                self.p += 1
            else:
                out['model'] = self.plain_target()
            out['kind_name'] = self.word()
        if head & 1:
            out['model'] = self.plain_target()
        if head & 2:
            out['extra'] = self.compact()
        if head & 4:
            if self.peek() == 0xfe:
                self.p += 1
            else:
                out['owner'] = self.compact()
        if self.peek() == 0xfe:
            self.p += 1
        else:
            out['position'] = self.compact()

    def plain_display(self):
        out = []
        for _ in range(self.compact()):
            out.append([self.word(), *self.shown()])
        return out

    def shown(self):
        """One display value: its kind and what follows. The kinds are those of cadmpeg, section 7.4."""
        kind = self.compact()
        if kind == 0:
            return [None]
        if kind == BLOCK:
            n = self.byte()-0xe6                    # a block says its own length: E6 plus the bytes that follow
            self.need(0 < n < 24, 'display block')
            self.p += n
            return [self.b[self.p-n:self.p].hex()]
        if kind == 12:
            return [kind, [self.shown() for _ in range(self.compact())]]
        return [kind, self.one(older162.REAL) if kind == 6 else self.word() if kind in (11, 14) else self.compact()]


class Loose(Plain):
    """A row that is only read: a short row keeps its start, and R18 has another header. None of this can be written."""
    loose = True


def read(spec, loose=False):
    """A framed specification as plain data. Raises Stop where a byte is left over. `loose` gives the rows alone."""
    if loose:
        doc, types, rows = rows187.Spec(spec), [], []
        kept = None if doc.inline else [[number, body.hex()] for number, body in doc.types]
        for (a, b), (c, d) in zip(doc.spans, doc.link_spans):
            o = Loose(spec, a, b, doc.words, types, doc.inline, doc.early).plain_object()
            o['link'] = dict(owner=None, links=[]) if 'opaque' in o else Loose(spec, c, d, doc.words, types, doc.inline, doc.early).plain_link(o)
            if doc.early and {'kind', 'kind_name', 'type'} & o['link'].keys():
                o['kind'] = o['link'].get('kind') or o['link'].get('kind_name') or early237.kind_of(bytes.fromhex(o['link']['type']))
            rows.append(dict(o, display=[]))
        return dict(rows=rows, types=kept, count=doc.count)
    doc = rows187.Spec(spec)
    r = Plain(spec, 4, len(spec), doc.words)
    out = dict(form=r.compact())
    r.need(r.compact() == 1 and r.byte() == 0 and r.uint() == len(WORDS), 'head')
    r.need(spec[r.p:r.p+len(WORDS)] == WORDS.encode(), 'head')
    r.p += len(WORDS)
    n = r.byte()-1
    out['built'] = spec[r.p:r.p+n].decode('latin1')
    r.p += n
    r.need(r.byte() == 0xe7, 'head')
    out['level'] = r.byte()
    out['more'] = spec[r.p:doc.types_at-4].decode('latin1')
    types = []
    if doc.inline:
        out['types'] = None
    else:
        out['types'] = []
        r.p = doc.types_count_at[1]
        for _ in doc.types:
            number, body = r.compact(), rows187.record(r)
            more = rows187.record(r).hex() if r.peek() == 0xe5 else None
            r.need(more or r.byte() == 0xe6, 'type record end')
            r.need(r.byte() == 0x81, 'type record end')
            out['types'].append([number, body.hex()]+([more] if more else []))
    out['count'] = doc.count
    out['rows'] = rows = []
    for (a, b), (c, d) in zip(doc.spans, doc.link_spans):
        o = Plain(spec, a, b, doc.words, types, doc.inline).plain_object()
        o['link'] = Plain(spec, c, d, doc.words, types, doc.inline).plain_link(o)
        rows.append(o)
    r = Plain(spec, doc.visual_at, len(spec), doc.words)
    end = r.frame(11)
    for o in rows:
        o['display'] = r.plain_display()
    r.need(r.p == end, 'display rows')
    # A word that no row uses: it keeps its place in the dictionary.
    order = []
    Writer(out, order).write()
    spare = [[i, w] for i, w in enumerate(doc.words) if w not in set(order)]
    if spare:
        out['spare'] = spare
    return out


# ---------------------------------------------------------------- rows to bytes

def number(n):
    if not isinstance(n, int) or not 0 <= n <= NONE:
        raise Refused(f'no number: {n!r}')
    return bytes([0x81+n]) if n < 80 else bytes([0xd1+n//256, n % 256]) if n < 5120 else b'\x80'+pack('<I', n)


def real(x):
    if x in (1, 0, -1) and not (x == 0 and str(x).startswith('-')) and not isinstance(x, float):
        return {1: b'\xe7', 0: b'\xe8', -1: b'\xe9'}[x]
    return b'\xe6'+pack('<d', x)


def short(raw):
    return bytes([0xe6+len(raw)])+raw


def frame(code, body):
    return b'\x7c'+bytes([code])+pack('<I', len(body)+6)+body


def record(text):
    body = bytes.fromhex(text)
    return b'\xe5'+pack('<I', len(body))+body


class Writer:
    """Writes the rows in order. The dictionary is filled in the order in which the words come."""
    def __init__(self, doc, order=None):
        self.doc, self.index, self.order = doc, {}, order
        self.spare = dict(map(tuple, doc.get('spare', [])))

    def word(self, text):
        if not isinstance(text, str):
            raise Refused(f'no name: {text!r}')
        if text not in self.index:
            while len(self.index) in self.spare:
                self.index[self.spare[len(self.index)]] = len(self.index)
            self.index[text] = len(self.index)
            if self.order is not None:
                self.order.append(text)
        k = self.index[text]
        return bytes([0x34+k]) if k < 202 else b'\x32'+pack('<I', k+1)

    def stamp(self, s):
        return b'\xfe\xf6'+bytes.fromhex(s) if isinstance(s, str) else number(s[0])+bytes([s[1]])

    def one(self, kind, v):
        if kind == older162.REAL:
            return real(v)
        if kind in older162.STRINGS:
            return self.word(v)
        if kind == older162.LINK:
            return number(v[0])+(record(v[1]) if isinstance(v[1], str) else short(bytes.fromhex(v[1]['short']))
                                 if isinstance(v[1], dict) else b'\xe8\x01\x6f'+number(v[1]))
        return number(v)

    def names(self, found):
        return number(found) if isinstance(found, int) else \
            number(0x100000000-len(found))+b''.join(map(self.word, found))

    def field(self, f, closed):
        out = self.word(f['name'])+number(f['seen'])
        out += bytes([0xe9 if 'mode' in f else 0xe8, f['marker'], f['type']])
        if 'mode' in f:
            out += bytes([f['mode']])
        out += self.word(f['tag'])
        v = f.get('value')
        if 'about' in f:
            out += (b'\xfe' if v is None else self.one(f['type'], v))+b'\x88'
            head, first, reals, last = f['about']
            out += b''.join(map(number, head))+self.names(first)
            out += number(len(reals))+b''.join(map(real, reals))+self.names(last)
        elif v is None:
            out += b'\xfe'
        elif f['marker'] & LIST:
            if f['type'] == older162.BYTES:
                body = bytes.fromhex(v['hex'])
                out += number(len(body))+(b'\x81' if body else b'')+body
            else:
                out += number(len(v))+(b'\x81' if v else b'')
                for item in v:
                    out += self.one(f['type'], item)
        else:
            out += self.one(f['type'], v)
        if closed:
            out += self.word(f['label']) if 'label' in f else b'\xfe'
        return out

    def object(self, o):
        h = bytes([o['first'], o['flag']])+self.word(o['kind'])+self.word(o['role'])+b'\xea'+pack('<I', o['serial'])
        h += self.stamp(o['stamp'])
        if o['flag'] & 8:
            h += number(o['extra'])
        h += number(o['ident'])+number(o['changed'])+number(o['made'])+bytes([o['mark']])
        if o['first'] == 8:
            h += number(o['key'][0])+self.word(o['key'][1])
        if self.doc['types'] is None and 'brings' in o:
            h += record(o['brings'][1])+number(o['brings'][0])
        elif self.doc['types'] is None and o['tag'] not in (0, NONE):
            h += b'\xfd'+number(o['tag'])
        else:
            h += number(o['tag'])
        fields = b''
        for f in o['fields']:
            fields += self.field(f, o['first'] != 1 or o.get('closed', False))
        out = bytes([o['lead']])+frame(6, h)+frame(7, fields+b'\xfe')
        if 'closing' in o:
            s = o['closing']
            out += self.stamp(s)
        elif 'parameter' in o:
            v = o['parameter']
            out += number(v['flag'])+bytes([v['type']])+number(v['number'])
            out += self.word(v['magnitude']) if 'magnitude' in v else b'\xfe'
            out += real(v['value']) if v['type'] in older162.VALUE_REAL else \
                number(v['value']) if v['type'] in older162.VALUE_NUMBER else self.word(v['value'])
            s = v.get('closing')
            if s is not None:
                out += self.stamp(s) if isinstance(s, str) else number(s[0])+bytes(s[1:])
        return frame(5, out)

    def target(self, t):
        if isinstance(t, list):
            return b'\xfd'+self.target(t[0])+self.word(t[1])
        if isinstance(t, dict):
            return b'\x7f'+b''.join(map(number, t['document'])) if 'document' in t else \
                record(t['described'])+number(t['number'])
        return number(t)

    def link(self, o):
        k = o['link']
        out, head = bytes([k['head']]), k['head']
        if head in (1, 5):
            out += self.word(k['kind'])+(self.target(k['model']) if head == 5 else b'')
        else:
            if head & 2:
                out += number(k['tag'])+(self.target(k['model']) if head & 4 else b'')
            elif head & 4:
                out += b'\x01'+number(k['tag']) if 'tag' in k else b'\0'+self.target(k['model'])
            if head & 8:
                out += number(k['extra'])
            if head & 0x10:
                out += self.target(k['outside']) if 'outside' in k else number(k['owner'])
            if head & 0x40:
                out += number(k['position'])
        inner = b''
        for name, to in k['links']:
            inner += self.word(name)
            if not (isinstance(to, dict) and 'entries' in to):
                inner += self.target(to)
                continue
            inner += number(len(to['entries']))
            if to['entries']:
                inner += number(to['place'])
            for e in to['entries']:
                if e is None:
                    inner += b'\xfe'
                    continue
                if 'mark' in e:
                    inner += bytes([e['mark']])
                inner += (b'\xfb' if e.get('fb') else b'')+self.target(e['to'])
                inner += self.word(e['via']) if 'via' in e else b''
                inner += number(e['seen'])
        return frame(9, out+frame(10, inner+b'\xfe'))

    def display(self, o):
        return number(len(o['display']))+b''.join(self.word(label)+self.shown(v) for label, *v in o['display'])

    def shown(self, v):
        if len(v) == 1:
            return number(0) if v[0] is None else number(BLOCK)+short(bytes.fromhex(v[0]))
        kind, value = v
        if kind == 12:
            return number(12)+number(len(value))+b''.join(map(self.shown, value))
        return number(kind)+(real(value) if kind == 6 else self.word(value) if kind in (11, 14) else number(value))

    def write(self):
        d = self.doc
        types = b'\xfe'
        if d['types'] is not None:
            types = b'\x7c\x0c'
            body = number(len(d['types']))
            for n, first, *more in d['types']:
                body += number(n)+record(first)+(record(more[0]) if more else b'\xe6')+b'\x81'
        table = b'\x7c\x03\x07\0\0\0\xfe' if d['types'] is None else frame(12, body)
        objects = frame(4, b''.join(map(self.object, d['rows']))+b'\xde')
        links = frame(8, b''.join(map(self.link, d['rows'])))
        display = frame(11, b''.join(map(self.display, d['rows'])))
        for k in sorted(self.spare):
            if k == len(self.index):
                self.index[self.spare[k]] = k
        words = number(len(self.index))
        for text in self.index:
            raw = text.encode('utf8')
            words += (bytes([len(raw)+1]) if len(raw) < 49 else b'\0'+pack('<I', len(raw)))+raw
        head = b'OSMX'+number(d['form'])+b'\x82\0'+pack('<I', len(WORDS))+WORDS.encode()
        built = d['built'].encode('latin1')
        head += bytes([len(built)+1])+built+b'\xe7'+bytes([d['level']])+d['more'].encode('latin1')
        body = table+number(d['count'])+objects+links+display+b'\xfe'
        return head+pack('<I', len(head)+4+len(body))+body+frame(2, words)


def write(doc):
    return Writer(doc).write()


# ---------------------------------------------------------------- what the rows are called

BASE = ('catalog', 'part', 'set', 'body', 'bag', 'properties', 'volume', 'area', 'mass',
        'xy', 'xy.inner', 'yz', 'yz.inner', 'zx', 'zx.inner')
SKETCH = ('sketch', 'solver', 'support', 'origin', 'h', 'v')
PAD = ('pad', 'solid', 'first', 'first.type', 'first.length', 'second', 'second.type', 'second.length', 'profile',
       'direction', 'symmetry', 'symmetry.active', 'thin1', 'thin2', 'handle1', 'handle2')
SINGLE = {'CATCatalogManager': 'catalog', 'MechanicalPart': 'part', 'DefaultValuesBag': 'bag',
          'MechanicalPartProperties': 'properties', 'VOLUME': 'volume', 'AREA': 'area', 'MASS': 'mass'}
BODIES = ('HybridBody', 'MechanicalTool')
PLANES = ('xy', 'yz', 'zx')
PLANE_NAMES = {'xy-plane': 'xy', 'yz-plane': 'yz', 'zx-plane': 'zx'}
CATALOGS = {'MechMod.feat': ('MechanicalPart', 'MechanicalTool', 'HybridBody', 'GSMTool', 'DefaultValuesBag',
                             'MechanicalPartProperties', 'Solid', 'ConstraintDYS', 'MFparameter'),
            'Literals.feat': ('VOLUME', 'AREA', 'MASS', 'LENGTH', 'RelationSymetric', 'Boolean'),
            'CATHybridShape.feat': ('GSMPlane', 'GSMInternal'),
            'PRTSKETCH.feat': ('PRTSketch',),
            'WF2D.feat': ('SolveManager', 'SketchSupport', '2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection',
                          '2DCircle', '2DLine', '2DPoint'),
            'PartDesign.feat': ('Pad', 'Limit', 'PrismLimitType', 'Profile', 'Axis1')}
CATALOG_OF = {kind: name for name, kinds in CATALOGS.items() for kind in kinds}
FIRST_ID = 6000     # numbers below are counts of changes, those a catalogue starts at included


def links_of(o):
    return {name: to for name, to in o['link']['links']}


def single(o, name):
    """The serial a single link leads to, or None. A link to a field of an object leads to that object."""
    to = links_of(o).get(name) if o else None
    to = to[0] if isinstance(to, list) else to
    return to if isinstance(to, int) else None


def base_labels(rows):
    """serial -> label for the rows every part starts from."""
    out = {}
    for o in rows:
        kind, label = o['kind'], None
        if kind in SINGLE:
            label = SINGLE[kind]
        elif kind in BODIES:
            label = 'body'
        elif kind == 'GSMTool':
            label = 'set'
        elif kind == 'GSMPlane':
            label = PLANE_NAMES.get(o['role'])
        elif kind == 'GSMInternal' and out.get(o['link'].get('owner')) in PLANES:
            label = out[o['link']['owner']]+'.inner'
        if label and label not in out.values():
            out[o['serial']] = label
    return out


def sketch_labels(rows, serial):
    """serial -> label for the six rows a sketch consists of before anything is drawn in it."""
    by = {o['serial']: o for o in rows}
    out = {serial: 'sketch'}
    for o in rows:
        owner = out.get(o['link'].get('owner'))
        label = {('sketch', 'SolveManager'): 'solver', ('sketch', 'SketchSupport'): 'support',
                 ('support', '2DAxis_Origin'): 'origin', ('support', '2DAxis_HDirection'): 'h',
                 ('support', '2DAxis_VDirection'): 'v'}.get((owner, o['kind']))
        if label and label not in out.values():
            out[o['serial']] = label
    return out if by[serial]['kind'] == 'PRTSketch' else {}


def pad_labels(rows, serial):
    by = {o['serial']: o for o in rows}
    pad = by[serial]
    out = {serial: 'pad', single(pad, 'ResultOUT'): 'solid', single(pad, 'Profile'): 'profile',
           single(pad, 'Direction'): 'direction', single(pad, 'SymRel'): 'symmetry',
           single(pad, 'ThickThin1'): 'thin1', single(pad, 'ThickThin2'): 'thin2'}
    for field, name in (('EndLimit', 'first'), ('StartLimit', 'second')):
        limit = single(pad, field)
        out[limit] = name
        out[single(by.get(limit), 'Type')] = name+'.type'
        out[single(by.get(limit), 'Length')] = name+'.length'
    out[single(by.get(single(pad, 'SymRel')), 'active')] = 'symmetry.active'
    for o in rows:
        if o['kind'] == 'MFparameter' and o['link'].get('owner') == serial:
            of = out.get(single(o, 'MAvalue'))
            if of in ('first.length', 'second.length'):
                out[o['serial']] = 'handle'+('1' if of == 'first.length' else '2')
    return {s: n for s, n in out.items() if s is not None}


def circle_label(rows, serial):
    """The circle of a sketch that holds one curve, drawn around the origin of its axes."""
    found = [o for o in rows if o['link'].get('owner') == serial and o['kind'].startswith('2D')]
    names = sketch_labels(rows, serial)
    return {found[0]['serial']: 'circle'} if len(found) == 1 and found[0]['kind'] == '2DCircle' and \
        names.get(single(found[0], 'Center')) == 'origin' else {}


# ---------------------------------------------------------------- rows to a template

def own_type(o, types, brought):
    """[slot of the catalogue in the document, record] of the type a row stands under."""
    if o['tag'] in (0, NONE):
        return None
    return brought.get(o['tag']) if types is None else types[o['tag']-1]


def plain_rows(doc):
    """Rows with their type in place of its number in the table, in the shape R21 writes."""
    brought, out = {}, []
    for o in doc['rows']:
        if 'brings' in o:
            brought[o['tag']] = o['brings']
        o = json.loads(json.dumps(o))
        o['type'] = own_type(o, doc['types'], brought)
        for name in ('tag', 'brings'):
            o.pop(name, None)
        o['link'].pop('tag', None)
        if doc['types'] is None:
            # R19 and R20 say the same with other numbers, and have no second stamp.
            if o['link']['head'] & 2:
                o['link']['head'] = o['link']['head'] & ~2 | 4
            o['mark'] = {2: 3}.get(o['mark'], o['mark'])
        out.append(o)
    return out


def derive(o, label, names, idents):
    """One row with placeholders: $s serial, $i identifier, $t and $u the two stamps, $c changed, $m made,
    $n a count of changes with the number it had, $v a value of the design."""
    o = json.loads(json.dumps(o))
    serial = lambda s: '$s:'+names.get(s, '?') if isinstance(s, int) else s
    o['serial'] = '$s:'+label
    o['stamp'] = '$t:'+label
    if 'closing' in o:
        o['closing'] = '$u:'+label
    if o['ident']:
        o['ident'] = '$i:'+label
    for key, mark in (('changed', '$c:'), ('made', '$m:')):
        if o[key] and o['kind'] != 'PrismLimitType':
            o[key] = mark+label
    if label == 'part':
        o['role'] = '$name'
    if o['type']:
        o['type'] = o['kind']
    if 0 < o.get('extra', 0) < FIRST_ID:
        o['extra'] = f"$n:{o['extra']}"             # the how manieth of its kind

    def target(to):
        return [target(to[0]), to[1]] if isinstance(to, list) else serial(to)
    k = o['link']
    for key in ('owner', 'position'):
        if key in k:
            k[key] = serial(k[key])
    told = {}
    for i, (name, to) in enumerate(k['links']):
        if isinstance(to, dict) and 'entries' in to:
            # What the template does not know, such as what is drawn in a sketch, is left out of its lists.
            to['entries'] = [e for e in to['entries'] if e and not (isinstance(e['to'], int) and e['to'] not in names)]
            told[name] = [e['to'] for e in to['entries'] if isinstance(e['to'], int)]
            for e in to['entries']:
                own = idents.get(e['to']) if isinstance(e['to'], int) else None
                e['to'] = target(e['to'])
                if e['seen'] and e['seen'] == own:
                    e['seen'] = '$i:'+e['to'][3:]
        else:
            told[name] = [to] if isinstance(to, int) else []
            k['links'][i] = [name, target(to)]
    for f in o['fields']:
        by_ident = {idents[s]: names[s] for s in told.get(f['name'], []) if s in names and idents.get(s)}
        if 'mode' in f and f['mode'] == 4 and f.get('value') is None:
            pass                                    # never set in this part: the catalogue's own number
        elif f['marker'] & 0x0c and f['seen'] in by_ident:
            f['seen'] = '$i:'+by_ident[f['seen']]
        elif f['seen'] >= FIRST_ID:
            f['seen'] = '$i:?'
        else:
            f['seen'] = f"$n:{f['seen']}"
        v = f.get('value')
        if f['name'] == 'ShowNoShowStamp':
            f['value'] = '$c:?'
        elif f['name'] in ('DataBloc', 'LastReportName', 'catalogLinks', 'Rev') and v is not None or \
                label == 'bag' and f['name'] != 'CreationRelease':
            f['value'] = '$v:'+('circle' if label == 'circle' else f['name'])
    p = o.get('parameter')
    if p:
        if label in ('first.length', 'second.length'):
            p['value'], p['number'] = '$v:'+label, f"$n:{p['number']}"
        if isinstance(p.get('closing'), list):
            p['closing'] = '$g'
    return o


# ---------------------------------------------------------------- a template against real rows

def unify(t, r, known, path, out):
    """Compare template and row. A placeholder takes the value it meets, and has to meet it again."""
    if isinstance(t, str) and t.startswith('$'):
        if t.startswith('$n:'):
            if not isinstance(r, int) or r >= FIRST_ID:
                out['differs'].append(f'{path}: not a count')
            elif r != int(t[3:]):
                out['counts'].append(path)
            return
        if t in ('$g', '$c:?', '$i:?', '$s:?', '$?'):
            return
        if r is None:
            out['differs'].append(f'{path}: absent')
        elif t in known and known[t] != r:
            out['differs'].append(f'{path}: {t}')
        else:
            known.setdefault(t, r)
        return
    if isinstance(t, dict) and isinstance(r, dict) and set(t) == set(r):
        for key in t:
            unify(t[key], r[key], known, path+'.'+key, out)
    elif isinstance(t, list) and isinstance(r, list) and len(t) == len(r):
        for i, (a, b) in enumerate(zip(t, r)):
            unify(a, b, known, f'{path}[{i}]', out)
    elif t != r or type(t) is not type(r):
        out['differs'].append(path)


def within(t, r, known, path, out):
    """Every entry of the template's list stands in the real one. More may stand there, and the order is noted."""
    places = []
    for a in t:
        to = known.get(a['to'], a['to']) if isinstance(a['to'], str) else a['to']
        at = next((i for i, e in enumerate(r) if e and e['to'] == to), None)
        if at is None:
            out['differs'].append(path+': an entry is not there')
            return
        unify(a, r[at], known, path, out)
        places.append(at)
    if places != sorted(places):
        out['order'].append(path)
    if len(r) > len(t):
        out['longer'].append(path)


def compare(t, r, known, types):
    """What a real row has that its template does not say: a dict of lists, and whether the order is the same."""
    out = dict(differs=[], counts=[], missing=[], extra=[], order=[], longer=[], form='R21')
    for key in ('lead', 'first', 'flag', 'kind', 'role', 'serial', 'ident', 'changed', 'made', 'extra', 'mark', 'key',
                'parameter'):
        if key in t or key in r:
            unify(t.get(key), r.get(key), known, key, out)
    record_ = types.get(t['type']) if t.get('type') else None
    if bool(record_) != bool(r.get('type')):
        out['differs'].append('type')
    elif record_ and r['type'][1][:-8] != record_[:-8]:
        out['form'] = 'other'                       # R23 and later write the same type in a longer way
    for key in ('head', 'owner', 'position', 'extra', 'kind', 'model'):
        unify(t['link'].get(key), r['link'].get(key), known, 'link.'+key, out)
    for what, a, b in (('field', {f['name']: f for f in t['fields']}, {f['name']: f for f in r['fields']}),
                       ('link', links_of(t), links_of(r))):
        for name in a:
            if name not in b:
                out['missing'].append(f'{what} {name}')
            elif what == 'link' and isinstance(a[name], dict) and isinstance(b[name], dict) and 'entries' in a[name] \
                    and 'entries' in b[name]:
                within(a[name]['entries'], b[name]['entries'], known, f'link {name}', out)
            else:
                unify(a[name], b[name], known, f'{what} {name}', out)
        out['extra'] += [f'{what} {name}' for name in b if name not in a]
        if [n for n in a if n in b] != [n for n in b if n in a]:
            out['order'].append(what)
    return out


# ---------------------------------------------------------------- where the types lead

OCTETS = re.compile(rb'\xe0\x03\0\0\0\0"(....)', re.S)
CATALOGUE = re.compile(rb'([\w .-]+\.(?:feat|CATfct))', re.I)


def catalogues(data):
    """Place -> [file, family or generic] of the catalogues in CATDocumentProperty (H-151). The list behind
    the entries names their places, which may have gaps. Place 0 is the document."""
    found, end = [], 0
    for m in OCTETS.finditer(data):
        if m.start() < end:
            continue
        n = struct.unpack('<I', m[1])[0]
        raw = data[m.end():m.end()+3*n]
        if raw[::3] != b';'*n:
            raise Refused('the list of catalogues')
        text, end = raw[2::3], m.end()+3*n
        name = CATALOGUE.findall(text)
        found.append([name[-1].decode('latin1') if name else None, 'family' if text[:2] == b'\x11\x03' else 'generic'])
    places = [struct.unpack('<I', x)[0] for x in re.findall(rb'\$(....)', data[end:], re.S)]
    if len(places)+1 != len(found):
        raise Refused('places of the catalogues')
    return dict(zip([0]+places, found))


def misled(doc, places):
    """Rows whose type record does not start with the place of their catalogue, and links to no generic entry."""
    out = [o['serial'] for o in plain_rows(doc) if o['type'] and o['kind'] in CATALOG_OF and
           places.get(o['type'][0]) != [CATALOG_OF[o['kind']], 'family']]
    links = [n for n, _ in doc['rows'][0]['fields'][0]['value']]
    return out, [n for n in links if places.get(n, [None, None])[1] != 'generic']


# ---------------------------------------------------------------- a template to rows

def fill(t, values):
    """The rows with every placeholder replaced. What is not known is refused."""
    if isinstance(t, str) and t.startswith('$'):
        if t.startswith('$n:'):
            return values.get(t, int(t[3:]))
        if t not in values:
            raise Refused('no value for '+t)
        return values[t]
    if isinstance(t, dict):
        return {k: fill(v, values) for k, v in t.items()}
    if isinstance(t, list):
        return [fill(v, values) for v in t]
    return t


def typed(rows, types, slots):
    """Give every row the place of its type in a table made in the order of first use."""
    table, place = [], {}
    for o in rows:
        kind = o.pop('type')
        if kind is None:
            o['tag'] = NONE
            continue
        if kind not in place:
            table.append([slots[CATALOG_OF[kind]], types[kind]])
            place[kind] = len(table)
        o['tag'] = o['link']['tag'] = place[kind]
    return table


# ---------------------------------------------------------------- the template of this record

def template():
    return json.loads(RECORD.read_text(encoding='utf8'))['template']


def learn(doc, what):
    """The named rows of one real part as template rows, and the types they stand under."""
    rows = plain_rows(doc)
    names = base_labels(rows)
    for o in rows:
        if o['kind'] == 'PRTSketch' and 'sketch' not in names.values():
            names.update(sketch_labels(rows, o['serial']))
            names.update(circle_label(rows, o['serial']))
        if o['kind'] == 'Pad' and 'pad' not in names.values():
            names.update(pad_labels(rows, o['serial']))
    idents = {o['serial']: o['ident'] for o in rows}
    made = {names[o['serial']]: derive(o, names[o['serial']], names, idents) for o in rows
            if names.get(o['serial']) in what}
    types = {o['kind']: o['type'][1] for o in rows if names.get(o['serial']) in what and o['type']}
    base = next(o['ident'] for o in rows if names.get(o['serial']) == 'body')
    first = next(o['closing'][0] for o in rows if o['kind'] == 'CATCatalogManager')
    offsets = {}
    for o in rows:
        label = names.get(o['serial'])
        if label in what:
            at = lambda s: s[0]-first if isinstance(s, list) else None
            offsets[label] = [o['ident']-base if o['ident'] else None, at(o['stamp']), at(o.get('closing'))]
    return made, types, offsets


def on_plane(rows, t, plane):
    """Lead the support of the sketch to a reference plane and lay its two directions in it."""
    o = rows['support']
    for f in o['fields']:
        if f['name'] == 'GenerElts':
            f['seen'] = '$i:'+plane
        if f['name'] == 'DataBloc':
            f['value'] = list(t['planes'][plane])
    o['link']['links'] = [[n, '$s:'+plane if n == 'GenerElts' else to] for n, to in o['link']['links']]


def hold(rows, label, name, kid, seen=True):
    """Put an entry at the end of a list field, with its field in the form of a list that is not empty."""
    o = rows[label]
    f = next(f for f in o['fields'] if f['name'] == name)
    f.pop('mode', None)
    f['seen'] = '$i:'+kid
    entry = dict(to='$s:'+kid, seen='$i:'+kid if seen else 0)
    for n, to in o['link']['links']:
        if n == name:
            to['entries'].append(entry)
            return
    place = [g['name'] for g in o['fields'] if g['name'] in {n for n, _ in o['link']['links']} | {name}].index(name)
    o['link']['links'].insert(place, [name, dict(place=0, entries=[entry])])


def set_link(rows, label, name, to, seen):
    o = rows[label]
    for f in o['fields']:
        if f['name'] == name:
            f.pop('mode', None)
            f['seen'] = seen
    if name not in links_of(o):
        o['link']['links'].append([name, to])
    o['link']['links'] = [[n, to if n == name else was] for n, was in o['link']['links']]


def no_constraints(rows):
    """A solver without a constraint has the field as the catalogue has it, and no link."""
    for f in rows['solver']['fields']:
        if f['name'] == 'Constraints':
            f.update(seen=0, mode=4)
    rows['solver']['link']['links'] = [[n, to] for n, to in rows['solver']['link']['links'] if n != 'Constraints']


def nothing_drawn(rows):
    """What CATIA leaves out of a sketch until something is drawn in it."""
    s = rows['sketch']
    s['fields'] = [f for f in s['fields'] if f['name'] not in ('bloc_children', 'LastReportName')]
    s['link']['links'] = [[n, to] for n, to in s['link']['links'] if n != 'bloc_children']
    for name, to in s['link']['links']:
        if name == '_FtrList':
            to['entries'] = [e for e in to['entries'] if e['to'] != '$s:circle']
    rows['support']['fields'] = [f for f in rows['support']['fields'] if f['name'] not in ('fixed', 'ReportNote')]


def assemble(t, plane=None, pad=False, circle=False, body='HybridBody', open_body=True):
    """Labels in order and template rows of a part: empty, with a sketch on a plane, with a pad on that sketch."""
    rows = {k: json.loads(json.dumps(v)) for k, v in t['rows'].items()}
    order = [label for label in BASE if open_body or label != 'set']
    if body == 'MechanicalTool':
        rows['body'], rows['properties'] = rows['body@tool'], rows['properties@tool']
    if not open_body:
        for name, to in rows['part']['link']['links']:
            if name == '_FtrList':
                to['entries'] = [e for e in to['entries'] if e['to'] != '$s:set']
        set_link(rows, 'part', 'CurrentFeature', '$s:body', '$n:2')
    if plane:
        order += list(SKETCH)+['circle']*circle
        on_plane(rows, t, plane)
        s = rows['sketch']
        if not circle:
            nothing_drawn(rows)
        no_constraints(rows)
        for f in s['fields']:
            if f['name'] == 'Geometries':
                f['seen'] = '$i:v'
        for f in rows['solver']['fields']:
            if f['name'] == 'OutputGeoms':
                f['seen'] = '$i:v'
        hold(rows, 'body', '_FtrList', 'pad' if pad else 'sketch')
        set_link(rows, 'part', 'CurrentFeature', '$s:pad' if pad else '$s:sketch', '$n:4' if pad else '$n:3')
        if not pad:
            s['link']['owner'] = '$s:body'
            s['display'] = [[n, '84c4ff00' if n == 'VPGlobal' else v] for n, v in s['display']]
    if pad:
        order += [label for label in PAD if label in rows]
        if body == 'MechanicalTool':
            set_link(rows, 'body', 'ResultOUT', ['$s:pad', 'ResultOUT'], '$i:solid')
            set_link(rows, 'properties', 'ResultIN', ['$s:body', 'ResultOUT'], '$i:solid')
    return order, rows


def idents_for(order, base):
    """Identifiers in the order in which CATIA gives them out: what is made first, then what depends on it."""
    late = [x for x in ('support', 'solver', 'origin', 'h', 'v', 'sketch', 'profile', 'direction', 'symmetry',
                        'symmetry.active', 'thin1', 'handle1', 'handle2', 'first.length', 'first', 'second', 'pad',
                        'solid') if x in order]
    out, n = {}, base+20
    for label in (['circle'] if 'circle' in order else [])+late:
        out[label] = n = n+1
    return out, n


def instantiate(t, name='Part1', plane=None, pad=None, radius=None, body='HybridBody', open_body=True, now=1600000000,
                event=1000000000, ident=20000, unique='00000001000000015f5e100000000001'):
    """A whole specification as rows, from the template: placeholders replaced, types and serials given out."""
    if pad is not None and radius is None:
        raise Refused('a pad needs a profile')
    order, rows = assemble(t, plane, pad is not None, radius is not None, body, open_body)
    values = {'$name': name, '$g': [0, 73], '$c:?': now}
    late, last = idents_for(order, ident)
    for i, label in enumerate(order):
        off = t['offsets'].get(label) or [None, None, None]
        values['$s:'+label] = i+1
        values['$i:'+label] = late.get(label, ident+(off[0] or 0))
        values['$t:'+label] = [event+(off[1] or 0) if label in BASE else event+100+2*i, 0]
        values['$u:'+label] = [event+off[2] if label in BASE and off[2] is not None else event+101+2*i, 0]
        values['$c:'+label] = values['$m:'+label] = now
    values['$t:catalog'] = unique
    values['$u:catalog'] = [event, 0]
    if plane:
        # What holds a changed object gets a new identifier after it.
        for label in ('body', 'properties', 'part'):
            last += 1
            values['$i:'+label] = last
    slots = dict(t['slots']['pad' if pad is not None else 'sketch' if plane else 'empty'])
    links = slots.pop('links')
    made = []
    for label in order:
        row = rows[label]
        mine = dict(values)
        if label == 'circle':
            mine['$v:circle'] = [0, 0, 0, float(radius), 0, 6.283185307179586, 1]
        if label == 'sketch':
            mine['$v:LastReportName'] = 1
        if label == 'direction':
            mine['$v:Rev'] = 0
        if label == 'first.length':
            mine['$v:first.length'] = float(pad)
        if label == 'second.length':
            mine['$v:second.length'] = 0
        mine['$v:catalogLinks'] = [[n, 0] for n in links]
        row['fields'] = [f for f in row['fields'] if f['name'] != 'ShowNoShowStamp']
        made.append(fill(row, mine))
    table = typed(made, t['types'], slots)
    return dict(form=t['form'], built=t['built'], level=t['level'], more='', types=table, count=len(made), rows=made)


# ---------------------------------------------------------------- measured on the public parts

def verdict(found, real, t):
    if real['flag'] & 4 and not t['flag'] & 4:
        return 'waits for an update'
    if found['differs'] or found['missing']:
        return 'other'
    if found['extra']:
        return 'same, and more fields'
    return 'same, other order' if found['order'] else 'same'


def in_use(plain, names, by):
    """The base rows of a part that holds something: where its lists and its current feature lead is left open."""
    rows = json.loads(json.dumps(plain))
    part, body = (by[next(s for s, n in names.items() if n == x)] for x in ('part', 'body'))
    open_ = lambda to: ['$s:?', '$?'] if isinstance(to, list) else '$s:?'
    at = {name: i for i, (name, _) in enumerate(rows['part']['link']['links'])}
    if 'CurrentFeature' in links_of(part):
        rows['part']['link']['links'][at['CurrentFeature']][1] = open_(links_of(part)['CurrentFeature'])
    if 'set' not in names.values():
        rows['part']['link']['links'][at['_FtrList']][1]['entries'] = [
            e for e in rows['part']['link']['links'][at['_FtrList']][1]['entries'] if e['to'] != '$s:set']
    for label, real in (('part', part), ('body', body), *((n, by[s]) for s, n in names.items() if n == 'set')):
        row, have = rows[label], links_of(real)
        for f in row['fields']:
            if f['name'] in ('_FtrList', 'ResultOUT') and (label == 'part' or f['name'] in have):
                f['seen'] = '$i:?'
                f.pop('mode', None)
                if f['name'] not in links_of(row):
                    row['link']['links'].append([f['name'], dict(place=0, entries=[]) if f['name'] == '_FtrList'
                                                 else open_(have[f['name']])])
    if body['kind'] == 'MechanicalTool':
        for f in rows['properties']['fields']:
            if f['name'] == 'ResultIN':
                f['seen'] = '$i:?'
    return rows


def measure(doc, t):
    """Every base row, every sketch on a reference plane and every pad of one part against the template."""
    rows = plain_rows(doc)
    names = base_labels(rows)
    by = {o['serial']: o for o in rows}
    out, why = Counter(), Counter()
    tool = by[next(s for s, n in names.items() if n == 'body')]['kind'] == 'MechanicalTool'

    def group(labels, wanted, rows_of, about):
        known = {}
        for s, label in labels.items():
            known['$s:'+label] = s
            if by[s]['ident']:
                known['$i:'+label] = by[s]['ident']
        for s, label in labels.items():
            if label not in wanted or label not in rows_of:
                continue
            found = compare(rows_of[label], by[s], known, t['types'])
            v = verdict(found, by[s], rows_of[label])
            out[about, label, v] += 1
            out['type record', found['form'], ''] += 1
            if v in ('other', 'same, and more fields'):
                for key in ('differs', 'missing', 'extra'):
                    for path in found[key]:
                        why[about, label, key+' '+path.split(':')[0]] += 1
        return known

    plain = dict(t['rows'])
    if tool:
        plain['body'], plain['properties'] = plain['body@tool'], plain['properties@tool']
    group(names, BASE, in_use(plain, names, by), 'base')
    order = [names[o['serial']] for o in rows if o['serial'] in names]
    ident = {n: by[s]['ident'] for s, n in names.items()}
    steps = [ident.get(n, 0)-ident['bag'] for n in ('xy.inner', 'xy', 'yz.inner', 'yz', 'zx.inner', 'zx')]
    out['identifiers of the planes', 'after the bag', 'bag +9 to +14' if steps == list(range(9, 15)) else
        'in steps of one' if steps == list(range(steps[0], steps[0]+6)) else 'other'] += 1
    out['order', ' '.join(x for x in order if '.' not in x and x not in ('volume', 'area', 'mass')), ''] += 1
    for o in rows:
        if o['kind'] == 'PRTSketch':
            labels = sketch_labels(rows, o['serial'])
            support = next((s for s, n in labels.items() if n == 'support'), None)
            plane = names.get(single(by.get(support), 'GenerElts'))
            if plane not in PLANES or len(labels) != 6:
                continue
            want = {k: json.loads(json.dumps(v)) for k, v in t['rows'].items() if k in SKETCH}
            on_plane(want, t, plane)
            want['sketch']['link']['owner'] = '$s:?'
            solver = links_of(by[next(s for s, n in labels.items() if n == 'solver')])
            if 'Constraints' not in solver:
                no_constraints(want)
            for f in want['solver']['fields']:
                # Projected geometry and outputs belong to what is drawn, like the constraints.
                if f['name'] == 'OutputGeoms' or f['name'] == 'ImportedGeometries' and f['name'] in solver:
                    f['seen'] = '$i:?'
                    f.pop('mode', None)
            if 'ImportedGeometries' in solver:
                want['solver']['link']['links'].append(['ImportedGeometries', dict(place=0, entries=[])])
            kids = links_of(o).get('_FtrList') or dict(entries=[])
            if all(e is None or e['to'] in labels for e in kids['entries']):
                nothing_drawn(want)
                out['nothing drawn', 'in a sketch', ''] += 1
            drawn = {f['name']: f for f in o['fields']}
            if isinstance(drawn.get('LastReportName', {}).get('value'), int):
                f = drawn['LastReportName']
                out['counted from', 'LastReportName', str(f['seen']-f['value'])] += 1
            for name, to in want['sketch']['link']['links']:
                if isinstance(to, dict):
                    to['entries'] = [e for e in to['entries'] if e['to'] != '$s:circle']
            group({**labels, **{s: n for s, n in names.items() if n in PLANES}}, SKETCH, want, 'sketch')
            place = [f.get('value') for f in by[support]['fields'] if f['name'] == 'DataBloc'][0]
            out['plane', plane, 'as listed' if place == t['planes'][plane] else 'other'] += 1
        elif o['kind'] == 'Pad':
            labels = pad_labels(rows, o['serial'])
            want = {k: json.loads(json.dumps(v)) for k, v in t['rows'].items() if k in PAD}
            want['pad']['link']['owner'] = '$s:?'
            if 'ResultIN' in links_of(o):
                out['pad on', 'a body that holds something', ''] += 1
                continue
            drawn = links_of(by.get(single(o, 'Profile'), dict(link=dict(links=[])))).get('ProfileList')
            drawn = [e['to'] for e in drawn['entries'] if e] if isinstance(drawn, dict) else []
            out['pad on', 'one sketch' if len(drawn) == 1 and isinstance(drawn[0], int) and
                by[drawn[0]]['kind'] == 'PRTSketch' else 'other', ''] += 1
            if len(drawn) != 1 or not isinstance(drawn[0], int) or by[drawn[0]]['kind'] != 'PRTSketch':
                continue
            # A sketch the pad owns stands in its list. One that stays in the body or in a set does not.
            owner = by[drawn[0]]['link'].get('owner')
            of = links_of(o).get('_FtrList') or dict(entries=[])
            listed = drawn[0] in [e['to'] for e in of['entries'] if e]
            out['sketch of a pad', 'owned by the pad' if owner == o['serial'] else 'owned by '+(
                'the body' if names.get(owner) == 'body' else by[owner]['kind'] if owner in by else 'nobody'),
                'listed' if listed else 'not listed'] += 1
            labels = {**labels, drawn[0]: 'sketch'}
            there = set(labels.values())-({'sketch'} if owner != o['serial'] else set())
            for name, to in want['pad']['link']['links']:
                if name == '_FtrList':
                    to['entries'] = [e for e in to['entries'] if e['to'][3:] in there]
            group(labels, PAD, want, 'pad')
            out['pad order', ' '.join(labels[x['serial']] for x in rows if x['serial'] in labels), ''] += 1
    return out, why


def _measure(key):
    from tools import corpus187
    spec = corpus187.spec(key)
    try:
        doc = read(spec)
    except ERRORS:
        return key, None, None, False
    return (key, *measure(doc, _measure.template), write(doc) == spec)


def _start(t):
    _measure.template = t


def sources(held, corpus):
    """The three parts the template is taken from: two empty ones, and the smallest with a pad on one circle."""
    empty, pads = {}, []
    for key in sorted((k for k in held if held[k]['bytes'] < 9500), key=lambda k: (held[k]['bytes'], k)):
        try:
            doc = read(corpus.spec(key))
        except ERRORS:
            continue
        kinds = Counter(o['kind'] for o in doc['rows'])
        if set(kinds) <= set(SINGLE) | set(BODIES) | {'GSMTool', 'GSMPlane', 'GSMInternal'}:
            body = next(k for k in kinds if k in BODIES)
            if not any(f['name'] == 'ShowNoShowStamp' for o in doc['rows'] for f in o['fields']):
                empty.setdefault((body, kinds['GSMTool']), key)
        rows = plain_rows(doc)
        pad = [o for o in rows if o['kind'] == 'Pad']
        sketch = [o for o in rows if o['kind'] == 'PRTSketch']
        if len(pad) == len(sketch) == 1 and circle_label(rows, sketch[0]['serial']):
            names = {n: s for s, n in pad_labels(rows, pad[0]['serial']).items()}
            second = next(o for o in rows if o['serial'] == names['second.length'])
            if not second['parameter']['number'] and len(names) == 16:
                pads.append(key)
    return empty, pads


def slots_of(doc):
    """Where the document lists the catalogues of this part: the number each type record starts with, minus none."""
    out = {'links': [n for n, _ in doc['rows'][0]['fields'][0]['value']]}
    for o in plain_rows(doc):
        if o['type'] and o['kind'] in CATALOG_OF:
            out[CATALOG_OF[o['kind']]] = o['type'][0]
    return out


def teach(corpus):
    """The template as data, from the three sources."""
    empty, pads = sources(corpus.parts({'R21'}), corpus)
    a, b, c = (read(corpus.spec(k)) for k in (empty['HybridBody', 1], empty['MechanicalTool', 0], pads[0]))
    rows, types, offsets = learn(a, BASE)
    other, more, _ = learn(b, ('body', 'properties'))
    rows['body@tool'], rows['properties@tool'] = other['body'], other['properties']
    types.update(more)
    top, more, _ = learn(c, SKETCH+PAD+('circle',))
    rows.update(top)
    types.update(more)
    for plane in PLANES:
        # Set where a plane was hidden and shown by hand: a fresh one does not have it.
        rows[plane]['fields'] = [f for f in rows[plane]['fields'] if f['name'] != 'VisuGraph']
    first, last = slots_of(a), slots_of(c)
    return dict(form=c['form'], built=c['built'], level=c['level'],
                planes=dict(xy=[1, 0, 0, 0, 1, 0, 0, 0, 0], yz=[0, 1, 0, 0, 0, 1, 0, 0, 0],
                            zx=[-1, 0, 0, 0, 0, 1, 0, 0, 0]),
                slots=dict(empty={k: first[k] if k != 'links' else [1, 3, 7] for k in first},
                           sketch={k: v for k, v in last.items() if k != 'PartDesign.feat'}, pad=last),
                types=types, offsets=offsets, rows=rows)


def generated(t):
    """What the shipped parts, written by programs, have that the template does not say."""
    out, why, back, n = defaultdict(Counter), defaultdict(Counter), 0, 0
    for name in ('native', 'features', 'ladder'):
        for path in sorted((ROOT/'examples'/name).glob('*.CATPart')):
            spec = rows172.specification(path.read_bytes())
            n += 1
            try:
                doc = read(spec)
            except ERRORS:
                continue
            back += write(doc) == spec
            found, reasons = measure(doc, t)
            for (about, label, v), c in found.items():
                if about in ('base', 'sketch', 'pad', 'plane', 'sketch of a pad', 'identifiers of the planes'):
                    out[about+' '+label][v] += c
            for (about, label, path_), c in reasons.items():
                why[about+' '+label][path_] += c
    return {'parts': n, 'written back': back, 'rows': {k: dict(sorted(v.items())) for k, v in sorted(out.items())},
            'why': {k: dict(sorted(v.items())) for k, v in sorted(why.items())}}


GROUPS = {'R19 and R20': ('R19', 'R20'), 'R21': ('R21',),
          'R23 to R34': tuple(f'R{n}' for n in range(23, 35))}


def survey(corpus, t, processes=2):
    """Every framed part of R19 and later against the template. The producers it was taken from are left out."""
    held = {k: r for k, r in corpus.parts().items() if r['release'] not in ('R17', 'R18')}
    with Pool(processes, _start, (t,)) as pool:
        got = [g for g in pool.imap_unordered(_measure, sorted(held), chunksize=8) if g[1] is not None]
    empty, pads = sources(corpus.parts({'R21'}), corpus)
    taken = {held[k]['producer'] for k in (empty['HybridBody', 1], empty['MechanicalTool', 0], pads[0])}
    out = {'parts': len(held), 'read': len(got), 'written back': sum(g[3] for g in got),
           'producers the template was taken from': len(taken)}

    def table(keep, prefixes, least=1):
        cells = defaultdict(lambda: [0, set(), set()])
        for key, found, _, _ in got:
            if keep(held[key]):
                for k, n in found.items():
                    if k[0] in prefixes:
                        c = cells[k]
                        c[0] += n
                        c[1].add(held[key]['design_number'])
                        c[2].add(held[key]['producer'])
        rows = defaultdict(dict)
        for (about, label, v), (n, d, p) in sorted(cells.items(), key=lambda kv: -len(kv[1][1])):
            if len(d) >= least:
                rows[about+' '+label][v or 'all'] = dict(rows=n, designs=len(d), producers=len(p))
        return dict(rows)

    for name, releases in GROUPS.items():
        mine = lambda r, s=releases: r['release'] in s and r['producer'] not in taken
        why = defaultdict(lambda: [0, set(), set()])
        for key, _, reasons, _ in got:
            if mine(held[key]):
                for k, n in reasons.items():
                    w = why[k]
                    w[0] += n
                    w[1].add(held[key]['design_number'])
                    w[2].add(held[key]['producer'])
        reasons = defaultdict(list)
        for (about, label, path), (n, d, p) in sorted(why.items(), key=lambda kv: -len(kv[1][1])):
            if len(p) >= 3 and len(reasons[about+' '+label]) < 6:
                reasons[about+' '+label].append([path, n, len(d), len(p)])
        out[name+', other producers'] = dict(
            parts=sum(mine(held[g[0]]) for g in got), rows=table(mine, ('base', 'sketch', 'pad')), why=dict(reasons))
    every = lambda r: True
    out['planes'] = table(every, ('plane',))
    out['a sketch and its pad'] = table(every, ('sketch of a pad',), 3)
    out['order of the base rows'] = table(every, ('order',), 10)
    out['order of the rows of a pad'] = table(every, ('pad order',), 10)
    out['identifiers of the planes'] = table(every, ('identifiers of the planes',))
    out['counted from'] = {name: table(lambda r, s=s: r['release'] in s, ('counted from',), 3) for name, s in
                           GROUPS.items()}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('rows').add_argument('part', type=Path)
    w = sub.add_parser('write')
    w.add_argument('output', type=Path)
    w.add_argument('--plane', choices=PLANES)
    w.add_argument('--radius', type=float)
    w.add_argument('--pad', type=float)
    w.add_argument('--body', choices=BODIES, default='HybridBody')
    w.add_argument('--no-set', action='store_true')
    sub.add_parser('check').add_argument('part', type=Path)
    sub.add_parser('streams').add_argument('part', type=Path)
    sub.add_parser('survey')
    args = parser.parse_args(argv)
    if args.command == 'rows':
        print(json.dumps(read(rows172.specification(args.part.read_bytes())), indent=1))
    elif args.command == 'check':
        found, why = measure(read(rows172.specification(args.part.read_bytes())), template())
        print(json.dumps(dict(rows={' '.join(k): n for k, n in sorted(found.items())},
                              why={' '.join(k): n for k, n in sorted(why.items())}), indent=1))
    elif args.command == 'streams':
        typed_, fixed = profile98.catalog(args.part.read_bytes())
        print(json.dumps(dict(streams={e['type'] or '?': len(e['payload']) for e in typed_} |
                              {k: len(v) for k, v in fixed.items()},
                              catalogues=catalogues(fixed['CATIA1/CATDocumentProperty'])), indent=1))
    elif args.command == 'write':
        made = instantiate(template(), plane=args.plane, radius=args.radius, pad=args.pad, body=args.body,
                           open_body=not args.no_set)
        args.output.write_bytes(write(made))
        print(len(made['rows']), 'rows. The specification only: no geometry, no display, no catalogue list.')
    else:
        from tools import corpus187
        t = teach(corpus187)
        print(json.dumps(dict(template=t, survey=survey(corpus187, t), generated=generated(t))))


if __name__ == '__main__':
    main()
