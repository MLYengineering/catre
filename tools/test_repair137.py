"""H-137. Synthetic polygon controls and the local R21 Y +6 mm comparison."""
from collections import Counter
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
from itertools import combinations
import json
from math import dist, pi
import os
from pathlib import Path
from struct import pack
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import display90, display136, mesh136, repair137 as r, shift135

DEV = os.getenv('CATRE_DEV48')
RUST = os.getenv('CATRE_CADMPEG135')
STATE = Path(__file__).resolve().parents[1]/'state'


class Controls(TestCase):
    def test_pivot_and_boundary_on_both_planes(self):
        polygon = [(0, 0), (4, 0), (4, 4), (1, 1), (0, 4)]
        for z, cycle in [(25, b'\x01\x02\x03\x04\x00'), (0, b'\x01\x00\x04\x03\x02')]:
            points = [(*p, z) for p in polygon]
            self.assertLess(r._score(points, cycle, z), 0)
            fixed = r._rotate(points, cycle, z)
            self.assertEqual(fixed[0], 3)
            self.assertIn(fixed, cycle+cycle)
            self.assertEqual(r._score(points, fixed, z), 2)
            self.assertEqual(r._rotate(points, fixed, z), fixed)

    def test_no_pivot_or_invalid_polygon(self):
        polygon = [(0, 0), (6, 0), (6, 6), (4, 6), (4, 2), (2, 2), (2, 6), (0, 6)]
        points = [(*p, 25) for p in polygon]
        with self.assertRaisesRegex(ValueError, 'no positive'):
            r._rotate(points, bytes(range(8)), 25)
        for cycle in (bytes([0, 1, 1]), bytes([0, 1]), bytes([0, 1, 2, 0])):
            with self.assertRaisesRegex(ValueError, 'invalid fan'):
                r._rotate(points, cycle, 25)
        with self.assertRaisesRegex(ValueError, 'nonplanar'):
            r._rotate(points, bytes(range(3)), 0)

    def test_reject_overlapping_fan_even_with_positive_areas(self):
        points = [(x, y, 25) for x, y in [(0, 0), (1, 0), (0, 1), (-1, 0), (0, -1), (1, 1)]]
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            r._rotate(points, bytes(range(6)), 25)

    def test_fans_after_triangle_list_and_strip(self):
        # One triangle, one four-index strip, then two fans with a shared normal.
        prefix = bytes(4)+bytes((0, 4, 2, 10, 1, 1, 79, 1, 1, 2, 255))
        header = prefix+pack('<I3f', 16, 0, 0, -1)+bytes((4, 4, 5))
        scene = header+bytes(range(16))+bytes(8)
        faces, end, fans = display90._facet_layout(scene, 0, 16)
        self.assertEqual((faces, end), ([set(range(16))], len(scene)))
        self.assertEqual([scene[a:b] for _, _, a, b in fans], [bytes(range(7, 11)), bytes(range(11, 16))])
        self.assertEqual([n for _, n, _, _ in fans], [(0, 0, -1)]*2)
        with self.assertRaises(ValueError):
            display90._facet_layout(scene[:-1], 0, 16)

    def test_missing_input_is_private(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()) as out:
            self.assertEqual(r.main([folder]), 2)
            self.assertEqual(json.loads(out.getvalue()), dict(status='unsupported', native_edit_verified=False))


def crossings(vertices, triangles):
    def orient(i, j, k):
        a, b, c = vertices[i], vertices[j], vertices[k]
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

    result = []
    for z in (0, 25):
        edges = {tuple(sorted(pair))
                 for a, b, c in triangles
                 if all(abs(vertices[i][2]-z) < 1e-5 for i in (a, b, c))
                 for pair in ((a, b), (b, c), (c, a))}
        result.append(sum(orient(a, b, c)*orient(a, b, d) < 0 and
                          orient(c, d, a)*orient(c, d, b) < 0
                          for (a, b), (c, d) in combinations(edges, 2)
                          if len({a, b, c, d}) == 4))
    return tuple(result)


