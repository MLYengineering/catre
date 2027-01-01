"""H-238. Serialized through slots on synthetic rectangular and rounded stock."""
from dataclasses import replace
from functools import lru_cache
from importlib.util import find_spec
from math import dist, pi, sin
from struct import pack
from unittest import TestCase, skipUnless

from catre import display, display_check, slot_display, slot_part
from catre.check_document import read_regions
from catre.product import Identity
from tools.test_long_display228 import _external
from tools.test_slot_cgm238 import _stock


@lru_cache(maxsize=3)
def _render(radius, drilled):
    plan = slot_part._local(_stock(radius, drilled))
    raw = slot_part._render(plan, Identity(1600000000, 238, line_id=5120))
    return plan, raw, slot_display.verify(raw, plan)


@skipUnless(find_spec('scipy'), 'requires SciPy')
class SlotDisplay(TestCase):
    def test_closed_rims_and_chord_volume(self):
        for radius, drilled in ((0., False), (0., True), (5., True)):
            with self.subTest(radius=radius, drilled=drilled):
                plan, raw, report = _render(radius, drilled)
                self.assertEqual(len(report['bores']), len(plan.bores))
                self.assertEqual(report['slots'], sorted([*sorted((list(s.start), list(s.end))), s.width]
                                                         for s in plan.slots))
                self.assertEqual(report['euler_characteristic'], 2-2*(len(plan.slots)+len(plan.bores)))
                self.assertLess(report['max_sag_mm'], .1)
                # All these radii fit eight chords per half-turn. The
                # straight portion of each slot remains an exact rectangle.
                unit = 8*sin(pi/8)
                area = 80*60-(4-unit)*radius**2-4*unit*len(plan.bores)
                for s in plan.slots:
                    area -= s.width*dist(s.start, s.end)+unit*(s.width/2)**2
                self.assertAlmostEqual(report['volume_mm3'], area*plan.length, delta=.002)
                self.assertTrue(display.validate_cache(raw, read_regions(raw)))

    def test_one_side_byte_leaves_the_mesh_unchanged(self):
        from tools import brep206, display232
        plan, raw, _ = _render(5., True)
        nested = read_regions(raw)[36]
        regions = read_regions(nested.payload)
        reps = regions[13]
        (view,), _ = display232.read(display232.unpacked(nested.payload))
        body = brep206.shown(raw)[1]
        self.assertEqual(display232.check(view, body, view.tags.group), [])
        faces = display_check.records(reps.payload)[0]
        reversed_planes = [tag for tag, chart, side in faces if not chart and side == 255]
        self.assertEqual(len(reversed_planes), 1+2*len(plan.slots))
        # Skip the stock entrance and select a reversed planar tool wall.
        i = 14
        for tag, chart, side in faces:
            i += 73 if chart else 49
            if tag == reversed_planes[-1]:
                break
        pos = nested.offset+reps.offset+i-1
        self.assertEqual(raw[pos], 255)
        stale = raw[:pos]+bytes([1])+raw[pos+1:]
        data = read_regions(stale)[36].payload
        self.assertEqual(read_regions(data)[12].payload, regions[12].payload)
        (bad,), _ = display232.read(display232.unpacked(data))
        self.assertEqual(display232.check(bad, body, view.tags.group), ['1 faces with the other side'])
        with self.assertRaisesRegex(ValueError, 'display face direction'):
            slot_display.verify(stale, plan)

    def test_equal_volume_move_is_not_the_same_slot(self):
        plan, raw, _ = _render(0., False)
        moved = replace(plan.slots[0], start=(-25, -19), end=(-16, -19))
        with self.assertRaisesRegex(ValueError, 'display slot location'):
            slot_display.verify(raw, replace(plan, slots=(moved, *plan.slots[1:])))

    def test_duplicated_lower_rim_preserves_every_triangle(self):
        plan, raw, _ = _render(0., False)
        nested = read_regions(raw)[36]
        regions = read_regions(nested.payload)
        top, bottom = (pack('>4f', -26., -19., z, 2.) for z in (8., 0.))
        reps = regions[13]
        self.assertEqual(reps.payload.count(top), 1)
        p = nested.offset+reps.offset+reps.payload.index(top)
        wrong = raw[:p]+bottom+raw[p+len(top):]
        self.assertEqual(read_regions(read_regions(wrong)[36].payload)[12].payload, regions[12].payload)
        with self.assertRaisesRegex(ValueError, 'section display rims'):
            slot_display.verify(wrong, plan)

    def test_slot_ends_must_share_both_tangents(self):
        ends = {i: (float(i), 0., 4., 0., 0., -2.) for i in range(4)}
        planes = [(0, 4), (0, 5), (1, 4), (1, 5), (2, 6), (2, 7), (3, 6), (3, 7)]
        self.assertEqual(len(slot_display._slots(ends, [(0, None, pair) for pair in planes])), 2)
        # Exchange one side between equal-radius ends. The same wall
        # records and the same incidence counts now describe no pair.
        planes[0], planes[4] = (0, 6), (2, 4)
        with self.assertRaises(ValueError):
            slot_display._slots(ends, [(0, None, pair) for pair in planes])

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_independent_closed_material_and_runs(self):
        from catpart.geometry.composite import parse_strip_records
        from catpart.geometry.export import export_mesh_with_faces
        from examples.interop.mesh_centroid import measure

        for radius, drilled in ((0., False), (5., True)):
            plan, raw, report = _render(radius, drilled)
            nested = read_regions(read_regions(raw)[36].payload)
            scene = nested[12].payload
            check = display_check.check(scene, nested[13].payload)
            self.assertEqual(check['normal_matches'], report['normals'])
            self.assertEqual(check['edges_with_arc'], 4*(len(plan.slots)+len(plan.bores))+(8 if radius else 0))
            points, triangles, degenerate = _external(scene)
            self.assertEqual((len(points), len(triangles), degenerate),
                             (report['samples'], report['triangles'], 0))
            self.assertAlmostEqual(measure(points, triangles)['volume_mm3'], report['volume_mm3'])
            _, vertices, facets, groups = export_mesh_with_faces(raw)
            self.assertEqual((len(vertices), len(facets), len(groups)),
                             (len(points), len(triangles), report['faces']))
            self.assertAlmostEqual(measure(vertices, facets)['volume_mm3'], report['volume_mm3'])
            records, _ = parse_strip_records(scene, 0, len(scene), len(points))
            self.assertEqual(len(records), report['faces'])
            caps = [(marker, len(runs)) for _, marker, _, runs, _, _ in records if len(runs) > 1]
            self.assertEqual(len(caps), 2)
            self.assertTrue(all(size <= 64 for _, size in caps))
            if drilled:
                self.assertIn(0x4a, {kind for kind, _ in caps})
