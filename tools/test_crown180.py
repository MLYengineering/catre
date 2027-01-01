"""H-180. Synthetic flanged stem with a split transition and one circular crown."""
from importlib.util import find_spec
from math import asin, dist, pi, sqrt
from unittest import TestCase, skipUnless

from catre.crown_profile import recover
from catre.section_profile import prism


def stem():
    # A 10 mm parent arc with 2 mm blends atop a rounded 8 by 7 stem.
    x = sqrt(60)
    p, q = (1.25*x, 2.5), (-1.25*x, 2.5)
    angle = asin(1/4)
    return [
        ((5, 0), (x, 0), None, 0, 0),
        ((x, 0), p, (x, 2), 2, pi/2 + angle),
        (p, q, (0, 0), 10, pi - 2*angle),
        (q, (-x-2, 2), (-x, 2), 2, angle),
        ((-x-2, 2), (-x, 0), (-x, 2), 2, pi/2),
        ((-x, 0), (-5, 0), None, 0, 0),
        ((-5, 0), (-4, -1), (-5, -1), 1, pi/2),
        ((-4, -1), (-4, -6), None, 0, 0),
        ((-4, -6), (-3, -7), (-3, -6), 1, pi/2),
        ((-3, -7), (3, -7), None, 0, 0),
        ((3, -7), (4, -6), (3, -6), 1, pi/2),
        ((4, -6), (4, -1), None, 0, 0),
        ((4, -1), (5, 0), (5, -1), 1, pi/2),
    ]


def area(radius, blend):
    # The four stem fillets cancel. Add a sector, two blend sectors
    # and two triangles from the parent centre to the blend centres.
    angle = asin(blend/(radius-blend))
    return (8*7 + radius**2*(pi/2-angle) + blend**2*(pi/2+angle)
            + blend*sqrt(radius*(radius-2*blend)))


class CrownTests(TestCase):
    def test_split_across_seam_and_reversed_winding(self):
        edges = stem()
        rotated = edges[4:] + edges[:4]
        for walk in (edges, rotated, [(b, a, c, r, t) for a, b, c, r, t in rotated[::-1]]):
            crown = recover(walk)
            self.assertEqual(crown.drivers(), {'crown1.radius': 10, 'crown1.fillet': 2})
            self.assertEqual(len(crown.outline()), 12)
            bigger = crown.edit({'crown1.radius': 12, 'crown1.fillet': 3})
            self.assertEqual(crown, bigger.edit(crown.drivers()))
            self.assertTrue(any(mid and dist(mid, (0, 12)) < 1e-8 for _, mid, _ in bigger.outline()))

    def test_reject_contradictory_geometry_and_edits(self):
        edges = stem()
        a, b, c, r, t = edges[2]
        for bad in ((a, b, c, r, 2*pi-t), (a, b, (0, 1), r, t), (a, b, c, r+1, t)):
            with self.assertRaises(ValueError):
                recover(edges[:2] + [bad] + edges[3:])
        # An alternative circle through the same endpoints has no tangent joins.
        with self.assertRaises(ValueError):
            recover(edges[:2] + [(a, b, (0, 5), r, t)] + edges[3:])
        for changes in ({'crown1.fillet': 5}, {'crown1.radius': 7}, {'crown1.radius': float('nan')},
                        {'crown1.fillet': -1}, {'unknown': 1}):
            with self.assertRaises(ValueError):
                recover(edges).edit(changes)

    @skipUnless(find_spec('OCP'), 'requires OCP')
    def test_regenerated_volume_against_sectors(self):
        from catre.step_import import _volume

        original = recover(stem())
        for changes in ({}, {'crown1.radius': 11}, {'crown1.fillet': 3},
                        {'crown1.radius': 12, 'crown1.fillet': 2.5}):
            model = original.edit(changes) if changes else original
            volume, _ = _volume(prism(model.outline(), -2, 5))
            self.assertAlmostEqual(volume, 5*area(model.radius, model.fillet), delta=1e-7)


@skipUnless(find_spec('OCP'), 'requires OCP')
class CrownIntegration(TestCase):
    def test_external_crown_and_bore_survive_one_joint_step_edit(self):
        from catre import machining, section_reader, step_import

        body = prism(recover(stem()).outline(), 0, 5)
        bit = machining._bore(machining.Bore(2, (0, 0), 2), 5)
        plan, report = section_reader.recognize(machining._sub(body, bit))
        self.assertEqual(report['symmetric_difference_mm3'], 0)
        self.assertEqual(plan.tree()['pad']['crown']['fillet'], 2)
        edited = plan.edit({'crown1.fillet': 2.5, 'bore1.diameter': 3})
        self.assertEqual(edited.tree()['pad']['crown']['fillet'], 2.5)
        raw, rebuilt = edited.step_bytes()
        self.assertAlmostEqual(rebuilt['volume_mm3'], (area(10, 2.5)-pi*1.5**2)*5, delta=1e-6)
        reread, _ = section_reader.recognize(step_import._load_step(raw))
        self.assertEqual(reread.drivers(), edited.drivers())
        self.assertEqual(plan.edit({'bore1.diameter': 3}).section, plan.section)

    def test_crown_recesses_are_out_of_scope(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.gp import gp_Pnt
        from catre import machining, section_reader

        body = BRepPrimAPI_MakeBox(gp_Pnt(-15, -15, 0), 30, 30, 5).Shape()
        for z in (-1, 2):
            cut = prism(recover(stem()).outline(), z, 7)
            with self.assertRaises(ValueError):
                section_reader.recognize(machining._sub(body, cut))

    def test_paired_radius_driver_follows_the_virtual_corner(self):
        from catre import machining, section_profile, section_reader

        def tube(size, radius, z, height):
            corners = [section_profile.Corner((x*size, y*size), radius)
                       for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            return prism(section_profile.outline(corners), z, height)

        source = machining._sub(tube(15, 4, 0, 5), tube(13, 2, -1, 7))
        plan, _ = section_reader.recognize(source)
        first = plan.tree()['round_groups'][0]['members']
        self.assertEqual([m['radius'] for m in first], [2, 4])
        # Moving the lower-left centre rightwards used to swap driver 1 and 2.
        edited = plan.edit({'round1.radius': 3})
        self.assertEqual(edited.drivers(), dict(plan.drivers(), **{'round1.radius': 3}))
        self.assertEqual([m['radius'] for m in edited.tree()['round_groups'][0]['members']], [3, 5])
        restored = edited.edit({'round1.radius': 2})
        self.assertEqual(restored, plan)
