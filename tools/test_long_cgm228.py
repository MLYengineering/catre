"""H-228. Recover each drilled shell and the full graph from synthetic sections."""
from dataclasses import replace
from struct import pack_into
from unittest import TestCase

from catre import history218, polygon_spec, rounded_history, rounded_spec
from catre import section_cgm, section_result, section_solid
from catre.lineage import confirmed
from catre.machining import Bore
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import read_graph
from tools.test_polygon_display222 import _plate
from tools.test_section_solid181 import block


def _plan(sharp, n):
    p = _plate() if sharp else block()
    extra = tuple(Bore(2, xy, 3.2) for xy in ((-4., -2.), (4., 2.), (4., -4.), (-4., 4.)))
    return replace(p, bores=(p.bores+extra)[:n])


def _build(plan, sharp):
    uid = Identity(1600000000, 228, line_id=5120 if sharp else 4096)
    stock = section_cgm._stock(plan, polygon=sharp)
    journal = section_cgm.journal(plan)
    cgm = cgm_stream(journal, uid.epoch+uid.elapsed, uid.uid(0x100))
    if sharp:
        spec = polygon_spec.compose(stock, identity=uid.sketch, plan=plan)
        graph = history218.history(cgm, spec, uid, journal, polygon=True)
    else:
        spec = rounded_spec.compose(stock, identity=uid.sketch, plan=plan,
                                    tangencies=True, constrain_outline=True)
        graph = rounded_history.history(cgm, spec, uid, journal)
    return cgm, spec, graph


class LongHistory(TestCase):
    def test_every_prefix_matches_its_own_solid(self):
        for sharp, edges in ((False, 8), (True, 6)):
            for n in (5, 6, 7):
                with self.subTest(sharp=sharp, n=n):
                    plan = _plan(sharp, n)
                    cgm, spec, graph = _build(plan, sharp)
                    history = (history218.verify(cgm, spec, graph, polygon=True) if sharp
                               else rounded_history.verify(cgm, spec, graph))
                    decoded, _, tags, sketch = section_result._read_stages(cgm)
                    self.assertEqual(decoded.bores, plan.bores)
                    self.assertEqual((history['sketch_body'], history['result_bodies']), (sketch, tags))
                    self.assertEqual(len(set(history['wall_parents'])), edges)
                    self.assertEqual(history['face_counts'], tuple(edges+2+2*i for i in range(n+1)))
                    for i, tag in enumerate(tags):
                        stage = section_solid.read(cgm, tag)
                        self.assertEqual(stage['holes'], sorted((*b.center, b.diameter) for b in plan.bores[:i]))
                        self.assertEqual(stage['faces'], history['face_counts'][i])
                        self.assertEqual(stage['vertices'], 2*edges+4*i)
                        self.assertEqual(stage['edges'], 3*edges+6*i)

    def test_late_support_and_cap_cannot_skip_a_stage(self):
        cgm, spec, graph = _build(_plan(False, 7), False)
        scopes, cells, _ = read_graph(graph)
        stages = {s.feature:s for s in scopes.values()}
        chain = confirmed(spec, graph)
        # A stale seventh ZX support does not disturb the operation arrows.
        bad = bytearray(graph)
        support = stages[chain[-1].operation+15]
        old = stages[chain[-2].operation+15]
        pack_into('<I', bad, support.offset+36+4*len(support.nodes), old.body)
        self.assertEqual(confirmed(spec, bad), chain)
        with self.assertRaisesRegex(ValueError, 'history body allocation order'):
            rounded_history.verify(cgm, spec, bad)
        # Leave all the CGM faces alone but attach the seventh exit to the fifth.
        bad = bytearray(graph)
        last = cells[stages[chain[-1].result].nodes[0]]
        pack_into('<I', bad, last.offset+16, stages[chain[-3].result].nodes[0])
        self.assertEqual(confirmed(spec, bad), chain)
        with self.assertRaisesRegex(ValueError, 'Hole cap ancestry'):
            rounded_history.verify(cgm, spec, bad)

    def test_eighth_hole_fails_before_allocation(self):
        for sharp in (False, True):
            with self.assertRaisesRegex(ValueError, 'seven bores'):
                section_cgm.journal(_plan(sharp, 8))
