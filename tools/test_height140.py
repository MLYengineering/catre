"""H-140. Synthetic specification controls, optional full development trial."""
from importlib.util import find_spec
import json
from math import dist, pi, sin, tau
import os
from pathlib import Path
import subprocess
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.synchro import flag_at, STALE
from tools import height140 as h, k18, reader140, shift135

DEV = os.getenv('CATRE_DEV48')
RUST = os.getenv('CATRE_CADMPEG135')
STATE = Path(__file__).resolve().parents[1] / 'state'


class Generated(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = k18.build('base')
        cls.raised = k18.create(k18.Block(180, 100, 27), k18.Blind(-65, -25, 10, 12),
                                k18.Through(-30, -25, 10), k18.Identity(1797811200, 18001))
        cls.slots = h._slots(cls.raw, 25)

    def test_detached_is_a_third_choice(self):
        self.assertEqual(self.slots, h._slots(self.raised, 27))
        self.assertEqual(self.slots, (10704, 19373, 18492))
        a, b, c = self.slots
        trial = h._replace(self.raw, [a, b], 25, 27)
        spec = read_regions(self.raised)[16]
        self.assertEqual(h._changed(read_regions(trial)[16].payload, spec.payload), 1)
        self.assertTrue(read_regions(h._replace(trial, [c], 25, 27))[16] == spec)
        for omit in (a, b):
            with self.subTest(omit=omit), self.assertRaisesRegex(ValueError, 'stale bound length'):
                h._slots(h._replace(self.raised, [omit], 27, 25), 27)

    def test_wrong_mode(self):
        e = h.Experiment(self.raw)
        p = e.base+e.rows[104].end-3
        self.assertEqual(self.raw[p], 0x84)
        bad = self.raw[:p]+b'\x83'+self.raw[p+1:]
        with self.assertRaisesRegex(ValueError, 'Up To Last signature'):
            h._slots(bad, 25)

    def test_limit_and_child_flags(self):
        e = h.Experiment(self.raw)
        for i in (27, 29, 103, 104, 105):
            bad = bytearray(self.raw)
            bad[e.base+flag_at(e.rows[i])] |= STALE
            # The graph decoder already refuses the changed child headers.
            reason = 'pending limit' if i in (27, 103) else 'unknown or duplicate object ID'
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, reason):
                h._slots(bytes(bad), 25)

    @skipUnless(find_spec('catpart'), 'optional pinned Python reader')
    def test_synthetic_display_gain(self):
        from catpart.geometry.export import export_mesh_with_faces
        from examples.interop.mesh_centroid import measure

        def mesh(raw, z):
            summary, points, faces, _ = export_mesh_with_faces(raw)
            self.assertEqual((summary['quality']['status'], len(points), len(faces)),
                             ('complete', 200, 400))
            self.assertEqual(max(v[2] for v in points), z)
            ring = [v for v in points if v[2] == z and abs(dist(v[:2], (-30, -25))-5) < 1e-5]
            self.assertEqual(len(ring), 48)
            return measure(points, faces)

        old = mesh(self.raw, 25)
        stale = h._replace(self.raw, self.slots[:2], 25, 27)
        self.assertEqual(mesh(stale, 25), old)
        gain = mesh(self.raised, 27)['volume_mm3']-old['volume_mm3']
        self.assertAlmostEqual(gain, 35843.368551, places=5)
        self.assertLess(abs(gain-(36000-48*25*sin(tau/48))), .001)

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_independent_readings(self):
        """One detached and two bound substitutions. Leave the 27 mm solid untouched."""
        a, b, c = self.slots
        for slot in (None, c, b, a):
            raw = self.raised if slot is None else h._replace(self.raised, [slot], 27, 25)

            def command(*args):
                proc = subprocess.run([RUST, *args, '--from', 'catia', '--limits', 'service', '-'],
                                      input=raw, capture_output=True, timeout=60, check=True)
                return json.loads(proc.stdout)

            doc = command('dump')
            self.assertEqual(command('check', '--json')['status'], 'ok')
            body, = command('measure', '--json', '--mesh')['measure']['bodies']
            self.assertEqual(body['bbox']['max']['z'], 27)
            design = doc['design']
            reading = reader140.normalize(design, 25 if slot == a else 27, 25 if slot == b else 27)
            decoded = reading, doc['geometry'], doc['model']
            if slot is None:
                baseline = decoded
            else:
                self.assertTrue(decoded == baseline)


@skipUnless(DEV and find_spec('catpart'), 'H-048 pair and pinned reader')
class Plate(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.pending = shift135.inputs(Path(DEV))
        cls.raised = h._project(cls.raw, 25, 27)
        cls.slots = h._slots(cls.raw, 25)

    def test_pending_and_unexplained_changes(self):
        with self.assertRaisesRegex(ValueError, 'pending operation'):
            h._project(self.pending, 25, 27)
        a, b, c = self.slots
        self.assertEqual((a, b, c), (11372, 20077, 19192))
        for slot in (a, b):
            with self.subTest(slot=slot), self.assertRaises(ValueError):
                h._verify(self.raw, h._replace(self.raised, [slot], 27, 25))
        with self.assertRaisesRegex(ValueError, 'unexpected detached depth'):
            h._verify(self.raw, h._replace(self.raised, [c], 25, 27))
        # Surface 728 on the first blind floor. The seven face counts still match.
        with self.assertRaises(ValueError):
            h._verify(self.raw, h._replace(self.raised, [64079], 12, 14))

    def test_stale_exit_or_display(self):
        for trial in (h._replace(self.raw, self.slots[:2], 25, 27),
                      h.display140.rebuild(self.raised, 27, 25),
                      h._replace(self.raised, [68883], 26.9, 24.9)):
            with self.assertRaises(ValueError):
                h._verify(self.raw, trial)

    def test_older_guards_remain_scoped(self):
        for module in (shift135, h.thread138):
            with self.assertRaises(ValueError):
                module._inspect(self.raised)

    def test_both_trials(self):
        solid = bool(find_spec('cadquery'))
        expected = json.loads((STATE/'h140.json').read_text())
        for name in ('original', 'combined'):
            case = expected[name]
            self.assertEqual(case['changed_bytes_by_region'], {'16': 2, '20': 63, '36': 75})
            self.assertAlmostEqual(case['stages'][-1]['gain_mm3'], 36000-50*pi, places=5)
            if not solid:
                case.pop('stages')
            if not RUST:
                case.pop('cadmpeg')
        self.assertEqual(h.report(Path(DEV), solid=solid, cadmpeg=RUST), expected)
