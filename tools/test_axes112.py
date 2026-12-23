"""Read-only H-112 controls. Synthetic surfaces require only the standard library."""
import json
import os
from pathlib import Path
from struct import pack, pack_into
from types import SimpleNamespace
from unittest import TestCase, skipUnless

from catre.cgm_check import decode_targets, objects, payload
from catre.check_document import read_regions
from catre.scope import allocations
from catre.spec_stream import ref
from tools import audit83, axes112 as probe, native94, sketch_links94, wire97

DEV = os.getenv('CATRE_DEV83')
READY = DEV and all((Path(DEV)/k).is_file()
                    for k in json.loads(audit83.BEFORE.read_text())['files'])
REPORT = json.loads((probe.ROOT/'state/h112.json').read_text())


class SyntheticTests(TestCase):
    def surfaces(self, x, inherited=()):
        """Two vertical edges with unequal radii, plus an earlier feature's face."""
        contour, cells, cgm = [], {}, {}
        for j, r in enumerate((5., 12.)):
            contour.append(dict(ea=j+1, a=[r, 1], b=[r, 6]))
            face = 50+2*j
            # Single forward reference to the next record.
            cgm[face] = (95, b'\x81\x03')
            cgm[face+1] = (40, pack('<3dB3d', 0, 0, 0, 0x1d, 1, 1, r))
            cells[10+j] = SimpleNamespace(owner=42, parents=(j+1,),
                                          details=pack('<4sIB', b'\1\0\4\0', face, 0))
        cells[12] = SimpleNamespace(owner=42, parents=(33,))
        return probe._surfaces(cgm, cells, SimpleNamespace(nodes=(1, 2)),
                               SimpleNamespace(serial=42, nodes=(10, 11, 12)),
                               dict(center=dict(a=[x, -2]), contour=contour), inherited)

    def test_move_axis_without_moving_contour(self):
        uses, before = self.surfaces(0, (33,))
        _, after = self.surfaces(1, (33,))
        self.assertEqual(uses, [1, 1])
        self.assertEqual([(r['predicted'], r['saved']) for r in before], [(5, 5), (12, 12)])
        self.assertEqual([(r['predicted'], r['saved']) for r in after], [(4, 5), (11, 12)])

    def test_foreign_parent_is_not_implicit_inheritance(self):
        with self.assertRaisesRegex(ValueError, 'foreign face parent'):
            self.surfaces(0)

    def test_refuse_a_different_release(self):
        raw = (probe.ROOT/'examples/native/K5_11.CATPart').read_bytes()
        start = read_regions(raw)[16].offset + 83
        with self.assertRaisesRegex(ValueError, 'unsupported specification'):
            probe.inspect(raw[:start]+b'V5R22'+raw[start+5:], 25)

    def test_non_revolution_operation(self):
        raw = (probe.ROOT/'examples/native/K5_11.CATPart').read_bytes()
        with self.assertRaisesRegex(ValueError, 'operation type'):
            probe.inspect(raw, 25)


@skipUnless(READY, 'requires all 40 authorized H-083 development inputs')
class DevelopmentTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, = [raw for _, name, raw in audit83.inputs(Path(DEV))
                    if name == 'pd_shaft_groove.CATPart']
        cls.book = sketch_links94._doc(cls.raw)

    def test_audit_and_control_reasons(self):
        result = probe.audit(Path(DEV))
        self.assertEqual(result, REPORT)
        self.assertEqual(result['named']['with_axes'], result['named']['total'])
        for item in result['results']:
            self.assertEqual(item['checks']['shifted_axis'], 'revolution radius')
            self.assertEqual(item['checks']['foreign_axis'], 'local center line')
            self.assertEqual(len(item['checks']), 6)
            self.assertTrue(item['shorter_axis_passes'])

    def test_positive_membership_and_h094_boundary(self):
        for op, ea, axis, radii in [(26, 15, 25, [10, 35]), (58, 47, 57, [30, 38])]:
            with self.assertRaisesRegex(ValueError, 'line endpoint links'):
                self.book.extract(ea)
            result = probe.inspect(self.raw, op)
            self.assertEqual(result['center']['ea'], axis)
            self.assertEqual(len(result['lines']), 5)
            self.assertEqual(len(result['edges']), 4)
            self.assertNotIn(axis, [line['ea'] for line in result['contour']])
            self.assertEqual([r['saved'] for r in result['radii']], radii)

    def test_missing_endpoint_never_exempts_an_ordinary_line(self):
        for op, line in [(26, 21), (58, 53)]:
            data = bytearray(self.raw)
            start, _ = self.book.link(line)
            self.assertEqual(data[start:start+1], ref(self.book.w, 'StartPoint'))
            data[start:start+1] = ref(self.book.w, 'CurrentCenterLine')
            with self.assertRaisesRegex(ValueError, 'line endpoint links'):
                probe.inspect(bytes(data), op)

    def test_wire_disagreement_with_intact_constraint_cycle(self):
        region = self.book.regions[20]
        cgm = objects(region.payload)
        for op in (26, 58):
            result = probe.inspect(self.raw, op)
            edge = result['edges'][2]
            links, _ = decode_targets(edge, payload(cgm, edge, 94), 4)
            _, curve, _ = wire97._incidence(cgm, links[2])
            frame, = [f for f in allocations(region.payload) if f.tag == curve]
            data = bytearray(self.raw)
            pack_into('<d', data, region.offset+frame.end-40, result['contour'][2]['a'][1]+1)
            self.assertEqual(read_regions(data)[16].payload, self.book.data)
            with self.assertRaisesRegex(ValueError, 'directed wire disagreement'):
                probe.inspect(bytes(data), op)

    def test_shorter_axis_still_differs_from_script(self):
        plans = json.loads((probe.ROOT/'state/h093.json').read_text())['plans']
        recipe = plans['pd_shaft_groove.CATPart']['recipes']['repair']
        for case, sketch in zip(REPORT['results'], recipe, strict=True):
            start, stop = case['shortened_at']
            data = self.raw[:start]+pack('<d', -9)+self.raw[stop:]
            result = probe.inspect(data, case['operation'])
            actual = [('Line', *line['a'], *line['b']) for line in result['lines']]
            self.assertFalse(native94.matches(sketch['geometry'], actual))
