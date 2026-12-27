"""Offline no-solid controls. Native files and the CAAclean development set are optional."""
from contextlib import redirect_stdout
from dataclasses import replace
from importlib.util import find_spec
from io import StringIO
import json
import os
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, empty_display, empty_geometry, empty_history
from catre.check_document import read_regions
from catre.graph import decode
from catre.results import roster
from catre.scope import allocations, count, ids, read_graph
from catre.spec_stream import parse
from tools import empty132 as t, k24, k513
from tools.audit83 import inputs
from tools.mixed55 import UNSUPPORTED

ROOT = Path(__file__).resolve().parents[1]
BASE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
A5 = (ROOT/'examples/ablate/A5_all_off.CATPart').read_bytes()
RECORD = json.loads((ROOT/'state/h132.json').read_text())
TWIN = os.getenv('CATRE_TWIN132')
DEV = os.getenv('CATRE_DEV83')


def flip(raw, pos):
    return raw[:pos]+bytes([raw[pos] ^ 1])+raw[pos+1:]


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = t.build(BASE)
        cls.before = read_regions(BASE)
        cls.after = read_regions(cls.raw)

    def test_isolate_four_streams_from_a5(self):
        a5 = read_regions(A5)
        self.assertEqual(self.after[16].payload, a5[16].payload)
        self.assertEqual([i for i in a5 if a5[i].payload != self.after[i].payload], [20, 23, 26, 36])
        self.assertEqual(k24.assemble(self.after, {i: a5[i].payload for i in t.RESULTS}), A5)
        self.assertEqual(t.check(self.raw), {k: v for k, v in RECORD.items() if k != 'native_pair'})
        with self.assertRaises(ValueError):
            editor.inspect(self.raw)

    def test_both_sketch_wires_and_no_solid(self):
        spec, geom, history = (self.after[i].payload for i in (16, 20, 23))
        rows = parse(spec).rows
        self.assertEqual([r.kind for r in rows if r.kind in ('Pad', 'Solid', 'Pocket')],
                         ['Pad', 'Solid', 'Pocket', 'Solid'])
        scopes, cells, _ = read_graph(history)
        self.assertEqual((count(history, 3), len(scopes), len(cells)), (0, 13, 45))
        sk = {r.serial for r in rows if r.kind == 'PRTSketch'}
        self.assertEqual({s.feature: len(s.nodes) for s in scopes.values() if s.feature in sk},
                         {15: 4, 53: 2})
        frames = list(allocations(geom))
        self.assertEqual(len(frames), 262)
        self.assertFalse({0x65, 0x60, 0x28} & {f.kind for f in frames})
        self.assertEqual(self.after[26].payload, roster([2, 35, 68]))
        nested = read_regions(self.after[36].payload)
        self.assertNotIn('SurfacicReps', [r.name for r in nested.values()])

    def test_restoring_each_active_stream_fails(self):
        for i in (16, *t.RESULTS):
            mixed = k24.assemble(self.after, {i: self.before[i].payload})
            with self.subTest(region=i), self.assertRaises(t.returned.ERRORS):
                t._facts(self.before, read_regions(mixed))
        controls = sorted((ROOT/'examples/ablate').glob('A[1-7]_*.CATPart'))
        self.assertEqual(len(controls), 7)
        for path in controls:
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                t.check(path.read_bytes())

    def test_stale_geometry_cannot_hide_a_different_driver_or_mode(self):
        t._design(self.after)
        spec = self.after[16].payload
        stream = parse(spec)
        row, = [r for r in stream.rows if r.kind == 'LENGTH' and r.role == 'Radius']
        at = decode(spec, row.offset, row.end, stream.words).payload
        changed = spec[:at]+pack('<d', 18)+spec[at+8:]
        mode = self.after[30].payload
        at = 0
        for _ in range(5):
            at += 4+4*count(mode, at)
        for index, data, error in [(16, changed, 'driving lengths'),
                                   (30, flip(mode, at+4), 'mode identifier mismatch')]:
            with self.subTest(region=index), self.assertRaisesRegex(ValueError, error):
                t._facts(self.before, read_regions(k24.assemble(self.after, {index: data})), native=True)

    def test_bad_geometry_reference_and_footer(self):
        data = self.after[20].payload
        frames = list(allocations(data))
        arc, = [f for f in frames if f.kind == 25]
        bad = bytearray(data)
        # A zero backward distance now points to the circle itself.
        bad[arc.start+5] = 1
        with self.assertRaises(ValueError):
            empty_geometry.projection(bytes(bad), self.after[23].payload)
        with self.assertRaisesRegex(ValueError, 'footer'):
            empty_geometry.check(self.before[20].payload, flip(data, frames[-1].end+2),
                                 self.after[23].payload)

    def test_history_root_and_display_damage(self):
        history = self.before[23].payload
        with self.assertRaises(ValueError):
            empty_history.build(history[:3]+bytes(4)+history[7:], self.before[16].payload)
        data = self.after[36].payload
        at = read_regions(data)[12].offset
        for offset in (51, 182, 300, 514, 581):
            bad = read_regions(k24.assemble(self.after, {36: flip(data, at+offset)}))
            with self.subTest(scene=offset), self.assertRaises(ValueError):
                empty_display.check(self.before, bad)

    def test_closed_input_and_new_identity(self):
        for source in (A5, self.raw, BASE[:-1], flip(BASE, self.before[41].offset+10)):
            with self.assertRaises(ValueError):
                t.build(source)
        other = replace(k513.IDENTITY, nonce=41931)
        raw = t.build(uid=other)
        self.assertNotEqual(self.raw, raw)
        self.assertEqual(t.check(raw, uid=other)['generated']['solid_domains'], 0)
        with self.assertRaises(t.returned.ERRORS):
            t.check(raw)

    def test_exclusive_publication_and_private_failure(self):
        with TemporaryDirectory() as name, redirect_stdout(StringIO()) as out:
            path = Path(name)/'trial.CATPart'
            self.assertEqual(t.main(['--output', str(path)]), 0)
            self.assertEqual(path.read_bytes(), self.raw)
            self.assertEqual(t.main(['--check', str(path)]), 0)
            path.write_bytes(b'keep')
            self.assertEqual(t.main(['--output', str(path)]), 2)
            self.assertEqual(path.read_bytes(), b'keep')
            self.assertEqual(t.main(['--twin', name]), 2)
            self.assertNotIn(name, out.getvalue())

    @skipUnless(find_spec('catpart'), 'optional pinned display reader')
    def test_mesh_removed(self):
        from catpart.geometry.export import export_mesh_with_faces
        for raw, expected in ((BASE, (104, 204)), (A5, (104, 204)), (self.raw, (0, 0))):
            self.assertEqual(tuple(map(len, export_mesh_with_faces(raw)[1:3])), expected)


