"""Saved-file controls for the ordered R21 Hole collection."""
import json
from importlib.util import find_spec
from itertools import combinations
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator, plate_measure
from tools import ordered162, repeat158


A, B, C = (-55, 24, 10), (12, -32, 10), (54, 18, 10)
BASE = generator.pad(180, 110, 20).pocket(15, 10)
PLAN = BASE.hole_pair(A, B).hole(*C)


class Ordered(TestCase):
    def test_select_by_number_and_refill_lowest_available(self):
        for removed in (1, 2, 3):
            sparse = PLAN.without_hole(removed)
            self.assertEqual(sparse.hole(*(A, B, C)[removed-1]), PLAN)
            with self.assertRaises(ValueError):
                sparse.without_hole(removed)
        self.assertEqual(BASE.hole(*C, number=3).hole(*A).hole(*B), PLAN)
        for number in (0, True, 1.0, 4, '2'):
            for method in (lambda: BASE.hole(*C, number=number), lambda: PLAN.without_hole(number)):
                with self.assertRaises(ValueError):
                    method()
        for action in (lambda: PLAN.hole(55, -34, 8), lambda: BASE.hole(*C, positioned=False, number=3),
                       lambda: PLAN.without_hole(2).hole(*B, number=3),
                       lambda: PLAN.without_hole(2).hole(*C)):
            with self.assertRaises(ValueError):
                action()


