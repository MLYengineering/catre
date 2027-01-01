"""M6 plate measurements and failures isolated by stream. Generated controls only."""
from importlib.util import find_spec
from math import pi
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless
from zipfile import ZipFile

from catre.check_document import read_regions
from catre.construct import Block
from catre.plate_measure import check
from catre.product import Identity
from catre.q2 import create_q2
from catre.scope import allocations
from tools import k24, session2


EXAMPLES = Path(__file__).resolve().parents[1]/'examples'
SMALL = dict(width=140, length=80, height=16)
TWO = dict(SMALL, pocket=(15, 10), hole=(-44, 21, 10), second=(38, -16, 10))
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


def paired(dimensions):
    from catre.generator import pad
    design = pad(dimensions['width'], dimensions['length'], dimensions['height'])
    design = design.pocket(*dimensions['pocket']).hole(*dimensions['hole']).hole(*dimensions['second'])
    return design.build(identity=Identity(1797811200, 19001))[0]


def swapped_charts():
    """Exchange one half-wall descriptor per Hole, leaving the triangle data intact."""
    raw = paired(TWO)
    a, b = [b'\x1a\x00\x33\x33'+pack('>6f', x, y, 8, 0, 0, -5)
            for x, y in ((-44, 21), (38, -16))]
    if raw.count(a) != 2 or raw.count(b) != 2:
        raise ValueError('missing half-wall charts')
    i, j = raw.index(a), raw.index(b)
    changed = bytearray(raw)
    changed[i:i+len(a)], changed[j:j+len(b)] = b, a
    return raw, bytes(changed)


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
        with self.assertRaisesRegex(ValueError, 'requires a first'):
            check(pad, **SMALL, second=(38, -16, 10))
        for overlap in ((-34, 21, 10), (15, 0, 10)):
            with self.assertRaisesRegex(ValueError, 'overlapping'):
                check(pad, **dict(TWO, second=overlap))


@skipUnless(find_spec('scipy'), 'optional triangulator')
class Generated(TestCase):
    def test_equal_volume_distinct_caps(self):
        desired = dict(TWO, second=(38, -16, 14))
        wrong = dict(TWO, hole=(-44, 21, 14))
        a, b = paired(desired), paired(wrong)
        first, other = check(a, **desired), check(b, **wrong)
        self.assertAlmostEqual(first['solid']['volume_mm3'], other['solid']['volume_mm3'])
        self.assertLess(first['solid']['centroid_mm'][0], 0)
        self.assertGreater(other['solid']['centroid_mm'][0], 0)
        self.assertEqual(first['solid']['rims'],
                         [[-44, 21, 5, 0], [-44, 21, 5, 16], [0, 0, 15, 0],
                          [0, 0, 15, 10], [38, -16, 7, 0], [38, -16, 7, 16]])
        self.assertEqual(first['display']['triangles'], 500)
        with self.assertRaisesRegex(ValueError, 'CGM cut'):
            check(b, **desired)
        stale = k24.assemble(read_regions(a), {36: read_regions(b)[36].payload})
        with self.assertRaisesRegex(ValueError, 'display wall chart'):
            check(stale, **desired)

    def test_equal_diameter_chart_swap(self):
        raw, swapped = swapped_charts()
        check(raw, **TWO)
        with self.assertRaisesRegex(ValueError, 'display wall location'):
            check(swapped, **TWO)

    def test_inherited_wall_direction(self):
        regions = read_regions(paired(TWO))
        cgm = bytearray(regions[20].payload)
        # Only the last shell has 13 faces. Its last direction bit is in byte three.
        shell = [f for f in allocations(cgm) if f.kind == 97][-1]
        self.assertEqual(cgm[shell.end-3:shell.end], b'\x01\xff\xff')
        cgm[shell.end-3] ^= 1
        malformed = k24.assemble(regions, {20: bytes(cgm)})
        with self.assertRaisesRegex(ValueError, 'face direction'):
            check(malformed, **TWO)

    def test_fractional_center_at_seam(self):
        from catre.through63 import Through, create
        hole = -34.4, 16.3, 8
        raw = create(Block(142.2, 75.2, 12.3), Through(*hole), Identity(1797811200, 18001))
        report = check(raw, width=142.2, length=75.2, height=12.3, hole=hole)
        self.assertEqual(report['solid']['cuts'], [[-34.4, 16.3, 4, 12.3]])


@skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
class Reader(TestCase):
    @skipUnless(find_spec('scipy'), 'optional triangulator')
    def test_chart_swap_keeps_mesh(self):
        from catpart.geometry.export import export_mesh_with_faces
        raw, swapped = swapped_charts()
        points, triangles = export_mesh_with_faces(raw)[1:3]
        self.assertEqual((len(points), len(triangles)), (248, 500))
        self.assertEqual((points, triangles), tuple(export_mesh_with_faces(swapped)[1:3]))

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
