"""H-180. Never count a verified neutral part as a successful R21 conversion."""
from importlib.util import find_spec
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator, machining, section_reader, step_export, step_frame, step_import
from tools import controls180, machine180
from tools.transfer175 import _prism, _bore, _cut, write_step


@skipUnless(find_spec('OCP'), 'requires the STEP kernel')
class Mechanical(TestCase):
    def test_riser_shared_endpoints_and_correct_corner(self):
        from catre.section_profile import Corner, indexed_ring
        from tools import riser180
        plan, _ = section_reader.recognize(riser180.control(2.))
        ring = indexed_ring(plan.section)
        self.assertEqual(indexed_ring(plan.section[1:]+plan.section[:1]), ring)
        self.assertEqual([(e['start'], e['end']) for e in ring['edges']],
                         [(i, (i+1) % 8) for i in range(8)])
        self.assertEqual([e['kind'] for e in ring['edges']], ['line', 'arc']*4)
        straight = indexed_ring(tuple(Corner(c.xy) for c in plan.section))
        self.assertEqual([e['kind'] for e in straight['edges']], ['line']*4)
        result = riser180.check()
        a, b = result['before'], result['after']
        self.assertEqual(a['profile'], ring)
        self.assertEqual(a['through_x_y_d_mm'], b['through_x_y_d_mm'])
        self.assertEqual(sum(p != q for p, q in zip(ring['points'], b['profile']['points'], strict=True)), 2)
        self.assertAlmostEqual(b['comparison']['volume_mm3'], 6099.681646, delta=1e-6)
        self.assertAlmostEqual(b['comparison']['centroid_mm'][0], .008261051, delta=1e-9)
        self.assertLess(result['wrong_corner_centroid_mm'][0], 0)
        for residual in result['wrong_corner_residuals_mm3']:
            self.assertAlmostEqual(residual, 2.897125, delta=1e-6)
        self.assertFalse(result['catpart_written'] or result['native_edit_verified'])
        # A radius edit at the other lower corner keeps volume and stock.
        with self.assertRaisesRegex(ValueError, 'centroid'):
            machining.compare(plan.edit({'round3.radius': 2.5}).local(), riser180.control(2.5))

    def test_rounds_side_bore_and_floor_as_one_part(self):
        stock = controls180.block()
        plan, measured = section_reader.recognize(stock)
        self.assertAlmostEqual(measured['volume_mm3'], controls180.volume(), delta=1e-6)
        self.assertEqual(len(plan.bores), 5)
        self.assertEqual(plan.bores[0].span, (-43, -25))
        self.assertEqual(len(plan.tree()['round_groups']), 8)
        changes = {k: v+1 for k, v in plan.drivers().items() if k.startswith('round')}
        changes.update({'bore1.diameter': 8, 'pocket1.depth': 16})
        expected = dict(outer_r=6, inner_r=8, pocket_depth=16, wall_d=8)
        with TemporaryDirectory() as folder:
            source, out = Path(folder)/'base.step', Path(folder)/'edited.step'
            write_step(stock, source)
            report = machining.convert(source, out, changes=changes)
            self.assertFalse(report['catpart_written'] or report['native_edit_verified'])
            self.assertEqual(report['rebuilt']['symmetric_difference_mm3'], 0)
            measured = machining.compare(controls180.block(**expected), step_import.read_solid(out))
            self.assertAlmostEqual(measured['volume_mm3'], controls180.volume(**expected), delta=1e-6)
            bad = Path(folder)/'incomplete.CATPart'
            with self.assertRaises(ValueError):
                step_import.convert(source, bad, normalize=True)
            self.assertFalse(bad.exists())
            with self.assertRaises(ValueError):
                machining.convert(source, bad, changes=changes)
            self.assertFalse(bad.exists())

    def test_lost_intersection_invalid_trims_and_identical_edit_fail_closed(self):
        plan, _ = section_reader.recognize(controls180.block())
        for changes in ({'pocket1.depth': 9}, {'pocket1.depth': 24}, {'round1.radius': 100},
                        {'bore1.diameter': 6}, {'bore1.diameter': float('nan')}, {'unknown': 1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan.edit(changes)

    @skipUnless(find_spec('scipy'), 'requires the display triangulator')
    def test_drilled_component_in_source_pose(self):
        from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
        pose = gp_Trsf()
        pose.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(1, 2, 1)), .29)
        pose.SetTranslationPart(gp_Vec(44, -12, 9))
        holes = [_bore(x, y, 3, 10) for x in (-30, 30) for y in (-10, 10)]
        part = _cut(_prism(0, 0, 0, 88, 42, 9), *holes)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'plate.step'
            write_step(step_frame.transform(part, pose), path)
            audit = machine180.audit(path, cadmpeg=environ.get('CATRE_CADMPEG141'))
            self.assertEqual(audit['dimension'], 'hole4.diameter')
            self.assertTrue(audit['equal_volume_sibling_rejected'])
            self.assertEqual(audit['source_round_trip_mm3'], 0)
            self.assertEqual(audit['edited_difference_mm3'], 0)
            self.assertAlmostEqual(audit['after_mm3'], audit['predicted_mm3'], delta=1e-6)

    @skipUnless(find_spec('scipy'), 'requires the display triangulator')
    def test_blind_floor_survives_import_and_pocket_change(self):
        def independent(depth):
            return _cut(_prism(0, 0, 0, 180, 110, 20), _bore(10, 4, 5, 16),
                        _bore(-35, 24, 5, 13), _bore(-65, 24, 5, 8),
                        _prism(0, 0, -1, 50, 30, depth+1))
        with TemporaryDirectory() as folder:
            source, out = Path(folder)/'control.step', Path(folder)/'edited.step'
            base, changed = Path(folder)/'base.CATPart', Path(folder)/'changed.CATPart'
            write_step(independent(6), source)
            step_import.convert(source, base, normalize=True)
            editor.edit_file(base, 'pocket.depth', 9, changed)
            design, report = generator.inspect(changed.read_bytes())
            self.assertEqual(design.geometry()['third'], (10, 4, 10, 16))
            self.assertEqual(report['solid']['rims'][-2:], [[10, 4, 5, 9], [10, 4, 5, 16]])
            step_export.convert(changed, out, place_like=source)
            machining.compare(independent(9), step_import.read_solid(out))


