"""H-185. Separate curve relations, contact on finite segments and smooth joins."""
from importlib.util import find_spec
from math import nan, pi, tau
import os
from unittest import TestCase, skipUnless

from catre.links import CORNER_TYPE
from tools import graft172, tangent185 as audit
from tools.test_rounded_history184 import build


LINE = (0., 0., 1., 0., 0., 1., 1.)
ARC = (1., 1., 0., 1., 3*pi/2, 0., 1.)


class Contact(TestCase):
    def test_seam_turn_and_both_orders(self):
        for line in (LINE, (1., 0., -1., 0., 0., 1., 1.)):
            for arc in (ARC, (1., 1., pi/2, 1., pi, 3*pi/2, 1.),
                        (1., 1., 0., 1., 0., 3*pi/2, -1.)):
                with self.subTest(line=line, arc=arc):
                    self.assertEqual(audit.contact(line, arc), 'smooth_join')

    def test_exact_carrier_tangency_with_no_smooth_join(self):
        self.assertEqual(audit.contact((*LINE[:5], .9, 1.), ARC), 'extension')
        self.assertEqual(audit.contact(LINE, (*ARC[:4], 0., pi, 1.)), 'extension')
        self.assertEqual(audit.contact(LINE, (*ARC[:4], pi, tau, 1.)), 'trimmed_interior')
        self.assertEqual(audit.contact(LINE, (*ARC[:4], 3*pi/2, pi, -1.)), 'same_ray')
        self.assertEqual(audit.contact((*LINE[:4], 1., 1., 1.), ARC), 'degenerate_line')
        self.assertEqual(audit.contact(LINE, (1., 1.5, *ARC[2:])), 'not_tangent')

    def test_reject_uncertain_geometry(self):
        for arc in ((*ARC[:4], 0., tau, 1.), (*ARC[:6], 0.), (nan, *ARC[1:])):
            with self.assertRaises(ValueError):
                audit.contact(LINE, arc)


class Stored(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = graft172.Doc(build()[1])

    def test_geometric_contact_is_not_a_declaration(self):
        self.assertEqual(audit.inspect(self.base), [])
        self.assertEqual(audit._profile(self.base), {'smooth_join': 8})

    def test_compare_operands_and_direction(self):
        for pair in ((21, 22), (22, 21)):
            doc = graft172.Doc(audit._substitute(self.base, pair))
            hit, = audit.inspect(doc)
            self.assertEqual(hit['operands'], pair)
            self.assertEqual(hit['contact'], 'smooth_join')
            self.assertFalse(hit['shared'])
            self.assertEqual(hit['line_first'], pair[0] == 21)

    def test_mismatched_target_lists_are_not_evidence(self):
        direct = audit._substitute(self.base, (21, 22))
        stale = audit._substitute(self.base, (21, 22), (21, 24))
        self.assertEqual(sum(x != y for x, y in zip(direct, stale, strict=True)), 1)
        with self.assertRaisesRegex(ValueError, 'operand lists'):
            audit.inspect(graft172.Doc(stale))

    def test_require_the_correct_descriptor_and_owner(self):
        doc = graft172.Doc(audit._substitute(self.base, (21, 22)))
        begin, end = doc.links[45]['spans']['ftype']
        self.assertEqual(end-begin, 52)
        self.assertEqual(doc.spec[begin+30:begin+34], bytes((36, 0, 0, 0)))
        # A type 34 declaration with the same operands is insufficient.
        data = doc.spec[:begin]+CORNER_TYPE+doc.spec[end:]
        self.assertFalse(audit.inspect(graft172.Doc(data)))
        doc.owner[22] = 16
        with self.assertRaisesRegex(ValueError, 'non-local'):
            audit.inspect(doc)

    def test_moved_end_needs_its_point(self):
        doc = graft172.Doc(audit._substitute(self.base, (21, 22), shorten=True))
        self.assertEqual(audit.inspect(doc)[0]['contact'], 'extension')
        doc.links[21]['links']['EndPoint'] = 57
        with self.assertRaisesRegex(ValueError, 'linked endpoint'):
            audit.inspect(doc)

    def test_cross_check_by_offsets(self):
        doc = graft172.Doc(audit._substitute(self.base, (21, 22)))
        hits = audit.inspect(doc)
        ref = lambda i: f"catia:outer:entity-record#{3+doc.objects[i]['at']:010}"
        entities = [dict(id=n, native_ref=ref(n), sketch='s') for n in (21, 22)]
        pair = dict(a=dict(kind='entity', value=21), b=dict(kind='entity', value=22))
        item = dict(native_ref=ref(45), sketch='s', relation=dict(kind='tangent', value=pair))
        model = dict(sketch_constraints=[item], sketch_entities=entities)
        raw = b'abc'+doc.spec
        self.assertEqual(audit.compare_rust(doc, raw, hits, model), {'ordered_match': 1})
        pair['a'], pair['b'] = pair['b'], pair['a']
        self.assertEqual(audit.compare_rust(doc, raw, hits, model), {'mismatch': 1})
        model['sketch_constraints'].append(item)
        self.assertEqual(audit.compare_rust(doc, raw, hits, model), {'missing_or_ambiguous': 1})

    @skipUnless(find_spec('scipy'), 'full R21 controls need SciPy')
    def test_document_controls(self):
        exe = os.environ.get('CATRE_CADMPEG141')
        result = audit.controls(exe)['substitutions']
        self.assertEqual(result['shortened']['contact'], 'extension')
        self.assertEqual(result['other_arc']['contact'], 'not_tangent')
        self.assertTrue(result['stale_blocs']['refused'])
        if exe:
            for name, case in result.items():
                self.assertEqual(case['rust'], {'ordered_match': 1})
                expected = [('warning', 'design.solved-sketch-geometry-misses-constraint')]
                self.assertEqual(case['findings'], expected if name == 'other_arc' else [])

    @skipUnless(find_spec('tools.outline182') and find_spec('OCP'), 'requires H-182 and OCCT')
    def test_kink(self):
        from tools import outline182
        results = audit.kink()
        self.assertEqual(results['original']['measured'], {'smooth_join': 8})
        self.assertEqual(results['kink']['measured'], {'smooth_join': 6, 'not_tangent': 2})
        self.assertAlmostEqual(results['kink']['max_sine'], .175592642, places=8)
        if hasattr(outline182, 'share'):
            for case in results.values():
                self.assertEqual(case['h183']['shared'], 8)
                self.assertEqual(case['h183']['rows_removed'], 16)
                self.assertEqual(case['h183']['measured'], case['measured'])
        if hasattr(outline182, 'tangent'):
            for case in results.values():
                for mode, ties in [('tied', 8), ('shared', 0)]:
                    check = case['writer'][mode]
                    self.assertEqual(check['ties'], ties)
                    self.assertEqual(check['tangencies'], case['occt_smooth'])
                    self.assertEqual(check['constraints'], ties + case['occt_smooth'])
                    # H-186 (#116) opens the list and marks its solver. The
                    # operand is what the host last saw, even after sharing.
                    self.assertEqual(check['marker'], 0xe4)
                    self.assertFalse(check['synced_bit'])
                    self.assertTrue(check['solver_stale'])
                    self.assertEqual(check['stale_members'], [])
                    self.assertEqual(check['operand'], 4129)
                    self.assertEqual(check['operand_in_list'], mode == 'tied')
                    self.assertEqual(check['operand_in_part'], mode == 'tied')
