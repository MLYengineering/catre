"""H-242. Full slotted polygon documents, synthetic designs only."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi
from struct import pack
from unittest import TestCase, skipUnless

from catre import editor, slot_history, slot_part, slot_reference, slot_spec
from catre.check_document import read_regions
from catre.lineage import confirmed
from catre.machining import Slot
from catre.scope import read_graph
from tools import brep206, series228, stand242
from tools.test_stand_spec242 import _stand, _UID


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires cadquery-ocp and SciPy')
class StandPart(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = _stand()
        cls.raw = slot_part._render(cls.plan, _UID)
        regions = read_regions(cls.raw)
        cls.cgm, cls.spec, cls.graph = (regions[i].payload for i in (20, 16, 23))

    def test_middle_pocket_propagates_past_two_other_cuts(self):
        changed = editor.edit(self.raw, 'slot3.width', 3.5)
        regions = read_regions(changed)
        recovered = slot_spec.read_plan(regions[16].payload)
        self.assertEqual(recovered, self.plan.edit({'slot3.width': 3.5}))
        history = slot_history.verify(*(regions[i].payload for i in (20, 16, 23)), recovered)
        self.assertEqual(history['face_counts'], [*range(8, 31, 2), 34, 38, 42, 46, 50])
        self.assertGreater(series228._prefix(self.raw, changed, history['result_bodies'][:15]), 0)

    def test_diagonal_swap_keeps_mass_and_centre_but_moves_material(self):
        def stored(pair):
            slots = tuple(Slot((x, y), (x, y+5.), 3.5 if i in pair else 4.) for i, (x, y) in
                          enumerate(((-20., 0.), (-20., 16.), (20., 0.), (20., 16.))))
            plan = replace(self.plan, slots=slots)
            regions = read_regions(slot_part._render(plan, _UID))
            history = slot_history.verify(*(regions[i].payload for i in (20, 16, 23)), plan)
            return slot_reference.stored(brep206.walk(regions[20].payload), history['result_bodies'][-1])

        first, other = stored((0, 3)), stored((1, 2))
        expected = 2*self.plan.length*(5.*.5+pi*(4**2-3.5**2)/4)
        for volume in stand242._wrong(first, other)['one_way_mm3']:
            self.assertAlmostEqual(volume, expected, places=6)
        with self.assertRaisesRegex(ValueError, 'same material'):
            stand242._wrong(first, first)

    def test_rotated_reversed_outline_and_signed_zero(self):
        p = self.plan
        corners = (p.section[2:]+p.section[:2])[::-1]
        cut = replace(p.slots[0], start=(-0., p.slots[0].start[1]))
        alt = replace(p, section=corners, slots=(cut, *p.slots[1:]))
        self.assertEqual(slot_part._render(slot_part._local(alt), _UID), self.raw)

    def test_stale_polygon_wall_generator(self):
        scopes, cells, _ = read_graph(self.graph)
        first = confirmed(self.spec, self.graph)[0]
        pad, = [s for s in scopes.values() if s.feature == first.operation]
        a, b = [cells[n] for n in pad.nodes[2:4]]
        old = pack('<IHI', a.owner, 1, *a.parents)+a.details
        wrong = pack('<IHI', a.owner, 1, *b.parents)+a.details
        self.assertEqual(self.graph.count(old), 1)
        with self.assertRaisesRegex(ValueError, 'wrong Pad wall parent'):
            slot_history.verify(self.cgm, self.spec, self.graph.replace(old, wrong), self.plan)

    def test_wrong_drilling_and_footprint_are_rejected_before_render(self):
        p = self.plan
        moved = replace(p, bores=p.bores[::-1])
        with self.assertRaisesRegex(ValueError, 'wrong Hole occurrence'):
            slot_history.verify(self.cgm, self.spec, self.graph, moved)
        for plan in (replace(p, bores=p.bores+p.bores[:1]),
                     replace(p, section=(replace(p.section[0], radius=1.), *p.section[1:])),
                     replace(p, section=p.section[:4])):
            with self.assertRaisesRegex(ValueError, 'unsupported slotted stock'):
                slot_part._local(plan)
