"""H-218. Match directed sketch edges to retained walls in two synthetic outlines."""
from dataclasses import replace
from struct import pack_into
from unittest import TestCase

from catre import history218, rounded_history, section_cgm, signed_spec
from catre.bore56 import LINE, data_packet
from catre.centering import attrs
from catre.lineage import confirmed
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import read_graph
from catre.section_profile import Corner
from catre.sections import end_of
from catre.spec_stream import ref
from tools import dependencies113, report97, solver77
from tools.test_display218 import _plate


def build(plan):
    uid = Identity(1860700000, 5533, line_id=5120)
    spec = signed_spec.compose(section_cgm._stock(plan, signed=True), identity=uid.sketch, plan=plan)
    j = section_cgm.journal(plan)
    cgm = cgm_stream(j, uid.epoch+uid.elapsed, uid.uid(0x100))
    return cgm, spec, history218.history(cgm, spec, uid, j)


class History(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cgm, cls.spec, cls.graph = build(_plate())
        cls.report = history218.verify(cls.cgm, cls.spec, cls.graph)

    def test_six_and_eight_turns(self):
        xy = ((-70, -80), (70, -80), (70, -25), (40, -25), (40, 80), (-70, 80))
        plan = replace(_plate(1), section=tuple(Corner(p, 5.) for p in xy))
        six = history218.verify(*build(plan))
        self.assertEqual(six['reentrant_labels'], (8,))
        self.assertEqual(six['face_counts'], (14, 16))
        self.assertEqual(self.report['reentrant_labels'], (10, 12))
        self.assertEqual(self.report['face_counts'], (18, 20, 22, 24, 26))
        self.assertEqual((self.report['scope_count'], self.report['cell_count']), (54, 193))
        self.assertEqual(len(set(self.report['wall_parents'])), 16)
        with self.assertRaisesRegex(ValueError, 'profile size'):
            rounded_history.verify(self.cgm, self.spec, self.graph)

    def test_edits_retain_the_graph_at_fixed_identity(self):
        radius_edit = build(_plate(radius=4.))
        for cgm, spec, graph in (radius_edit, build(_plate(diameter=6.))):
            self.assertNotEqual(cgm, self.cgm)
            self.assertNotEqual(spec, self.spec)
            self.assertEqual(graph, self.graph)
            self.assertEqual(history218.verify(cgm, spec, graph), self.report)
        with self.assertRaisesRegex(ValueError, 'profile point binding'):
            history218.verify(self.cgm, radius_edit[1], self.graph)

    def test_decimal_labels_and_report_ranks(self):
        # The independent H-113 reader still sees an intact, ordered wire
        # after exchanging the two equal-radius inside turns' labels.
        wires, labels = dependencies113._wire(self.graph, self.cgm, 15)
        self.assertEqual(list(labels), list(range(1, 17)))
        for i, (_, (start, end)) in labels.items():
            self.assertEqual(self.graph[start:end], str(i).encode('ascii'))
        a, b = [slice(*labels[i][1]) for i in (10, 12)]
        bad = bytearray(self.graph)
        bad[a], bad[b] = bad[b], bad[a]
        self.assertEqual(dependencies113._wire(bad, self.cgm, 15)[0], wires)
        with self.assertRaisesRegex(ValueError, 'profile label'):
            history218.verify(self.cgm, self.spec, bad)

        book = solver77.Sketches(self.spec, 0)
        arcs = self.report['profile_serials'][9:12:2]
        a, b = [slice(*report97.report(book, s)[1]) for s in arcs]
        bad = bytearray(self.spec)
        bad[a], bad[b] = bad[b], bad[a]
        with self.assertRaisesRegex(ValueError, 'profile rank'):
            history218.verify(self.cgm, bytes(bad), self.graph)

    def test_equal_inside_walls_cannot_exchange_parents(self):
        scopes, cells, _ = read_graph(self.graph)
        by_feature = {s.feature: s for s in scopes.values()}
        sketch = by_feature[15]
        walls = {cells[k].parents[0]: cells[k] for k in by_feature[25].nodes[2:]}
        a, b = (walls[sketch.nodes[i-1]] for i in (10, 12))
        bad = bytearray(self.graph)
        for wall, other in ((a, b), (b, a)):
            pack_into('<I', bad, wall.offset+16, other.parents[0])
        self.assertEqual(confirmed(self.spec, self.graph), confirmed(self.spec, bad))
        with self.assertRaisesRegex(ValueError, 'wrong Pad wall parent'):
            history218.verify(self.cgm, self.spec, bad)

    def test_four_edge_counter_with_sixteen_valid_ranks(self):
        book = solver77.Sketches(self.spec, 0)
        row = book.rows[15]
        token = b'\xfe'+ref(book.w, 'LastReportName')
        pos = self.spec.index(token, row.offset, row.end)+len(token)
        self.assertEqual(self.spec[pos:pos+2], b'\xd3\x7b')  # 619+16
        bad = self.spec[:pos]+b'\xd3\x6f'+self.spec[pos+2:]  # 619+4
        with self.assertRaisesRegex(ValueError, 'LastReportName count'):
            history218.verify(self.cgm, bad, self.graph)

    def test_wrong_arc_sense_with_both_endpoints_unchanged(self):
        book = solver77.Sketches(self.spec, 0)
        row = book.rows[self.report['profile_serials'][9]]
        values, _, end = data_packet(attrs(self.spec, row), ref(book.w, 'DataBloc')+b'\xd5\x3d', LINE, 7)
        self.assertEqual(values[-1], -1.)
        pos = end_of(self.spec, row.offset+7, row.end, 6)+6+end-2
        self.assertEqual(self.spec[pos], 0xe9)
        bad = self.spec[:pos]+b'\xe7'+self.spec[pos+1:]
        with self.assertRaisesRegex(ValueError, 'directed arc'):
            history218.verify(self.cgm, bad, self.graph)
