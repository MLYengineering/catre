"""End-to-end H-158 controls, independent of input filenames and CATIA."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator
from tools import repeat158 as trial


class Repeated(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = trial.design()
        cls.base, cls.start = cls.plan.build(identity=trial.UID)

    def test_equal_drivers_and_reverse(self):
        meta = editor.inspect(self.base)
        self.assertEqual(meta['family'], 'M5.2')
        self.assertEqual(len(meta['editable_mm']), 9)
        self.assertNotIn('hole.diameter', meta['editable_mm'])
        with self.assertRaises(ValueError):
            editor.edit(self.base, 'hole.diameter', 14)
        raw, _ = editor._change(self.base, 'hole2.diameter', 14, uid=trial.NEXT)
        plan, report = generator.inspect(raw)
        self.assertFalse(report['native_edit_verified'])
        self.assertEqual(plan.bore, self.plan.bore)
        self.assertEqual(plan.recess, self.plan.recess)
        self.assertEqual(report['design_mm']['second'], (38, -16, 14))
        self.assertEqual(report['solid']['topology']['euler'], -2)
        self.assertAlmostEqual(report['solid']['volume_mm3'], 168411.77082757)
        self.assertEqual(editor._change(raw, 'hole2.diameter', 10, uid=trial.UID)[0], self.base)
        trial.preserved(self.plan._render(trial.NEXT), raw)

    def test_position_and_height_commute(self):
        def apply(a, b):
            return editor._change(editor.edit(self.base, *a), *b, uid=trial.NEXT)[0]
        thick, move = ('pad.height', 19), ('hole2.offset_x', 34)
        final = apply(thick, move)
        self.assertEqual(final, apply(move, thick))
        recovered, result = generator.inspect(final)
        self.assertEqual(recovered.bore, self.plan.bore)
        self.assertEqual(result['design_mm']['second'], (34, -16, 10))
        self.assertAlmostEqual(result['solid']['volume_mm3'], 202746.903509, places=5)
        for x, y in ((-44, 21), (34, -16)):
            for z in (0, 19):
                self.assertIn([x, y, 5, z], result['solid']['rims'])

    def test_reject_one_reference(self):
        for raw in (self.base, editor.edit(self.base, 'hole2.diameter', 14)):
            for field in ('serial', 'id'):
                bad, offset = trial.crossed(raw, field)
                self.assertEqual([i for i, (a, b) in enumerate(zip(raw, bad, strict=True))
                                  if a != b], [offset])
                with self.assertRaisesRegex(ValueError, 'Diameter|diameter'):
                    generator.inspect(bad)
                with self.assertRaises(ValueError):
                    editor.edit(bad, 'hole2.offset_x', 34)

    def test_reject_invalid_sequences_and_collisions(self):
        stock = generator.pad(140, 80, 16)
        cut = stock.pocket(15, 10)
        once = cut.hole(-44, 21, 10)
        for invalid in (
            lambda: self.plan.hole(-44, -15, 8).hole(45, 20, 8),
            lambda: once.hole(38, -16, 10, positioned=False),
            lambda: cut.hole(-44, 21, 10, positioned=False).hole(38, -16, 10),
            lambda: stock.hole(-44, 21, 10).hole(38, -16, 10),
            lambda: once.hole(-34, 21, 10),
            lambda: once.hole(-44, 21, 10),
            lambda: once.hole(1, -3, 10),
            lambda: once.hole(0, -30, 10),
            lambda: editor.edit(self.base, 'hole2.diameter', 60),
            lambda: editor.edit(self.base, 'hole2.offset_x', 1),
        ):
            with self.assertRaises(ValueError):
                invalid()

    def test_cli_extend_and_reopen(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            source, joined, direct, final = [folder/(k+'.CATPart') for k in ('a', 'b', 'c', 'd')]
            def cli(*args):
                out = subprocess.run([sys.executable, '-m', 'catre', *args], cwd=Path(__file__).resolve().parents[1],
                                     capture_output=True, text=True)
                self.assertEqual(out.returncode, 0, out.stderr)
                return json.loads(out.stdout)
            first = ['--pad', '140', '80', '16', '--pocket', '15', '10', '--hole', '-44', '21', '10']
            extra = ['--hole', '38', '-16', '10']
            meta = cli('compose', *first, source)
            before = source.read_bytes()
            joined_meta = cli('compose', '--from-part', source, '--expect-sha256', meta['sha256'],
                              *extra, joined)
            self.assertEqual(source.read_bytes(), before)
            self.assertEqual(joined_meta['operations'], ['Pad', 'Pocket', 'Hole', 'Hole'])
            cli('compose', *first, *extra, direct)
            self.assertEqual(generator.reopen(joined), generator.reopen(direct))
            cli('edit', joined, 'hole2.diameter', '14', final)
            self.assertEqual(generator.reopen(final).geometry()['second'], (38, -16, 14))


@skipUnless(os.getenv('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
class Reader(TestCase):
    def test_wrong_owner_keeps_mesh(self):
        exe = os.environ['CATRE_CADMPEG141']
        base, _ = trial.design().build(identity=trial.UID)
        for d in (10, 14):
            raw = base if d == 10 else editor._change(base, 'hole2.diameter', d, uid=trial.NEXT)[0]
            actual = trial.compare_reader(exe, raw, [(-44, 21, 10), (38, -16, d)])
            self.assertEqual(actual, {
                'serial': dict(offset=30723, second=[38, -16, 10, False], findings=[], same_mesh=True),
                'id': dict(offset=23277, second=[38, -16, d, True], findings=[], same_mesh=True)})
