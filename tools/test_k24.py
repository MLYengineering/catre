"""K24 edit on generated parts, and on native development files when supplied."""
from io import StringIO
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main, skipUnless
from unittest.mock import patch

from catre.check_document import read_regions
from catre.synchro import STALE, SYNCED, State, flag_at
from tools import k24
from tools.audit103 import STALE as NATIVE_STALE, UPDATED, compare
from tools.mixed55 import Experiment
from tools.test_short83 import shorten

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'examples/native'
EPOCH = 1900000000
DEV = os.environ.get('CATRE_DEV48')
FTC07 = os.environ.get('CATRE_NIST_FTC07')
HAS_PAIR = DEV and all((Path(DEV)/d).is_file() for d in (UPDATED, NATIVE_STALE))
COHORT = os.environ.get('CATRE_DEV83')


def state(raw):
    e = Experiment(raw)
    return State(e.s, e.rows, e.w)


class SyntheticTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (NATIVE/'K5_11.CATPart').read_bytes()
        cls.data, cls.report = k24.edit(cls.raw, 20, epoch=EPOCH)

    def test_flag_rule_on_generated_parts(self):
        for name in ('K5_7', 'K5_9', 'K5_11'):
            s = state((NATIVE/(name+'.CATPart')).read_bytes())
            roles = [(s.role(i), s.stale(i)) for i in s.fields]
            self.assertFalse({('synced', True), ('open', False)} & set(roles))
            self.assertTrue({('synced', False), ('open', True)} <= set(roles))

    def test_edit_marks_the_whole_chain(self):
        self.assertEqual((self.report['old_mm'], self.report['new_mm']), (16, 20))
        self.assertEqual(self.report['stale_features'], ['Pad_Block', 'Pocket_Circle'])
        self.assertEqual(self.report['bytes'], [60818, 60818])
        self.assertFalse(self.report['catia_tested'])
        s = state(self.data)
        self.assertEqual({i for i in s.fields if s.stale(i) and s.role(i)=='open'} -
                         {i for i in s.fields if state(self.raw).stale(i)}, {2, 3, 5, 25, 27, 60})
        # The limit still names the identifier it saw last. The length has a new one.
        limit = {f.name: f for f in s.fields[27]}['Length']
        ids = k24.Part(self.data).ids
        self.assertEqual((limit.operand, ids[29]), (27023, 27070))
        self.assertFalse(limit.marker & SYNCED)

    def test_everything_else_is_untouched(self):
        a, b = read_regions(self.raw), read_regions(self.data)
        self.assertEqual([i for i in a if a[i].payload!=b[i].payload], [12, 16])
        self.assertLess(sum(x!=y for x, y in zip(self.raw, self.data)), 40)
        part = k24.Part(self.raw)
        self.assertEqual(k24.assemble(part.regions, {}), self.raw)

    def test_incomplete_edits_differ(self):
        self.assertEqual(compare(self.data, self.data), [])
        self.assertEqual(compare(self.raw, self.data), [2, 3, 5, 25, 27, 29, 60])

    def test_wider_identifier(self):
        # The old identifier takes two bytes and the next free one takes five.
        from catre.body_modes import modes
        from catre.product import Identity
        from tools.k59 import build
        try:
            raw, _ = build(15, 10, Identity(1797670000, 39711, line_id=5040), mode_builder=modes)
        except ImportError:
            self.skipTest('the circle writer needs SciPy')
        regions = read_regions(raw)
        raw = k24.assemble(regions, {16: shorten(regions[16].payload)})
        data, report = k24.edit(raw, 20, epoch=EPOCH)
        self.assertEqual(report['bytes'][1]-report['bytes'][0], 3)
        self.assertEqual([k24.Part(x).ids[29] for x in (raw, data)], [5081, 5128])

    def test_refusals(self):
        for mm in (16, 0, -1, float('nan'), float('inf'), 1e6, True):
            with self.assertRaises(ValueError):
                k24.edit(self.raw, mm, epoch=EPOCH)
        with self.assertRaisesRegex(ValueError, 'not up to date'):
            k24.edit(self.data, 25, epoch=EPOCH)
        with self.assertRaisesRegex(ValueError, 'name exactly one Pad'):
            k24.edit(self.raw, 20, epoch=EPOCH, name='Pocket_Circle')
        with self.assertRaisesRegex(ValueError, 'length header'):
            k24.edit(self.raw, 20, epoch=1)

    def test_other_release_named(self):
        with self.assertRaisesRegex(ValueError, 'saved by V5R29SP3HF0'):
            k24.Part(self.raw.replace(b'V5R21SP0HF0', b'V5R29SP3HF0'))
        with self.assertRaisesRegex(ValueError, 'not a CATIA V5 document'):
            k24.Part(b'something else')

    def test_other_limit_and_support_refused(self):
        part = k24.Part(self.raw)
        row = part.e.rows[28]
        self.assertEqual(row.kind, 'PrismLimitType')
        base = part.regions[16].offset
        for at, new, reason in ((row.end-3, b'\x82', 'not a dimension'),):
            bad = self.raw[:base+at]+new+self.raw[base+at+1:]
            with self.assertRaisesRegex(ValueError, reason):
                k24.edit(bad, 20, epoch=EPOCH)
        part.state.links[17] = dict(part.state.links[17], GenerElts=26)
        with self.assertRaisesRegex(ValueError, 'model face'):
            part.plan(part.pad())

    def test_command_never_overwrites(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)/'new.CATPart'
            args = ['k24', str(NATIVE/'K5_11.CATPart'), str(out), '--pad-length', '20']
            with patch('sys.argv', args), redirect_stdout(StringIO()) as text:
                k24.main()
            self.assertEqual(json.loads(text.getvalue())['new_mm'], 20)
            before = out.read_bytes()
            with patch('sys.argv', args), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                k24.main()
            self.assertEqual(out.read_bytes(), before)
            with patch('sys.argv', ['k24', str(out)]), redirect_stdout(StringIO()) as text:
                k24.main()
            pad, = json.loads(text.getvalue())['pads']
            self.assertFalse(pad['editable'])


@skipUnless(HAS_PAIR, 'two local R21 development inputs required')
class NativePairTests(TestCase):
    def test_same_content_as_the_native_stale_save(self):
        from tools.audit103 import plate
        recorded = json.loads((ROOT/'state/h103.json').read_text())['plate']
        self.assertEqual(plate(Path(DEV)), recorded)
        self.assertEqual(recorded['records_equal'], 273)
        self.assertEqual(recorded['edit']['stale_features'], ['Pad_Base', 'Hole_Blind', 'Hole_Through',
            'Hole_Counterbore', 'Hole_Threaded', 'CoolingPort_A', 'Pocket_Control'])


@skipUnless(COHORT and DEV and FTC07, 'H-083 cohort, H-087 pairs and FTC-07 required')
class CohortTests(TestCase):
    def test_snapshots(self):
        from tools import audit103, state102
        folder = Path(COHORT)
        self.assertEqual(state102.audit(folder, Path(FTC07).read_bytes()),
                         json.loads((ROOT/'state/h102.json').read_text()))
        self.assertEqual(audit103.cohort(folder), json.loads((ROOT/'state/h103.json').read_text())['cohort'])


if __name__=='__main__':
    main()
