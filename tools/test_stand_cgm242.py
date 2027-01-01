"""H-242. Ordered drill and slot cuts in a convex polygon. Synthetic inputs only."""
from dataclasses import replace
from math import dist, pi, sqrt
from unittest import TestCase

from catre import cgm_check, mixed_geometry, results, section_cgm, section_wire, slot_cgm
from catre.construct import Block
from catre.machining import Bore, Plan, Slot
from catre.section_profile import Corner
from catre.through63 import Through
from tools import brep206


def _stock(n):
    # Clip one to four corners from a 120 x 100 rectangle.
    points = [(-60., -40.), (-50., -50.)] if n == 8 else [(-60., -50.)]
    points += [(50., -50.), (60., -40.)] if n >= 7 else [(60., -50.)]
    points += [(60., 40.), (50., 50.)]
    points += [(-50., 50.), (-60., 40.)] if n >= 6 else [(-60., 50.)]
    bores = tuple(Bore(2, (x, -18.), 3.+i/10) for i, x in enumerate(range(50, -51, -10)))
    slots = tuple(Slot((x, 17.), (x+3, 21.), 4.) for x in range(-40, 41, 20))
    return Plan(6., tuple(Corner(p) for p in points), (), bores, slots, ())


def _read(plan):
    j = slot_cgm.journal(plan)
    raw = results.cgm_stream(j, 0, bytes(16))
    return j.ids, brep206.walk(raw), cgm_check.objects(raw)


def _result(book, tag):
    target, = brep206.refs(book.get(tag, brep206.BODY))[0]
    return brep206.shape(book, brep206.solid(book, target))


class StandCGM(TestCase):
    def test_eleven_ordered_drills_and_five_slots(self):
        plan = _stock(8)
        ids, book, _ = _read(plan)
        self.assertEqual(len({ids[w+'section'] for w in mixed_geometry._SLOT_WIRES}), 11)
        results = [tag for name, tag in ids.items() if name.endswith('_result') or name == 'solid']
        self.assertEqual(len(results), 17)
        area = 120*100-4*10*10/2
        for i, tag in enumerate(results):
            if 1 <= i <= 11:
                area -= pi*(plan.bores[i-1].diameter/2)**2
            elif i > 11:
                slot = plan.slots[i-12]
                area -= dist(slot.start, slot.end)*slot.width+pi*(slot.width/2)**2
            with self.subTest(stage=i):
                shape = _result(book, tag)
                shell, = shape.solid.shells.values()
                self.assertEqual(len(shell), 10+2*min(i, 11)+4*max(0, i-11))
                self.assertEqual(brep206.check(shape, book), [])
                self.assertAlmostEqual(shape.integrate()['volume'], area*plan.length)

    def test_central_width_reuses_all_tags_and_later_walls(self):
        plan = _stock(6)
        slots = (*plan.slots[:2], replace(plan.slots[2], width=3.), *plan.slots[3:])
        first = slot_cgm.journal(plan)
        second = slot_cgm.journal(replace(plan, slots=slots))
        self.assertEqual(first.ids, second.ids)
        changed = [a.name for a, b in zip(first.items, second.items, strict=True) if a != b]
        self.assertTrue(changed and all(key.startswith('slot3_') for key in changed))
        # The final shell reuses all four of the edited cutter's walls.
        shell = next(r for r in second.items if r.name == 'slot5_result_shell')
        self.assertTrue({f'slot3_face{i}' for i in range(4)} <= set(shell.refs))

    def test_zero_drills_and_each_outline_size(self):
        for n in range(5, 9):
            plan = _stock(n)
            with self.subTest(sides=n):
                ids, book, charts = _read(replace(plan, bores=(), slots=plan.slots[:1]))
                edges = section_wire.read_wire(charts, ids['sketch'])
                # The first line ends at the lexicographically first untrimmed corner.
                self.assertEqual([edge.end for edge in edges], [c.xy for c in plan.section])
                self.assertNotIn('section', ids)
                for key in ('base_result', 'slot1_pad', 'solid'):
                    self.assertEqual(brep206.check(_result(book, ids[key]), book), [])

    def test_clearance_against_oblique_edge_in_both_directions(self):
        plan = _stock(5)
        # Right bevel x+y=100. Both discs are inside the rectangular bounds.
        # The second one touches the bevel when its radius equals 2/sqrt(2).
        radius = 2/sqrt(2)
        for a, b in (((50., 44.), (54., 44.)), ((54., 44.), (50., 44.))):
            with self.subTest(first=a):
                clear = Slot(a, b, 2*(radius-.002))
                slot_cgm.journal(replace(plan, slots=(clear,)))
                for r in (radius, radius+.1):
                    with self.assertRaisesRegex(ValueError, 'slot reaches polygon side'):
                        slot_cgm.journal(replace(plan, slots=(Slot(a, b, 2*r),)))

    def test_limit_is_local_to_slotted_polygons(self):
        plan = _stock(6)
        with self.assertRaises(ValueError):
            section_cgm.journal(replace(plan, slots=()))
        with self.assertRaises(ValueError):
            mixed_geometry.journal(Block(120., 100., 6.), *(Through(*b.center, b.diameter) for b in plan.bores))
        rectangle = tuple(Corner(p) for p, _ in Block(120., 100., 6.).edges())
        for bad in (replace(plan, section=rectangle), replace(plan, section=plan.section[::-1]),
                    replace(plan, bores=(*plan.bores, Bore(2, (0., 0.), 2.))),
                    replace(plan, section=(replace(plan.section[0], radius=2.), *plan.section[1:]))):
            with self.subTest(plan=bad), self.assertRaises(ValueError):
                slot_cgm.journal(bad)
