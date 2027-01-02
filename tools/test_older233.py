"""H-233. The body of K5.13 written in the older A8/B5 form by this test, and read back. No older CAD file is needed."""
from math import pi
import os
from pathlib import Path
from struct import pack, unpack_from
import unittest

from tools import brep206 as b, older233 as o

ROOT = Path(__file__).resolve().parents[1]
K5 = (ROOT/'examples/native/K5_13.CATPart').read_bytes()


def ident(n):
    """An object ID or a count: below 128 in one byte, else a mask of its bytes that are not zero."""
    if n < 128:
        return bytes([128+n])
    low = [n & 255, n >> 8 & 255, n >> 16]
    return bytes([sum(8 << k for k in range(3) if low[k])])+bytes(x for x in low if x)


def many(tags):
    return ident(len(tags))+b''.join(map(ident, tags))


def one(x):
    return b'\1\0' if x else b'\xff\xff'


def older(book, r):
    """One compact record of K5.13 in the older form. Written from formats/h233.md, without tools.older233."""
    if r.kind in (b.PLANE, b.CYLINDER):
        s = b.surface(book, r.tag)
        head = b'\x80'+pack('<9d', *s.origin, *s.x, *s.y)
        box = pack('<4d', *(s.domain or (-1., 1., -1., 1.)))
        return head+(pack('<2d', 1, 1)+box if r.kind == b.PLANE else pack('<d', s.radius)+box+pack('<3d', 1, 1, 0))
    if r.kind == b.EDGE:
        tags, i = [], 0
        while i < len(r.data)-1:
            t, i = b.token(r.tag, r.data, i)
            tags.append(t)
        return many(tags)+r.data[i:]
    if r.kind in (b.LINE, b.CIRCLE, b.VERTEX):
        (t,), i = b.refs(r, 1)
        rest = r.data[i:]
        if r.kind == b.CIRCLE:
            rest = rest[:16]+b'\5\5'+rest[16:40]+pack('<d', 1 if rest[40] == 1 else -1)+rest[41:]
        return many([t])+rest
    tags, i = b.refs(r)
    rest = r.data[i:]
    if r.kind == b.SHELL:
        word = int.from_bytes(rest[:(len(tags)+11)//8], 'little')
        return many(tags)+ident(len(tags))+b'\5'+b''.join(one(word >> 4+k & 1) for k in range(len(tags)))+b'\3'
    if r.kind == b.LOOP:
        n, j = b.counter(rest, 0)
        word = int.from_bytes(rest[j+1:j+1+(3*n+7)//8], 'little')
        head = bytes([3 if rest[j] & 0x80 else 5, 3 if rest[j] & 0x10 else 5, 3])
        return many(tags)+ident(n)+head+b''.join(one(word >> k & 1) for k in range(3*n))+b'\1'
    if r.kind == b.STATION:
        rows = b''
        for value, arc in b.stations(book, r.tag).values():
            rows += pack('<d', value)+bytes([4*arc+1])
        return many(tags)+ident(len(tags))+rows
    if r.kind in b.WRAPPER:
        if len(tags) != 2:
            return many(tags)+b'\x81\1'+bytes(25)
        size = {1: 48, 2: 64, 3: 80}[rest[1]]
        return many(tags)+b'\x81'+bytes([4*rest[1]+1])+(rest[3:]+bytes(8))[:size]+b'\1'
    return many(tags)+rest


NUMBER = {0x5b: 0x1f4, b.SOLID: 0x20d, b.REGION: 0x201, b.SHELL: 0x208, b.FACE: 0x200, b.LOOP: 0x209, b.EDGE: 0x1ff, b.VERTEX: 0x1fe,
          b.POINT: 0x0d, b.STATION: 0x0e, b.LINE: 0x96, b.CIRCLE: 0x97, 0x23: 0xbf, 0x24: 0xc0, 0x25: 0xc1, b.PLANE: 0xc8, b.CYLINDER: 0xc9}


def oldest(book, r):
    """One compact record of K5.13 in the E5 form: everything wide, lines without a mode, planes without their zeros."""
    data = older(book, r)
    if r.kind == b.PLANE:
        s = b.surface(book, r.tag)
        parts = (*s.x, *s.y)
        mask = sum(1 << k for k, x in enumerate(parts) if x == 0)
        return (b'\x80'+pack('<3d', *s.origin)+bytes([mask])+b''.join(pack('<d', x) for x in parts if x != 0)
                + pack('<2d', 1, 1)+pack('<4d', *(s.domain or (-1., 1., -1., 1.))))
    if r.kind in (b.LINE, b.CIRCLE):
        c = b.pcurve(book, r.tag)
        if r.kind == b.LINE:
            return many([c.support])+pack('<6d', *c.a, *c.b, *c.span)
        return many([c.support])+pack('<2d', *c.a)+pack('<2I', 1, 1)+pack('<5d', c.radius, *c.span, c.turn, 0)
    if r.kind == b.FACE:
        tags, i = o.names(data)
        return data[:i]+one(b.sign(data, i)[0] > 0)
    tags, i = o.names(data) if r.kind != b.PLANE else ([], 0)
    if r.kind == b.SHELL:
        n, j = b.counter(data, i)
        return data[:j]+one(True)+data[j+1:-1]+b'\xff\xff'
    if r.kind == b.LOOP:
        n, j = b.counter(data, i)
        return data[:j]+b''.join(one(x == 5) for x in data[j:j+3])+data[j+3:-1]+bytes(2)
    if r.kind == b.STATION:
        rows = b''.join(pack('<di', value, arc) for value, arc in b.stations(book, r.tag).values())
        return many(tags)+ident(len(tags))+rows
    if r.kind in b.WRAPPER:
        if len(tags) != 2:
            return many(tags)+b'\x81\0\0'+bytes(28)
        return data[:i+1]+bytes([data[i+1] >> 2, 0])+data[i+2:-1]+bytes(4)
    return data


def first(book, r):
    """One compact record of K5.13 as R6 to R17 write it: nothing left out, and the surface of a loop named by the face only."""
    data = oldest(book, r)
    if r.kind == b.PLANE:
        s = b.surface(book, r.tag)
        return b'\x80'+pack('<9d', *s.origin, *s.x, *s.y)+pack('<2d', 1, 1)+pack('<4d', *(s.domain or (-1., 1., -1., 1.)))
    tags, i = o.names(data) if r.kind != b.CYLINDER else ([], 0)
    if r.kind == b.LINE:
        c = b.pcurve(book, r.tag)
        return many(tags)+pack('<8d', *c.a, -6.6e302, *c.b, *c.span, 1)
    if r.kind == b.CIRCLE:
        return data[:-8]
    if r.kind == b.CYLINDER:
        return data[:-8]
    if r.kind == b.FACE:
        return data+b'\0'
    if r.kind == b.EDGE:
        return data[:i]+b'\1\0\x80'
    if r.kind == b.LOOP:
        return many(tags[:-1])+data[i:]
    if r.kind == b.STATION:
        return many(tags)+pack('<I', len(tags))+data[i+len(ident(len(tags))):]
    return data


def journal_first(rows, listed, texts=1):
    """One text and no mark before the numbers."""
    body = b''.join(b'\xe5\x0d\3'+pack('<HII', NUMBER[kind], len(data), tag)+data for tag, kind, data in rows)
    text = b'CXR6'
    out = (pack('<I', len(text))+text)*texts+ident(len(rows))+(many(listed) if listed is not None else b'')+b'\x17\0'+o.ENVELOPE_E5+bytes(4)+pack('<I', len(body))+body
    return b'\1'+pack('<I', len(out))+out


def journal_e5(rows, listed):
    body = b''.join(b'\xe5\x0d\3'+pack('<HII', NUMBER[kind], len(data), tag)+data for tag, kind, data in rows)
    text = b'V5R19'
    out = pack('<I', len(text))+text+b'\3\0'+ident(len(rows))+many(listed)+b'\x17\0'+o.ENVELOPE_E5+bytes(4)+pack('<I', len(body))+body
    return b'\1'+pack('<I', len(out))+out


def journal(rows, listed):
    """B5 frames, or A8 ones where the payload is long, in the envelope of H-210."""
    body = b''
    for tag, kind, data in rows:
        body += (b'\xb5\3'+bytes([kind, len(data)])+pack('<I', tag) if len(data) < 256 else
                 b'\xa8\3'+bytes([kind])+pack('<2I', len(data), tag))+data
    text = b'V5R20'
    head = b''.join(pack('<I', len(text))+text for _ in range(2))+b'\x0b\0'+ident(len(rows))+many(listed)+b'\x17\0'
    out = head+o.ENVELOPE+bytes(4)+pack('<I', len(body))+body
    return b'\1'+pack('<I', len(out))+out


class Translated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book, cls.body = b.shown(K5)
        need, todo = {}, [cls.body.solid.tag]
        while todo:                                          # what the body needs, and nothing else
            tag = todo.pop()
            if tag in need:
                continue
            r = need[tag] = cls.book.records[tag]
            if r.kind in (b.PLANE, b.CYLINDER):
                continue
            if r.kind == b.EDGE:
                i = 0
                while i < len(r.data)-1:
                    t, i = b.token(tag, r.data, i)
                    todo.append(t)
            else:
                todo += b.refs(r, 1 if r.kind in (b.LINE, b.CIRCLE, b.VERTEX) else None)[0]
        group = max(cls.book.records)+1
        cls.rows = [(t, r.kind, older(cls.book, r)) for t, r in sorted(need.items())]+[(group, 0x5b, many([cls.body.solid.tag]))]
        cls.group = group

    def read(self, rows=None, listed=None):
        new, shown, why = o.book(journal(rows or self.rows, [self.group] if listed is None else listed))
        return new, shown, why

    def test_the_same_body_comes_back(self):
        new, shown, why = self.read()
        self.assertEqual((shown, why, b.visible(new)), ((self.group,), {}, [self.body.solid.tag]))
        h = b.shape(new, b.solid(new, self.body.solid.tag))
        self.assertEqual(b.check(h, new), [])
        a, c = h.integrate(), self.body.integrate()
        self.assertAlmostEqual(a['volume'], c['volume'], 6)
        self.assertLess(b.dist(a['centroid'], c['centroid']), 1e-9)
        for tag, place in self.body.places.items():
            self.assertLess(b.dist(place, h.places[tag]), 1e-9)

    def test_the_first_releases(self):
        """R6 to R17: wider records, one text, no mark. The same body, and the list may be missing."""
        kinds = {t: k for t, k, _ in self.rows}
        rows = [(t, k, first(self.book, self.book.records[t]) if t != self.group else d) for t, k, d in self.rows]
        for texts in (1, 2):
            new, shown, why = o.book(journal_first(rows, [self.group], texts))
            self.assertEqual((shown, why, b.visible(new)), ((self.group,), {}, [self.body.solid.tag]))
            h = b.shape(new, b.solid(new, self.body.solid.tag))
            self.assertEqual(b.check(h, new), [])
            self.assertAlmostEqual(h.integrate()['volume'], self.body.integrate()['volume'], 6)
        new, shown, _ = o.book(journal_first(rows, None))
        self.assertEqual((shown, b.solids(new)), ((), [self.body.solid.tag]))
        with self.assertRaisesRegex(b.Open, 'lists no group'):        # not "nothing is shown"
            b.visible(new)
        # A line whose last number is not one, and a loop that no face names, are refused.
        line = next(t for t, k in kinds.items() if k == b.LINE)
        bad = [(t, k, d[:-8]+pack('<d', 2) if t == line else d) for t, k, d in rows]
        self.assertIn(line, o.book(journal_first(bad, [self.group]))[2])
        _, _, why = o.book(journal_first([r for r in rows if r[1] != b.FACE], [self.group]))
        self.assertEqual({t for t, k in kinds.items() if k == b.LOOP}, set(why))

    def test_one_call_reads_every_form(self):
        wide = [(t, k, oldest(self.book, self.book.records[t]) if t != self.group else d) for t, k, d in self.rows]
        for stream in (b.extents(K5)[0], journal(self.rows, [self.group]), journal_e5(wide, [self.group])):
            new = b.read(stream)
            self.assertEqual(b.visible(new), [self.body.solid.tag])
        with self.assertRaises(b.Open):
            b.read(b'\1'+pack('<I', 4)+bytes(4))

    def test_the_count_of_a_part(self):
        from tools import survey240
        got = survey240.table(survey240.count(K5))
        self.assertEqual(got['compact']['files'], {'all': 1, 'show a volume': 1})
        self.assertEqual(got['compact']['shown'], {k: 1 for k in ('volumes', 'product holds', 'placed', 'clean at 0.001 mm', 'clean at 0.01 mm')})
        self.assertEqual(survey240.count(b'no part'), {'no geometry': 1})

    def test_order_and_numbers_of_the_records_do_not_matter(self):
        new, _, _ = self.read(self.rows[::-1])
        h = b.shape(new, b.solid(new, self.body.solid.tag))
        self.assertEqual(b.check(h, new), [])

    def test_every_written_sign_counts(self):
        """Each of the numbers of a shell and of a loop turned on its own is found."""
        for kind in (b.SHELL, b.LOOP):
            at = next(i for i, r in enumerate(self.rows) if r[1] == kind)
            tag, _, data = self.rows[at]
            tags, i = o.names(data)
            n, i = b.counter(data, i)
            wide = data[i:i+2] == b'\1\0' or data[i:i+2] == b'\xff\xff'
            i += (1 if kind == b.SHELL else 3)*(1+wide)
            for k in range(n if kind == b.SHELL else 3*n):
                bad = bytearray(data)
                bad[i+2*k:i+2*k+2] = one(bad[i+2*k] != 1)
                rows = [*self.rows[:at], (tag, kind, bytes(bad)), *self.rows[at+1:]]
                new, _, _ = self.read(rows)
                with self.subTest(kind=kind, number=k):
                    try:
                        found = b.check(b.shape(new, b.solid(new, self.body.solid.tag)), new)
                    except b.Open:
                        found = ['open']
                    self.assertTrue(found)

    def test_the_mark_of_a_cavity(self):
        """Shell and faces turned together are the same walls around a hole: negative, and marked so."""
        at = next(i for i, r in enumerate(self.rows) if r[1] == b.SHELL)
        tag, kind, data = self.rows[at]
        tags, i = o.names(data)
        n, i = b.counter(data, i)
        wide = data[i:i+2] == b'\1\0'
        bad = data[:i]+(b'\xff\xff' if wide else b'\3')+data[i+1+wide:]
        new, _, _ = self.read([*self.rows[:at], (tag, kind, bad), *self.rows[at+1:]])
        s = b.solid(new, self.body.solid.tag)
        self.assertEqual(s.inner, (tag,))
        self.assertAlmostEqual(b.shape(new, s).integrate()['volume'], -self.body.integrate()['volume'], 6)

    def test_a_number_that_is_no_sign_is_refused(self):
        at = next(i for i, r in enumerate(self.rows) if r[1] == b.LOOP)
        tag, kind, data = self.rows[at]
        end = 2 if data[-2:] == bytes(2) else 1
        bad = data[:-2-end]+b'\2\0'+data[-end:]
        new, _, why = self.read([*self.rows[:at], (tag, kind, bad), *self.rows[at+1:]])
        self.assertIn(tag, why)
        with self.assertRaises(b.Open):
            b.solid(new, self.body.solid.tag)


class TranslatedE5(Translated):
    """The same tests on the E5 form."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = [(t, k, oldest(cls.book, cls.book.records[t]) if t != cls.group else d) for t, k, d in cls.rows]

    def read(self, rows=None, listed=None):
        return o.book(journal_e5(rows or self.rows, [self.group] if listed is None else listed))


class Journal(unittest.TestCase):
    ROWS = [(5, 0x5b, b'\x80'), (300, 0x05, b'\x81\x85'), (7, 0x34, bytes(300))]

    def test_frames(self):
        found, shown, wide = o.journal(journal(self.ROWS, [5, 300]))
        self.assertEqual(shown, (5, 300))
        self.assertEqual({t: (r[0], r[3]-r[2]) for t, r in found.items()}, {5: (0x5b, 1), 300: (5, 2), 7: (0x34, 300)})

    def test_damage(self):
        good = journal(self.ROWS, [5])
        twice = journal([*self.ROWS, self.ROWS[0]], [5])
        short = bytearray(good)
        short[-1:] = b''
        for bad in (twice, bytes(short), good+b'\0', good.replace(o.ENVELOPE, b'\xa8\6\x7b')):
            with self.assertRaises(b.Open):
                o.journal(bad)


class Numbers(unittest.TestCase):
    def test_references_come_back(self):
        for tag, target in ((9, 9), (9, 1), (1, 9), (70000, 3), (3, 70000), (2, 9000000)):
            self.assertEqual(b.token(tag, o.back(tag, target), 0)[0], target)

    def test_counts_come_back(self):
        for n in (0, 1, 127, 128, 255, 256, 283, 65536, 70001):
            self.assertEqual(b.counter(o.count(n), 0), (n, len(o.count(n))))

    def test_compact_numbers(self):
        for data, n in ((b'\5', 1), (b'\xfd', 63), (b'\4\x40', 64), (b'\x08\0\1', 256)):
            self.assertEqual(o.number(data, 0), (n, len(data)))

    def test_cylinder_with_a_factor(self):
        """Radius 5 in the chart of radius 2: pi along u is a quarter turn."""
        data = b'\x80'+pack('<9d', 0, 0, 0, 1, 0, 0, 0, 1, 0)+pack('<5d', 5, 0, 4*pi, -1, 1)+pack('<3d', 2.5, 1, 0)
        new = b.Book({1: b.Record(1, b.CYLINDER, 3, 0, 0, 0, o.payload(1, b.CYLINDER, data))}, 0, 0, 0)
        self.assertAlmostEqual(b.surface(new, 1).at(pi, 0)[1], 5, 12)

    def test_short_and_wide_spline_are_the_same(self):
        knots, lanes, second = (0., 1., 3.), [float(k) for k in range(12)], [0.5]*6
        short = b'\x15\1\1\x0d\1'+pack('<3d', *knots)+b'\x19\x0d\x19'+b'\x0d\1'+pack('<12d', *lanes)+b'\5'+pack('<6d', *second)+pack('<2d', 0, 3)+b'\7'
        wide = pack('<5I', 5, 0, 0, 3, 0)+pack('<3d', *knots)+pack('<3I', 6, 3, 6)+pack('<I', 3)+pack('<12d', *lanes)+b'\1\0'+pack('<6d', *second)+pack('<2d', 0, 3)+b'\0\0'
        a, c = (o.payload(2, b.JET, b'\x81\x81'+x) for x in (short, wide))
        self.assertEqual(a, c)
        curve = b.pcurve(b.Book({2: b.Record(2, b.JET, 3, 0, 0, 0, a)}, 0, 0, 0), 2)
        self.assertEqual((curve.support, curve.knots, curve.at(1.)[0]), (1, knots, 1.))


@unittest.skipUnless(os.getenv('CATRE_DEV206') and os.getenv('CATRE_MANIFEST206'), 'no development parts')
class Development(unittest.TestCase):
    def test_counts(self):
        counts = o.survey(os.environ['CATRE_DEV206'], os.environ['CATRE_MANIFEST206'])['counts']
        for c in (counts['A8/B5'], counts['E5']):
            self.assertEqual(c['as often one way as the other'], {'True': c['graphs']})
            self.assertNotIn('False', c['volume positive'])
        self.assertEqual(counts['A8/B5']['without finding'], {'True': counts['A8/B5']['placed']})


if __name__ == '__main__':
    unittest.main()
