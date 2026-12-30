"""M6 plate measurements and failures isolated by stream. Generated controls only."""
from importlib.util import find_spec
from math import pi
from pathlib import Path
from unittest import TestCase, skipUnless
from zipfile import ZipFile

from catre.check_document import read_regions
from catre.construct import Block
from catre.plate_measure import check
from catre.product import Identity
from catre.q2 import create_q2
from tools import k24, session2


EXAMPLES = Path(__file__).resolve().parents[1]/'examples'
SMALL = dict(width=140, length=80, height=16)
LARGE = dict(width=180, length=100, height=25, pocket=(15, 10), hole=(-55, -25, 10))
CASES = (
    ('ladder/L1_block', SMALL, 6, 12),
    ('native/K5_13', dict(SMALL, pocket=(15, 10)), 9, 204),
    ('features/K14_through', dict(SMALL, hole=(-22, 13, 14)), 8, 208),
    ('features/K19_pocket_hole', LARGE, 11, 400),
    ('features/K20_positioned', LARGE, 11, 400),
)


def source(name):
    return (EXAMPLES/(name+'.CATPart')).read_bytes()


class Controls(TestCase):
    def test_four_sequences(self):
        for name, dimensions, faces, triangles in CASES:
            with self.subTest(name=name):
                measured = check(source(name), **dimensions)
                self.assertEqual(measured['solid']['faces'], faces)
                self.assertEqual(measured['display']['triangles'], triangles)
                self.assertFalse(measured['native_edit_verified'])

    def test_signed_centroid_and_curved_volume(self):
        raw = source('features/K20_positioned')
        result = check(raw, **LARGE)
        volume = 450000-2875*pi
        solid = result['solid']
        self.assertAlmostEqual(solid['volume_mm3'], volume)
        self.assertAlmostEqual(solid['centroid_mm'][0], 55*625*pi/volume)
        self.assertAlmostEqual(solid['centroid_mm'][1], 25*625*pi/volume)
        self.assertAlmostEqual(solid['centroid_mm'][2], 12.5+7.5*2250*pi/volume)
        self.assertGreater(result['display']['volume_mm3'], volume)
        for hole in ((55, -25, 10), (-55, 25, 10)):
            with self.assertRaisesRegex(ValueError, 'CGM cut'):
                check(raw, **dict(LARGE, hole=hole))

    def test_stale_solid_and_display(self):
        with ZipFile(session2.SHIPPED/session2.BUNDLE) as z:
            old = z.read('E27_original.CATPart')
            moved = z.read('E27_edited.CATPart')
        target = dict(LARGE, hole=(-50, -25, 10))
        a = check(old, **LARGE)['solid']
        b = check(moved, **target)['solid']
        self.assertEqual(a['volume_mm3'], b['volume_mm3'])
        self.assertLess(b['centroid_mm'][0], a['centroid_mm'][0])
        for slot, layer in ((20, 'CGM cut'), (36, 'display wall chart')):
            stale = k24.assemble(read_regions(moved), {slot: read_regions(old)[slot].payload})
            with self.assertRaisesRegex(ValueError, layer):
                check(stale, **target)

    def test_no_display_and_invalid_cuts(self):
        pad = create_q2(Block(140, 80, 16), Identity(1797811200, 18001))
        with self.assertRaisesRegex(ValueError, 'missing display'):
            check(pad, **SMALL)
        for change in (dict(height=True), dict(hole=(68, 0, 5)), dict(pocket=(5, 16)),
                       dict(hole=(0, 0, 10), pocket=(8, 5)), dict(pocket=(float('nan'), 2))):
            with self.assertRaises(ValueError):
                check(pad, **dict(SMALL, **change))


@skipUnless(find_spec('scipy'), 'optional triangulator')
class Generated(TestCase):
    def test_fractional_center_at_seam(self):
        from catre.through63 import Through, create
        hole = -34.4, 16.3, 8
        raw = create(Block(142.2, 75.2, 12.3), Through(*hole), Identity(1797811200, 18001))
        report = check(raw, width=142.2, length=75.2, height=12.3, hole=hole)
        self.assertEqual(report['solid']['cuts'], [[-34.4, 16.3, 4, 12.3]])


@skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
class Reader(TestCase):
    def test_independent_triangles(self):
        from catpart.geometry.export import export_mesh_with_faces
        from examples.interop.mesh_centroid import measure
        for name, dimensions, _, _ in CASES:
            raw = source(name)
            display = check(raw, **dimensions)['display']
            _, points, triangles, _ = export_mesh_with_faces(raw)
            other = measure(points, triangles)
            self.assertEqual(display['triangles'], len(triangles))
            self.assertAlmostEqual(display['volume_mm3'], other['volume_mm3'])
            for a, b in zip(display['centroid_mm'], other['centroid_mm'], strict=True):
                self.assertAlmostEqual(a, b)
