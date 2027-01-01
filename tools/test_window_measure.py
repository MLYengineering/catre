"""H-166 · A rotated rectangular Pocket can preserve volume, centroid and circular rims."""
from importlib.util import find_spec
from itertools import product
from math import pi
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless

from catre import generator, plate_measure
from catre.check_document import read_regions
from catre.display_check import records
from catre.product import Identity
from tools import k24, plate_reference


K57 = dict(width=140, length=80, height=16, pocket=(60, 30, 10))
TARGET = dict(width=180, length=110, height=24, pocket=(50, 30, 9),
              hole=(-65, 24, 10, 12), second=(-35, 24, 10, 13), third=(54, 18, 10))
ROTATED = dict(TARGET, pocket=(30, 50, 9))


class Rectangle(TestCase):
    def test_published_k57(self):
        raw = (Path(__file__).resolve().parents[1]/'examples/native/K5_7.CATPart').read_bytes()
        report = plate_measure.check(raw, **K57)
        self.assertEqual(report['solid']['rims'], [])
        self.assertEqual(report['display']['triangles'], 28)
        for layer in ('solid', 'display'):
            self.assertEqual(report[layer]['faces'], 11)
            self.assertEqual(report[layer]['volume_mm3'], 161200)
            self.assertEqual(report[layer]['window_corners'],
                             list(map(list, product((-30, 30), (-15, 15), (0, 10)))))
        with self.assertRaisesRegex(ValueError, 'CGM stock or rectangular Pocket'):
            plate_measure.check(raw, **dict(K57, pocket=(30, 60, 10)))

    def test_rectangular_limits_and_tangency(self):
        for pocket in ((0, 30, 10), (140, 30, 10), (60, 80, 10), (60, 30, 16), (60, 30, True)):
            with self.subTest(pocket=pocket), self.assertRaisesRegex(ValueError, 'rectangular Pocket'):
                plate_measure.check(b'', **dict(K57, pocket=pocket))
        # Blind inside, against a wall, and tangent at the corner along a 3-4-5 triangle.
        for hole in ((1, 2, 10, 8), (35, 0, 10), (-33, 19, 10, 8)):
            with self.subTest(hole=hole), self.assertRaisesRegex(ValueError, 'overlapping'):
                plate_measure.check(b'', **K57, hole=hole)


def _render(dimensions):
    part = generator.pad(dimensions['width'], dimensions['length'], dimensions['height'])
    part = part.rectangular_pocket(*dimensions['pocket']).blind_hole(*dimensions['hole'], number=1)
    part = part.blind_hole(*dimensions['second']).hole(*dimensions['third'])
    return part._render(Identity(1797811200, 19001))


@skipUnless(find_spec('scipy'), 'optional triangulator')
class MixedWindow(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = _render(TARGET)
        cls.report = plate_measure.check(cls.raw, **TARGET)

    def test_rotated_window_preserves_volume_centroid_and_rims(self):
        wrong = _render(ROTATED)
        other = plate_measure.check(wrong, **ROTATED)
        solid = self.report['solid']
        self.assertAlmostEqual(solid['volume_mm3'], 180*110*24-50*30*9-25*pi*(12+13+24))
        self.assertEqual(solid['rims'], other['solid']['rims'])
        self.assertEqual(solid['window_corners'], self.report['display']['window_corners'])
        for layer in ('solid', 'display'):
            self.assertNotEqual(self.report[layer]['window_corners'], other[layer]['window_corners'])
            self.assertAlmostEqual(self.report[layer]['volume_mm3'], other[layer]['volume_mm3'])
            for a, b in zip(self.report[layer]['centroid_mm'], other[layer]['centroid_mm'], strict=True):
                self.assertAlmostEqual(a, b)
        for slot, reason in ((20, 'CGM stock or rectangular Pocket'), (36, 'display rectangular Pocket corners')):
            stale = k24.assemble(read_regions(self.raw), {slot: read_regions(wrong)[slot].payload})
            with self.subTest(slot=slot), self.assertRaisesRegex(ValueError, reason):
                plate_measure.check(stale, **TARGET)

    def test_swapped_rectangular_faces_or_floor_edges_preserve_mesh(self):
        nested = read_regions(read_regions(self.raw)[36].payload)
        faces, edges, *_ = records(nested[13].payload)
        # Four outer walls precede the four cut walls and the rectangular floor.
        walls = [pack('<IH2s', tag, 2, b'32') for tag, _, _ in faces[4:8]]
        floor = [pack('<BIH2s', 96, tag, 2, b'36') for tag, arc, pair in edges if not arc and 8 in pair]
        for tags, reason in ((walls, 'rectangular Pocket normal'), (floor, 'rectangular Pocket edge')):
            self.assertEqual(len(tags), 4)
            a, b = tags[:2]
            self.assertEqual((self.raw.count(a), self.raw.count(b)), (1, 1))
            i, j = self.raw.index(a), self.raw.index(b)
            changed = bytearray(self.raw)
            changed[i:i+len(a)], changed[j:j+len(b)] = b, a
            scene = read_regions(read_regions(bytes(changed))[36].payload)[12].payload
            self.assertEqual(scene, nested[12].payload)
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                plate_measure.check(bytes(changed), **TARGET)

    @skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
    def test_reference_checks_eight_corners_not_just_mass_and_rims(self):
        result = plate_reference.check(self.report, **TARGET)
        self.assertEqual(result['window_corners'], self.report['solid']['window_corners'])
        self.assertEqual(len(result['rims']), 6)
        with self.assertRaisesRegex(ValueError, 'rectangular Pocket corner mismatch'):
            plate_reference.check(self.report, **ROTATED)
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            plate_reference.check({}, **K57, hole=(-33, 19, 10, 8))
