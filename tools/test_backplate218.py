"""Complete document controls for a synthetic notched plate. No STEP fixture."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from catre import archive, display, editor, signed_part, step_export
from catre.check_document import read_regions
from catre.product import Identity
from catre.section_profile import Corner
from tools import backplate218, transfer215
from tools.test_display218 import _plate


def substitute(raw, other, index):
    items = read_regions(raw)
    items[index].payload = read_regions(other)[index].payload
    ticks = int.from_bytes(items[2].times[:4], 'big')+(int.from_bytes(items[2].times[4:8], 'big') << 32)
    entries = [archive.Entry(v.name, v.parent, v.payload if v.kind == 2 else None, v.marker)
               for v in items.values()]
    return archive.pack(entries, items[2].name, ticks)


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires cadquery-ocp and SciPy')
class Documents(TestCase):
    @classmethod
    def setUpClass(cls):
        # The Studio file points in the opposite direction. None of its
        # cached result bodies may stand in for the actual U-shaped Pad.
        plan = _plate()
        cls.source, _ = transfer215.write(replace(plan, section=plan.section[::-1]))
        cls.raw, cls.report = backplate218.run('build', cls.source)

    def test_from_shared_points_to_explicit_coincidences(self):
        r = self.report
        self.assertEqual(r['input_profile']['outline']['rank'], 88)
        self.assertEqual(r['profile']['outline']['rank'], 120)
        self.assertEqual(r['profile']['outline']['free'], 0)
        self.assertEqual(r['profile']['constraints']['coincidence'], 16)
        self.assertEqual(r['profile']['radius_field_pairs'], 8)
        self.assertEqual(r['history']['face_counts'], (18, 20, 22, 24, 26))
        self.assertEqual(r['display']['euler_characteristic'], -6)
        self.assertTrue(display.validate_cache(self.raw, read_regions(self.raw)))
        self.assertFalse(r['native_edit_verified'])
        self.assertEqual(len(r['stages']), 5)
        for i, stage in enumerate(r['stages']):
            expected = 6*(140*160-80*105+(2*400-6*25)*(1-pi/4)-i*pi*2.5**2)
            self.assertAlmostEqual(stage['stored_mm3'], expected)
            self.assertEqual(stage['symmetric_difference_mm3'], 0.)
        with self.assertRaises(ValueError):
            signed_part.inspect(self.source)

    def test_change_inside_radius_and_bore_together(self):
        # round3 is the corner (-40, -25). Shrinking an inside fillet
        # removes material. The same change on an outside turn adds it.
        altered = editor.edit_many(self.raw, {'round3.radius': 18., 'bore2.diameter': 6.})
        plan, after = signed_part.inspect(altered)
        self.assertEqual(plan.bores[1].center, (55, -50))
        self.assertIn([-22., -7., -18.], after['display']['signed_quarters'])
        delta = 6*((18**2-20**2)*(1-pi/4)-pi*(6**2-5**2)/4)
        self.assertAlmostEqual(after['stages'][-1]['stored_mm3']-self.report['stages'][-1]['stored_mm3'], delta)
        self.assertEqual(after['history'], self.report['history'])
        with self.assertRaisesRegex(ValueError, 'stale section display'):
            signed_part.inspect(substitute(altered, self.raw, 36))

    def test_stale_mesh_at_fixed_identity_and_export(self):
        old = _plate()
        uid = Identity(1700000000, 5117, line_id=5120)
        a = signed_part._render(old, uid)
        b = signed_part._render(old.edit({'round1.radius': 4.}), uid)
        with self.assertRaisesRegex(ValueError, 'stale section display'):
            signed_part.inspect(substitute(b, a, 36))
        with self.assertRaisesRegex(ValueError, 'local Pad frame'):
            step_export._prepare(a, True)
        data, report = step_export._prepare(a, None)
        self.assertTrue(data.startswith(b'ISO-10303-21'))
        self.assertEqual(report['step']['symmetric_difference_mm3'], 0.)
        self.assertFalse(report['history_exported'])

    def test_smaller_section_and_generic_reader(self):
        points = ((-70, -80), (70, -80), (70, -25), (40, -25), (40, 80), (-70, 80))
        plan = replace(_plate(1), section=tuple(Corner(p, 5.) for p in points))
        raw, result = signed_part.build(plan)
        self.assertEqual(result['profile']['smooth_pairs'], 12)
        self.assertEqual(result['history']['face_counts'], (14, 16))
        self.assertEqual(editor.inspect(raw)['family'], 'M5.12')
        with self.assertRaisesRegex(ValueError, 'expected a notched plate'):
            signed_part.build(replace(plan, bores=()))
