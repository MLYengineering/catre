"""H-120 controls for the in-memory R21 shaft sketch. No native file writes."""
from importlib.util import find_spec
import json
from math import dist, hypot, pi
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.cgm_check import objects
from tools import dependencies113 as wires, shaft120 as probe, solver77, spread114

ROOT = Path(__file__).resolve().parents[1]
DEV = os.getenv('CATRE_DEV48')
DIGEST = solver77.DEV[1][0]


class LineTests(TestCase):
    def test_move_one_trim_or_translate_the_line(self):
        old = (.5, 0, -1, 0, -75.5, .5)
        self.assertEqual(probe.line(old, (1, 0), (0, 0)), (.5, 0, -1, 0, -76.5, .5))
        self.assertEqual(probe.line(old, (0, 2), (0, 2)), (.5, 2, -1, 0, -75.5, .5))
        with self.assertRaisesRegex(ValueError, 'horizontal'):
            probe.line(old, (0, 2), (0, 0))

    def test_alternate_origins_same_endpoints(self):
        old = (2, 4, .8, -.6, -1, 4)
        lines = [probe.line(old, (1, 0), (0, -1), keep_high=choice) for choice in (True, False)]
        self.assertNotEqual(*lines)
        for x, y, u, v, lo, hi in lines:
            self.assertAlmostEqual(hypot(u, v), 1)
            for t, target in ((lo, (2.2, 4.6)), (hi, (5.2, .6))):
                self.assertLess(dist((x+u*t, y+v*t), target), 1e-12)
        with self.assertRaisesRegex(ValueError, 'taper branch'):
            probe.line(old, (5, 0), (0, 0))

    def test_guard_scalar_ranges(self):
        a = probe.Edit(1, 'x', 0, 3.)
        for bad in (probe.Edit(2, 'x', 7, 4.), probe.Edit(2, 'x', 9, 4.),
                    probe.Edit(2, 'x', 8, float('nan')), probe.Edit(2, 'x', 8, 1e90, 'f')):
            with self.assertRaises(ValueError):
                probe.apply(bytes(16), [a, bad])


@skipUnless(DEV and (Path(DEV)/DIGEST).is_file() and find_spec('catpart'),
            'requires the SHA-named H-048 shaft and pinned catpart-parser')
class ShaftTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = wires.streams(spread114.checked(Path(DEV), DIGEST))
        cls.book, _, cls.path, _, _ = probe._read(cls.st)

    def test_input_18_does_not_drive_offset_55(self):
        result, spec, geo = probe.revised(self.st, {18: 1})
        now = solver77.Sketches(result['CATPrtCont'], 0)
        self.assertEqual(self.book.nodes[47].value, self.book.nodes[55].value)
        self.assertEqual(now.nodes[47].value, self.book.nodes[47].value+1)
        self.assertEqual(now.nodes[55].value, self.book.nodes[55].value)
        self.assertEqual({e.owner for e in spec}, {18, 47, 38, 40, 37, 39, 43})
        self.assertEqual([e.field for e in spec if e.owner == 43], ['low'])
        self.assertEqual([e.field for e in spec if e.owner == 39], ['x'])
        self.assertEqual({e.owner for e in geo}, {2005, 2006, 2007, 2019, 2020, 2021})
        self.assertEqual(set(k for k in result if result[k] != self.st[k]),
                         {'CATPrtCont', 'CGMGeom'})

    def test_cancelled_dimension_and_translated_taper(self):
        _, cancelled, _ = probe.revised(self.st, {17: 3, 19: -6})
        self.assertFalse({36, 55} & {e.owner for e in cancelled})
        _, spec, geo = probe.revised(self.st, {18: 1, 20: 1})
        self.assertEqual([e.field for e in spec if e.owner == 37], ['x'])
        self.assertFalse({2019, 2020, 2021} & {e.owner for e in geo})
        self.assertEqual([e.start for e in geo if e.owner == 2005], [3461])

    def test_new_map_and_incidence_checks(self):
        result, _, edits = probe.revised(self.st, {18: 1})
        data = bytearray(result['CGMGeom'])
        expected = wires._segment(objects(data), 2018, False)
        for edit in edits:
            if edit.field == 'map':
                data[edit.start:edit.stop] = self.st['CGMGeom'][edit.start:edit.stop]
        self.assertEqual(wires._segment(objects(data), 2018, False), expected)
        with self.assertRaisesRegex(ValueError, 'map interval'):
            probe.revised(dict(result, CGMGeom=bytes(data)), {})
        data = bytearray(result['CGMGeom'])
        data[3799] = data[3808] = 4
        self.assertEqual(wires._segment(objects(data), 2018, False), expected)
        with self.assertRaisesRegex(ValueError, 'incidence mode'):
            probe.revised(dict(result, CGMGeom=bytes(data)), {})

    def test_invalid_source_branch_and_resolution(self):
        for changes in ({47: 1}, {18.0: 1}, {17: True}, {17: float('inf')},
                        {19: 1.5e-8}, {18: 1e90}, {18: -75}, {19: -114.3}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                probe.revised(self.st, changes)

    def test_noop_inverse_and_trial_counts(self):
        self.assertEqual(probe.revised(self.st, {}), (self.st, [], []))
        report = probe.audit(Path(DEV))
        self.assertEqual(report, json.loads((ROOT/'state/h120.json').read_text()))
        runs = report['trials']
        self.assertEqual(len(runs), 7)
        for row in runs:
            for field in ('spec', 'wire'):
                self.assertEqual(sum(row[field+'_omissions'].values()), row[field+'_scalars'])
            self.assertEqual(row['outside_marker_path'], sorted(row['moved_points']+row['moved_lines']))
        self.assertEqual([sum(row[k] for row in runs) for k in
                          ('spec_scalars', 'wire_scalars', 'map_scalars')], [90, 156, 30])
        self.assertEqual(sum(not any(r['inverse_differing_bytes'].values()) for r in runs), 1)

    @skipUnless(find_spec('cadquery'), 'CadQuery required for the independent revolution')
    def test_revolved_wire_against_separate_primitives(self):
        import cadquery as cq
        for changes in ({}, *probe.CASES):
            with self.subTest(changes=changes):
                result, _, _ = probe.revised(self.st, changes)
                book = objects(result['CGMGeom'])
                segments = [wires._segment(book, edge, False) for edge in reversed(self.path['edges'])]
                for left, right in zip(segments, segments[1:]):
                    self.assertLess(dist(left[1], right[0]), 1e-8)
                points = [a for a, _ in segments]+[segments[-1][1]]
                actual = cq.Workplane('XY').polyline(points).close().revolve(360, (0, 0), (1, 0)).val()
                # Derive a separate target directly from the four original input values.
                a, length, b, width = [self.book.nodes[k].value+changes.get(k, 0) for k in (17, 18, 19, 20)]
                large, mid, small = b/2, (2*a+b)/6, a/2
                cylinder = cq.Solid.makeCylinder(large, width, (0, 0, 0), (1, 0, 0))
                cone = cq.Solid.makeCone(mid, small, length-width, (width, 0, 0), (1, 0, 0))
                target = cylinder.fuse(cone)
                volume = pi*(large**2*width+(length-width)*(small**2+mid*small+mid**2)/3)
                for solid in (actual, target):
                    self.assertTrue(solid.isValid())
                    self.assertEqual(len(solid.Solids()), 1)
                    self.assertAlmostEqual(solid.Volume(), volume, delta=1e-6)
                for remainder in (actual.cut(target), target.cut(actual)):
                    self.assertTrue(remainder.isValid())
                    self.assertFalse(remainder.Solids())
