"""H-175. Synthetic STEP solids from Open CASCADE, independent of the CATPart writer."""
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre import editor, generator, step_import
from tools.transfer175 import _prism, _bore, _cut, _moments, sample, write_step, limit_roles


@skipUnless(find_spec('OCP'), 'requires the Open CASCADE STEP reader')
class ImportTests(TestCase):
    @skipUnless(find_spec('scipy'), 'requires display triangulation')
    def test_from_step_to_reopened_edit(self):
        baseline = sample()
        with TemporaryDirectory() as folder:
            path = Path(folder)/'control.step'
            write_step(baseline, path)
            original = path.read_bytes()
            design, comparison = step_import.read(path)
            self.assertEqual(path.read_bytes(), original)
        json.dumps(comparison, allow_nan=False)
        self.assertTrue(comparison['history_inferred'])
        self.assertFalse(comparison['native_edit_verified'])
        self.assertLessEqual(comparison['symmetric_difference_mm3'], comparison['volume_tolerance_mm3'])
        self.assertEqual(design.geometry(), dict(width=180, length=110, height=20, pocket=(52, 32, 6),
                                                hole=(-56, 24, 8, 9), second=(53, -23, 12, 10),
                                                third=(10, 4, 10)))
        # Reopen the emitted file in isolation. Compare the edit with a fresh solid
        # constructed directly in the kernel, never from recovered dimensions.
        with TemporaryDirectory() as folder:
            path = Path(folder)/'out.CATPart'
            first = design.save(path)
            self.assertEqual(generator.reopen(path), design)
            original = path.read_bytes()
            other = editor.edit_many(original, {'pocket.depth': 8, 'pad.height': 23})
        for raw, height in ((original, 20), (other, 23)):
            limits = limit_roles(raw)
            self.assertEqual(limits['start_lengths_mm'], [9, 10, height])
            self.assertEqual(limits['ownerless_lengths_mm'], [9, 10, height])
        _, second = generator.inspect(other)
        for observed, reference, depth in ((first, baseline, 6), (second, sample(height=23, recess=8), 8)):
            self.assertEqual(observed['operations'], ['Pad', 'Pocket', 'Hole', 'Hole', 'Hole'])
            self.assertEqual(observed['floor_slot'], 3)
            self.assertFalse(observed['native_edit_verified'])
            volume, center = _moments(reference)
            solid = observed['solid']
            self.assertAlmostEqual(solid['volume_mm3'], volume, delta=1e-6)
            for measured, expected in zip(solid['centroid_mm'], center, strict=True):
                self.assertAlmostEqual(measured, expected, delta=1e-7)
            for key in ('solid', 'display'):
                self.assertEqual(observed[key]['floor_opening'], [10, 4, 5, depth])

    def test_opposite_diagonals_have_the_same_volume_and_centroid(self):
        stock = _cut(_prism(0, 0, 0, 100, 80, 16), _bore(0, 0, 11, 6))
        observations = []
        for y in (-15, 15):
            part = _cut(stock, _bore(30, -y, 4, 17), _bore(-30, y, 4, 17))
            design, _ = step_import.recognize(part)
            dims = design.geometry()
            self.assertEqual(dims['hole'], (-30, y, 8))
            self.assertEqual(dims['second'], (30, -y, 8))
            self.assertEqual(dims['pocket'], (11, 6))
            observations.append((part, design))
        (first, _), (second, wrong) = observations
        v1, a = _moments(first)
        v2, b = _moments(second)
        self.assertAlmostEqual(v1, v2, delta=1e-6)
        for left, right in zip(a, b, strict=True):
            self.assertAlmostEqual(left, right, delta=1e-7)
        # Feed the verifier a plausible but reflected design.
        with patch.object(step_import, '_infer', return_value=wrong), self.assertRaises(ValueError):
            step_import.recognize(first)

    def test_refuse_unsupported_geometry(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
        from OCP.gp import gp_Pnt

        stock = _prism(0, 0, 0, 100, 80, 16)
        eight = [_bore(x, y, 3, 17) for y in (-12, 12) for x in (-40, -20, 20, 40)]
        for label, part in (
                ('off-center Pocket', _cut(stock, _prism(5, 0, -1, 20, 10, 6))),
                ('opposite side', _cut(stock, _prism(0, 0, 12, 20, 10, 6))),
                ('spherical seat', _cut(stock, BRepPrimAPI_MakeSphere(gp_Pnt(0, 0, 0), 5).Shape())),
                ('unsupported eighth hole', _cut(stock, *eight))):
            with self.subTest(case=label), self.assertRaises(ValueError):
                step_import.recognize(part)

    def test_refuse_two_solids_in_one_step(self):
        from OCP.BRep import BRep_Builder
        from OCP.TopoDS import TopoDS_Compound

        assembly, builder = TopoDS_Compound(), BRep_Builder()
        builder.MakeCompound(assembly)
        for x in (0, 72):
            builder.Add(assembly, _prism(x, 0, 0, 60, 50, 20))
        with TemporaryDirectory() as folder:
            path = Path(folder)/'pair.stp'
            write_step(assembly, path)
            with self.assertRaises(ValueError):
                step_import.read(path)

    def test_split_cylinder_is_one_hole_and_a_second_exchange_is_refused(self):
        from math import pi
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
        from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

        part = _prism(0, 0, 0, 111.25, 85.5, 23.75)
        for side in (-1, 1):
            axis = gp_Ax2(gp_Pnt(26.75, -19.5, -1), gp_Dir(0, 0, 1), gp_Dir(side, 0, 0))
            part = _cut(part, BRepPrimAPI_MakeCylinder(axis, 4.125, 26, pi).Shape())
        with TemporaryDirectory() as folder:
            path = Path(folder)/'split.step'
            write_step(part, path)
            raw = path.read_bytes()
            self.assertEqual(raw.count(b'CYLINDRICAL_SURFACE'), 2)
            design, _ = step_import.read(path)
            self.assertEqual(design.geometry(), dict(width=111.25, length=85.5, height=23.75,
                                                    pocket=None, hole=(26.75, -19.5, 8.25)))
            path.write_bytes(raw + raw)
            with self.assertRaises(ValueError):
                step_import.read(path)

    def test_publish_only_a_verified_new_file(self):
        with TemporaryDirectory() as folder:
            source, out = Path(folder)/'control.step', Path(folder)/'out.CATPart'
            write_step(_prism(2, 0, 0, 100, 80, 16), source)
            with self.assertRaises(ValueError):
                step_import.convert(source, out)
            self.assertFalse(out.exists())
            out.write_bytes(b'untouched')
            with self.assertRaisesRegex(ValueError, 'unused'):
                step_import.convert(source, out)
            self.assertEqual(out.read_bytes(), b'untouched')
