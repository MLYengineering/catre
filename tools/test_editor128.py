"""Cross-family regeneration without a user-supplied case, file name or JSON graph."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from catre import editor, mounting
from catre.check_document import read_regions
from catre.k59_measure import measure
from catre.product import Identity
from tools import features123, k11, k12, k13, k14, k15, k16, k18, k19, k20
from tools import k57, k59, k511, k512, k513, package127 as kit

NATIVE = kit.ROOT/'examples/native'
HOLES = (
    ('blind', 'K13', k13, 'hole.depth', 11, 'deeper'),
    ('through', 'K14', k14, 'pad.height', 20, 'thicker'),
    ('counterbore', 'K15', k15, 'hole.head_depth', 7, 'deeper_head'),
    ('thread', 'K16', k16, 'hole.thread_depth', 12, 'longer_thread'),
    ('two', 'K18', k18, 'hole1.depth', 16, 'deeper'),
    ('mixed', 'K19', k19, 'pocket.depth', 16, 'deeper'),
    ('positioned', 'K20', k20, 'hole.offset_x', 50, 'move'),
)


def feature(key):
    rung = features123.BY_KEY[key]
    return (rung.folder/rung.file).read_bytes()


def circle(k):
    return (NATIVE/f'K5_{k}.CATPart').read_bytes()


class EditorTests(TestCase):
    def assert_edit(self, original, family, name, mm, target, uid):
        before = editor.inspect(original)
        self.assertEqual(before['family'], family)
        self.assertEqual(before['sha256'], sha256(original).hexdigest())
        raw, _ = editor._change(original, name, mm, uid=uid)
        self.assertEqual(sha256(raw).digest(), sha256(target).digest(), family)
        after = editor.inspect(raw)
        self.assertFalse(after['native_edit_verified'])
        self.assertEqual(after['family'], family)
        self.assertEqual(after['editable_mm'], {**before['editable_mm'], name: mm})
        return raw

    def test_radius_revisions_preserve_their_own_layout(self):
        for k, module in [(9, k59), (11, k511), (12, k512), (13, k513)]:
            with self.subTest(revision=k):
                uid = Identity(1798490000, 18000+k, line_id=4096 if k == 9 else k511.LINE_ID)
                raw = self.assert_edit(circle(k), f'K5.{k}', 'pocket.radius', 18,
                                       module.build(18, 10, uid)[0], uid)
                obs = measure(raw)
                self.assertTrue(obs['consistent_depths'] and obs['consistent_radii'])
                self.assertEqual(obs['radius_mm']['cgm'], 18)
                self.assertEqual(obs['depth_mm']['cgm'], 10)

    def test_rectangle(self):
        uid = Identity(1798490000, 18100)
        self.assert_edit(feature('rect'), 'K5.7', 'pocket.depth', 12,
                         k57.build((140, 80, 16), (60, 30, 12), uid)[0], uid)

    def test_no_blind_to_through_conversion(self):
        raw = feature('rect')
        for name, mm in [('pad.height', 10), ('pocket.depth', 16)]:
            with self.assertRaises(ValueError):
                editor.edit(raw, name, mm)
        through, _ = k57.build((140, 80, 16), (60, 30, 16), Identity(1798490000, 18101))
        with self.assertRaises(ValueError):
            editor.inspect(through)

    def test_seven_hole_layouts_against_existing_builders(self):
        for key, family, module, name, mm, variant in HOLES:
            with self.subTest(family=family):
                # K20 intentionally gives all source variants one identity.
                # Rebuild the resolved variant at a separate test identity.
                if module is k20:
                    from catre.k19 import create
                    uid = Identity(1798490000, 19002)
                    plate, hole, _, _ = k19.read(k20.build(variant), positioned=True)
                    target = create(plate, hole, uid, positioned=True)
                    raw = self.assert_edit(feature(key), family, name, mm, target, uid)
                    self.assertEqual(k20.check(raw)['point']['xy'], [-50, -25])
                    continue
                target = module.build(variant)
                uid = Identity(1797811200, int(family[1:])*1000+1+list(module.CASES).index(variant))
                self.assert_edit(feature(key), family, name, mm, target, uid)

    def test_four_graph_cases_match_frozen_targets(self):
        frozen = json.loads((kit.ROOT/'state/h127.json').read_text())['cases']
        keys = {'K7': 'pad.height', 'K9': 'pocket.depth',
                'K11': 'pocket.A.radius', 'K12': 'pocket.offset_x'}
        for key, case in kit.CASES.items():
            with self.subTest(family=key):
                uid = Identity(1798400000, case.nonce)
                raw = kit.compile_source(key, kit.source(key), uid)
                self.assertEqual(editor.inspect(raw)['family'], key)
                new, _ = editor._change(raw, keys[key], case.after, uid=replace(uid, nonce=uid.nonce+1))
                self.assertEqual(sha256(new).hexdigest(), frozen[key]['edited']['sha256'])

    def test_every_advertised_driver(self):
        parts = {f'K5.{k}': circle(k) for k in (9, 11, 12, 13)}
        parts['K5.7'] = feature('rect')
        parts.update({family: feature(key) for key, family, *_ in HOLES})
        for key, case in kit.CASES.items():
            parts[key] = kit.compile_source(key, kit.source(key), Identity(1798400000, case.nonce))
        matrix = json.loads((kit.ROOT/'state/h128.json').read_text())
        self.assertEqual(parts.keys(), matrix['baseline_mm'].keys())
        self.assertEqual(matrix['change_mm'], -1)
        count = 0
        for family, raw in parts.items():
            info = editor.inspect(raw)
            self.assertEqual(info['family'], family)
            dims = info['editable_mm']
            self.assertEqual(dims, matrix['baseline_mm'][family], family)
            for name, old in dims.items():
                with self.subTest(family=family, driver=name):
                    out = editor.edit(raw, name, old - 1, expected_sha256=info['sha256'])
                    self.assertEqual(editor.inspect(out)['editable_mm'], {**dims, name: old - 1})
                    count += 1
        self.assertEqual((len(parts), count), (16, 45))

    def test_equal_radii_and_y_axis(self):
        uid = Identity(1798490000, 18200)
        raw = kit.compile_source('K11', kit.source('K11'), uid)
        out = replace(uid, nonce=18300)
        changed = self.assert_edit(raw, 'K11', 'pocket.B.radius', 4,
                                   k11.rebuild(raw, out, 'B', radius=4)[0], out)
        self.assertEqual(editor.inspect(changed)['editable_mm']['pocket.A.radius'], 5)
        raw = kit.compile_source('K12', kit.source('K12'), uid)
        _, info = mounting.inspect(raw)
        horizontal = info['positions'][0]['axes'][1]
        self.assert_edit(raw, 'K12', 'pocket.offset_y', 25,
                         k12.drive(raw, out, horizontal['constraint'], 25)[0], out)

    def test_same_solid_different_drivers_and_thread_only(self):
        mixed, positioned = feature('mixed'), feature('positioned')
        self.assertEqual(read_regions(mixed)[20].payload, read_regions(positioned)[20].payload)
        self.assertNotIn('hole.offset_x', editor.inspect(mixed)['editable_mm'])
        with self.assertRaises(ValueError):
            editor.edit(mixed, 'hole.offset_x', 50)
        moved = editor.edit(positioned, 'hole.offset_y', 20)
        self.assertEqual(k20.check(moved)['point']['xy'], [-55, -20])
        tapped = feature('thread')
        before = k16.check(tapped)['bore_mm']
        self.assertNotIn('hole.diameter', editor.inspect(tapped)['editable_mm'])
        after = k16.check(editor.edit(tapped, 'hole.thread_depth', 12))['bore_mm']
        self.assertEqual(after, {**before, 'thread_depth': 12})

    def test_stale_stream_and_corrupt_auxiliary(self):
        raw = circle(13)
        other = k513.build(18, 10)[0]
        r = read_regions(raw)[16]
        replacement = read_regions(other)[16].payload
        self.assertEqual(len(replacement), len(r.payload))
        stale = raw[:r.offset] + replacement + raw[r.offset+len(replacement):]
        bad = bytearray(raw)
        bad[read_regions(raw)[4].offset] ^= 1
        for data in (b'', b'V5_CFV2', raw[:-1], stale, bytes(bad)):
            with self.assertRaises(ValueError):
                editor.inspect(data)

    def test_fails_closed_before_writing(self):
        raw = circle(13)
        with TemporaryDirectory() as tmp:
            src, dst = Path(tmp)/'renamed.CATPart', Path(tmp)/'copy.CATPart'
            src.write_bytes(raw)
            for name, mm in [('pocket.radius', x) for x in (0, True, float('nan'), float('inf'), 15)] + [
                    ('pocket.depth', 16), ('radius', 18), ('hole.depth', 12)]:
                with self.assertRaises(ValueError):
                    editor.edit_file(src, name, mm, dst)
            with self.assertRaisesRegex(ValueError, 'revision'):
                editor.edit_file(src, 'pocket.radius', 18, dst, expected_sha256='0'*64)
            self.assertFalse(dst.exists())
            dst.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):
                editor.edit_file(src, 'pocket.radius', 18, dst)
            self.assertEqual(dst.read_bytes(), b'keep')
            self.assertEqual(src.read_bytes(), raw)

    def test_unrelated_change_is_rejected(self):
        # Feed the editor a plausible, freshly built output with the wrong depth.
        model = editor._decode(circle(13))
        altered = replace(model, render=lambda d, uid: k513.build(d['pocket.radius'], 9, uid)[0])
        real = editor._decode
        with patch.object(editor, '_decode', side_effect=lambda raw: altered if raw == circle(13) else real(raw)):
            with self.assertRaisesRegex(ValueError, 'unexpected family or dimension'):
                editor.edit(circle(13), 'pocket.radius', 18)

    def test_cli_inspect_edit_reopen_and_edit_again(self):
        def run(*args):
            result = subprocess.run([sys.executable, '-m', 'catre', *map(str, args)],
                                    cwd=kit.ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        with TemporaryDirectory() as tmp:
            a, b, c = [Path(tmp)/name for name in ('K20.CATPart', 'b.CATPart', 'c.CATPart')]
            a.write_bytes(circle(13))
            info = run('inspect', a)
            self.assertEqual(info['family'], 'K5.13')
            first = run('edit', a, 'pocket.radius', 18, b, '--expect-sha256', info['sha256'])
            self.assertEqual(first, run('inspect', b))
            final = run('edit', b, 'pocket.depth', 12, c)
            self.assertEqual(final['editable_mm'], {'pocket.radius': 18, 'pocket.depth': 12})
            self.assertEqual(final['sha256'], sha256(c.read_bytes()).hexdigest())
            self.assertEqual(len({read_regions(p.read_bytes())[2].name for p in (a, b, c)}), 3)
            self.assertEqual(a.read_bytes(), circle(13))