@skipUnless(DEV and find_spec('catpart'), 'H-048 plate pair and pinned reader')
class Development(TestCase):
    @classmethod
    def setUpClass(cls):
        from catpart.geometry.export import export_mesh_with_faces
        cls.export = staticmethod(export_mesh_with_faces)
        cls.raw, cls.pending = shift135.inputs(Path(DEV))
        cls.model = shift135._move(cls.raw, r.TARGET)
        cls.stale, _, cls.layout = display136._translated(cls.raw, cls.model, (r.TARGET,))
        cls.fresh, cls.result = r._rebuild(cls.raw, cls.model)

    def test_report_and_independent_stages(self):
        solid = find_spec('cadquery') is not None
        expected = json.loads((STATE/'h137.json').read_text())
        if not solid:
            del expected['solid']
        self.assertEqual(r.report(Path(DEV), solid=solid), expected)

    def test_only_two_cyclic_polygons_and_no_other_bytes(self):
        fields = self.result['repairs']
        self.assertEqual({f['z_mm'] for f in fields}, {0, 25})
        allowed = set()
        for change in fields:
            lo, hi = change['span']
            old, new = self.stale[lo:hi], self.fresh[lo:hi]
            self.assertEqual(len(set(old)), len(old))
            self.assertIn(new, old+old)
            allowed.update(range(lo, hi))
        self.assertEqual({i for i, (a, b) in enumerate(zip(self.stale, self.fresh, strict=True))
                          if a != b}, allowed)
        self.assertEqual(r._repair(self.fresh, self.layout)[1], [])

    def test_both_one_sided_repairs_fail_at_equal_volume(self):
        self.assertEqual(crossings(*self.export(self.raw)[1:3]), (0, 0))
        _, v, t, _ = self.export(self.fresh)
        self.assertEqual(crossings(v, t), (0, 0))
        volume = mesh136.measure(v, t)['volume_mm3']
        for field in [None, *self.result['repairs']]:
            broken = self.stale
            if field:
                lo, hi = field['span']
                broken = self.fresh[:lo]+self.stale[lo:hi]+self.fresh[hi:]
            _, points, tris, _ = self.export(broken)
            self.assertAlmostEqual(mesh136.measure(points, tris)['volume_mm3'], volume)
            expected = tuple(int(not field or field['z_mm'] == z) for z in (0, 25))
            self.assertEqual(crossings(points, tris), expected)
            with self.assertRaisesRegex(ValueError, 'inverted triangle'):
                mesh136.compare(self.raw, broken, r.TARGET)

    def test_wrong_axis_sibling_and_pending_pad(self):
        with self.assertRaisesRegex(ValueError, 'unsupported display move'):
            r._rebuild(self.raw, shift135._move(self.raw, (-24, -25)))
        with self.assertRaisesRegex(ValueError, 'pending operation'):
            r._rebuild(self.pending, self.model)
        before = self.export(self.raw)
        stats, pts, tris, groups = self.export(self.fresh)
        # Translate a point on the fixed outer boundary without changing triangle indices.
        changed = list(pts)
        i = next(i for i, p in enumerate(pts) if p == (90, 50, 25))
        changed[i] = (89.99, 50, 25)
        with self.assertRaisesRegex(ValueError, 'changed sibling'):
            mesh136.verify(before, (stats, changed, tris, groups), r.TARGET)

    def test_five_mm_moves_need_no_new_connectivity(self):
        for target in display136.TARGETS:
            model = shift135._move(self.raw, target)
            fresh, _ = display136._rebuild(self.raw, model)
            layout = display136._layout(fresh, shift135._inspect(fresh))
            repaired, changes = r._repair(fresh, layout)
            self.assertFalse(changes)
            self.assertTrue(repaired == fresh)

    @staticmethod
    def rust(raw, command, *args):
        cmd = [RUST, command, '-', '--from', 'catia', *args]
        return json.loads(subprocess.run(cmd, input=raw, timeout=60, capture_output=True,
                                         check=True).stdout)

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_two_readers_match_every_oriented_display_triangle(self):
        def oriented(vertices, triangles):
            return Counter(mesh136._cycle(vertices[i] for i in tri) for tri in triangles)

        observed = []
        for data in (self.raw, self.stale, self.fresh):
            tessellation, = self.rust(data, 'dump')['model']['tessellations']
            mesh = tessellation['mesh']
            points = [tuple(p[c] for c in 'xyz') for p in mesh['vertices']]
            rust = oriented(points, mesh['triangles'])
            self.assertEqual(rust.total(), 384)
            self.assertTrue(rust == oriented(*self.export(data)[1:3]))
            observed.append(rust)
        self.assertEqual((observed[1]-observed[2]).total(), 15)

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_rust_solid_measurement_misses_both_display_crossings(self):
        def measures(raw):
            return self.rust(raw, 'measure', '--json', '--mesh')['measure']

        a, b = measures(self.raw)['bodies'][0], measures(self.fresh)
        self.assertTrue(measures(self.stale) == b)
        self.assertEqual(Counter(f['status'] for f in b['mesh']['faces']), {'meshed': 26})
        body, = b['bodies']
        self.assertTrue(body['shells'][0]['closed'] and body['orientation']['consistent'])
        v0, v1 = (q['volume']['value'] for q in (a, body))
        self.assertAlmostEqual(v0, v1, places=6)
        shift = [(v0*a['centroid']['value'][c]-v1*body['centroid']['value'][c])/(625*pi)
                 for c in 'xyz']
        self.assertLess(dist(shift, (0, 6, 0)), .0002)
        source, left, right = (self.rust(raw, 'dump') for raw in (self.raw, self.stale, self.fresh))
        self.assertTrue(left['geometry'] == right['geometry'])
        arcs = source['native']['catia']['consolidated_circles']
        moving = [row for row in arcs if tuple(row['center_pair']) == mesh136.SOURCE]
        self.assertEqual(len(moving), 4)
        for row in moving:
            self.assertFalse(row['full_circle'])
            self.assertAlmostEqual(row['radius'], 5, places=12)
            row['center_pair'] = list(r.TARGET)
        self.assertTrue(arcs == right['native']['catia']['consolidated_circles'])
        for raw in (self.stale, self.fresh):
            self.assertFalse(self.rust(raw, 'check', '--json')['check_report']['findings'])
