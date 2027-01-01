"""Remove a preceding operation and recover both independent Hole drivers from disk."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator
from tools import repeat158, reorder159


class Reorder(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = repeat158.design()
        cls.plan = cls.full.without_pocket()
        cls.bare = cls.plan.build(identity=repeat158.UID)[0]

    def test_driver_round_trips_after_removal(self):
        meta = editor.inspect(self.bare)
        self.assertEqual(meta['family'], 'M5.3')
        changes = {'pad.height': 18, 'hole1.diameter': 12, 'hole2.diameter': 14,
                   'hole1.offset_x': 47, 'hole1.offset_y': 23,
                   'hole2.offset_x': 36, 'hole2.offset_y': 15}
        self.assertEqual(meta['editable_mm'].keys(), changes.keys())
        for field, value in changes.items():
            with self.subTest(field=field):
                raw = editor._change(self.bare, field, value, uid=repeat158.NEXT)[0]
                self.assertEqual(editor.inspect(raw)['editable_mm'], {**meta['editable_mm'], field: value})
                self.assertEqual(editor._change(raw, field, meta['editable_mm'][field],
                                                uid=repeat158.UID)[0], self.bare)
        with self.assertRaises(ValueError):
            editor.edit(self.bare, 'pocket.depth', 8)

    def test_no_silent_promotion_or_overlap(self):
        stock = generator.pad(140, 80, 16)
        a, b = (-44, 21, 10), (38, -16, 10)
        self.assertEqual(stock.hole_pair(a, b), self.plan)
        self.assertEqual(self.plan.insert_pocket(15, 10), self.full)
        self.assertEqual(self.plan.insert_pocket(11, 6), stock.pocket(11, 6).hole_pair(a, b))
        once = stock.hole(*a)
        for invalid in (
            lambda: self.plan.without_pocket(),
            lambda: self.full.insert_pocket(12, 8),
            lambda: self.plan.insert_pocket(15, 16),
            lambda: once.insert_pocket(15, 10),
            lambda: once.hole_pair(a, b),
            lambda: stock.hole_pair(a, a),
            lambda: stock.hole_pair(a, (38, -16)),
            lambda: stock.pocket(15, 10).hole(*a, positioned=False).without_pocket(),
        ):
            with self.assertRaises(ValueError):
                invalid()

    def test_pre_removal_diameter_serial_is_not_a_valid_target(self):
        for serial in (101, 140):
            bad, offset = reorder159.stale(self.bare, serial)
            self.assertEqual([i for i, (a, b) in enumerate(zip(self.bare, bad, strict=True))
                              if a != b], [offset])
            with self.assertRaises(ValueError):
                generator.inspect(bad)
            with self.assertRaises(ValueError):
                editor.edit(bad, 'hole2.diameter', 14)

    def test_isolated_processes_and_no_partial_publication(self):
        def cli(*args, ok=True):
            result = subprocess.run([sys.executable, '-m', 'catre', *args], capture_output=True,
                                    text=True, cwd=Path(__file__).resolve().parents[1])
            if ok:
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn('Traceback', result.stderr)

        with TemporaryDirectory() as work:
            source, bare, wide, final, moved, bad = [Path(work)/(c+'.CATPart') for c in 'abcdef']
            meta = self.full.save(source)
            original = source.read_bytes()
            remove = ('compose', '--from-part', source, '--remove-pocket')
            cli(*remove, '--expect-sha256', '0'*64, bad, ok=False)
            cli(*remove, '--pocket', '12', '8', bad, ok=False)
            cli(*remove, '--hole', '-41', '-18', '8', bad, ok=False)
            info = cli(*remove, '--expect-sha256', meta['sha256'], bare)
            self.assertEqual(info['operations'], ['Pad', 'Hole', 'Hole'])
            self.assertEqual(info['specification_objects'], 132)
            self.assertEqual(source.read_bytes(), original)
            saved = bare.read_bytes()
            cli(*remove, bare, ok=False)
            self.assertEqual(bare.read_bytes(), saved)
            cli('edit', bare, 'hole2.diameter', '14', wide)
            cli('compose', '--from-part', wide, '--pocket', '45', '12',
                '--pocket', '14', '7', bad, ok=False)
            cli('compose', '--from-part', wide, '--pocket', '15', '10', final)
            self.assertEqual(generator.reopen(final),
                             generator.pad(140, 80, 16).pocket(15, 10).hole(-44, 21, 10).hole(38, -16, 14))
            cli('edit', bare, 'hole2.offset_x', '5', moved)
            cli('compose', '--from-part', moved, '--pocket', '15', '10', bad, ok=False)
            self.assertFalse(bad.exists())
            cli('compose', '--pad', '140', '80', '16', '--hole', '-44', '21', '10',
                '--hole', '38', '-16', '10', bad)
            self.assertEqual(generator.reopen(bad), self.plan)

    @skipUnless(os.getenv('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
    def test_reader_omits_diameter_on_wrong_kind_and_missing_target(self):
        raw = editor._change(self.bare, 'hole2.diameter', 14, uid=repeat158.NEXT)[0]
        controls = reorder159.reader_control(os.environ['CATRE_CADMPEG141'], raw)
        self.assertEqual(controls, [dict(stale=i, byte=26607, diameters=[True, False],
                                         findings=[], same_mesh=True) for i in (101, 140)])
