"""Drill external-style bar layouts in generated R21 documents using synthetic dimensions."""
from importlib.util import find_spec
from math import pi
from os import environ
from unittest import TestCase, skipUnless

from catre import drill_plan, editor, generator, plate_measure
from tools import plate_reference, reader141, repeat158


STOCK = (170, 60, 10)
CUTS = tuple((15*i-45, (-1)**i*10, 5) for i in range(8))


class Pattern(TestCase):
    def test_explicit_and_bounded(self):
        block = generator.pad(*STOCK)
        first = block.through_pattern(CUTS[:3])
        self.assertEqual(first, block.hole_pair(*CUTS[:2]).hole(*CUTS[2]))
        for rejected in (lambda: first.hole(*CUTS[3]), lambda: first.axis_hole(*CUTS[3], number=4),
                         lambda: first.through_pattern(CUTS[:4]),
                         lambda: block.pocket(5, 6).through_pattern(CUTS[:4]),
                         lambda: block.through_pattern((*CUTS[:3], CUTS[0])),
                         lambda: block.through_pattern((*CUTS[:3], (*CUTS[3], 7))),
                         lambda: drill_plan.Plan(*STOCK, CUTS).as_design()):
            with self.assertRaises(ValueError):
                rejected()


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class Repeated(TestCase):
    def test_all_counts_and_euler_characteristic(self):
        for count in range(4, 8):
            with self.subTest(count=count):
                plan = drill_plan.Plan(*STOCK, CUTS[:count])
                design = plan.as_design()
                raw, report = design.build(identity=repeat158.UID, verify_structure=True)
                self.assertEqual(report['design_mm']['extra_holes'], CUTS[3:count])
                self.assertEqual(report['structure']['operations'], ['Pad']+['Hole']*count)
                self.assertEqual(report['structure']['rows_checked'], 54+39*count-1)
                self.assertEqual(report['solid']['topology']['euler'], 2-2*count)
                self.assertEqual(len(report['solid']['rims']), 2*count)
                self.assertAlmostEqual(report['solid']['volume_mm3'], 10*(170*60-count*pi*2.5**2))
                self.assertLess(report['display']['points'], 255)
                self.assertFalse(report['native_edit_verified'])
                self.assertEqual(editor.inspect(raw)['family'], 'M5.10')
                if find_spec('OCP'):
                    plate_reference.check(report, **design.geometry())
                with self.assertRaises(ValueError):
                    plate_measure.check(raw, **dict(design.geometry(), extra_holes=CUTS[3:count-1]))

    def test_fourth_diameter_rebuild_reverse_and_axis_binding(self):
        plan = drill_plan.Plan(*STOCK, CUTS[:4])
        source = plan.as_design()._render(repeat158.UID)
        changed, model = editor._change(source, 'hole4.diameter', 6, uid=repeat158.NEXT)
        self.assertNotIn('hole4.offset_x', model.values)
        self.assertEqual(changed, plan.with_diameter(4, 6).as_design()._render(repeat158.NEXT))
        self.assertEqual(editor._change(changed, 'hole4.diameter', 5, uid=repeat158.UID)[0], source)
        with self.assertRaises(ValueError):
            editor.edit(source, 'hole4.offset_x', 2)

    @skipUnless(environ.get('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
    def test_rust_diameter_owners_and_through_limits(self):
        plan = drill_plan.Plan(*STOCK, CUTS[:4])
        for item in (plan, plan.with_diameter(4, 6)):
            raw = item.as_design()._render(repeat158.UID)
            (design, _, _), findings = reader141._read(environ['CATRE_CADMPEG141'], raw)
            self.assertEqual(findings, [])
            self.assertEqual(repeat158.hole_picks(design), [[*cut, True] for cut in item.holes])
            ops = [f['definition']['operation'] for f in design['features']]
            self.assertEqual([o['value']['extent'] for o in ops if o['kind'] == 'hole'], [{'kind': 'last'}]*4)
