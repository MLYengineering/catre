"""H-140. Check the CGM layer separately from the specification and display."""
from importlib.util import find_spec
import os
from pathlib import Path
from struct import pack, unpack_from
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from tools import cgm140, shift135

DEV = os.getenv('CATRE_DEV48')


class Controls(TestCase):
    def test_refuse_other_sizes_before_reading(self):
        for old, new in ((25, 25), (25, 26), (24, 27), (25, float('nan'))):
            with self.subTest(old=old, new=new), self.assertRaisesRegex(ValueError, '25 to 27'):
                cgm140.rebuild(b'', old, new)


@skipUnless(DEV, 'updated local H-048 plate')
class Plate(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = next(shift135.inputs(Path(DEV)))
        cls.raised = cgm140.rebuild(cls.raw, 25, 27)

    def test_scope_and_exact_inverse(self):
        cgm = read_regions(self.raw)[20]
        end = cgm.offset + len(cgm.payload)
        self.assertTrue(self.raw[:cgm.offset] == self.raised[:cgm.offset])
        self.assertTrue(self.raw[end:] == self.raised[end:])
        self.assertTrue(cgm140.rebuild(self.raised, 27, 25) == self.raw)

    def test_missed_fields(self):
        changes = [p for p, (a, b) in enumerate(zip(self.raw, self.raised, strict=True)) if a != b]
        self.assertEqual(len(changes), 63)
        for p in changes:
            damaged = self.raised[:p] + self.raw[p:p+1] + self.raised[p+1:]
            with self.subTest(at=p), self.assertRaises(ValueError):
                cgm140._plan(damaged, 27)

    def test_exit_and_stationary_section(self):
        for at in (68883, 69393):
            self.assertAlmostEqual(unpack_from('<d', self.raised, at)[0], 26.9)
        # Replacing the nominal section by a segment to the exit is an error.
        at = 68315-16
        self.assertEqual(unpack_from('<2d', self.raised, at), (-6, 6))
        bad = self.raised[:at] + pack('<2d', -13.5, 13.5) + self.raised[at+16:]
        with self.assertRaisesRegex(ValueError, 'through section'):
            cgm140._plan(bad, 27)

    @skipUnless(find_spec('cadquery'), 'optional CadQuery')
    def test_only_the_two_mm_top_layer_is_added(self):
        self._added_layer(self.raw, self.raised, (-30, -25))

    @skipUnless(find_spec('cadquery') and find_spec('catpart'), 'CadQuery and pinned reader')
    def test_raise_after_both_h139_edits(self):
        from tools import combine139, thread138

        both = thread138._edit(combine139._move(self.raw), 12)
        raised = cgm140.rebuild(both, 25, 27)
        self.assertTrue(cgm140.rebuild(raised, 27, 25) == both)
        self._added_layer(both, raised, combine139.TARGET)

    def _added_layer(self, source, raised, xy):
        import cadquery as cq
        from tools.audit47 import delta
        from tools.stage135 import _stages

        layer = cq.Solid.makeBox(180, 100, 2, (-90, -50, 25))
        pierced = layer.cut(cq.Solid.makeCylinder(5, 2, (*xy, 25)))
        stages = zip(_stages(source), _stages(raised), [layer]*2+[pierced]*5, strict=True)
        for i, (before, after, addition) in enumerate(stages, 1):
            with self.subTest(stage=i):
                self.assertLess(before.cut(after).Volume(), 1e-6)
                self.assertLess(delta(after.cut(before), addition), 1e-6)
