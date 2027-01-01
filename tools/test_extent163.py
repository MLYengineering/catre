"""H-163. Check the actual selection and the joint edit after reopening from disk."""
from dataclasses import replace
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator, plate_measure
from tools import blind162, extent163 as ex, ordered162


class Selection(TestCase):
    def test_orders_defaults_and_duplicate_numbers(self):
        plan = ex.build(True, ex.cuts('BBB'))
        a, b, c = plan.holes
        self.assertEqual((a.depth, b.depth, c.depth), (8, 8, 8))
        pair = plan.without_hole(2)
        self.assertEqual(pair.blind_hole(b.x, b.y, b.diameter, b.depth), plan)
        base = generator.pad(*ex.STOCK)
        for number in (0, 4, True, 1.0, None):
            with self.assertRaises(ValueError):
                base.blind_hole(-55, 24, 10, 8, number=number)
        for number in (1, 3):
            with self.assertRaises(ValueError):
                pair.blind_hole(12, -32, 10, 8, number=number)


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class Reopen(TestCase):
    def test_three_depths_same_volume_wrong_location(self):
        start = ex.build(True, ex.cuts('BBB'))._render(ex.UID)
        results = []
        for n in (1, 2, 3):
            changed = editor.edit(start, f'hole{n}.depth', 13)
            report, check = blind162.verify_depth(start, changed, 13, number=n)
            self.assertEqual(check['driver'], dict(row=97+41*(n-1), local_id=4204+60*(n-1), depth_mm=13))
            self.assertEqual(check['fixed_rims'], 7)
            results.append(report['solid'])
            with self.assertRaisesRegex(ValueError, 'unrelated edit'):
                blind162.verify_depth(start, changed, 13, number=1+n%3)
        self.assertEqual(len({round(r['volume_mm3'], 5) for r in results}), 1)
        self.assertEqual(len({tuple(r['centroid_mm'][:2]) for r in results}), 3)

    def test_joint_swap_and_equal_shape_control(self):
        result = ex.exchange(kernel=bool(find_spec('OCP')))
        self.assertEqual(result['refused_single_moves'], 2)
        self.assertTrue(result['wrong_edit_refused'])
        self.assertEqual(result['centroid_x_mm'][1], result['centroid_x_mm'][2])
        self.assertTrue(result['joint_reversal'])

    def test_a_time_that_looks_like_a_field_hides_no_field(self):
        # The time of saving stands in front of ResultOUT. At this second it ends in FE 32, like a field name.
        plan = ex.build(False, ex.cuts('BTB'))
        for second in (0x6b3832fd, 0x6b3832fe):
            raw, _ = plan.build(identity=replace(ex.UID, epoch=second))
            self.assertEqual(generator.inspect(raw)[0].hole_slots, (1, 2, 3))

    def test_height_and_depth_are_one_final_design(self):
        plan = ex.build(False, ex.cuts('BTB'))
        raw, report = plan.build(identity=ex.UID)
        with self.assertRaises(ValueError):
            editor.edit(raw, 'hole3.depth', 21)
        targets = {'hole1.depth': 18, 'hole3.depth': 21, 'pad.height': 25}
        made = editor.edit_many(raw, targets, expected_sha256=report['sha256'])
        result, check = generator.inspect(made)
        self.assertEqual(result.stock.height, 25)
        self.assertEqual(result.hole_slots, (1, 2, 3))
        self.assertIn([12, -32, 5, 25], check['solid']['rims'])
        self.assertIn([-55, 24, 5, 18], check['solid']['rims'])
        self.assertIn([54, 18, 5, 21], check['solid']['rims'])
        for bad in ({}, {'hole1.depth': 8}, {'hole1.depth': 13, 'hole2.depth': 7},
                    {'pad.height': 12, 'hole1.depth': 12}, {'hole3.depth': True},
                    {'hole3.depth': float('nan')}, [('hole3.depth', 11)]):
            with self.assertRaises(ValueError):
                editor.edit_many(raw, bad)
        with self.assertRaisesRegex(ValueError, 'source revision'):
            editor.edit_many(made, {'hole3.depth': 10}, expected_sha256=report['sha256'])
        plain = generator.pad(*ex.STOCK).pocket(*ex.POCKET)._render(ex.UID)
        with self.assertRaisesRegex(ValueError, 'positioned'):
            editor.edit_many(plain, {'pocket.depth': 6, 'pad.height': 18})

    def test_cli_numbered_add_remove_swap_and_no_partial_outputs(self):
        def run(*args, ok=True):
            proc = subprocess.run([sys.executable, '-m', *args], cwd=Path(__file__).resolve().parents[1],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
            if ok:
                return json.loads(proc.stdout)
        with TemporaryDirectory() as work:
            full, changed, reduced, last = [Path(work)/(name+'.CATPart') for name in 'abcd']
            add = ('catre', 'compose', '--pad', '180', '110', '20', '--pocket', '15', '10')
            a = ('--bore', '1', '-65', '24', '10', '8')
            b = ('--bore', '2', '-35', '24', '10', '13')
            c = ('--bore', '3', '54', '18', '10', 'through')
            for invalid in (a, (*c[:-1], '0'), (*c[:-1], '20'), (*c[:-1], 'nan'),
                            ('--hole', '54', '18', '10'), ('--free-hole',),
                            ('--bore', '4', '54', '18', '10', 'through')):
                run(*add, *a, *invalid, full, ok=False)
                self.assertFalse(full.exists())
            initial = run(*add, *c, *b, *a, full)
            self.assertEqual(initial['hole_slots'], [1, 2, 3])
            original = full.read_bytes()
            edit = ('catre', 'edit', full, 'hole1.offset_x', '35', changed)
            for more in ((), ('--also', 'hole1.offset_x', '65'), ('--also', 'hole3.depth', '10'),
                         ('--also', 'hole2.offset_x', '65', '--expect-sha256', '0'*64)):
                run(*edit, *more, ok=False)
                self.assertFalse(changed.exists())
            result = run(*edit, '--also', 'hole2.offset_x', '65', '--expect-sha256', initial['sha256'])
            self.assertEqual(result['editable_mm']['hole2.depth'], 13)
            self.assertEqual(generator.reopen(changed).geometry()['hole'], (-35, 24, 10, 8))
            run('catre', 'compose', '--from-part', changed, '--remove-hole', '2', reduced)
            keep = ordered162.verify_removal(changed.read_bytes(), reduced.read_bytes(), 2)[0]
            self.assertEqual(keep.hole_slots, (1, 3))
            run('catre', 'edit', reduced, 'hole1.depth', '11', last)
            compare = ('tools.blind162', '--compare', reduced, last, '--depth', '11')
            run(*compare, '--number', '3', ok=False)
            check = run(*compare, '--number', '1')
            self.assertEqual(check['driver']['local_id'], 4204)
            self.assertEqual(full.read_bytes(), original)


@skipUnless(find_spec('tools.editor156') and find_spec('scipy'), 'requires M4 and SciPy')
class Pending(TestCase):
    def test_selected_limit_on_equal_blind_owners(self):
        from tools import editor156, pending149
        if not hasattr(editor156, 'find'):
            self.skipTest('requires full parameter names from PR #92')
        for pattern in ('BBB', 'B-B', '-BB', '--B'):
            plan = ex.build(True, ex.cuts(pattern))
            raw = plan._render(ex.UID)
            for ordinal, number in enumerate(plan.hole_slots, 1):
                alias = 'Bore_Blind' if number == 1 else f'Bore_Blind_{number}'
                path = fr'Part1\PartBody\{alias}\HoleLimit.{ordinal}\Depth'
                serial = blind162.driver(raw, number)['row']
                self.assertEqual(editor156.find(raw, path), serial)
                made = editor156.edit(raw, path, 13)
                self.assertEqual(made, editor156.edit(raw, serial, 13))
                self.assertTrue(editor156.verify(raw, made, serial, 13)['ok'])
                plate_measure.check(made, **plan.geometry())
                if ordinal != number:
                    with self.assertRaises(pending149.Refused):
                        editor156.find(raw, path.replace(f'Limit.{ordinal}', f'Limit.{number}'))
