"""Publicly reproducible controls for the opt-in nominal STEP specification."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, machining, rounded_part, rounded_step, section_profile, step_import
from catre.check_document import read_regions
from catre.display_check import records
from tools import outline214, transfer215 as bridge
from tools.controls180 import _rounded_box
from tools.transfer175 import _bore, _cut, write_step


def plate(radii=(2., 3., 5., 4.), diameter=4., x=-15.):
    corners = dict(zip([(-1, -1), (-1, 1), (1, -1), (1, 1)], radii, strict=True))
    stock = _rounded_box(48, 64, 0, 6, 2., corner_radii=corners)
    return step_import._single(_cut(stock, _bore(x, 8, diameter/2, 7), _bore(10, -16, 3, 7)))


class Budget(TestCase):
    def test_two_adjacent_errors_cannot_spend_the_budget_twice(self):
        points = [(-5., -5.), (5., -5.), (5., 5.), (-5., 5.)]
        corners = tuple(section_profile.Corner(p, 1.) for p in points)
        edges = []
        for i, (start, mid, stop) in enumerate(section_profile.outline(corners)):
            center = section_profile.tangent(corners, i//2)[3] if mid else None
            edges.append((start, stop, center, 1. if mid else 0., pi/2 if mid else 0.))
        self.assertEqual(bridge._corners(edges, 1e-5)[0], corners)
        shift = lambda p, dy: (p[0], p[1]+dy)
        a, b, c, r, angle = edges[1]
        edges[1] = (shift(a, 9e-6), shift(b, 9e-6), shift(c, 9e-6), r, angle)
        edges[0] = (edges[0][0], shift(a, 18e-6), None, 0., 0.)
        with self.assertRaisesRegex(ValueError, 'fit budget'):
            bridge._corners(edges, 1e-5)


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'needs Open CASCADE and SciPy')
class Transfer(TestCase):
    def test_complete_control_and_wrong_corner(self):
        with TemporaryDirectory() as folder:
            source, out = Path(folder)/'control.step', Path(folder)/'complete.CATPart'
            write_step(plate(), source)
            rounded_step.convert(source, out, constrain_outline=True)
            original = out.read_bytes()
        changed = editor.edit(original, 'round1.radius', 1.5)
        for raw, solid in ((original, plate()), (changed, plate((1.5, 3., 5., 4.)))):
            plan, report = rounded_part.inspect(raw)
            self.assertEqual(outline214.audit(raw)['outline']['free'], 0)
            stored = rounded_step.stored_solid(raw, report)
            self.assertEqual(machining.compare(stored, solid)['symmetric_difference_mm3'], 0.)
            self.assertEqual([b.center for b in plan.bores], [(-15., 8.), (10., -16.)])
            faces = records(read_regions(read_regions(raw)[36].payload)[13].payload)[0]
            charts = sorted((c[0], c[1], c[-1]) for _, c, _ in faces if c)
            r = 2. if raw == original else 1.5
            expected = [(-24+r, -32+r, r), (-21., 29., 3.), (19., -27., 5.), (20., 28., 4.)]
            expected.extend([(-15., 8., -2.), (10., -16., -3.)]*2)
            self.assertEqual(charts, sorted(expected))
        # Swapping two radii or reflecting a bore leaves volume invariant.
        for wrong in (plate((3., 1.5, 5., 4.)), plate((1.5, 3., 5., 4.), x=15.)):
            self.assertAlmostEqual(step_import._volume(wrong)[0], step_import._volume(stored)[0])
            with self.assertRaisesRegex(ValueError, 'centroid'):
                machining.compare(stored, wrong)

    def test_saved_specification_drives_a_revision(self):
        model = plate()
        plan, fit = bridge.fit(model, 1e-6)
        self.assertTrue(fit['exact_source_match'])
        raw, initial = bridge.write(plan)
        self.assertEqual(initial['checked_pad_relations'], 20)
        self.assertEqual(initial['radius_field_pairs'], 4)
        part = bridge.constraints191.Part(bridge.constraints191.specification(raw))
        owner = bridge.tangent185.specification(raw).find('Sketch.Pad.1')
        radius = next(row for row in part.rows.values() if row['role'] == 'Radius')
        # Range is still present, so the population rule alone would pass.
        radius['fields'] = [f for f in radius['fields'] if f['name'] != 'Tolerance']
        with self.assertRaisesRegex(ValueError, 'radius Tolerance'):
            bridge._radius_defaults(part, owner)
        made, after = bridge.edit(raw, {'bore1.diameter': 5.})
        changed, _ = bridge._read(made)
        self.assertEqual(after['outline']['free'], 0)
        self.assertEqual(after['smooth_pairs'], 8)
        revision = bridge._revision(model, plate(diameter=5.), plan, changed, 1e-6)
        self.assertTrue(revision['strict_recut_match'])
        self.assertAlmostEqual(revision['observed_removal_mm3'], 13.5*pi)
        with self.assertRaisesRegex(ValueError, 'signed bore'):
            bridge._revision(model, plate(diameter=5., x=15.), plan, changed, 1e-6)
        with self.assertRaisesRegex(ValueError, 'corner binding'):
            bridge._same(changed, replace(changed, section=plan.edit(
                {'round1.radius': 3., 'round2.radius': 2.}).section))

    def test_inner_turn_and_edited_outer_corner(self):
        # A six-turn section is beyond the complete writer. Preserve the
        # re-entrant turn through the specification and a separate edit.
        xy = [(-32., -25.), (32., -25.), (32., -4.), (6., -4.), (6., 25.), (-32., 25.)]
        corners = tuple(section_profile.Corner(p, 6. if i == 3 else 2.) for i, p in enumerate(xy))
        pad = section_profile.prism(section_profile.outline(corners), 0., 4.)
        src = step_import._single(_cut(pad, _bore(-15., 10., 2., 5.)))
        plan, fit = bridge.fit(src, 1e-6)
        self.assertTrue(fit['exact_source_match'])
        made, audit = bridge.write(plan)
        self.assertEqual((audit['smooth_pairs'], audit['outline']['rank']), (12, 66))
        edited, _ = bridge.edit(made, {'round1.radius': 3.})
        result, _ = bridge._read(edited)
        self.assertEqual({c.xy: c.radius for c in result.section},
                         {p: 3. if i == 0 else 6. if i == 3 else 2. for i, p in enumerate(xy)})
        self.assertEqual(result.bores, plan.bores)

    def test_partial_depth_and_excessive_budget_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'fit budget'):
            bridge.fit(plate(), .01)
        blind = step_import._single(_cut(plate(), _bore(-3., -4., 1., 3.)))
        with self.assertRaisesRegex(ValueError, 'partial wall|end planes'):
            bridge.fit(blind, 1e-6)
