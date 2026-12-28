"""H-136. File-free controls and the optional SHA-checked R21 plate."""
from collections import Counter
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
from math import cos, dist, pi, sin, tau
import os
from pathlib import Path
from struct import pack
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import display136 as d, mesh136 as mesh, shift135

DEV = os.getenv('CATRE_DEV48')
RUST = os.getenv('CATRE_CADMPEG135')
STATE = Path(__file__).resolve().parents[1]/'state'


class Controls(TestCase):
    def test_compressed_pair_and_shared_prefix(self):
        # XYZ, Z only, duplicate XYZ, then YZ. Three positions and two normals.
        header = bytes.fromhex('ffff0200010402') + bytes(4)
        data = (header + bytes((0xd8, 255)) + pack('<I6f', 6, 1, 2, 0, 25, 4, 25)
                + bytes((255,)) + pack('<I', 4) + bytes(9))
        points, fields, end = d.display90._coordinates(data, 0)
        self.assertEqual(points, [(1, 2, 0), (1, 2, 25), (1, 2, 25), (1, 4, 25)])
        self.assertEqual([size for _, size in fields], [3, 1, 0, 2])
        self.assertEqual(end, len(data))
        moved = d._translate(data, {'sample': [fields[0][0]]}, (5, 0))
        self.assertTrue(all(x == 6 for x, _, _ in d.display90._coordinates(moved, 0)[0]))
        with self.assertRaisesRegex(ValueError, 'prefix crosses wall'):
            list(d._samples(data, 2, fields, {1}, points, (1, 2)))

    def test_chart_endianness_and_noncentral_box(self):
        data = pack('>2f', -30, -25) + b'gap' + pack('<2f', -30.25, -24)
        slots = dict(wall=[0], box=[11])
        self.assertEqual(d._translate(data, slots, (0, 5)),
                         pack('>2f', -30, -20) + b'gap' + pack('<2f', -30.25, -19))
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            d._translate(data, dict(slots, sphere=[4]), (0, 5))

    def test_signed_rings_and_wrong_axis(self):
        xy, wrong = d.TARGETS
        angles = [.5+k*tau/12 for k in range(12)]
        v = [(xy[0]+5*cos(t), xy[1]+5*sin(t), z) for z in (0, 25) for t in angles]
        self.assertEqual(len(mesh._rings(v, xy)), 24)
        for points, target in ((v, wrong), (v[:-1], xy), (v[:-1]+v[:1], xy)):
            with self.assertRaises(ValueError):
                mesh._rings(points, target)

    def test_reversed_and_collapsed_triangle(self):
        v = [(0, 0, 25), (1, 0, 25), (0, 1, 25)]
        for t in ((0, 2, 1), (0, 1, 1)):
            with self.assertRaisesRegex(ValueError, 'inverted triangle'):
                mesh._cap(v, [t], {}, 25)

    def test_missing_input_is_private(self):
        with TemporaryDirectory() as path, redirect_stdout(StringIO()) as out:
            self.assertEqual(d.main([path]), 2)
            self.assertEqual(json.loads(out.getvalue()), dict(status='unsupported', native_edit_verified=False))


