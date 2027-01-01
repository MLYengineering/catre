"""H-230 control records are synthetic. Full example checks use the CC0 plate."""
from importlib.util import find_spec
from math import cos, pi, sin
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest

from tools import bounds230 as m
from tools.faces215 import Record


def older(family, records):
    data = bytearray()
    index = {}
    for tag, (kind, body) in records.items():
        start = len(data)
        data.extend(body)
        index[tag] = Record(kind, start, start, len(data))
    return m.Older(SimpleNamespace(family=family, records=index, cgm=bytes(data)), None)


def patch():
    axis = bytes([5, 1, 1, 9, 1])+struct.pack('<2d', 0., 1.)+bytes([9, 9])
    grid = struct.pack('<12d', 0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0)
    return b'\x80'+2*axis+b'\x05'+grid+struct.pack('<4d', 1, 1, 1, 1)+bytes(141)


class Ranges(unittest.TestCase):
    def test_interval_across_zero_and_reversal(self):
        for start, stop in ((-.2, .5), (.5, -.2)):
            self.assertEqual(list(m.extrema(1, 0, start, stop)), [0.])
            self.assertEqual(list(m.extrema(0, 1, start, stop)), [])
        self.assertEqual(list(m.extrema(0, 0, -1, 2)), [])
        with self.assertRaisesRegex(m.Open, 'angle_range'):
            list(m.extrema(1, 0, -1, 1000))

    def test_torus_interior(self):
        def at(u, v):
            return ((3+cos(v))*cos(u), (3+cos(v))*sin(u), sin(v))
        torus = SimpleNamespace(scale=(1, 1), x=(1, 0, 0), y=(0, 1, 0), z=(0, 0, 1), at=at)
        ring = [(-.5, -.4), (.5, -.4), (.5, .4), (-.5, .4)]
        sides = list(zip(ring, ring[1:]+ring[:1]))
        self.assertEqual(m.bounds(m.trimmed_rectangle(torus, sides))[1], 4.)
        self.assertLess(m.bounds([at(*p) for p in ring])[1], 4.)
        with self.assertRaisesRegex(m.Open, 'rectangle'):
            m.trimmed_rectangle(torus, sides[:-1]+sides[:1])

    def test_margin_binary32_rounding(self):
        box = (-1., 1., -2., 2., -1024., 1024.)
        stored = struct.unpack('<6f', m.packed(box, .103))
        low, high = m.common_margin(box, stored)
        self.assertLessEqual(low, .103)
        self.assertGreaterEqual(high, .103)
        low, high = m.common_margin(box, (-1.104,)+stored[1:])
        self.assertGreater(low, high)
        self.assertEqual(m.common_margin((0.,)*6, (0.,)*6)[0], 0.)

    def test_one_step_is_not_exact(self):
        points = [(0., 0., 0.), (1., 1., 1.)]
        packed = list(struct.unpack('<6I', m.packed(m.bounds(points), .1)))
        packed[0] += 1
        obs = m.score(points, points, [], struct.unpack('<6f', struct.pack('<6I', *packed)))
        self.assertTrue(obs['one_step'])
        self.assertFalse(obs['exact'])
        with self.assertRaisesRegex(m.Open, 'points'):
            m.bounds([(0., float('nan'), 1.)])


class Absolute(unittest.TestCase):
    def test_named_station_coordinate_is_second(self):
        for family, kind, fmt, arc in [('E5', 14, '<dI', 1), ('AB', 6, '<dB', 5)]:
            data = bytes([130, 129, 130, 130])+struct.pack(fmt, 20., arc)+struct.pack(fmt, -3., arc)
            obj = older(family, {1: (1, b''), 2: (2, b''), 3: (kind, data)})
            self.assertEqual(obj.station(3, 1, [2]), (2, -3., 20.))
            with self.assertRaisesRegex(m.Open, 'station_links'):
                obj.station(3, 2, [1])

    def test_bad_station_arc(self):
        d = bytes([130, 129, 130, 130])+struct.pack('<dIdI', 5, 1, 5, 2)
        obj = older('E5', {1: (1, b''), 2: (2, b''), 3: (14, d)})
        with self.assertRaisesRegex(m.Open, 'station_value'):
            obj.station(3, 1, [2])

    def test_ab_line_constant_coordinate(self):
        def line(mode):
            return bytes([129, 131, mode])+struct.pack('<3d', 5, -2, 1)
        obj = older('AB', {1: (24, line(5)), 2: (24, line(9)), 3: (39, b'')})
        self.assertEqual(obj.line(1), (3, 5., 0., 0., 1., -2., 1.))
        self.assertEqual(obj.line(2), (3, 0., 5., 1., 0., -2., 1.))

    def test_e5_rotated_ellipse(self):
        s = SimpleNamespace(kind=39, x=(1, 0, 0), y=(0, 1, 0), at=lambda u, v: (u, v, 0.))
        d = bytes([129, 130])+struct.pack('<2dII7d', 0, 0, 1, 1, 4, 3, pi/2, 0, 10*pi, 1, 0)
        obj = older('E5', {1: (0x98, d), 2: (0xc8, b'')})
        obj.g = SimpleNamespace(PLANE=39)
        obj.surfaces[2] = s
        found = m.bounds(obj.conic(1, 0, 10*pi))
        for a, b in zip(found, (-3, 3, -4, 4, 0, 0)):
            self.assertAlmostEqual(a, b)
        self.assertGreater(m.bounds(obj.conic(1, 0, pi/2))[0], -3)

    def test_refuse_unresolved_and_truncated(self):
        with self.assertRaisesRegex(m.Open, 'unresolved'):
            older('E5', {1: (0, b'\x81\x82')}).refs(1)
        with self.assertRaisesRegex(m.Open, 'count'):
            older('AB', {1: (0, b'\x82\x81')}).refs(1)


