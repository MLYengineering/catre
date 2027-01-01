"""H-232. The second reader of CGMGeom: content with parts that CATIA took, and one wrong number or link at a time.

Standard library only. The counts on public parts need the local index and are skipped without it."""
from math import pi
from pathlib import Path
import re
import struct
import unittest

from tools import corpus187, judge232, ring232, swap232
from tools.judge232 import CIRCLE, CYLINDER, EDGE, FACE, GROUP, LEADS, LINE, LOOP, POINT, ROSTER, SHELL, SOLID, STATION, TIE, VERTEX, geometry, judge, walk

EXAMPLES = Path(__file__).resolve().parents[1]/'examples'
L1, L2 = ((EXAMPLES/'ladder'/name).read_bytes() for name in ('L1_block.CATPart', 'L2_through.CATPart'))


class Sound(unittest.TestCase):
    def test_it_shares_no_code(self):
        text = Path(judge232.__file__).read_text()
        self.assertEqual(re.findall(r'^\s*(?:from|import) (?:tools|catre)\b.*', text, re.M), [])

    def test_parts_that_catia_took(self):
        for raw, want in ((L1, [179_200]), (L2, [179_200, 800*pi*4.5, 179_200-800*pi*4.5])):
            found = judge(geometry(raw))
            self.assertEqual((found.bad, found.leads, judge232.frame(raw)), ([], [], []))
            self.assertEqual(len(found.volumes), len(want))
            self.assertGreater(sum(found.asked.values()), 600)

    def test_what_the_writers_write(self):
        for raw in (swap232.write(L1), swap232.write(L2), ring232.write(), ring232.write(layout='native'), ring232.write(built=False), ring232.write(off=True)):
            said = judge232.part(raw)
            self.assertEqual((said['frame'], said['bad'], said['leads']), ([], [], []))
        for size in ((20, 12, 30), (1e4, 9e3, 1e4)):
            self.assertAlmostEqual(judge(geometry(ring232.write(*size))).volumes[0]/ring232.volume(*size), 1, places=9)

    def test_no_stream(self):
        for data in (b'', bytes(100), geometry(L1)[:-20], geometry(L1)[:200]):
            with self.assertRaises(judge232.Unread):
                judge(data)
        with self.assertRaises(judge232.Unread):
            judge232.frame(b'V5_CFV2')


