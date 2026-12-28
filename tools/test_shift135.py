"""Split-rim checks. The CI controls use locations only, with no CAD input."""
from contextlib import redirect_stdout
from copy import deepcopy
from importlib.util import find_spec
from io import StringIO
import json
import os
from pathlib import Path
from struct import pack, unpack_from
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import shift135 as h, stage135

STATE = Path(__file__).resolve().parents[1]/'state'
DEV = os.getenv('CATRE_DEV48')
RUST = os.getenv('CATRE_CADMPEG135')
TARGETS = ((-25, -25), (-30, -20))


class Controls(TestCase):
    def setUp(self):
        # A blank byte array carrying only the scalars at H-115's measured locations.
        self.info = next(iter(json.loads((STATE/'h115.json').read_text())['native'].values()))
        self.blank = bytearray(71000)
        for p, data in h._values(self.info, self.info['xy']):
            self.blank[p:p+len(data)] = data

    def test_axes_fixed_widths_and_both_boxes(self):
        for xy in TARGETS:
            data = self.blank.copy()
            changes = list(h._changes(data, self.info, xy))
            self.assertEqual(sorted(len(v) for _, v in changes), [4]*4+[8]*11)
            for pos, value in changes:
                data[pos:pos+len(value)] = value
            x, y = xy
            self.assertEqual(data[18964:18981], pack('<dBd', x, 0, y))
            for pos in (68501, 68915, 69170, 69425, 69680):
                self.assertEqual(unpack_from('<2d', data, pos), xy)
            self.assertEqual(data[68327:68343], pack('<4f', x+4.999, x+5.001, y-.001, y+.001))
            self.assertEqual(data[70358:70374], pack('<4f', x-5.1, x+5.1, y-5.1, y+5.1))
            self.assertEqual(list(h._changes(data, dict(self.info, xy=xy), xy)), [])

    def test_bad_placement_missing_scalar_and_alias(self):
        for bad in ((True, -25), (float('nan'), 1), (0, float('inf')), (1,), (0, 1, 2)):
            with self.assertRaises(ValueError):
                list(h._changes(self.blank, self.info, bad))
        bad = deepcopy(self.info)
        bad['rims']['entry'][1] = bad['rims']['entry'][0]
        with self.assertRaises(ValueError):
            list(h._changes(self.blank, bad, TARGETS[0]))
        self.blank[68915] ^= 1
        with self.assertRaises(ValueError):
            list(h._changes(self.blank, self.info, TARGETS[0]))

    def test_missing_input_is_private(self):
        with TemporaryDirectory() as path, redirect_stdout(StringIO()) as out:
            self.assertEqual(h.main([path]), 2)
            self.assertEqual(json.loads(out.getvalue()), dict(status='unsupported', native_edit_verified=False))


@skipUnless(DEV, 'two local H-048 plate saves')
class Development(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.stale = h.inputs(Path(DEV))
        cls.source = h._inspect(cls.raw)
        cls.moved = [h._move(cls.raw, xy) for xy in TARGETS]

    def test_recorded_stages_and_display(self):
        solid, mesh = find_spec('cadquery') is not None, find_spec('catpart') is not None
        record = json.loads((STATE/'h135.json').read_text())
        for trial in record['trials']:
            if not solid:
                del trial['solid']
            if not mesh:
                del trial['display']
        self.assertEqual(h.report(Path(DEV), solid=solid, display=mesh), record)

    def test_each_omission_fails_readback(self):
        for target, moved in zip(TARGETS, self.moved, strict=True):
            changes = list(h._changes(self.raw, self.source[0], target))
            self.assertEqual(len(changes), 15)
            for at, data in changes:
                end = at+len(data)
                broken = moved[:at]+self.raw[at:end]+moved[end:]
                with self.subTest(at=at), self.assertRaises(ValueError):
                    h._inspect(broken)

    def test_wrong_axis_stale_pad_collision_and_sibling(self):
        with self.assertRaisesRegex(ValueError, 'wrong signed position'):
            h._verify(self.raw, self.moved[1], TARGETS[0], self.source)
        with self.assertRaisesRegex(ValueError, 'pending operation'):
            h._move(self.stale, TARGETS[0])
        # X = -10 leaves a 1 mm gap to the R9 head at X = 5. At -9 the rims touch.
        near = h._move(self.raw, (-10, -25))
        self.assertEqual(h._move(near, (-30, -25)), self.raw)
        for xy in ((-65, -25), (-9, -25), (-8, -25), (0, 25), (-85, 1)):
            with self.subTest(xy=xy), self.assertRaises(ValueError):
                h._move(self.raw, xy)
        e = h.Experiment(self.raw)
        sibling = e.run()['records'][1]['point']
        at = sibling['span'][0]+1
        broken = self.moved[0][:at]+pack('<d', -63)+self.moved[0][at+8:]
        with self.assertRaises(ValueError):
            h._verify(self.raw, broken, TARGETS[0], self.source)

    def test_crossed_height_pair_preserves_centers_and_min_max(self):
        for entry, exit_ in ((69138, 68883), (69648, 69393)):
            broken = bytearray(self.raw)
            broken[entry:entry+8], broken[exit_:exit_+8] = broken[exit_:exit_+8], broken[entry:entry+8]
            self.assertEqual(h.motion115.locate(bytes(broken))[0], self.source[0])
            with self.assertRaisesRegex(ValueError, 'crossed opening'):
                h._inspect(bytes(broken))

    def test_matching_centers_hide_broken_maps(self):
        for pos, error in ((68975, 'split intervals'), (68956, 'arc phase'),
                           (68802, 'seam residual'), (68743, 'side trim')):
            bad = self.raw[:pos]+pack('<d', 1)+self.raw[pos+8:]
            self.assertEqual(h.motion115.locate(bad)[0], self.source[0])
            with self.assertRaisesRegex(ValueError, error):
                h._inspect(bad)

    @skipUnless(find_spec('cadquery'), 'optional independent solid comparison')
    def test_solid_rejects_equal_volume_on_wrong_axis(self):
        with self.assertRaisesRegex(ValueError, 'stored stage difference'):
            stage135.compare(self.raw, self.moved[1], TARGETS[0])

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_native_circle_list_catches_what_the_neutral_solid_misses(self):
        def run(raw, command='dump'):
            args = [RUST, command, '-', '--from', 'catia']
            if command == 'check':
                args.append('--json')
            return json.loads(subprocess.run(args, input=raw, capture_output=True,
                                             timeout=60, check=True).stdout)

        def arcs(doc, xy):
            return [a['byte_offset']+8 for a in doc['native']['catia']['consolidated_circles']
                    if tuple(a['center_pair']) == xy and not a['full_circle'] and abs(a['radius']-5) < 1e-9]

        old = self.source[0]['xy']
        original = arcs(run(self.raw), old)
        self.assertEqual(len(set(original)), 4)
        for xy, raw in zip(TARGETS, self.moved, strict=True):
            doc = run(raw)
            self.assertEqual(arcs(doc, xy), original)
            self.assertFalse(arcs(doc, old))
            for p in original:
                self.assertEqual(unpack_from('<2d', raw, p), xy)
                broken = raw[:p]+self.raw[p:p+16]+raw[p+16:]
                partial = run(broken)
                self.assertEqual(len(arcs(partial, xy)), 3)
                self.assertEqual(arcs(partial, old), [p])
                self.assertTrue(partial['geometry'] == doc['geometry'])
                check = run(broken, 'check')
                self.assertTrue(check['status'] == 'ok' and not check['check_report']['findings'])
