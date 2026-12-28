"""Two Hole edits and both inverse orders. No CAD files in the test outputs."""
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import combine139 as h, display136, reader138, shift135, thread138

DEV = os.getenv('CATRE_DEV48')
RUST = os.getenv('CATRE_CADMPEG135')
STATE = Path(__file__).resolve().parents[1] / 'state'


class Controls(TestCase):
    def test_exact_union_and_refusals(self):
        self.assertEqual(h._disjoint(b'ab', b'xb', b'ay', b'xy'),
                         dict(position=1, thread=1, union=2))
        for b, c, d in ((b'xb', b'xb', b'xb'), (b'xb', b'ay', b'xx'),
                        (b'xb', b'ay', b'xy!'), (b'ab', b'ay', b'ay')):
            with self.subTest(b=b, c=c, d=d), self.assertRaises(ValueError):
                h._disjoint(b'ab', b, c, d)

    def test_missing_input(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()) as out:
            self.assertEqual(h.run(h.report, 'combined edits', [folder]), 2)
            self.assertEqual(json.loads(out.getvalue()),
                             dict(status='unsupported', native_edit_verified=False))


@skipUnless(DEV and find_spec('catpart'), 'H-048 pair and pinned reader')
class Plate(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.pending = shift135.inputs(Path(DEV))
        cls.saved = json.loads((STATE/'h139.json').read_text())
        cls.result, cls.moved, cls.both, cls.wrong = h._exercise(cls.raw)

    def test_two_orders_and_exact_undo(self):
        expected = {k: v for k, v in self.saved.items() if k not in ('cadmpeg', 'solid', 'pending_refused')}
        self.assertEqual(self.result, expected)
        self.assertEqual(self.result['changed_bytes'], dict(position=65, thread=1, union=66))
        self.assertEqual(self.result['exact_undo_orders'], 2)
        self.assertEqual(thread138._inspect(self.both)[0].mm, 12)
        self.assertEqual(shift135._inspect(self.both)[0]['xy'], (-25, -25))

    def test_missing_edit_or_wrong_owner(self):
        for bad in (self.moved, self.wrong, thread138._edit(self.raw, 12)):
            with self.assertRaisesRegex(ValueError, 'wrong axis|wrong owner'):
                h._verify(self.raw, bad)
        with self.assertRaisesRegex(ValueError, 'pending operation'):
            h._exercise(self.pending)

    def test_wrong_axis_and_stale_display(self):
        y = (-30, -20)
        stale = shift135._move(self.raw, h.TARGET)
        wrong_axis = display136._rebuild(self.raw, shift135._move(self.raw, y))[0]
        with self.assertRaisesRegex(ValueError, 'wrong axis'):
            h._verify(self.raw, thread138._edit(wrong_axis, 12))
        with self.assertRaisesRegex(ValueError, 'wall chart'):
            h._verify(self.raw, thread138._edit(stale, 12))

    @skipUnless(find_spec('cadquery'), 'optional CadQuery')
    def test_stages(self):
        from tools.stage135 import compare
        self.assertEqual(compare(self.raw, self.both, h.TARGET), self.saved['solid'])

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_reader(self):
        self.assertEqual(reader138.compare(RUST, self.moved, self.both, self.wrong),
                         self.saved['cadmpeg'])
