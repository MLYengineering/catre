"""H-138. Use generated K16 controls in CI and the SHA-checked native pair locally."""
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre.foundation import compact
from catre.spec_stream import ref
from tools import k16, key80, reader138, rebind81, thread138 as h

DEV = os.getenv('CATRE_DEV48')
RUST = os.getenv('CATRE_CADMPEG135')
STATE = Path(__file__).resolve().parents[1] / 'state'


def misbind(raw, parameter, length):
    """Retarget one MAvalue serial without touching its Hole or the two LENGTHs."""
    e = h.Experiment(raw)
    row = e.rows[parameter]
    start = e.base + row.link_end - 1 - len(row.data)
    link = ref(e.w, 'MAvalue') + compact(length)
    if row.kind != 'MFparameter' or len(row.data) != len(link) or row.data == link:
        raise ValueError('bad control')
    return raw[:start] + link + raw[start+len(link):]


class Generated(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = k16.build('base')
        cls.longer = k16.create(k16.STOCK, k16.CASES['longer_thread'],
                                k16.Identity(1797811200, 16001))

    def test_exact_fresh_build_and_inverse(self):
        self.assertEqual(h._edit(self.raw, 12), self.longer)
        self.assertEqual(h._edit(self.longer, 10), self.raw)
        self.assertEqual(h._edit(self.longer, 12), self.longer)
        self.assertEqual(k16.check(self.longer)['metric']['thread_mm'], 12)

    def test_corrected_display_keys_keep_the_binding(self):
        corrected, plan = rebind81.build('k16', 'base')
        self.assertNotEqual(self.raw, corrected)
        trial = h._edit(corrected, 12)
        self.assertEqual(key80.inspect(trial), key80.inspect(corrected))
        self.assertEqual(h._inspect(trial), h._inspect(self.longer))
        at = plan['changes'][0]['file_span'][0]
        mixed = self.raw[:at] + corrected[at:at+1] + self.raw[at+1:]
        with self.assertRaisesRegex(ValueError, 'incomplete Hole bindings'):
            h._edit(mixed, 12)

    def test_same_value_different_parameter(self):
        for raw in (self.raw, self.longer):
            with self.subTest(depth=h._inspect(raw)[0].mm):
                bad = misbind(raw, 90, 74)
                self.assertEqual([i for i, (a, b) in enumerate(zip(raw, bad, strict=True))
                                  if a != b], [20765])
                self.assertEqual(h.Experiment(bad).fields(64)['ThreadDepth'], 73)
                with self.assertRaisesRegex(ValueError, 'parameter binding mismatch'):
                    h._edit(bad, 12)

    def test_conflicting_mode_and_invalid_dimensions(self):
        marker = k16.metric(h.Experiment(self.raw), 64)['markers']['thread']['span'][1] - 2
        bad = bytearray(self.raw)
        bad[marker] ^= 3
        with self.assertRaisesRegex(ValueError, 'thread and table conflict'):
            h._edit(bytes(bad), 12)
        for mm in (True, '12', 0, -1, 15, 16, float('nan'), float('inf')):
            with self.subTest(mm=mm), self.assertRaises(ValueError):
                h._edit(self.raw, mm)
        with self.assertRaisesRegex(ValueError, 'M10'):
            h._edit(k16.build('m8'), 12)

    def test_unrelated_change_and_wrong_depth(self):
        original = h._inspect(self.raw)
        with self.assertRaisesRegex(ValueError, 'wrong owner or depth'):
            h._verify(self.raw, self.longer, 11, original)
        bad = bytearray(self.longer)
        bad[h.read_regions(self.longer)[36].offset + 200] ^= 1
        with self.assertRaisesRegex(ValueError, 'unexpected bytes'):
            h._verify(self.raw, bytes(bad), 12, original)

    def test_no_private_path_in_report(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()) as out:
            self.assertEqual(h.main([folder]), 2)
            self.assertEqual(json.loads(out.getvalue()),
                             dict(status='unsupported', native_edit_verified=False))

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_cadmpeg_length_and_duplicate_target(self):
        def read(cmd, raw):
            args = [RUST, cmd, '--from', 'catia', '--limits', 'service', '-']
            if cmd == 'check':
                args.append('--json')
            return json.loads(subprocess.run(args, input=raw, timeout=60, check=True,
                                             capture_output=True).stdout)

        self.assertEqual(reader138.compare(RUST, self.raw, self.longer),
                         dict(thread_depths_mm=[[10], [12]], parameters=10, triangles=204))
        for raw in (self.raw, self.longer):
            bad = misbind(raw, 90, 74)
            a, b = read('dump', raw), read('dump', bad)
            self.assertNotEqual(a['native'], b['native'])
            for key in ('design', 'geometry', 'model'):
                self.assertEqual(a[key], b[key])
            report = read('check', raw)
            self.assertEqual(report, read('check', bad))
            self.assertFalse(report['check_report']['findings'])


@skipUnless(DEV, 'local H-048 pair')
class Plate(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.pending = h.shift135.inputs(Path(DEV))
        cls.saved = json.loads((STATE / 'h138.json').read_text())

    def test_owner_controls_and_byte_scope(self):
        actual = h.report(Path(DEV))
        self.assertEqual(actual, {k: v for k, v in self.saved.items() if k not in ('cadmpeg', 'solid')})
        self.assertEqual(actual['changed_bytes'], [29452])
        self.assertEqual(actual['rejected'], ['unchanged', 'smooth_only', 'both'])
        self.assertFalse(actual['native_edit_verified'])

    def test_foreign_alias_outside_tapped_closure(self):
        # The local M10 row still agrees when another Hole claims the same input.
        bad = misbind(self.raw, 252, 191)
        self.assertEqual(k16.metric(h.Experiment(bad), 182), k16.metric(h.Experiment(self.raw), 182))
        with self.assertRaisesRegex(ValueError, 'ambiguous thread binding'):
            h._edit(bad, 12)

    def test_other_table_and_pending_plate(self):
        with self.assertRaisesRegex(ValueError, 'pending operation'):
            h._edit(self.pending, 12)
        e = h.Experiment(self.raw)
        m = k16.metric(e, 182)
        pilot = self.raw.index(ref(e.w, '8.376mm'), *m['sheet'])
        for pos, reason in ((m['markers']['standard']['link'][1]-1, 'wrong table kind'),
                            (m['markers']['standard']['roster'][1]-2, 'default table roster'),
                            (pilot+1, 'metric row disagreement')):
            bad = bytearray(self.raw)
            bad[pos] ^= 1
            with self.subTest(pos=pos), self.assertRaisesRegex(ValueError, reason):
                h._edit(bytes(bad), 12)

    @skipUnless(find_spec('cadquery'), 'optional CadQuery solid check')
    def test_all_stored_stages(self):
        from tools.stage135 import compare
        actual = compare(self.raw, h._edit(self.raw, 12), (-30, -25))
        self.assertEqual(len(actual['stages']), 7)
        self.assertEqual(actual['stages'], self.saved['solid'])

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_independent_owner_and_wrong_owner(self):
        edited, wrong, _ = h._controls(self.raw)
        self.assertEqual(reader138.compare(RUST, self.raw, edited, wrong), self.saved['cadmpeg'])
        with self.assertRaises(ValueError):
            reader138.compare(RUST, self.raw, wrong, edited)
