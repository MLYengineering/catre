"""H-162 companion · Measure a positioned flat-bottom Hole in a generated plate."""
from importlib.util import find_spec
from math import pi
from struct import pack
from unittest import TestCase, skipUnless

from catre import generator, plate_measure
from catre.cgm_check import face_cycles, objects, payload
from catre.check_document import read_regions
from catre.display_check import records
from catre.product import Identity
from tools import k24, plate_reference


UID = Identity(1797811200, 19001)
STOCK = dict(width=180, length=110, height=20)
A, B, C = (-55, 24, 10), (12, -32, 10, 8), (54, 18, 10)
BASE = generator.pad(**STOCK)
PAIR = BASE.pocket(15, 10).hole(*A, number=1).hole(*C, number=3)
FULL = dict(STOCK, pocket=(15, 10), hole=A, second=B, third=C)


class Limits(TestCase):
    def test_blind_is_distinct_from_through(self):
        for depth in (0, -1, True, float('nan'), 20, 21):
            with self.subTest(depth=depth), self.assertRaisesRegex(ValueError, 'blind Hole depth'):
                plate_measure.check(b'', **STOCK, hole=(*B[:3], depth))
        with self.assertRaisesRegex(ValueError, 'one blind Hole'):
            plate_measure.check(b'', **STOCK, hole=(*A, 10), second=B)
        for first, last in ((B, C), (C, B)):
            with self.assertRaisesRegex(ValueError, 'middle Hole'):
                plate_measure.check(b'', **STOCK, hole=first, second=A, third=last)

    @skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
    def test_reference_rejects_through_conversion(self):
        for depth in (20, 21):
            with self.assertRaisesRegex(ValueError, 'blind Hole depth'):
                plate_reference.check({}, **STOCK, hole=(*B[:3], depth))


@skipUnless(find_spec('scipy'), 'optional triangulator')
class BlindMeasure(TestCase):
    def test_physical_position_with_and_without_pocket(self):
        for pocket in (None, (15, 10)):
            base = BASE.pocket(*pocket) if pocket else BASE
            for first, last in ((False, False), (True, False), (False, True), (True, True)):
                design = base.blind_hole(*B)
                if first:
                    design = design.hole(*A, number=1)
                if last:
                    design = design.hole(*C, number=3)
                cuts = ([A] if first else []) + [B] + ([C] if last else [])
                dims = dict(STOCK, pocket=pocket, **dict(zip(('hole', 'second', 'third'), cuts)))
                with self.subTest(cuts=cuts, pocket=pocket):
                    report = plate_measure.check(design._render(UID), **dims)
                    solid = report['solid']
                    through = first + last
                    removed = 200 + 500*through + (2250 if pocket else 0)
                    self.assertAlmostEqual(solid['volume_mm3'], 396000-pi*removed)
                    self.assertEqual(solid['topology']['euler'], 2-2*through)
                    self.assertIn([12, -32, 5, 8], solid['rims'])
                    self.assertNotIn([12, -32, 5, 20], solid['rims'])
                    self.assertEqual(report['display']['faces'], 9+2*through+(3 if pocket else 0))

    def test_only_depth_changes(self):
        old = PAIR.blind_hole(*B)._render(UID)
        deeper = (*B[:3], 13)
        new = PAIR.blind_hole(*deeper)._render(UID)
        target = dict(FULL, second=deeper)
        before = plate_measure.check(old, **FULL)
        after = plate_measure.check(new, **target)
        self.assertAlmostEqual(before['solid']['volume_mm3']-after['solid']['volume_mm3'], 125*pi)
        for layer in ('solid', 'display'):
            self.assertLess(after[layer]['centroid_mm'][0], before[layer]['centroid_mm'][0])
            self.assertGreater(after[layer]['centroid_mm'][1], before[layer]['centroid_mm'][1])
        for slot, reason in ((20, 'CGM cut center'), (36, 'display wall chart')):
            stale = k24.assemble(read_regions(new), {slot: read_regions(old)[slot].payload})
            with self.assertRaisesRegex(ValueError, reason):
                plate_measure.check(stale, **target)
        # Restore only the old floor plane. Both wall trims still reach 13 mm.
        current, previous = [pack('<3dB2d', 0, 0, z, 238, 1, 1) for z in (13, 8)]
        self.assertEqual(new.count(current), 1)
        with self.assertRaisesRegex(ValueError, 'CGM rim mismatch'):
            plate_measure.check(new.replace(current, previous), **target)
        with self.assertRaisesRegex(ValueError, 'CGM shell coverage'):
            plate_measure.check(new, **dict(FULL, second=B[:3]))

    def test_equal_floors_cannot_trade_locations(self):
        # Equal radius and depth. Swapping the two floor circles preserves the
        # set of rims. Swapping just the display tags preserves every triangle.
        raw = BASE.pocket(5, 8).blind_hole(*B)._render(UID)
        dims = dict(STOCK, pocket=(5, 8), hole=B)
        plate_measure.check(raw, **dims)
        regions = read_regions(raw)
        book = objects(regions[20].payload)
        faces, *_ = records(read_regions(regions[36].payload)[13].payload)
        tags, circles = [], []
        for face, chart, direction in faces:
            paths = face_cycles(book, face)
            if not chart and direction == 255 and len(paths) == 1:
                tags.append(pack('<IH2s', face, 2, b'32'))
                circles.append(payload(book, paths[0][1][0][3], 25))
        for (a, b), reason in ((tags, 'display floor location'), (circles, 'CGM wall and rim')):
            self.assertEqual((raw.count(a), raw.count(b)), (1, 1))
            self.assertEqual(len(a), len(b))
            i, j = raw.index(a), raw.index(b)
            swapped = bytearray(raw)
            swapped[i:i+len(a)], swapped[j:j+len(b)] = b, a
            with self.assertRaisesRegex(ValueError, reason):
                plate_measure.check(bytes(swapped), **dims)

    @skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
    def test_reference_requires_signed_center_and_floor(self):
        raw = PAIR.blind_hole(*B)._render(UID)
        measured = plate_measure.check(raw, **FULL)
        reference = plate_reference.check(measured, **FULL)
        self.assertEqual(reference['rims'], measured['solid']['rims'])
        mirror = dict(FULL, second=(12, 32, 10, 8))
        with self.assertRaisesRegex(ValueError, 'CGM cut center'):
            plate_measure.check(raw, **mirror)
        with self.assertRaisesRegex(ValueError, 'centroid'):
            plate_reference.check(measured, **mirror)
        rims = measured['solid']['rims']
        rims[rims.index([12, -32, 5, 8])][3] = 9
        with self.assertRaisesRegex(ValueError, 'rim mismatch'):
            plate_reference.check(measured, **FULL)
