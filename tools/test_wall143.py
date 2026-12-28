"""H-143. Read the stored through cylinder without an external reader or writer."""
from math import pi
from struct import pack_into
from unittest import TestCase

from catre.check_document import read_regions
from tools import bore56, features123, wall143
from tools.motion115 import Geometry


def _part(key):
    rung = features123.BY_KEY[key]
    return (rung.folder/rung.file).read_bytes()


class Wall(TestCase):
    def test_one_through_cut(self):
        for key, xy, radius, height in [('through', [-22, 13], 7, 16), ('two', [-30, -25], 5, 25),
                                       ('mixed', [-55, -25], 5, 25),
                                       ('positioned', [-55, -25], 5, 25)]:
            with self.subTest(key=key):
                self.assertEqual(wall143.read(_part(key)),
                                 dict(xy_mm=xy, radius_mm=radius, z_mm=[0, height]))

    def test_no_through_cut(self):
        for key in ('rect', 'blind', 'thread', 'counterbore'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                wall143.read(_part(key))

    def test_independent_of_specification_and_display(self):
        raw = _part('positioned')
        blank = bytearray(raw)
        for k in (16, 36):
            region = read_regions(raw)[k]
            blank[region.offset:region.offset+len(region.payload)] = bytes(len(region.payload))
        self.assertEqual(wall143.read(bytes(blank)), wall143.read(raw))

    def test_crossed_trims_keep_sorted_levels(self):
        raw = _part('positioned')
        geo = Geometry(read_regions(raw))
        a, b = [geo.end[t]-24 for t in bore56.trims(raw)[-1]['faces'][0]['curves']]
        bad = bytearray(raw)
        bad[a:a+8], bad[b:b+8] = raw[b:b+8], raw[a:a+8]
        self.assertEqual(bore56.trims(bytes(bad))[-1]['trim_z'], [0, 25])
        with self.assertRaises(ValueError):
            wall143.read(bytes(bad))

    def test_stale_cap_wall_or_seam(self):
        raw = _part('positioned')
        geo = Geometry(read_regions(raw))
        for tag, size, value in [(759, 49, -50), (760, 49, -50), (750, 82, float('nan')),
                                 (752, 8, 11), (765, 24, -10)]:
            bad = bytearray(raw)
            pack_into('<d', bad, geo.end[tag]-size, value)
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                wall143.read(bytes(bad))

    def test_shifted_seam_and_half_rim_keep_extent(self):
        raw = _part('positioned')
        geo = Geometry(read_regions(raw))
        before = bore56.trims(raw)
        for tag, size, values, reason in [(752, 24, (1,), 'seam pair'),
                                          (754, 24, (1,), 'seam pair'),
                                          (757, 16, (1, 1+5*pi), 'rim domain')]:
            bad = bytearray(raw)
            pack_into('<'+len(values)*'d', bad, geo.end[tag]-size, *values)
            with self.subTest(tag=tag):
                self.assertEqual(bore56.trims(bytes(bad)), before)
                with self.assertRaisesRegex(ValueError, reason):
                    wall143.read(bytes(bad))
