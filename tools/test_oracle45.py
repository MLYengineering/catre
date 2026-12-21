"""Offline regression and negative controls. These tests never connect to CATIA."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from tools import catia_k59 as oracle
from tools.diff_k59 import compare, inspect, payload, rows_of
from catre.check_document import read_regions


def measured(radius=15, scale=1):
    # Independent numeric targets for this plate. Derive first moments from the remaining roof.
    v = {15: 172131.416529423, 18: 169021.239802369}[radius]
    z = 5 + 3 * 179200 / v
    return dict(radius_mm=radius, dimension_mm=scale * radius, mode=0, constraint_status=0,
                depth_mm=10, center_mm=[0.,0.], up_to_date=True, volume_mm3=v,
                cog_mm=[0.,0.,z], constraint_count=1)


class Fake:
    def __init__(self, scale=1):
        self.events = []
        self.scale = scale

    def system(self):
        return dict(version=5, release=21, service_pack=0)

    def open(self, path):
        self.events.append('open')
        self.r = 18 if path.read_bytes() == b'test edit' else 15

    def update(self):
        self.events.append('update')

    def measure(self):
        self.events.append('measure')
        return measured(self.r, self.scale)

    def edit(self, scale):
        self.events.append('edit')
        assert scale == self.scale
        self.r = 18

    def save(self, path):
        self.events.append('save')
        path.write_bytes(b'test edit')

    def close(self):
        self.events.append('close')


class OracleTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)

    def execute(self, fake, folder='first', recheck=None):
        target = self.root / folder
        target.mkdir()
        result = oracle.run(target, lambda: fake, recheck)
        self.assertEqual(result, json.loads((target / oracle.REPORT).read_text()))
        return result

    def test_radius_cycle(self):
        f = Fake()
        result = self.execute(f)
        self.assertEqual(result['result'], 'same_session_pass')
        self.assertEqual(f.events, ['open','update','measure','edit','update','measure',
                                    'save','close','open','update','measure','close'])

    def test_diameter_cycle_and_recheck(self):
        self.assertEqual(self.execute(Fake(2))['scale'], 2)
        f = Fake(2)
        r = self.execute(f, 'again', self.root / 'first')
        self.assertEqual(r['result'], 'recheck_pass')
        self.assertEqual(f.events, ['open','update','measure','close'])

    def test_changed_saved_file(self):
        self.execute(Fake())
        (self.root/'first'/oracle.SAVED).write_bytes(b'unexpected')
        f = Fake()
        self.assertEqual(self.execute(f, 'again', self.root/'first')['reason'], 'saved_hash_mismatch')
        self.assertFalse(f.events)

    def test_wrong_input_never_connects(self):
        with patch.object(oracle, 'REFERENCE', oracle.REFERENCE.with_name('K5_7.CATPart')):
            self.assertEqual(oracle.run(self.root, self.fail)['reason'], 'unexpected_original')

    def test_stale_after_reopen(self):
        f = Fake()
        def stale(path):
            path.write_bytes(b'stale geometry')
        f.save = stale
        result = self.execute(f)
        self.assertEqual(result['stage'], 'reopened_validate')
        self.assertEqual(result['result'], 'stopped')

    def test_warning_privacy(self):
        f = Fake()
        f.update = lambda: (_ for _ in ()).throw(RuntimeError('sensitive local name'))
        result = self.execute(f)
        self.assertEqual(result['result'], 'inconclusive')
        self.assertNotIn('sensitive', json.dumps(result))
        self.assertNotIn('save', f.events)

    def test_refusal_matrix(self):
        for k, v in [('constraint_count',0),('constraint_count',2),('mode',1),('constraint_status',4),
                     ('dimension_mm',18),('radius_mm',14),('center_mm',[0,0.2]),('depth_mm',16),
                     ('volume_mm3',0.00017213),('volume_mm3',float('nan')),('up_to_date',False),
                     ('cog_mm',[0,0,7.8]),('cog_mm',[0.01,0,8.1232])]:
            with self.subTest(field=k), self.assertRaises(oracle.Stop):
                oracle.validate({**measured(), k:v}, 15)

    def test_nonempty_session(self):
        cad = oracle.Catia.__new__(oracle.Catia)
        cad.docs = SimpleNamespace(count=1)
        with self.assertRaises(oracle.Stop):
            cad.empty()

    def test_no_guess_for_multiple_matches(self):
        for candidates in ([], [1,2]):
            with self.assertRaises(oracle.Stop):
                oracle.unique(candidates, 'ambiguous')


def is_four_corner_loop(edges):
    neighbors = {}
    for a, b in edges:
        neighbors.setdefault(a, set()).add(b)
        neighbors.setdefault(b, set()).add(a)
    # Four vertices with two distinct neighbors each must form one cycle.
    return len(edges) == len(neighbors) == 4 and all(len(ns) == 2 for ns in neighbors.values())


class DiffTests(unittest.TestCase):
    data = oracle.REFERENCE.read_bytes()

    def test_self(self):
        report = compare(self.data, self.data)
        self.assertEqual(report['differences'], {'Pocket':{},'Pad':{}})
        self.assertFalse(report['incomplete'])
        self.assertFalse(report['native_edit_verified'])
        self.assertEqual(report['generated']['Pocket']['observed']['2DCircle.1']['center'],
                         '2DAxis_Origin.1')

    def test_wrong_stored_radius(self):
        import struct
        r = inspect(self.data)['Pocket']['objects']['ConstraintDYS.1']
        start, end = r['value_span']
        base = read_regions(self.data)[16].offset
        changed = bytearray(self.data)
        changed[base+start+1:base+end] = struct.pack('<d',18.)
        diff = compare(self.data, bytes(changed))['differences']
        self.assertFalse(diff['Pocket']['ConstraintDYS.1'][1]['matches'])
        self.assertFalse(diff['Pad'])

    def test_broken_center(self):
        raw = bytearray(self.data)
        rows, _ = rows_of(payload(self.data))
        base = read_regions(self.data)[16].offset
        raw[base + rows[59].link_end-2] = 129 + 57
        diff = compare(self.data, bytes(raw))['differences']
        self.assertIn('2DCircle.1', diff['Pocket'])

    def test_shared_rectangle(self):
        r = compare(self.data, oracle.REFERENCE.with_name('K5_7.CATPart').read_bytes())
        self.assertEqual(r['differences']['Pad']['2DLine.2'][0],['2DPoint.3','2DPoint.4'])
        self.assertEqual(r['differences']['Pad']['2DLine.2'][1],['2DPoint.2','2DPoint.3'])
        for feature in ('Pad', 'Pocket'):
            with self.subTest(feature=feature):
                observed = r['control'][feature]['observed']
                edges = [pair for name, pair in observed.items() if name.startswith('2DLine.')]
                self.assertTrue(is_four_corner_loop(edges), edges)

    def test_four_corner_loop(self):
        self.assertTrue(is_four_corner_loop([('C', 'B'), ('A', 'D'), ('A', 'B'), ('D', 'C')]))
        self.assertFalse(is_four_corner_loop([('A', 'B'), ('B', 'A'), ('C', 'D'), ('D', 'C')]))

    def test_truncated(self):
        with self.assertRaises(ValueError):
            inspect(self.data[:-8])