@skipUnless(find_spec('scipy'), 'requires the display triangulator')
class BoltGrid(TestCase):
    def test_edit_all_pitches_preserves_middle_axis_and_corner_signs(self):
        from catre import bolt_grid
        cuts = tuple((x, y, 4) for x in (-22, 0, 22) for y in (-10, 10))
        base = generator.pad(80, 40, 8)
        raw, _ = base.through_pattern(cuts).build()
        changed = bolt_grid.edit(raw, pitch_x=23, pitch_y=24, diameter=5, thickness=9)
        self.assertEqual(bolt_grid.inspect(changed), dict(columns=3, rows=2, pitch_x=23, pitch_y=24,
                                                          diameter=5, thickness=9))
        expected = tuple((x, y, 5) for x in (-23, 0, 23) for y in (-12, 12))
        self.assertEqual(generator.inspect(changed)[0], generator.pad(80, 40, 9).through_pattern(expected))
        for bad in (dict(pitch_y=20), dict(pitch_y=1), dict(thickness=True), dict(diameter=float('nan'))):
            with self.assertRaises(ValueError):
                bolt_grid.edit(raw, **bad)
        for incomplete in (cuts[:-1], (*cuts[:-1], (22, 10, 5))):
            with self.assertRaises(ValueError):
                bolt_grid.edit(base.through_pattern(incomplete).build()[0], pitch_x=20)

    @skipUnless(find_spec('OCP'), 'requires the STEP kernel')
    def test_equal_volume_centroid_and_old_spacing(self):
        from tools.grid180 import check
        cuts = tuple((x, y, 4) for x in (-24, 24) for y in (-12, 12))
        raw, _ = generator.pad(80, 40, 8).through_pattern(cuts).build()
        _, _, report = check(raw, pitch_x=50, pitch_y=22, diameter=5, thickness=10,
                             cadmpeg=environ.get('CATRE_CADMPEG141'))
        self.assertEqual(report['changed'], 13)
        self.assertEqual(report['difference_mm3'], 0)
        self.assertGreater(min(report['stale_pitch_differences_mm3']), 1)
