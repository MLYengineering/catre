"""Reopen the CGM and display without a STEP input or dimension sidecar."""
from dataclasses import replace
from importlib.util import find_spec
from unittest import TestCase, skipUnless

from catre import section_cgm, section_result, section_solid
from catre.machining import Bore
from catre.scope import allocations
from tools import riser181
from tools.test_section_solid181 import block


class Limits(TestCase):
    def test_refuse_lost_cuts_and_invalid_clearance(self):
        source = block(radius=2.)
        hole = source.bores[0]
        for bad in (replace(source, slots=(object(),)), replace(source, recesses=(object(),)),
                    replace(source, bores=(replace(hole, span=(0, 3)),)),
                    replace(source, bores=(replace(hole, axis=1),)),
                    replace(source, bores=(hole, hole)),
                    replace(source, bores=source.bores+(hole,)),
                    replace(source, section=source.section[::-1])):
            with self.subTest(plan=bad), self.assertRaises(ValueError):
                section_cgm.build(bad)
        # Clear of both bounding planes, but the rim crosses a rounded wall.
        bad = replace(source, bores=(Bore(2, (17., 13.45), 2.),))
        with self.assertRaisesRegex(ValueError, 'rounded corner'):
            section_cgm.build(bad)


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires OCCT and SciPy')
class Geometry(TestCase):
    def test_standalone_edit_measure_and_reverse(self):
        have_sketch = find_spec('tools.outline182') is not None
        audit = riser181.check(sketch=have_sketch)
        if have_sketch:
            trial = audit['sketch_only']
            self.assertEqual(trial['before']['matching_edges'], 8)
            self.assertEqual(trial['lower_left']['matching_edges'], 8)
            self.assertEqual(trial['wrong_corner_matching_edges'], 3)
            self.assertEqual(trial['same_endpoints']['matching_edges'], 7)
            self.assertEqual(trial['same_endpoints']['point_ties_34'], 8)
            self.assertAlmostEqual(trial['same_endpoints']['radial_dot'], .175592642, places=8)
        self.assertEqual(audit['byte_exact_reversals'], 3)
        self.assertTrue(audit['wrong_display_rejected'])
        self.assertFalse(audit['catpart_written'] or audit['native_edit_verified'])
        self.assertEqual(audit['source_pose']['symmetric_difference_mm3'], 0.)
        for key, volume in (('before', 6102.578771), ('lower_left', 6099.681646),
                            ('lower_right', 6099.681646), ('corner_and_bore', 6090.209744)):
            state = audit['states'][key]
            self.assertAlmostEqual(state['material']['volume_mm3'], volume, delta=1e-6)
            self.assertEqual(state['material']['symmetric_difference_mm3'], 0.)
            self.assertEqual(len(state['body_spans']), 5)
            self.assertEqual(state['display']['triangles'], 508)

    def test_no_rounding_of_drivers_or_reordering_of_bores(self):
        base = block(radius=2.)
        base = replace(base, bores=base.bores[::-1])
        a = section_result.build(base)
        changes = {'round4.radius': 2.2, 'bore2.diameter': 3.35}
        b = section_result.edit(*a, changes)
        outcome = section_result.decode(*b).plan
        self.assertEqual(outcome.drivers(), {**base.drivers(), **changes})
        self.assertEqual([x.center for x in outcome.bores], [x.center for x in base.bores])
        self.assertEqual(section_result.edit(*b, {'round4.radius': 2., 'bore2.diameter': 3.2}), a)
        with self.assertRaisesRegex(ValueError, 'stale section display'):
            section_result.edit(a[0], b[1], changes)

    def test_stale_intermediate_despite_a_readable_final_body(self):
        cgm, display = section_result.build(block())
        state = section_result.decode(cgm, display)
        # A stale bounding box belongs to the second cut only.
        frame, = (f for f in allocations(cgm) if f.tag == state.stages[2])
        corrupt = bytearray(cgm)
        corrupt[frame.end-3] ^= 1
        self.assertEqual(section_solid.read(corrupt, state.stages[-1]), state.body)
        with self.assertRaisesRegex(ValueError, 'unrecognized section stream'):
            section_result.decode(bytes(corrupt), display)