class Patches(unittest.TestCase):
    def test_opposite_grid_edges(self):
        a = m.patch_grid(patch())
        b = tuple(row[::-1] for row in a)
        obs = m.seam_test([a, b], (-.1, 1.1, -.1, 1.1, -.2, .2))
        self.assertTrue(obs['opposite_seams'])
        self.assertFalse(obs['same_seams'] or obs['common_pole_margin'])
        self.assertFalse(m.seam_test([a, a], (-1, 2)*3)['opposite_seams'])

    def test_patch_truncation_and_weight(self):
        data = patch()
        with self.assertRaisesRegex(m.Open, 'patch_size'):
            m.patch_grid(data[:-1])
        with self.assertRaisesRegex(m.Open, 'weights'):
            m.patch_grid(data[:-149]+bytes(8)+data[-141:])
        with self.assertRaisesRegex(m.Open, 'multiplicity'):
            m.patch_grid(data[:22]+b'\0'+data[23:])


@unittest.skipUnless(find_spec('tools.brep206'), 'H-206 missing, see formats/h230.md')
class Geometry(unittest.TestCase):
    def test_plate_and_missing_result(self):
        from tools import brep206
        raw = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
        x = m.Part(raw)
        obs = m.inspect(x, 25, brep206)
        self.assertTrue(obs['exact'])
        self.assertFalse(obs['narrower'] or obs['wider'])
        x.part.results_of[26].clear()
        with self.assertRaisesRegex(m.Open, 'serial_index'):
            m.inspect(x, 25, brep206)
        x.past['results'].pop(54)
        self.assertEqual(m.inspect(x, 25, brep206), dict(missing=1))
        with self.assertRaisesRegex(m.Open, 'not_first'):
            m.inspect(x, 60, brep206)
    def test_two_half_arcs_with_unrelated_mapping_parameters(self):
        from tools import brep206
        # A doubly used circular boundary. The mapping values deliberately span
        # a tiny fraction of the circle. Chart stations cover the whole ring.
        for e5 in (False, True):
            def links(*tags):
                return bytes([128+len(tags), *(128+t for t in tags)])

            def station(mapping, curve, p):
                fmt, one = ('<dI', 1) if e5 else ('<dB', 5)
                return (14 if e5 else 6,
                        links(mapping, curve)+bytes([130])+struct.pack(fmt, p/10, one)+struct.pack(fmt, p, one))

            face, loop, edge, vertex, mapping, circle, plane = (
                (512, 521, 511, 510, 192, 151, 200) if e5 else (95, 98, 94, 93, 36, 25, 39))
            data = b'\x80'+struct.pack('<3d', 1, 2, 3)
            data += bytes([46])+struct.pack('<2d', 1, 1) if e5 else struct.pack('<6d', 1, 0, 0, 0, 1, 0)
            data += struct.pack('<6d', 1, 1, -3, 3, -3, 3)
            arc = links(1)+bytes(16)+(struct.pack('<II', 1, 1) if e5 else b'\x05\x05')
            arc += struct.pack('<5d', 2, 0, 4*pi, 1, 0)
            records = {1: (plane, data), 2: (face, links(1, 4)), 3: (face, links(1, 5)),
                       4: (loop, links(6, 8, 7, 9, 1)), 5: (loop, links(7, 9, 6, 8, 1)),
                       6: (circle, arc), 7: (circle, arc),
                       8: (edge, links(10, 12, 13, 14, 15)+b'!'),
                       9: (edge, links(11, 13, 12, 16, 17)+b'!'),
                       10: (mapping, links(6)), 11: (mapping, links(7)),
                       12: (vertex, b''), 13: (vertex, b''),
                       14: station(10, 6, 0), 15: station(10, 6, 2*pi),
                       16: station(11, 7, 2*pi), 17: station(11, 7, 4*pi)}
            obj = older('E5' if e5 else 'AB', records)
            stage = dict(faces=[dict(path=[2]), dict(path=[3])])
            box = (-1.1, 3.1, -.1, 4.1, 2.9, 3.1)
            result = m.older_result(obj.x, stage, box, brep206)
            self.assertTrue(result['exact'])
            self.assertFalse(result['mapping_instead'] or result['vertices'])
            self.assertEqual((result['edges'], result['changed_parameter']), (2, 3))
            with self.assertRaisesRegex(m.Open, 'edge'):
                m.older_result(obj.x, dict(faces=stage['faces'][:1]), box, brep206)

    def test_multiple_patches_stay_open(self):
        patch = SimpleNamespace(kind=0x34, poles=[])
        h = SimpleNamespace(surfaces={i: patch for i in range(3)})
        geo = SimpleNamespace(walk=lambda _: None, solid=lambda *_: None,
                              shape=lambda *_: h, check=lambda *_: [])
        self.assertEqual(m.compact(SimpleNamespace(cgm=b''), [1], (0.,)*6, geo), {'open_patch': 1})
