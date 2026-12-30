"""M5 integration. All output and all damaged controls are temporary or in memory."""
from collections import Counter
import json
import os
from pathlib import Path
from struct import pack
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator
from catre.foundation import compact
from catre.product import Identity
from catre.spec_stream import ref
from tools import compose157, pocket73, reader141, update57
from tools.mixed55 import Experiment

ROOT = Path(__file__).resolve().parents[1]
UID = Identity(1797811200, 19001)


def stale_predecessors(raw):
    """Keep the geometry and all but one byte. Redirect one incoming reference to the Pad."""
    e = Experiment(raw)
    row = e.rows[93]
    pos = pocket73.location(row.data, e.base+row.link_end-1-len(row.data),
                            ref(e.w, 'ResultIN')+b'\xfd', compact(62))[0]
    yield raw[:pos]+compact(25)+raw[pos+1:]
    for owner, field in ((93, 'ResultIN'), (99, 'Init')):
        pos = update57.tagged(e, owner, field)['offset']-5
        if raw[pos:pos+4] != pack('<I', e.nodes[63].ident):
            raise ValueError('control is missing the Pocket result')
        yield raw[:pos]+pack('<I', e.nodes[26].ident)+raw[pos+4:]


class Composition(TestCase):
    def test_survey_inputs(self):
        cases = list(compose157.designs())
        self.assertEqual(len(cases), 100)
        self.assertEqual(len({tuple(d.geometry().values()) for _, d in cases}), 100)
        recorded = json.loads((ROOT/'state/h157.json').read_text())
        self.assertEqual(recorded['by_layout'], dict(Counter(k for k, _ in cases)))

    def test_all_stages_roundtrip_and_edit(self):
        base = generator.pad(180, 100, 25)
        cut = base.pocket(15, 10)
        for family, model in (('Q2', base), ('K5.10', cut), ('K14', base.hole(-55, -25, 10)),
                              ('K19', cut.hole(-55, -25, 10, positioned=False)),
                              ('K20', cut.hole(-55, -25, 10))):
            with self.subTest(family=family):
                raw, report = model.build(identity=UID)
                self.assertEqual(editor.inspect(raw)['family'], family)
                self.assertFalse(report['native_edit_verified'])
                updated = editor.edit(raw, 'pad.height', 27)
                seen, measured = generator.inspect(updated)
                self.assertEqual(seen.geometry(), dict(model.geometry(), height=27))
                self.assertNotEqual(report['sha256'], measured['sha256'])
                if model.bore:
                    self.assertIn([-55, -25, 5, 27], measured['solid']['cuts'])

    def test_new_part_from_saved_stage(self):
        with TemporaryDirectory() as folder:
            plan = generator.pad(160, 90, 22)
            for i in range(3):
                path = Path(folder)/f'stage{i}.CATPart'
                info = plan.save(path)
                source = path.read_bytes()
                self.assertEqual(info['operations'], ['Pad', 'Pocket', 'Hole'][:i+1])
                with self.assertRaisesRegex(ValueError, 'revision'):
                    generator.reopen(path, expected_sha256='wrong')
                again = generator.reopen(path, expected_sha256=info['sha256'])
                self.assertEqual(again, plan)
                if i == 0:
                    plan = again.pocket(14, 8)
                elif i == 1:
                    plan = again.hole(-50, 23, 12)
                else:
                    with self.assertRaises(FileExistsError):
                        plan.save(path)
                self.assertEqual(path.read_bytes(), source)

    def test_independent_edits_and_reversal(self):
        plan = generator.pad(140, 80, 16).pocket(15, 10).hole(-44, 21, 10)
        raw, _ = plan.build(identity=UID)

        def ordered(first, second):
            part = editor.edit(raw, *first)
            return editor._change(part, *second, uid=Identity(1797811201, 20002))[0]

        depth, diameter = ('pocket.depth', 12), ('hole.diameter', 14)
        both = ordered(depth, diameter)
        self.assertEqual(both, ordered(diameter, depth))
        recovered, report = generator.inspect(both)
        self.assertEqual(recovered.geometry(), dict(plan.geometry(), pocket=(15, 12), hole=(-44, 21, 14)))
        self.assertAlmostEqual(report['solid']['volume_mm3'], 168254.69119489315)
        undone = editor.edit(both, 'hole.diameter', 10)
        self.assertEqual(editor._change(undone, 'pocket.depth', 10, uid=UID)[0], raw)

    def test_refusals(self):
        base = generator.pad(140, 80, 16)
        p = base.pocket(15, 10)
        h = p.hole(-44, 21, 10)
        for bad in (lambda: base.pocket(15, 16), lambda: p.pocket(12, 4),
                    lambda: h.hole(-44, 21, 10), lambda: base.hole(68, 0, 10),
                    lambda: p.hole(12, 6, 10), lambda: p.hole(40, 0, 10),
                    lambda: p.hole(float('nan'), 4, 10), lambda: base.hole(30, 25, True),
                    lambda: base.hole(20, 20, 10, positioned=True),
                    lambda: base.hole(20, 20, 10).pocket(4, 2)):
            with self.assertRaises(ValueError):
                bad()
        for data in (b'', b'V5_CFV2', h.build(identity=UID)[0][:-1]):
            with self.assertRaises(ValueError):
                generator.inspect(data)

    def test_reject_one_wrong_predecessor(self):
        for _, plan in list(compose157.designs())[3:5]:
            raw, _ = plan.build(identity=UID)
            for bad in stale_predecessors(raw):
                self.assertEqual(sum(a != b for a, b in zip(raw, bad, strict=True)), 1)
                with self.assertRaises(ValueError):
                    generator.inspect(bad)

    def test_cli_and_shipped_sources(self):
        with TemporaryDirectory() as folder:
            def compose(*args):
                proc = subprocess.run([sys.executable, '-m', 'catre', 'compose', *args],
                                      cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout)

            cut, both = (Path(folder)/name for name in ('cut.CATPart', 'both.CATPart'))
            info = compose('--from-part', 'examples/ladder/L1_block.CATPart', '--pocket', '15', '10', cut)
            data = compose('--from-part', cut, '--expect-sha256', info['sha256'],
                           '--hole', '-44', '21', '10', both)
            self.assertTrue(data['hole_offsets'])
            other = generator.reopen(ROOT/'examples/native/K5_13.CATPart').hole(-44, 21, 10)
            self.assertEqual(generator.reopen(both), other)


@skipUnless(os.getenv('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
class Reader(TestCase):
    def test_predecessor_limit(self):
        exe = os.environ['CATRE_CADMPEG141']
        for _, plan in list(compose157.designs())[3:5]:
            raw, _ = plan.build(identity=UID)
            baseline = reader141._read(exe, raw)
            self.assertFalse(baseline[1])
            for bad in stale_predecessors(raw):
                self.assertEqual(reader141._read(exe, bad), baseline)
            if plan.positioned:
                # The axis verifier normalizes parameter values in place.
                reader141._normalize(baseline[0][0], (41, -15), 16, 15)

    def test_published_control(self):
        raw = (ROOT/'examples/features/K20_positioned.CATPart').read_bytes()
        bad = list(stale_predecessors(raw))[-1]
        self.assertEqual(raw[19417], 0x53)
        self.assertEqual(bad, raw[:19417]+bytes([0x31])+raw[19418:])
        with self.assertRaisesRegex(ValueError, 'end limit predecessor'):
            generator.inspect(bad)
        exe = os.environ['CATRE_CADMPEG141']
        self.assertEqual(reader141._read(exe, raw), reader141._read(exe, bad))
