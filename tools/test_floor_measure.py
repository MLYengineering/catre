"""H-168 · Read a through opening in a moving rectangular Pocket floor."""
from copy import deepcopy
from importlib.util import find_spec
from math import pi
from struct import pack
from unittest import TestCase, skipUnless

from catre import generator, plate_measure
from catre.cgm_check import counted, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.display_check import records
from catre.product import Identity
from tools import k24, plate_reference


START = dict(width=180, length=110, height=20, pocket=(50, 30, 6),
             hole=(-65, 24, 10, 8), second=(-35, 24, 10, 13), third=(10, 4, 10))
DEEPER = dict(START, pocket=(50, 30, 9))
TARGET = dict(DEEPER, height=24, hole=(-65, 24, 10, 12))


class Limits(TestCase):
    def test_only_a_final_circle_strictly_inside_and_deeper_than_the_floor(self):
        base = dict(width=180, length=110, height=20, pocket=(50, 30, 6))
        for request in (dict(hole=(10, 4, 10, 6)), dict(hole=(10, 4, 10), second=(-65, 24, 10)),
                        dict(hole=(20, 4, 10)), dict(hole=(19.998, 4, 10)), dict(hole=(10, -10, 10)),
                        dict(hole=(-27, 4, 10)), dict(hole=(10, 12, 10))):
            with self.subTest(request=request):
                with self.assertRaisesRegex(ValueError, 'overlapping'):
                    plate_measure.check(b'', **base, **request)
                if find_spec('OCP'):
                    with self.assertRaisesRegex(ValueError, 'overlapping'):
                        plate_reference.check({}, **base, **request)


def render(dims):
    design = generator.pad(dims['width'], dims['length'], dims['height']).rectangular_pocket(*dims['pocket'])
    design = design.blind_hole(*dims['hole'], number=1).blind_hole(*dims['second'], number=2)
    return design.floor_hole(*dims['third'])._render(Identity(1797811200, 19001))


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class Measured(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = render(TARGET)
        cls.report = plate_measure.check(cls.raw, **TARGET)

    def test_only_remaining_material_is_cut(self):
        solid = self.report['solid']
        self.assertEqual(solid['rims'][-2:], [[10, 4, 5, 9], [10, 4, 5, 24]])
        for layer in ('solid', 'display'):
            self.assertEqual(self.report[layer]['floor_opening'], [10, 4, 5, 9])
        self.assertAlmostEqual(solid['volume_mm3'], 180*110*24 - 50*30*9 - pi*25*(12+13+15))
        self.assertEqual(solid['topology']['euler'], 0)
        self.assertFalse(self.report['native_edit_verified'])

    def test_only_the_lower_rim_moves_with_pocket_depth(self):
        old, new = render(START), render(DEEPER)
        a = plate_measure.check(old, **START)['solid']
        b = plate_measure.check(new, **DEEPER)['solid']
        self.assertAlmostEqual(a['volume_mm3']-b['volume_mm3'], 3*(50*30-25*pi))
        self.assertEqual(set(map(tuple, a['rims'])) ^ set(map(tuple, b['rims'])),
                         {(10, 4, 5, 6), (10, 4, 5, 9)})
        for slot, layer in ((20, 'CGM'), (36, 'display')):
            stale = k24.assemble(read_regions(new), {slot: read_regions(old)[slot].payload})
            with self.subTest(layer=layer), self.assertRaisesRegex(ValueError, layer):
                plate_measure.check(stale, **DEEPER)

    def test_reject_moved_wall_and_reversed_floor_loop(self):
        # A wrong cylinder origin keeps all local seam and trim values.
        regions = read_regions(self.raw)
        book = objects(regions[20].payload)
        faces, edges, *_ = records(read_regions(regions[36].payload)[13].payload)
        _, _, pair = next(e for e in edges if e[1] == (10, 4, 9, 5))
        floor, = [faces[i][0] for i in pair if not faces[i][1]]
        wall, = [faces[i][0] for i in pair if faces[i][1]]
        chart = payload(book, face_cycles(book, wall)[0][0], 40)
        shifted = chart[:16]+pack('<d', 7.5)+chart[24:]
        self.assertEqual(self.raw.count(chart), 1)
        with self.assertRaisesRegex(ValueError, 'CGM cut center'):
            plate_measure.check(self.raw.replace(chart, shifted), **TARGET)
        # Sense 7 instead of 2 on both half-arcs leaves a closed circle.
        (_, _, opening), _ = counted(floor, payload(book, floor, 95))
        loop = payload(book, opening, 98)
        self.assertEqual(self.raw.count(loop), 1)
        reversed_loop = loop[:-3] + bytes([63]) + loop[-2:]
        with self.assertRaisesRegex(ValueError, 'CGM floor opening'):
            plate_measure.check(self.raw.replace(loop, reversed_loop), **TARGET)

    def test_wrong_display_neighbor_preserves_the_mesh(self):
        nested = read_regions(read_regions(self.raw)[36].payload)
        faces, edges, *_ = records(nested[13].payload)
        tag, arc, pair = next(e for e in edges if e[1] == (10, 4, 9, 5))
        entry = next(i for i, (_, curve, adj) in enumerate(edges) if curve and curve[2] == 0)
        stock, = [i for i in edges[entry][2] if not faces[i][1]]
        wall, = [i for i in pair if faces[i][1]]
        lead = pack('<BIH2s', 96, tag, 18, b'37') + pack('>4f', *arc)
        self.assertEqual(self.raw.count(lead+bytes(pair)), 1)
        wrong = self.raw.replace(lead+bytes(pair), lead+bytes(sorted((stock, wall), reverse=True)))
        self.assertEqual(nested[12].payload, read_regions(read_regions(wrong)[36].payload)[12].payload)
        with self.assertRaisesRegex(ValueError, 'display arc incidence'):
            plate_measure.check(wrong, **TARGET)

    @skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
    def test_reference_checks_lower_rim_even_at_equal_volume(self):
        measured = plate_reference.check(self.report, **TARGET)
        self.assertEqual(measured['rims'][-2:], [[10, 4, 5, 9], [10, 4, 5, 24]])
        wrong = deepcopy(self.report)
        wrong['solid']['rims'][-2][-1] = 0
        with self.assertRaisesRegex(ValueError, 'Open CASCADE rim mismatch'):
            plate_reference.check(wrong, **TARGET)
