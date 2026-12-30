"""H-162 companion. Prove what changes when a positioned middle Hole gets deeper."""
import json
from importlib.util import find_spec
from math import pi
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator, plate_measure
from tools import blind162, ordered162, repeat158

A, B, C = (-55, 24, 10), (12, -32, 10, 8), (54, 18, 10)
BASE = generator.pad(180, 110, 20).pocket(15, 10)
PAIR = BASE.hole(*A, number=1).hole(*C, number=3)
PLAN = PAIR.blind_hole(*B)


class Selection(TestCase):
    def test_fill_only_the_vacant_number_and_preserve_the_floor(self):
        self.assertEqual(PLAN, BASE.blind_hole(*B).hole(*A).hole(*C))
        self.assertEqual(PLAN.without_hole(2), PAIR)
        self.assertEqual(PLAN.without_pocket().insert_pocket(15, 10), PLAN)
        for depth in (0, 19.999, 20, 21, True, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                PAIR.blind_hole(*B[:3], depth)
        for action in (lambda: PLAN.blind_hole(*B), lambda: BASE.hole_pair(A, C).blind_hole(*B),
                       lambda: PAIR.blind_hole(*A, 8), lambda: PAIR.blind_hole(0, -32, 10, 8),
                       lambda: generator.pad(180, 110, 20).hole(*A).blind_hole(*B)):
            with self.assertRaises(ValueError):
                action()


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class Reopen(TestCase):
    def test_depth_and_thickness_have_distinct_owners_after_compaction(self):
        for base in (PLAN, PLAN.without_pocket()):
            for plan in (base, base.without_hole(1), base.without_hole(3),
                         base.without_hole(1).without_hole(3)):
                with self.subTest(pocket=bool(plan.recess), slots=plan.hole_slots):
                    raw, report = plan.build(identity=repeat158.UID)
                    slot = 'hole' if len(plan.holes) == 1 else 'hole2'
                    self.assertEqual(report['specification_objects'], (81 if plan.recess else 54)
                                     + 39*len(plan.holes)+2)
                    info = editor.inspect(raw)
                    self.assertEqual(info['family'], 'M5.7')
                    self.assertEqual(info['editable_mm'][slot+'.depth'], 8)
                    self.assertFalse(any(f'hole{i}.depth' in info['editable_mm'] for i in (1, 3)))
                    changed = editor._change(raw, slot+'.depth', 13, uid=repeat158.NEXT)[0]
                    _, check = blind162.verify_depth(raw, changed, 13)
                    self.assertEqual(check['driver']['local_id'], 4264)
                    self.assertEqual(check['fixed_rims'], 2*(len(plan.holes)+bool(plan.recess))-1)
                    self.assertEqual(editor._change(changed, slot+'.depth', 8, uid=repeat158.UID)[0], raw)
        raw = PLAN._render(repeat158.UID)
        taller = generator.inspect(editor.edit(raw, 'pad.height', 22))[1]
        self.assertEqual(taller['design_mm']['second'], B)
        self.assertIn([12, -32, 5, 8], taller['solid']['rims'])
        self.assertIn([54, 18, 5, 22], taller['solid']['rims'])
        for key, value in (('pad.height', 8), ('hole2.depth', 20), ('hole1.depth', 13),
                           ('hole2.depth', 8), ('hole.depth', 9)):
            with self.assertRaises(ValueError):
                editor.edit(raw, key, value)

    def test_equal_volume_changes_to_different_floors(self):
        # A radius ratio of 3 gives an area ratio of 9.
        raw = PLAN._render(repeat158.UID)
        intended = editor._change(raw, 'hole2.depth', 12.5, uid=repeat158.NEXT)[0]
        wrong = editor._change(raw, 'pocket.depth', 10.5, uid=repeat158.NEXT)[0]
        before, _ = generator.inspect(raw)
        self.assertEqual(before, PLAN)
        left, check = blind162.verify_depth(raw, intended, 12.5)
        right = generator.inspect(wrong)[1]
        self.assertAlmostEqual(check['volume_removed_mm3'], 112.5*pi, places=5)
        self.assertAlmostEqual(left['solid']['volume_mm3'], right['solid']['volume_mm3'])
        self.assertNotEqual(left['solid']['centroid_mm'][:2], right['solid']['centroid_mm'][:2])
        with self.assertRaisesRegex(ValueError, 'unrelated edit'):
            blind162.verify_depth(raw, wrong, 12.5)
        through = PAIR.hole(*B[:3])._render(repeat158.NEXT)
        with self.assertRaisesRegex(ValueError, 'extent'):
            blind162.verify_depth(raw, through, 12.5)

    def test_cli_separate_processes_and_no_partial_output(self):
        def run(*args, ok=True):
            proc = subprocess.run([sys.executable, '-m', *args], cwd=Path(__file__).resolve().parents[1],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
            if ok:
                return json.loads(proc.stdout)
        with TemporaryDirectory() as work:
            full, changed, pair, joined = [Path(work)/(name+'.CATPart') for name in 'abcd']
            blind = ('--blind-hole', '12', '-32', '10', '8')
            compose = ('catre', 'compose', '--pad', '180', '110', '20', '--pocket', '15', '10',
                       '--hole', '-55', '24', '10', *blind, '--hole', '54', '18', '10')
            run(*compose, *blind, full, ok=False)
            run(*compose, '--free-hole', full, ok=False)
            self.assertFalse(full.exists())
            initial = run(*compose, full)
            original = full.read_bytes()
            edit = ('catre', 'edit', full, 'hole2.depth')
            run(*edit, '20', changed, ok=False)
            run(*edit, '13', changed, '--expect-sha256', '0'*64, ok=False)
            self.assertFalse(changed.exists())
            after = run(*edit, '13', changed, '--expect-sha256', initial['sha256'])
            check = ('tools.blind162', '--compare', full, changed, '--depth')
            run(*check, '12', ok=False)
            self.assertEqual(run(*check, '13')['driver']['row'], 136)
            remove = ('catre', 'compose', '--from-part', changed, '--remove-hole', '2')
            run(*remove, *blind, pair, ok=False)
            run(*remove, '--expect-sha256', after['sha256'], pair)
            self.assertEqual(run('tools.ordered162', '--compare', changed, pair, '--removed', '2')
                             ['hole_slots'], [1, 3])
            run('catre', 'compose', '--from-part', pair, *blind, joined)
            self.assertEqual(generator.reopen(joined), PLAN)
            self.assertEqual(full.read_bytes(), original)


@skipUnless(find_spec('tools.editor156') and find_spec('scipy'), 'requires M4 and SciPy')
class Pending(TestCase):
    def test_depth_path_and_marks_after_removing_the_first_hole(self):
        from tools import crosscheck150 as c, editor156, pending149
        if not hasattr(editor156, 'find'):
            self.skipTest('requires full parameter names from PR #92')

        def path(n):
            return fr'Part1\PartBody\Bore_Blind_2\HoleLimit.{n}\Depth'

        for plan in (PLAN, PLAN.without_pocket()):
            for source, ordinal in ((plan, 2), (plan.without_hole(1), 1)):
                with self.subTest(pocket=bool(plan.recess), ordinal=ordinal):
                    raw = source._render(repeat158.UID)
                    driver = blind162.driver(raw)
                    access = dict(feature='Bore_Blind_2', kind='feature_length',
                                  member='BottomLimit.Dimension', from_mm=8, to_mm=13)
                    src = c.Source(raw)
                    serial = src.generated(access)
                    self.assertEqual(driver['row'], serial)
                    self.assertEqual(editor156.find(raw, path(ordinal)), serial)
                    with self.assertRaises(pending149.Refused):
                        editor156.find(raw, path(3-ordinal))
                    made = editor156.edit(raw, path(ordinal), 13)
                    self.assertEqual(made, editor156.edit(raw, serial, 13))
                    self.assertTrue(editor156.verify(raw, made, serial, 13)['ok'])
                    fields, stale, _ = src.spread(serial)
                    observed = c.Source(made)
                    self.assertEqual(c.Plan(fields, stale, None).project(src), c.observed(observed))
                    self.assertEqual(c.compare_lengths(c.length_suffixes(src, access), observed.data), 0)
                    plate_measure.check(made, **source.geometry())
                    with self.assertRaises(ValueError):
                        generator.inspect(made)
