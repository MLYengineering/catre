"""H-231. Drive a synthetic convex Pad across edge and Hole counts."""
from dataclasses import replace
from hashlib import sha256
from unittest import TestCase

from catre import feature_groups, polygon_spec
from catre.construct import integer
from catre.section_profile import Corner
from tools import constraints191, graft172, solver77
from tools.test_long_spec228 import _plan, _spec, redirect_y


def _plate(sides, holes):
    # Cut one to four corners of the same stock without moving a Hole.
    corners = (((-32, -20), (-32, -14), (-26, -20)),
               ((32, -20), (22, -20), (32, -15)),
               ((32, 20), (32, 11), (24, 20)),
               ((-32, 20), (-25, 20), (-32, 16)))
    section = tuple(Corner(point) for i, (tip, a, b) in enumerate(corners)
                    for point in ((a, b) if i < sides-4 else (tip,)))
    return replace(_plan(holes, True), section=section)


class SharpSketch(TestCase):
    def test_six_edge_layout_unchanged(self):
        # All seven series lengths, generated at fixed identity before H-231.
        data = b''.join(_spec(_plan(n, True), True) for n in range(1, 8))
        self.assertEqual(sha256(data).hexdigest(),
                         '03be16f71db2396ba6531e24ebe29b4bd316a4c7646ee7f9af2cbdd6d5d6de4c')

    def test_full_rank_across_the_identifier_boundary(self):
        for sides in range(5, 9):
            for holes in (1, 4, 5, 7):
                with self.subTest(sides=sides, holes=holes):
                    plan = _plate(sides, holes)
                    data = _spec(plan, True)
                    report = polygon_spec._verify(data, plan)
                    self.assertEqual(report['outline']['rank'], 6*sides)
                    self.assertEqual(report['outline']['free'], 0)
                    self.assertEqual(report['checked_pad_relations'], 3*sides)
                    self.assertEqual(report['geometric_fits'], 3*sides+2*holes)
                    self.assertEqual(len(feature_groups.read_groups(data)), holes)
                    solver = solver77.Sketches(data, 0).inspect(15)
                    self.assertTrue(solver['indexed'])
                    self.assertEqual(len(solver['dimensions']), 2*sides-4)
                    rotated = replace(plan, section=plan.section[1:]+plan.section[:1])
                    self.assertEqual(_spec(rotated, True), data)

    def test_coincident_endpoints_have_distinct_owners(self):
        plan = _plate(8, 7)
        data = _spec(plan, True)
        doc = graft172.Doc(data)
        # Exchange line 4's end with line 5's start across the Pad group.
        a, b = doc.links[24]['spans']['EndPoint']
        c, d = doc.links[53]['spans']['StartPoint']
        self.assertNotEqual(data[a:b], data[c:d])
        bad = data[:a]+data[c:d]+data[b:c]+data[a:b]+data[d:]
        checks, ranks = constraints191.check(constraints191.Part(bad))
        self.assertEqual(checks['the geometry fits the constraint'], [38, 38, []])
        self.assertEqual(ranks[15]['free'], 0)
        with self.assertRaisesRegex(ValueError, 'polygon endpoint binding'):
            polygon_spec._verify(bad, plan)

    def test_reject_duplicate_identifier_and_foreign_position_point(self):
        data = _spec(_plate(8, 7), True)
        doc = graft172.Doc(data)
        last_line = doc.objects[56]
        a, b = last_line['frames'][1]
        other = doc.objects[doc.find('Position_Bore_7')]['ident']
        bad = data[:a]+data[a:b].replace(integer(last_line['ident']), integer(other))+data[b:]
        with self.assertRaisesRegex(ValueError, 'duplicate object identifier'):
            feature_groups.read_groups(bad)
        wrong, _ = redirect_y(data)
        with self.assertRaisesRegex(ValueError, 'Hole axis binding'):
            feature_groups.read_groups(wrong)