class Wrong(unittest.TestCase):
    """The ring of the general writer, whose records are 31 to 74 for the planes and the last ones for the solid."""
    @classmethod
    def setUpClass(cls):
        cls.cgm = geometry(ring232.write())
        cls.book, cls.shown, _ = walk(cls.cgm)
        cls.solid = next(t for t, r in cls.book.items() if r.kind == SOLID)
        cls.face = next(t for t, r in cls.book.items() if r.kind == FACE and t > cls.solid and cls.book[r.refs[0]].kind == CYLINDER)
        cls.loop = cls.book[cls.face].refs[1]
        cls.edge = cls.book[cls.loop].refs[1]
        cls.station = cls.book[cls.edge].refs[2]
        cls.tie = cls.book[cls.station].refs[0]
        cls.round = next(c for c in cls.book[cls.loop].refs[::2] if cls.book[c].kind == LINE)

    def put(self, tag, at, new):
        """Other bytes behind the references of one record."""
        p = self.book[tag].at+at
        return self.cgm[:p]+new+self.cgm[p+len(new):]

    def turned(self, tag, at, bits):
        return self.put(tag, at, bytes([self.cgm[self.book[tag].at+at] ^ bits]))

    def named(self, tag, k, other):
        """Another record in place of the k-th reference. Both distances take one byte here."""
        r, far = self.book[tag], lambda x: 4*(x-tag-1)+3 if x > tag else 4*(tag-x)+1
        wide = [1 if (x-tag-1 if x > tag else tag-x) < 64 else 2 for x in r.refs]
        self.assertTrue(wide[k] == 1 and far(other) < 256)
        p = r.at-sum(wide[k:])
        return self.cgm[:p]+bytes([far(other)])+self.cgm[p+1:]

    def finds(self, data, *rules):
        found = judge(data)
        self.assertLessEqual(set(rules), set(found.where), found.bad+found.leads)
        self.assertEqual(bool(found.bad), any(r not in LEADS for r in rules))
        return found

    def test_loops_and_sides(self):
        self.finds(self.turned(self.loop, 2, 1), 'bit 2 of a loop', 'a loop with a gap', 'an edge that is not run once each way')
        self.finds(self.turned(self.loop, 2, 2), 'bit 1 of a loop')
        self.finds(self.turned(self.loop, 2, 4), 'bit 2 of a loop')
        self.finds(self.turned(self.loop, 1, 0x11), 'a loop marked as outline where it is a hole, or the other way')
        self.finds(self.put(self.face, 0, b'\xff\xff'), 'an outer loop that runs the wrong way', 'a face without area')
        shell = next(t for t, r in self.book.items() if r.kind == SHELL and self.face in r.refs)
        self.finds(self.turned(shell, 0, 0x10), 'an edge that is not run once each way')
        self.finds(self.put(shell, 0, bytes([self.book[shell].rest[0] ^ 0xf0, self.book[shell].rest[1] ^ 3])), 'a shell that is inside out')

    def test_a_loop_of_a_plane(self):
        """No body stands on it, and no other reader here asks for it."""
        loop = next(t for t, r in self.book.items() if r.kind == LOOP)
        self.assertLess(loop, self.solid)
        self.finds(self.turned(loop, 2, 1), 'a loop with a gap')

    def test_edges(self):
        self.finds(self.turned(self.edge, 0, 3), 'the byte of an edge says another way than its curve')
        other = next(c for c in self.book[self.loop].refs[2::2] if c not in self.book[self.tie].refs)
        self.finds(self.named(self.tie, 0, other), 'a station names a curve that the tie does not')
        self.finds(self.named(self.station, 1, other), 'a station names a curve that the tie does not')
        self.finds(self.put(self.station, 0, struct.pack('<d', 1.)), 'a corner at two places', 'a station with two parameters for one point')

    def test_ties(self):
        high, = struct.unpack_from('<d', self.book[self.tie].rest, 11)
        self.finds(self.put(self.tie, 11, struct.pack('<d', high/2+1)), 'the tie states a range that the edge leaves')
        self.finds(self.put(self.tie, 19, struct.pack('<d', 5.)), 'the tie states another gap than that of its curves')

    def test_ranges_are_leads(self):
        """Native parts leave these too, so they are told apart and make no part bad."""
        found = self.finds(self.put(self.round, 18, struct.pack('<d', 3.)), 'a chart curve ends before its edge')
        self.assertEqual((found.bad, len(found.leads)), ([], 1))
        wall = self.book[self.face].refs[0]
        at = len(self.book[wall].rest)-41
        low, high = struct.unpack_from('<2d', self.book[wall].rest, at+16)
        self.finds(self.put(wall, at+16, struct.pack('<2d', low+500, high+500)), 'a wall ends before its face')
        self.finds(self.put(wall, at-8, struct.pack('<d', 21.)), 'a corner at two places')

    def test_outline(self):
        halves = [t for t, r in self.book.items() if r.kind == EDGE and t < self.solid and r.rest == b'\1']
        other = self.book[halves[1]].refs[0]
        self.finds(self.named(halves[3], 0, other), 'a corner at two places', 'a corner does not list the station of its edge')

    def test_rosters(self):
        corner = self.book[self.edge].refs[0]
        roster = self.book[corner].refs[0]
        self.assertEqual((self.book[corner].kind, self.book[roster].kind), (VERTEX, ROSTER))
        stations = self.book[roster].refs
        self.finds(self.named(roster, stations.index(self.station), stations[stations.index(self.station)-1]), 'a corner does not list the station of its edge')

    def test_boxes_head_and_foot(self):
        box = struct.unpack_from('<6f', self.book[self.shown[-1]].rest, 5)
        self.assertEqual(self.book[self.shown[-1]].kind, GROUP)
        self.finds(self.put(self.shown[-1], 5, struct.pack('<f', box[0]+10)), 'a box that does not hold its corners')
        foot = self.cgm.rindex(struct.pack('<2d', .001, 1e6))
        self.finds(self.cgm[:foot]+struct.pack('<d', 1.)+self.cgm[foot+8:], 'the foot states other tolerances')

    def test_frame_of_the_file(self):
        raw = bytearray(ring232.write())
        raw[int.from_bytes(raw[8:12], 'big')+30] ^= 1
        self.assertEqual(judge232.frame(bytes(raw)), ['the tail says another sum of the streams'])

    def test_a_point_names_one_corner(self):
        """Class 64. Its tail is the number 3, as 03 00 or in short as 0D. Read as a reference it led nowhere in 63 of 512 parts."""
        point = next(r for r in self.book.values() if r.kind == POINT)
        self.assertEqual(([self.book[t].kind for t in point.refs], point.rest), ([VERTEX], b'\3\0'))
        held = swap232.brep206.walk(self.cgm)
        row = next(r for r in held.records.values() if r.kind == POINT)
        self.assertEqual(swap232.links(row), (list(point.refs), b'\3\0'))
        self.assertEqual([(len(refs), rest) for kind, _, refs, _, rest in ring232.records(self.cgm) if kind == POINT], [(1, b'\3\0')])

    def test_every_class_that_it_follows_is_there(self):
        self.assertLessEqual({CIRCLE, LINE, TIE, STATION, ROSTER, CYLINDER}, {r.kind for r in self.book.values()})


@unittest.skipUnless((corpus187.SPEC/'corpus.json').exists(), 'needs the local index of public parts')
class Native(unittest.TestCase):
    def test_no_native_part_leaves_a_rule_that_is_no_lead(self):
        found = swap232.rules(8)
        self.assertGreater(found['read'], 50)
        self.assertEqual({k for k, row in found['rules'].items() if row[1]}-LEADS, set())


if __name__ == '__main__':
    unittest.main()
