"""Complete document transfers and reversal. Synthetic parts only."""
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, machining, slot_history, slot_part, slot_step, step_export, step_import
from catre.check_document import read_regions
from catre.product import Identity
from catre.scope import read_graph
from tools import series228, slots238
from tools.test_backplate218 import substitute
from tools.test_slot_cgm238 import _stock


def _plate():
    stock = _stock(4., True)
    return replace(stock, slots=stock.slots[2:4], bores=stock.bores[2:4],
                   pose=((1., 0., 0., 7.), (0., 0., 1., -4.), (0., -1., 0., 9.)))


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires cadquery-ocp and SciPy')
class Slotted(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uid = Identity(1700000000, 2048, line_id=5120)
        cls.raw, cls.report = slot_part.build(_plate(), identity=cls.uid)

    def test_mix_and_reverse_without_source(self):
        self.assertEqual(self.report['history']['face_counts'], [10, 12, 14, 18, 22])
        self.assertEqual(self.report['structure']['operations'], ['Pad', 'Hole', 'Hole', 'Pocket', 'Pocket'])
        self.assertFalse(self.report['native_edit_verified'])
        changed = editor.edit_many(self.raw, {'slot2.width': 3., 'bore1.diameter': 3.5})
        recovered, report = slot_part.inspect(changed)
        self.assertEqual(report['editable_mm'], {**self.report['editable_mm'],
                                                'slot2.width': 3., 'bore1.diameter': 3.5})
        self.assertEqual(recovered.slots[0], _plate().slots[0])
        self.assertEqual(recovered.bores[-1], _plate().bores[-1])
        self.assertTrue(all(x['symmetric_difference_mm3'] == 0 for x in report['stages']))
        self.assertEqual(slot_part._render(recovered.edit({'slot2.width': 4., 'bore1.diameter': 4.}),
                                           self.uid), self.raw)

    def test_rotated_step_and_last_cut(self):
        with TemporaryDirectory() as d, series228.quiet_step():
            source, out, saved = (Path(d)/n for n in ('in.step', 'out.CATPart', 'edited.stp'))
            # An independently placed, sharp stock without a Hole.
            stock = replace(_stock(), slots=_stock().slots[:2], pose=_plate().pose)
            source.write_bytes(step_export._write(stock.solid()))
            result = step_import.convert(source, out, slots=True)
            self.assertEqual(result['step']['symmetric_difference_mm3'], 0.)
            raw = out.read_bytes()
            info = editor.inspect(raw)
            self.assertEqual(info['family'], 'M5.14')
            with self.assertRaises(ValueError):
                step_import.convert(source, out, slots=True)
            self.assertEqual(raw, out.read_bytes())
            with self.assertRaises(ValueError):
                step_import.convert(source, Path(d)/'unused.CATPart', polygon=True, slots=True)
            plan, _ = machining.read(source)
            changed = editor.edit(raw, 'slot2.width', 3.5)
            self.assertGreater(series228._prefix(raw, changed, result['history']['result_bodies']), 0)
            edited = Path(d)/'new.CATPart'
            edited.write_bytes(changed)
            step_export.convert(edited, saved, place_like=source)
            control = slots238._recut(step_import.read_solid(source), plan, 1, 3.5)
            machining.compare(control, step_import.read_solid(saved))
            with self.assertRaisesRegex(ValueError, 'incompatible placement'):
                slot_step.export(self.raw, source)

    def test_reject_stale_layers_and_wrong_occurrence(self):
        moved = replace(_plate(), slots=_plate().slots[::-1])
        other = slot_part._render(slot_part._local(moved), self.uid)
        for layer in (16, 20, 36):
            with self.subTest(layer=layer), self.assertRaises(ValueError):
                slot_part.inspect(substitute(self.raw, other, layer))
        with self.assertRaisesRegex(ValueError, 'wrong slot occurrence'):
            blocks = read_regions(self.raw)
            slot_history.verify(*(blocks[i].payload for i in (20, 16, 23)), moved)

    def test_history_head_and_cell_marks_follow_the_visible_scope(self):
        blocks = read_regions(self.raw)
        cgm, spec, graph = (blocks[i].payload for i in (20, 16, 23))
        scopes, cells, _ = read_graph(graph)
        result = list(scopes.values())[-1]
        cap = cells[result.nodes[0]]
        stale = graph[:3]+cap.serial.to_bytes(4, 'little')+graph[7:]
        with self.assertRaisesRegex(ValueError, 'history head'):
            slot_history.verify(cgm, spec, stale, _plate())
        at = cap.offset+10+6+4*len(cap.parents)+len(cap.details)-12
        self.assertEqual(graph[at], 1)
        with self.assertRaisesRegex(ValueError, 'shown cell'):
            slot_history.verify(cgm, spec, graph[:at]+b'\0'+graph[at+1:], _plate())

    def test_reject_swapped_wall_parents_even_if_surface_set_agrees(self):
        from struct import pack
        blocks = read_regions(self.raw)
        cgm, spec, graph = (blocks[i].payload for i in (20, 16, 23))
        scopes, cells, _ = read_graph(graph)
        result = list(scopes.values())[-1]
        tool = scopes[result.inputs[0]]
        left, right = (cells[i] for i in tool.nodes[1:3])
        def record(c):
            return pack('<IHI', c.owner, 1, c.parents[0])+c.details
        old = record(left)
        self.assertEqual(graph.count(old), 1)
        altered = graph.replace(old, record(replace(left, parents=right.parents)))
        with self.assertRaisesRegex(ValueError, 'wrong slot wall parent'):
            slot_history.verify(cgm, spec, altered, _plate())
