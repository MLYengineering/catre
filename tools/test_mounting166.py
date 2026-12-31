"""H-166. Reopen, jointly edit and reject a partial or misdirected mounting plate."""
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator, plate_measure
from tools import mounting166 as m
from tools.mixed55 import Experiment


class Selection(TestCase):
    def test_require_a_blind_rectangle_and_independently_positioned_holes(self):
        stock = generator.pad(180, 110, 20)
        with self.assertRaises(ValueError):
            stock.rectangular_pocket(50, 30, 20)
        plate = stock.rectangular_pocket(50, 30, 6)
        for args in ((1, 1, 10), (28, 19, 10), (30, 3, 10)):
            with self.assertRaisesRegex(ValueError, 'intersects'):
                plate.hole(*args)
        with self.assertRaisesRegex(ValueError, 'positioned'):
            plate.hole(54, 18, 10, positioned=False)
        with self.assertRaisesRegex(ValueError, 'already'):
            plate.rectangular_pocket(30, 20, 6)
        self.assertEqual(plate.hole(29, 19, 10).hole_slots, (1,))


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class Reopen(TestCase):
    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_independent_display_decoder(self):
        from catpart.geometry.export import export_mesh_with_faces
        from examples.interop.mesh_centroid import measure

        for dims in (m.BEFORE, m.AFTER):
            raw = m.plate(dims)._render(m.repeat158.UID)
            display = plate_measure.check(raw, **dims)['display']
            _, points, triangles, _ = export_mesh_with_faces(raw)
            self.assertEqual((len(points), len(triangles)), (232, 464))
            other = measure(points, triangles)
            self.assertAlmostEqual(display['volume_mm3'], other['volume_mm3'])
            for a, b in zip(display['centroid_mm'], other['centroid_mm'], strict=True):
                self.assertAlmostEqual(a, b)

    def test_predeclared_edit_owners_controls_and_byte_reversal(self):
        result = m.run(kernel=bool(find_spec('OCP')))
        self.assertEqual(result['fixed_drivers'], 12)
        self.assertEqual(result['stable_hole_ids'], 33)
        self.assertTrue(result['byte_reversal'] and result['byte_reinsertion'])
        self.assertFalse(result['native_edit_verified'])
        for key in ('before', 'after'):
            report = result[key]
            self.assertEqual((report['faces'], report['triangles'], report['objects']), (19, 464, 215))
        self.assertEqual(result['after']['rims'][1::2],
                         [[-65, 24, 5, 12], [-35, 24, 5, 13], [54, 18, 5, 24]])
        self.assertEqual(len(result['rejected']), 3)
        for refusal in result['rejected'].values():
            self.assertEqual(set(refusal), {'CGM', 'display'})

    def test_edit_two_sketch_dimensions_in_a_sparse_plate(self):
        plan = m.plate(m.BEFORE).without_hole(2)
        source = plan._render(m.repeat158.UID)
        changed = editor.edit_many(source, {'pocket.width': 30, 'pocket.length': 50})
        opened, report = generator.inspect(changed)
        self.assertEqual(opened.hole_slots, (1, 3))
        self.assertEqual(report['design_mm']['pocket'], (30, 50, 6))
        self.assertEqual(opened.without_pocket(), plan.without_pocket())
        with self.assertRaisesRegex(ValueError, 'non-driving'):
            editor.edit(source, 'pocket.diameter', 40)
        with self.assertRaisesRegex(ValueError, 'non-driving'):
            editor.edit(source, 'hole3.depth', 15)

    def test_future_native_width_target_offline(self):
        source = m.plate(m.AFTER)._render(m.repeat158.NEXT)
        changed = editor.edit(source, 'pocket.width', 54)
        expected = dict(m.AFTER, pocket=(54, 30, 9))
        target = (456771.548999, (-0.01048868, -0.17744776, 12.26407175))
        report = m.measure(changed, expected, target, kernel=bool(find_spec('OCP')), cadmpeg=None)
        self.assertEqual({x for x, _, _ in report['corners']}, {-27, 27})

    def test_cli_build_then_edit_from_disk(self):
        def run(*args, ok=True):
            p = subprocess.run([sys.executable, '-m', 'catre', *args], capture_output=True, text=True)
            self.assertEqual(p.returncode == 0, ok, p.stderr)
            if ok:
                return json.loads(p.stdout)

        with TemporaryDirectory() as folder:
            base, source, target = [Path(folder)/(name+'.CATPart') for name in ('base', 'source', 'target')]
            build = ('compose', '--pad', '180', '110', '20', '--rect-pocket', '50', '30', '6')
            run(*build, '--pocket', '10', '7', base, ok=False)
            self.assertFalse(base.exists())
            run(*build, base)
            self.assertEqual(editor.inspect_file(base)['family'], 'K5.7')
            initial = run('compose', '--from-part', base, '--bore', '3', '54', '18', '10', 'through',
                          '--bore', '1', '-65', '24', '10', '8', '--bore', '2', '-35', '24', '10', '13', source)
            self.assertEqual(generator.reopen(source).geometry(), m.BEFORE)
            run('edit', source, 'pocket.width', '120', target, '--also', 'pocket.length', '60', ok=False)
            self.assertFalse(target.exists())
            output = run('edit', source, 'pad.height', '24', target, '--also', 'pocket.depth', '9',
                         '--also', 'hole1.depth', '12', '--expect-sha256', initial['sha256'])
            self.assertEqual(output['family'], 'M5.8')
            self.assertEqual(generator.reopen(target).geometry(), m.AFTER)
            self.assertEqual(generator.reopen(source, expected_sha256=initial['sha256']).geometry(), m.BEFORE)


@skipUnless(find_spec('tools.editor156') and find_spec('scipy'), 'requires M4 and SciPy')
class Pending(TestCase):
    def test_three_single_pending_edits_keep_the_old_shape(self):
        from tools import editor156
        if not hasattr(editor156, 'find'):
            self.skipTest('requires named M4 parameters')
        source = m.plate(m.BEFORE)._render(m.repeat158.UID)
        e = Experiment(source)
        paths = (r'Pad_Block\FirstLimit\Length', r'Pocket_Rect\FirstLimit\Depth',
                 r'Bore_Blind\HoleLimit.1\Depth')
        for step, path, (_, value) in zip(e.chain[:3], paths, m.CHANGES, strict=True):
            hole = step.kind == 'Hole'
            limit = e.link(step.operation, 'StartLimit' if hole else 'EndLimit', 'HoleLimit' if hole else 'Limit')
            serial = e.link(limit, 'Length', 'LENGTH')
            name = 'Part1\\PartBody\\'+path
            self.assertEqual(editor156.find(source, name), serial)
            pending = editor156.edit(source, name, value)
            self.assertTrue(editor156.verify(source, pending, serial, value)['ok'])
            plate_measure.check(pending, **m.BEFORE)
            with self.assertRaises(ValueError):
                generator.inspect(pending)
