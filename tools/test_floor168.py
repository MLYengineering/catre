"""H-168 · Select the floor explicitly and preserve that choice across edits."""
from importlib.util import find_spec
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator
from tools import floor168 as f, lineage70, mounting166, plate_reference, repeat158


class Selection(TestCase):
    def test_require_the_terminal_through_hole_inside_the_floor(self):
        stock = generator.pad(180, 110, 20)
        pocket = stock.rectangular_pocket(50, 30, 6)
        for plan in (stock, stock.pocket(15, 6)):
            with self.assertRaises(ValueError):
                plan.floor_hole(10, 4, 10)
        for x, y in ((10, 10), (19.998, 4), (20, 4), (28, 4), (50, 4), (0, 4)):
            with self.assertRaises(ValueError):
                pocket.floor_hole(x, y, 10)
        with self.assertRaises(ValueError):
            pocket.hole(10, 4, 10)
        with self.assertRaises(ValueError):
            pocket.blind_hole(10, 4, 10, 12)
        plan = pocket.floor_hole(10, 4, 10, number=1)
        with self.assertRaises(ValueError):
            plan.hole(54, 18, 10)
        with self.assertRaises(ValueError):
            plan.floor_hole(-10, -4, 10)
        with self.assertRaises(ValueError):
            plan.without_pocket()
        self.assertEqual(plan.without_hole(1), pocket)


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class Reopen(TestCase):
    def test_frozen_edits_and_reversal(self):
        report = f.run(kernel=bool(find_spec('OCP')))
        self.assertEqual(report['joint']['wall_z_mm'], [9, 24])
        self.assertEqual(report['pocket_only']['wall_z_mm'], [9, 20])
        self.assertEqual(report['stable_hole_ids'], 33)
        self.assertEqual(report['controls']['parent']['changed_bytes'], 1)
        self.assertEqual(report['controls']['chart']['changed_bytes'], 3)
        self.assertFalse(report['native_edit_verified'])

    def test_every_terminal_number_and_outer_selection(self):
        # The same physical opening can have three different owner numbers.
        base = generator.pad(180, 110, 20).rectangular_pocket(50, 30, 6)
        count = 0
        for number in range(1, 4):
            for pattern in product('-TB', repeat=number-1):
                outer = base
                expected = []
                for n, state in enumerate(pattern, 1):
                    if state == '-':
                        continue
                    cut = f.BEFORE['hole' if n == 1 else 'second']
                    if state == 'T':
                        cut = cut[:3]
                    add = outer.blind_hole if state == 'B' else outer.hole
                    outer = add(*cut, number=n)
                    expected.append(cut)
                plan = outer.floor_hole(10, 4, 10, number=number)
                raw, report = plan.build(identity=repeat158.UID)
                self.assertEqual(report['floor_slot'], number)
                opened, _ = generator.inspect(raw)
                self.assertEqual(opened.without_hole(number), outer)
                self.assertEqual(report['display']['floor_opening'], [10, 4, 5, 6])
                if find_spec('OCP'):
                    dims = dict(width=180, length=110, height=20, pocket=(50, 30, 6))
                    dims.update(zip(('hole', 'second', 'third'), [*expected, (10, 4, 10)]))
                    plate_reference.check(report, **dims)
                count += 1
        self.assertEqual(count, 13)

    def test_same_shape_wrong_parent(self):
        raw = f.plate(f.BEFORE)._render(repeat158.UID)
        other = f.wrong_parent(raw)
        with self.assertRaisesRegex(ValueError, 'cap lineage'):
            lineage70.trace(other, after_pocket=True)
        for bad in (other, f.stale_chart(raw)):
            with self.assertRaises(ValueError):
                generator.inspect(bad)
            with self.assertRaises(ValueError):
                editor.edit(bad, 'pad.height', 22)

    def test_control_and_topology_changes(self):
        raw = f.plate(f.BEFORE)._render(repeat158.UID)
        disjoint = mounting166.plate(mounting166.BEFORE)._render(repeat158.UID)
        with self.assertRaisesRegex(ValueError, 'intersects'):
            editor.edit_many(disjoint, {'hole3.offset_x': 10, 'hole3.offset_y': 4})
        with self.assertRaisesRegex(ValueError, 'inside'):
            editor.edit(raw, 'hole3.offset_x', 54)
        with self.assertRaisesRegex(ValueError, 'non-driving'):
            editor.edit(raw, 'hole3.depth', 15)
        with self.assertRaisesRegex(ValueError, 'inside'):
            editor.edit(raw, 'pocket.width', 30)
        # Shrinking the Pocket and moving the Hole together is legal.
        changed = editor.edit_many(raw, {'pocket.width': 30, 'hole3.offset_x': 8})
        design, report = generator.inspect(changed)
        self.assertEqual(report['solid']['floor_opening'], [8, 4, 5, 6])
        self.assertEqual(design.geometry()['pocket'], (30, 30, 6))

    def test_cli_remove_and_reinsert_on_reopened_plate(self):
        def run(*args, ok=True):
            p = subprocess.run([sys.executable, '-m', 'catre', *args], capture_output=True, text=True)
            self.assertEqual(p.returncode == 0, ok, p.stderr)
            if ok:
                return json.loads(p.stdout)

        with TemporaryDirectory() as folder:
            source, target, bare, restored = [Path(folder)/(k+'.CATPart') for k in ('a', 'b', 'c', 'd')]
            arg = ('compose', '--pad', '180', '110', '20', '--rect-pocket', '50', '30', '6')
            run(*arg, '--bore', '3', '10', '4', '10', 'through', source, ok=False)
            self.assertFalse(source.exists())
            initial = run(*arg, '--bore', '1', '-65', '24', '10', '8', '--bore', '2', '-35', '24', '10', '13',
                          '--bore', '3', '10', '4', '10', 'floor-through', source)
            self.assertEqual(initial['floor_slot'], 3)
            run('edit', source, 'pocket.length', '18', target, ok=False)
            self.assertFalse(target.exists())
            edited = run('edit', source, 'pad.height', '24', target, '--also', 'pocket.depth', '9',
                         '--also', 'hole1.depth', '12', '--expect-sha256', initial['sha256'])
            self.assertEqual((edited['family'], edited['floor_slot']), ('M5.9', 3))
            run('compose', '--from-part', target, '--remove-hole', '3', bare)
            self.assertEqual(editor.inspect_file(bare)['family'], 'M5.8')
            run('compose', '--from-part', bare, '--bore', '3', '10', '4', '10', 'floor-through', restored)
            self.assertEqual(generator.reopen(restored), f.plate(f.AFTER))
            self.assertEqual(generator.reopen(source, expected_sha256=initial['sha256']), f.plate(f.BEFORE))
