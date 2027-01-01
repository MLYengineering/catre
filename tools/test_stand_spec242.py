"""H-242. Combine a driven polygon, ordered drillings and slot Pockets without a solid."""
from dataclasses import replace
from unittest import TestCase

from catre import polygon_spec, slot_spec, spec_stream
from catre.construct import Block, integer, scalar
from catre.machining import Bore, Plan, Slot
from catre.product import Identity
from catre.section_profile import Corner
from catre.section_result import _LOCAL
from tools import constraints191, graft172


def _stand(sides=6, holes=11, slots=5):
    # Clip successive corners of an 80 x 72 blank. The central slot has
    # no X lengths. The last two drillings have the same distance to H.
    tips = (((-40., -36.), (-40., -31.), (-34., -36.)),
            ((40., -36.), (35., -36.), (40., -30.)),
            ((40., 36.), (40., 30.), (34., 36.)),
            ((-40., 36.), (-36., 36.), (-40., 31.)))
    section = tuple(Corner(p) for i, (tip, a, b) in enumerate(tips)
                    for p in ((a, b) if i < sides-4 else (tip,)))
    drills = tuple(Bore(2, (6.*(i-5), -22.), 2.5+i/10) for i in range(holes))
    tools = (Slot((0., 4.), (0., 15.), 20.), Slot((-30., 8.), (-25., 10.), 4.),
             Slot((25., 10.), (30., 8.), 4.), Slot((-20., -9.), (-15., -9.), 3.),
             Slot((15., -9.), (20., -9.), 3.))
    return Plan(4., section, (), drills, tools[:slots], _LOCAL)


_UID = Identity(1600000000, 2048, line_id=5120)
_BLOCK = Block(80, 72, 4)


def _spec(plan):
    return slot_spec.compose(_BLOCK, identity=_UID.sketch, plan=plan)


class StandSpec(TestCase):
    def test_sides_groups_and_axis_slot(self):
        for sides, holes, slots in ((5, 0, 1), (6, 11, 5), (7, 1, 2), (8, 8, 3)):
            with self.subTest(sides=sides, holes=holes, slots=slots):
                plan = _stand(sides, holes, slots)
                spec = _spec(plan)
                self.assertEqual(slot_spec.read_plan(spec), plan)
                self.assertEqual(_spec(replace(plan, section=plan.section[1:]+plan.section[:1])), spec)
                doc = graft172.Doc(spec)
                ids = [row['ident'] for row in doc.objects.values() if row['ident']]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertLess(max(ids), _UID.line_id+1600)
                for kind in ('PRTSketch', 'Hole', 'ConstraintDYS', 'MFparameter', 'Pocket'):
                    values = [row['extra'] for row in doc.objects.values() if row['kind'] == kind]
                    self.assertEqual(values, list(range(1, len(values)+1)))
                part = constraints191.Part(spec)
                checks, ranks = constraints191.check(part)
                n = sides*3+holes*2+slots*14
                self.assertEqual(checks['the geometry fits the constraint'], [n, n, []])
                self.assertEqual((ranks[15]['rank'], ranks[15]['free']), (6*sides, 0))
                for i in range(1, holes+1):
                    position = doc.find('Position_Bore'+(f'_{i}' if i > 1 else ''))
                    self.assertEqual((ranks[position]['rank'], ranks[position]['free']), (2, 0))
                first = doc.find('Sketch_Slot_1')
                self.assertEqual((ranks[first]['rank'], ranks[first]['free']), (30, 0))
                self.assertEqual([part.rows[c]['number'] for c in part.constraints(first)[-4:]],
                                 [34, 33, 34, 33])

    def test_previous_slot_id_overlaps_a_later_hole(self):
        spec = _spec(_stand())
        doc = graft172.Doc(spec)
        # Reusing H-238's first edge ID would collide with Hole 9's private sketch.
        hole = doc.find('Bore_Through_9')
        wrong = _UID.line_id+600
        self.assertIn(wrong, [doc.objects[s]['ident'] for s in doc.below(hole)])
        line = doc.objects[doc.find('Sketch_Slot_1')+6]
        a, b = line['frames'][1]
        bad = spec[:a]+spec[a:b].replace(integer(line['ident']), integer(wrong))+spec[b:]
        with self.assertRaisesRegex(ValueError, 'duplicate object identifier'):
            slot_spec.read_plan(bad)

    def test_last_diameter_must_agree_with_the_section(self):
        spec = _spec(_stand())
        doc = graft172.Doc(spec)
        serial = doc.links[doc.find('Bore_Through_11')]['links']['Diameter']
        row = spec_stream.parse(spec).rows[serial-1]
        data = spec[row.offset:row.end]
        self.assertEqual(data.count(scalar(3.5)), 1)
        bad = spec[:row.offset]+data.replace(scalar(3.5), scalar(3.75))+spec[row.end:]
        with self.assertRaisesRegex(ValueError, 'Hole section line|Hole wall section'):
            slot_spec.read_plan(bad)

    def test_stale_double_digit_alias_still_fits(self):
        spec = _spec(_stand())
        self.assertEqual(spec.count(b'Position_Bore_11'), 1)
        bad = spec.replace(b'Position_Bore_11', b'Position_Bore_12')
        checks, _ = constraints191.check(constraints191.Part(bad))
        self.assertEqual(checks['the geometry fits the constraint'], [110, 110, []])
        with self.assertRaisesRegex(ValueError, 'numbered Hole binding'):
            slot_spec.read_plan(bad)

    def test_closed_bounds(self):
        with self.assertRaisesRegex(ValueError, 'one to 11'):
            _spec(_stand(holes=12))
        # The independent H-231 path still reserves IDs for seven only.
        with self.assertRaisesRegex(ValueError, 'one to seven'):
            polygon_spec.compose(_BLOCK, identity=_UID.sketch, plan=_stand(holes=8, slots=0))