@skipUnless(TWIN, 'local authorized twin files')
class NativePair(TestCase):
    def test_all_off_comparison_and_wrong_radius(self):
        folder = Path(TWIN)
        self.assertEqual(t.observe_twin(folder, t.build()), RECORD['native_pair'])

        def read(stage):
            return read_regions((folder/f'twin_{stage}.CATPart').read_bytes())

        target = read('all_off')
        for stage in ('first', 'resave', 'pending', 'pocket_off', 'updated'):
            old = read(stage)
            predicted = empty_history.build(old[23].payload, old[16].payload)
            diff = sum(a != b for a, b in zip(predicted, target[23].payload, strict=True))
            self.assertEqual(diff, 17 if stage == 'updated' else 0)
        pocket_off = read('pocket_off')
        self.assertEqual(empty_display.check(pocket_off, target)['scene_bytes'], 599)
        with self.assertRaisesRegex(ValueError, 'allocation limit'):
            empty_geometry.check(pocket_off[20].payload, target[20].payload, target[23].payload,
                                 native=True)


@skipUnless(DEV, 'local H-083 development files')
class Development(TestCase):
    def test_five_lists_outside_the_twin(self):
        # cadmpeg documents five consecutive counted arrays. Compare each layer.
        seen = []
        for _, _, raw in inputs(Path(DEV)):
            try:
                r = read_regions(raw)
                scopes = read_graph(r[23].payload)[0]
                kinds = {row.serial: row.kind for row in parse(r[16].payload).rows}
                visible = [s for s in scopes.values() if s.flag]
                expected = [s.body for s in visible]
                planes = [kinds[s.feature] for s in visible] == ['GSMPlane']*3
                data, pos, groups = r[26].payload, 0, []
                for _ in range(5):
                    n = count(data, pos)
                    groups.append(list(ids(data, pos+4, n)))
                    pos += 4+4*n
                if pos != len(data):
                    continue
            except UNSUPPORTED:
                continue
            seen.append((sorted(expected) == sorted(groups[0]), expected == groups[0],
                         roster(expected) == data, any(groups[1:]), planes))
        self.assertEqual(list(map(sum, zip(*seen))), [24, 23, 13, 10, 0])
        self.assertEqual(len(seen), 24)