@skipUnless(DEV and find_spec('catpart'), 'local H-048 pair and pinned reader')
class Development(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.pending = shift135.inputs(Path(DEV))
        cls.slots = d._slots(cls.raw, shift135._inspect(cls.raw))
        cls.models = [shift135._move(cls.raw, xy) for xy in d.TARGETS]
        cls.fresh = [d._rebuild(cls.raw, m)[0] for m in cls.models]

    def test_measurements_and_byte_scope(self):
        result = d.report(Path(DEV))
        self.assertEqual(result, json.loads((STATE/'h136.json').read_text()))
        for model, fresh in zip(self.models, self.fresh):
            allowed = {p+j for fields in self.slots.values() for p in fields for j in range(8)}
            self.assertEqual(len(allowed), 26*8)
            self.assertTrue(all(i in allowed or a == b
                                for i, (a, b) in enumerate(zip(model, fresh, strict=True))))

    def test_all_52_omissions_fail_structural_readback(self):
        for fresh in self.fresh:
            observed = shift135._inspect(fresh)
            for name, fields in self.slots.items():
                for p in fields:
                    broken = fresh[:p]+self.raw[p:p+8]+fresh[p+8:]
                    with self.subTest(field=name, at=p), self.assertRaises(ValueError):
                        d._slots(broken, observed)

    def test_old_cache_centers_only_wrong_axis_and_pending_pad(self):
        centers = {k: self.slots[k] for k in ('arc', 'wall', 'sphere')}
        for xy, model, wrong in zip(d.TARGETS, self.models, reversed(self.fresh)):
            partial = d._translate(model, centers, (xy[0]+30, xy[1]+25))
            for broken in (model, partial, wrong):
                with self.assertRaises(ValueError):
                    mesh.compare(self.raw, broken, xy)
        with self.assertRaisesRegex(ValueError, 'pending operation'):
            d._rebuild(self.pending, self.models[0])

    def test_misordered_arc_with_same_endpoints_and_rank_set(self):
        p = 112429
        fresh = self.fresh[0]
        broken = fresh[:p]+fresh[p:p+2][::-1]+fresh[p+2:]
        with self.assertRaisesRegex(ValueError, 'arc order'):
            d._slots(broken, shift135._inspect(broken))

    def test_six_mm_y_crosses_the_reusable_triangulation_limit(self):
        from catpart.geometry.export import export_mesh_with_faces
        xy = (-30, -19)
        model = shift135._move(self.raw, xy)
        with self.assertRaisesRegex(ValueError, 'unsupported display move'):
            d._rebuild(self.raw, model)
        # Bypass the target guard on a scratch copy. Even all 26 correct XY pairs
        # and a closed shell cannot guarantee positive area on each supporting plane.
        bad = d._translate(model, self.slots, (0, 6))
        self.assertEqual(d._slots(bad, shift135._inspect(bad)), self.slots)
        exported = export_mesh_with_faces(bad)
        summary, vertices, triangles, groups = exported
        self.assertTrue(summary['mesh']['closed'] and summary['mesh']['oriented'])
        self.assertAlmostEqual(mesh.measure(vertices, triangles)['volume_mm3'],
                               mesh.measure(*export_mesh_with_faces(self.raw)[1:3])['volume_mm3'])
        rim = mesh._rings(vertices, xy)
        inverted = {}
        for g in groups:
            ids = {i for t in g.triangles for i in t}
            if ids.intersection(rim) and ids.difference(rim):
                level = rim[next(iter(ids.intersection(rim)))][1]
                inverted[level] = sum(a < 0 for a in mesh._areas(vertices, g.triangles, level))
        self.assertEqual(inverted, {0: 1, 25: 1})
        with self.assertRaisesRegex(ValueError, 'inverted triangle'):
            mesh._analyze(exported, xy)

    @skipUnless(RUST, 'optional cadmpeg 3f7773e')
    def test_cadmpeg_centers_measurement_and_blind_spots(self):
        def run(raw, command, *args):
            cmd = [RUST, command, '-', '--from', 'catia', *args]
            return json.loads(subprocess.run(cmd, input=raw, timeout=60, capture_output=True,
                                             check=True).stdout)

        def measure(raw):
            m = run(raw, 'measure', '--json', '--mesh')['measure']
            body, = m['bodies']
            return body, Counter(f['status'] for f in m['mesh']['faces'])

        def centers(doc, target):
            geom = doc['geometry']
            for family, kind, key, n in (('surfaces', 'cylinder', 'origin', 2),
                                         ('curves', 'circle', 'center', 4)):
                values = [c['geometry']['value'] for c in geom[family]]
                xy = [(v[key]['x'], v[key]['y']) for v in values
                      if v['kind'] == kind and v['radius'] == 5]
                self.assertEqual(xy.count(target), n)
                self.assertNotIn(mesh.SOURCE, xy)
            arcs = doc['native']['catia']['consolidated_circles']
            self.assertEqual(sum(tuple(r['center_pair']) == target for r in arcs), 4)

        base, _ = measure(self.raw)
        v0 = base['volume']['value']
        for target, model, fresh in zip(d.TARGETS, self.models, self.fresh):
            delta = (target[0]+30, target[1]+25)
            doc = run(fresh, 'dump')
            centers(doc, target)
            self.assertFalse(run(fresh, 'check', '--json')['check_report']['findings'])
            body, faces = measure(fresh)
            self.assertEqual(faces, {'meshed': 26})
            self.assertTrue(body['shells'][0]['closed'] and body['orientation']['consistent'])
            v = body['volume']['value']
            self.assertAlmostEqual(v, v0, places=6)
            shift = [(v0*base['centroid']['value'][a]-v*body['centroid']['value'][a])/(625*pi)
                     for a in 'xyz']
            self.assertLess(dist(shift, (*delta, 0)), .0002)
            stale = d._translate(model, {k: self.slots[k] for k in ('arc', 'wall', 'sphere')}, delta)
            partial, faces = measure(stale)
            self.assertEqual(faces, {'meshed': 22, 'exhausted': 4})
            self.assertEqual(partial['status'], 'partial')
            self.assertNotIn('value', partial['volume'])
            self.assertFalse(run(stale, 'check', '--json')['check_report']['findings'])
            for family in ('box', 'sphere'):
                bad = d._translate(model, {k: v for k, v in self.slots.items() if k != family}, delta)
                self.assertTrue(run(bad, 'dump')['geometry'] == doc['geometry'])
                with self.assertRaises(ValueError):
                    d._slots(bad, shift135._inspect(bad))
