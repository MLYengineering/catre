"""H-238. Exercise the slot specification without a document, CGM, display or STEP."""
from dataclasses import replace
from math import cos, dist, pi, sin
from unittest import TestCase

from catre import radius, slot_spec, spec_stream
from catre.construct import Block, scalar
from catre.links import vector
from catre.machining import Slot
from catre.product import Identity
from tools import constraints191, graft172
from tools.test_slot_cgm238 import _stock


def _spec(plan):
    identity = Identity(1600000000, 2048, line_id=5120)
    return slot_spec.compose(Block(80, 60, plan.length), identity=identity.sketch, plan=plan)


class SlotSpec(TestCase):
    def test_combinations_and_counters(self):
        for r, drilled in ((0., False), (0., True), (5., False), (5., True)):
            with self.subTest(radius=r, drilled=drilled):
                plan = _stock(r, drilled)
                spec = _spec(plan)
                self.assertTrue(slot_spec.matches(spec_stream.parse(spec)))
                recovered = slot_spec.read_plan(spec)
                self.assertEqual(replace(recovered, pose=()), plan)
                self.assertEqual(_spec(recovered), spec)
                doc = graft172.Doc(spec)
                ids = [row['ident'] for row in doc.objects.values() if row['ident']]
                self.assertEqual(len(set(ids)), len(ids))
                for kind in ('PRTSketch', 'ConstraintDYS', 'MFparameter', 'Pocket'):
                    numbers = [row['extra'] for row in doc.objects.values() if row['kind'] == kind]
                    self.assertEqual(numbers, list(range(1, len(numbers)+1)))
                part = constraints191.Part(spec)
                checks, ranks = constraints191.check(part)
                count = (28 if r else 8)+2*len(plan.bores)+14*len(plan.slots)
                self.assertEqual(checks['the geometry fits the constraint'], [count, count, []])
                previous = doc.find('Bore_Through_7' if drilled else 'Pad_Block')
                for i in range(1, 6):
                    sketch, pocket = doc.find(f'Sketch_Slot_{i}'), doc.find(f'Pocket_Slot_{i}')
                    self.assertEqual(ranks[sketch]['rank'], 30)
                    self.assertEqual(ranks[sketch]['free'], 0)
                    self.assertEqual(doc.links[pocket]['links']['ResultIN'], (previous, 'ResultOUT'))
                    previous = pocket
                self.assertEqual(doc.links[3]['links']['ResultOUT'], (previous, 'ResultOUT'))

    def test_caps_and_zero_coordinates(self):
        slots = (Slot((-12., 0.), (0., 0.), 4.), Slot((7., -18.), (16., -6.), 5.))
        spec = _spec(replace(_stock(), slots=slots))
        self.assertEqual(slot_spec.read(spec), slots)
        doc = graft172.Doc(spec)
        part = constraints191.Part(spec)
        for i, slot in enumerate(slots, 1):
            sketch = doc.find(f'Sketch_Slot_{i}')
            kinds = [part.rows[s]['number'] for s in part.constraints(sketch)]
            self.assertEqual(kinds[:10], [34]*4+[36]*4+[44]*2)
            self.assertEqual(kinds[10:].count(34), 3 if i == 1 else 0)
            for arc, end, other in ((sketch+7, slot.end, slot.start), (sketch+9, slot.start, slot.end)):
                x, y, _, r, lo, hi, sense = part.value(arc, 'DataBloc')
                self.assertEqual((x, y, 2*r, sense), (*end, slot.width, 1))
                self.assertAlmostEqual(hi-lo, pi)
                # The cap midpoint must face away from the opposite centre.
                angle = (hi+lo)/2
                mid = x+r*cos(angle), y+r*sin(angle)
                self.assertAlmostEqual(dist(mid, other), dist(end, other)+r)

    def test_one_stale_radius_below_fit_tolerance(self):
        spec = _spec(_stock())
        last = radius.observations(spec)[-1]
        a, b = last['value_span']
        bad = spec[:a]+scalar(last['stored']+.0001)+spec[b:]
        checks, _ = constraints191.check(constraints191.Part(bad))
        self.assertEqual(checks['the geometry fits the constraint'], [78, 78, []])
        with self.assertRaisesRegex(ValueError, 'radius driver disagreement'):
            slot_spec.read(bad)

    def test_opposite_tangent_is_also_tangent_to_same_circle(self):
        spec = _spec(_stock())
        doc = graft172.Doc(spec)
        sketch = doc.find('Sketch_Slot_2')
        first = constraints191.Part(spec).constraints(sketch)[4]
        bad = bytearray(spec)
        for name in ('elts', 'blocs'):
            a, b = doc.links[first]['spans'][name]
            self.assertEqual(spec[a:b], vector(sketch+7, sketch+6))
            bad[a:b] = vector(sketch+7, sketch+8)
        checks, _ = constraints191.check(constraints191.Part(bytes(bad)))
        self.assertEqual(checks['the geometry fits the constraint'], [78, 78, []])
        with self.assertRaises(ValueError):
            slot_spec.read(bytes(bad))
