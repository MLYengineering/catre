"""Variable convex Pad histories and standalone CGM, using synthetic geometry."""
from dataclasses import replace
from struct import pack_into
from unittest import TestCase

from catre import cgm_check, history218, rounded_history, section_cgm
from catre import section_result, section_solid, section_wire
from catre.lineage import confirmed
from catre.scope import read_graph
from catre.section_profile import Corner, indexed_ring
from tools.test_long_cgm228 import _build, _plan


def plate(n):
    """Replace one more corner by a different slope at each size."""
    stock = ((-30., -20.), (30., -20.), (30., 20.), (-30., 20.))
    bevels = (((-30., -14.), (-24., -20.)), ((22., -20.), (30., -9.)),
              ((30., 8.), (26., 20.)), ((-25., 20.), (-30., 12.)))
    points = [p for pair in bevels[:n-4] for p in pair] + list(stock[n-4:])
    return replace(_plan(True, 7), section=tuple(Corner(p) for p in points))


class VariableSides(TestCase):
    def test_wire_and_ancestry_of_every_drilled_shell(self):
        for n in range(5, 9):
            with self.subTest(sides=n):
                plan = plate(n)
                raw, spec, graph = _build(plan, True)
                history = history218.verify(raw, spec, graph, polygon=True)
                model, body, stages, sketch = section_result._read_stages(raw)
                self.assertEqual(model.bores, plan.bores)
                self.assertEqual((stages, sketch), (history['result_bodies'], history['sketch_body']))
                self.assertEqual(history['face_counts'], tuple(n+2+2*i for i in range(8)))
                self.assertEqual(len(set(history['wall_parents'])), n)
                self.assertEqual(body['ring'], indexed_ring(plan.section))
                for i, stage in enumerate(stages):
                    shell = section_solid.read(raw, stage)
                    self.assertEqual(shell['holes'], sorted((*b.center, b.diameter) for b in plan.bores[:i]))
                    self.assertEqual((shell['faces'], shell['edges'], shell['vertices']),
                                     (n+2+2*i, 3*n+6*i, 2*n+4*i))

    def test_eight_edges_do_not_identify_a_rounded_rectangle(self):
        polygon = _build(plate(8), True)
        rounded = _build(_plan(False, 7), False)
        a = history218.verify(*polygon, polygon=True)
        b = rounded_history.verify(*rounded)
        for key in ('scope_count', 'cell_count', 'face_counts'):
            self.assertEqual(a[key], b[key])
        with self.assertRaisesRegex(ValueError, 'profile carrier'):
            rounded_history.verify(*polygon)
        with self.assertRaisesRegex(ValueError, 'profile carrier'):
            history218.verify(*rounded, polygon=True)
        ring = indexed_ring(plate(8).section)
        ring['edges'][1].update(kind='arc', via=(-29., -19.))
        with self.assertRaises(ValueError):
            section_wire.segments(ring)

    def test_changed_chart_and_missing_edge(self):
        plan = plate(8)
        raw, _, sketch = section_cgm.build(plan)
        book = cgm_check.objects(raw)
        journal = section_cgm.journal(plan)
        # One circular carrier in an otherwise straight octagon is neither layout.
        k = journal.ids['skc7']
        book[k] = (0x19, book[k][1])
        with self.assertRaises(ValueError):
            section_wire.read_wire(book, sketch)
        ring = indexed_ring(plan.section)
        ring['edges'].pop()
        with self.assertRaisesRegex(ValueError, 'junction count'):
            section_wire.segments(ring)

    def test_wrong_parent_keeps_the_entire_operation_chain(self):
        raw, spec, graph = _build(plate(5), True)
        scopes, cells, _ = read_graph(graph)
        pad = next(s for s in scopes.values() if s.feature == 25)
        a, b = [cells[k] for k in pad.nodes[-2:]]
        changed = bytearray(graph)
        for wall, other in ((a, b), (b, a)):
            pack_into('<I', changed, wall.offset+16, other.parents[0])
        self.assertEqual(confirmed(spec, changed), confirmed(spec, graph))
        with self.assertRaisesRegex(ValueError, 'wrong Pad wall parent'):
            history218.verify(raw, spec, changed, polygon=True)