@skipUnless(find_spec('scipy'), 'optional triangulator')
class Reopen(TestCase):
    def test_all_subsets_and_both_predecessors(self):
        for plan in (PLAN, PLAN.without_pocket()):
            for size in (1, 2, 3):
                for keep in combinations((1, 2, 3), size):
                    sub = plan
                    for n in set((1, 2, 3))-set(keep):
                        sub = sub.without_hole(n)
                    with self.subTest(pocket=bool(plan.recess), keep=keep):
                        raw, info = sub.build(identity=repeat158.UID)
                        self.assertEqual(info['hole_slots'], list(keep))
                        self.assertEqual([hole for _, hole in sub.groups], [plan.holes[i-1] for i in keep])
                        self.assertEqual(info['specification_objects'], (81 if plan.recess else 54)+39*size)
                        keys = {k.split('.')[0] for k in editor.inspect(raw)['editable_mm'] if k.startswith('hole')}
                        self.assertEqual(keys, {'hole'} if size == 1 else {f'hole{i}' for i in keep})
                        if sub.recess:
                            bare = sub.without_pocket()
                            self.assertEqual(bare.insert_pocket(15, 10)._render(repeat158.UID), raw)

    def test_stale_selection_and_renumbering_are_refused(self):
        full = PLAN._render(repeat158.UID)
        sparse = PLAN.without_hole(2)._render(repeat158.NEXT)
        dense = BASE.hole_pair(A, C)._render(repeat158.NEXT)
        with self.assertRaisesRegex(ValueError, 'wrong remaining owners'):
            ordered162.verify_removal(full, dense, 2)
        with self.assertRaisesRegex(ValueError, 'wrong remaining geometry'):
            ordered162.verify_removal(full, sparse, 1)
        for key in ('hole2.diameter', 'hole.diameter', 'hole2.offset_y'):
            with self.assertRaisesRegex(ValueError, 'unknown'):
                editor.edit(sparse, key, 14)
        # Reposition the last point across two fresh revisions. Preserve the sign of X on 1.
        shifted = editor.edit(sparse, 'hole3.offset_y', 23)
        shifted = editor.edit(shifted, 'hole1.offset_x', 58)
        plan = generator.inspect(shifted)[0]
        self.assertEqual(plan, BASE.hole(-58, 24, 10).hole(54, 23, 10, number=3))

    def test_cli_fresh_process_per_revision(self):
        def cli(*args, ok=True):
            proc = subprocess.run([sys.executable, '-m', *args], cwd=Path(__file__).resolve().parents[1],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
            if ok:
                return json.loads(proc.stdout)
        with TemporaryDirectory() as work:
            full, sparse, edited, restored = [Path(work)/(name+'.CATPart') for name in 'abcd']
            initial = cli('catre', 'compose', '--pad', '180', '110', '20', '--pocket', '15', '10',
                          '--hole', '-55', '24', '10', '--hole', '12', '-32', '10',
                          '--hole', '54', '18', '10', full)
            source = full.read_bytes()
            info = cli('catre', 'compose', '--from-part', full, '--expect-sha256', initial['sha256'],
                       '--remove-hole', '2', sparse)
            self.assertEqual(full.read_bytes(), source)
            got = cli('tools.ordered162', '--compare', full, sparse, '--removed', '2')
            self.assertEqual(got['hole_slots'], [1, 3])
            self.assertEqual(got['bindings'][1]['ids'][4], 4328)
            self.assertEqual(got['bindings'][1]['serials'][4], 140)
            cli('tools.ordered162', '--compare', full, sparse, '--removed', '3', ok=False)
            cli('catre', 'edit', sparse, 'hole2.diameter', '14', edited, ok=False)
            cli('catre', 'edit', sparse, 'hole3.diameter', '14', '--expect-sha256',
                initial['sha256'], edited, ok=False)
            self.assertFalse(edited.exists())
            after = cli('catre', 'edit', sparse, 'hole3.diameter', '14', '--expect-sha256',
                        info['sha256'], edited)
            self.assertEqual(after['hole_slots'], [1, 3])
            self.assertFalse(after['native_edit_verified'])
            cli('catre', 'compose', '--from-part', edited, '--hole', '12', '-32', '10', restored)
            self.assertEqual(generator.reopen(restored), BASE.hole_pair(A, B).hole(54, 18, 14))


@skipUnless(find_spec('tools.editor156') and find_spec('scipy'), 'requires M4 and SciPy')
class Pending(TestCase):
    def test_revision_specific_parameter_paths(self):
        from tools import editor156, pending149
        if not hasattr(editor156, 'find'):
            self.skipTest('requires the full parameter name selector from PR #92')
        root = r'Part1\PartBody\Bore_Through_3'
        diameter = root+r'\Diameter'

        def distance(n):
            return root+fr'\Position_Bore_3\Offset.{n}\Offset'

        for plan in (PLAN, PLAN.without_pocket()):
            full = plan._render(repeat158.UID)
            reduced = plan.without_hole(2)._render(repeat158.NEXT)
            first = 14 if plan.recess else 13
            row = 179 if plan.recess else 152
            for raw, shift, ordinal in ((full, 0, first), (reduced, 39, first-2)):
                for path, index, value in ((diameter, row, 14), (distance(ordinal), row+16, 57),
                                           (distance(ordinal+1), row+18, 23)):
                    with self.subTest(path=path, shift=shift):
                        self.assertEqual(editor156.find(raw, path), index-shift)
                        self.assertEqual(editor156.edit(raw, path, value),
                                         editor156.edit(raw, index-shift, value))
            for obsolete in (distance(first), distance(first+1), diameter.replace('_3', '_2')):
                with self.assertRaises(pending149.Refused):
                    editor156.edit(reduced, obsolete, 14)

    def test_same_alias_before_and_after_removal(self):
        from tools import crosscheck150 as c, editor156
        for triple in (PLAN, PLAN.without_pocket()):
            for plan in (triple, triple.without_hole(2)):
                raw = plan._render(repeat158.UID)
                src = c.Source(raw)
                for selector, old, target in ((dict(kind='feature_length', member='Diameter'), 10, 14),
                                              (dict(kind='axis_distance', axis='V'), 54, 57),
                                              (dict(kind='axis_distance', axis='H'), 18, 23)):
                    with self.subTest(slots=plan.hole_slots, pocket=bool(plan.recess), selector=selector):
                        request = dict(selector, feature='Bore_Through_3', from_mm=old, to_mm=target)
                        driver = src.generated(request)
                        fields, stale, _ = src.spread(driver)
                        predicted = c.Plan(fields, stale, None).project(src)
                        suffixes = c.length_suffixes(src, request)
                        made = editor156.edit(raw, driver, target)
                        seen = c.Source(made)
                        self.assertTrue(editor156.verify(raw, made, driver, target)['ok'])
                        self.assertEqual(predicted, c.observed(seen))
                        self.assertEqual(c.compare_lengths(suffixes, seen.data), 0)
                        plate_measure.check(made, **plan.geometry())
