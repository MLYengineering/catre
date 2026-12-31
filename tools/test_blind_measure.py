"""H-162-holes and H-163 · Measure positioned flat-bottom Holes in a generated plate."""
from importlib.util import find_spec
from math import pi
import os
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
BLIND_PAIR = BASE.blind_hole(*A, 8, number=1).blind_hole(*C, 8, number=3)


def swapped_floor_arcs(raw):
    """Exchange SurfacicReps edge IDs across cuts and between halves on one floor."""
    display = read_regions(read_regions(raw)[36].payload)
    _, edges, *_ = records(display[13].payload)
    arcs = [(tag, circle) for tag, circle, _ in edges if circle and circle[2] == 8]
    if len(arcs) != 4:
        raise ValueError('expected two split floor rims')
    tag, circle = arcs[0]
    for same_floor in (False, True):
        other = next(uid for uid, arc in arcs[1:] if (arc == circle) == same_floor)
        a, b = [pack('<BIH2s', 96, uid, 18, b'37') for uid in (tag, other)]
        if raw.count(a) != 1 or raw.count(b) != 1:
            raise ValueError('ambiguous edge tags')
        i, j = raw.index(a), raw.index(b)
        changed = bytearray(raw)
        changed[i:i+len(a)], changed[j:j+len(b)] = b, a
        yield tag, other, bytes(changed)


class Limits(TestCase):
    def test_blind_is_distinct_from_through(self):
        for depth in (0, -1, True, float('nan'), 20, 21):
            with self.subTest(depth=depth), self.assertRaisesRegex(ValueError, 'blind Hole depth'):
                plate_measure.check(b'', **STOCK, hole=(*B[:3], depth))
            for name in ('hole', 'second', 'third'):
                cuts = dict(hole=(*A, 8), second=B, third=(*C, 13))
                cuts[name] = (*cuts[name][:3], depth)
                with self.subTest(depth=depth, name=name), self.assertRaisesRegex(ValueError, 'blind Hole depth'):
                    plate_measure.check(b'', **STOCK, **cuts)

    @skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
    def test_reference_rejects_through_conversion(self):
        for depth in (20, 21):
            with self.assertRaisesRegex(ValueError, 'blind Hole depth'):
                plate_reference.check({}, **STOCK, hole=(*B[:3], depth))


@skipUnless(find_spec('scipy'), 'optional triangulator')
class BlindMeasure(TestCase):
    def test_equal_floors_keep_their_own_arc_references(self):
        for design, dims in ((BLIND_PAIR, dict(STOCK, hole=(*A, 8), second=(*C, 8))),
                             (BASE.pocket(5, 8).blind_hole(*B), dict(STOCK, pocket=(5, 8), hole=B))):
            raw = design._render(UID)
            measured = plate_measure.check(raw, **dims)
            self.assertEqual(measured['display']['triangles'], 396)
            display = read_regions(read_regions(raw)[36].payload)
            for _, _, swapped in swapped_floor_arcs(raw):
                scene = read_regions(read_regions(swapped)[36].payload)[12].payload
                self.assertEqual(scene, display[12].payload)
                with self.assertRaisesRegex(ValueError, 'display arc incidence'):
                    plate_measure.check(swapped, **dims)

    def test_equal_volume_depth_swap_on_two_blind_holes(self):
        # Mirrored locations also preserve the rounded mesh's volume and Z centroid.
        left = (-C[0], -C[1], C[2])

        def part(d1, d3):
            plan = BASE.pocket(15, 10).blind_hole(*left, d1, number=1).blind_hole(*B)
            raw = plan.blind_hole(*C, d3, number=3)._render(UID)
            dims = dict(FULL, hole=(*left, d1), third=(*C, d3))
            return raw, dims, plate_measure.check(raw, **dims)

        wanted, dims, report = part(13, 8)
        wrong, _, other = part(8, 13)
        for layer in ('solid', 'display'):
            self.assertAlmostEqual(report[layer]['volume_mm3'], other[layer]['volume_mm3'])
            self.assertAlmostEqual(report[layer]['centroid_mm'][2], other[layer]['centroid_mm'][2])
            self.assertGreater(report[layer]['centroid_mm'][0], other[layer]['centroid_mm'][0])
        for slot, reason in ((20, 'CGM cut center'), (36, 'display wall chart')):
            stale = k24.assemble(read_regions(wanted), {slot: read_regions(wrong)[slot].payload})
            with self.assertRaisesRegex(ValueError, reason):
                plate_measure.check(stale, **dims)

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


@skipUnless(find_spec('scipy'), 'optional triangulator')
class ArcReaders(TestCase):
    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_swaps_keep_points_and_triangles(self):
        from catpart.geometry.export import export_mesh_with_faces
        raw = BLIND_PAIR._render(UID)
        points, triangles = export_mesh_with_faces(raw)[1:3]
        self.assertEqual((len(points), len(triangles)), (200, 396))
        for _, _, swapped in swapped_floor_arcs(raw):
            self.assertEqual((points, triangles), tuple(export_mesh_with_faces(swapped)[1:3]))

    @skipUnless(os.getenv('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
    def test_swaps_change_only_the_source_edge_ids(self):
        from tools.reader141 import _read
        exe = os.environ['CATRE_CADMPEG141']
        raw = BLIND_PAIR._render(UID)
        original, findings = _read(exe, raw)
        self.assertFalse(findings)
        for a, b, swapped in swapped_floor_arcs(raw):
            observed, findings = _read(exe, swapped)
            self.assertFalse(findings)
            # Undo precisely the observed exchange, then compare the entire
            # design, geometry and model returned by the reader.
            ids = [f'cgm-edge-support:{tag:06x}' for tag in (a, b)]
            refs = [c['source_object'] for c in observed[1]['curves']
                    if (c.get('source_object') or {}).get('object_id') in ids]
            self.assertCountEqual([ref['object_id'] for ref in refs], ids)
            self.assertNotEqual(observed, original)
            refs[0]['object_id'], refs[1]['object_id'] = refs[1]['object_id'], refs[0]['object_id']
            self.assertEqual(observed, original)
