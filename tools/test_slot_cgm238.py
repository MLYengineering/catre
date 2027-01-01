"""H-238. Synthetic slotted stock, independently measured from CGM records."""
from dataclasses import replace
from importlib.util import find_spec
from math import dist, pi
from struct import pack
from unittest import TestCase, skipUnless

from catre import cgm_check, results, slot_cgm
from catre.machining import Bore, Plan, Slot
from catre.section_profile import Corner
from tools import brep206 as brep


def _stock(radius=0., drilled=False):
    section = tuple(Corner(p, radius) for p in ((-40, -30), (40, -30), (40, 30), (-40, 30)))
    holes = tuple(Bore(2, (x, 0), 4.) for x in range(-27, 28, 9)) if drilled else ()
    slots = (Slot((-26, -19), (-17, -19), 4.), Slot((-24, 10), (-24, 20), 5.),
             Slot((16, -12), (25, -18), 6.), Slot((26, 19), (17, 12), 4.),
             Slot((3, 10), (-6, 12), 3.))
    return Plan(8., section, (), holes, slots, ())


def _stream(j):
    return results.cgm_stream(j, 0, bytes(16))


def _body(book, tag):
    root, = brep.refs(book.get(tag, brep.BODY))[0]
    return brep.shape(book, brep.solid(book, root))


class SlotCGM(TestCase):
    def test_axes_oblique_and_seam_crossing(self):
        plan = _stock()
        j = slot_cgm.journal(plan)
        book = cgm_check.objects(_stream(j))
        for i, slot in enumerate(plan.slots, 1):
            prefix = f'slot{i}_'
            edges = slot_cgm.read_edges(book, j.ids[prefix+'sketch'])
            self.assertEqual([s.center for s in edges], [None, slot.end, None, slot.start])
            for k in (1, 3):
                x, y, z, r, low, high, a, b = slot_cgm.half_cylinder(book, j.ids[prefix+f'wall{k}'])
                self.assertEqual((x, y), edges[k].center)
                self.assertEqual((z+low, z+high, 2*r), (0., plan.length, slot.width))
                self.assertEqual((a, b), (edges[k].lo, edges[k].hi))
            self.assertAlmostEqual(dist(edges[0].start, edges[0].end), dist(slot.start, slot.end))
            if i == 1:
                self.assertEqual(edges[0].start, (-26., -21.))
                self.assertGreater(edges[1].hi, 2*pi*edges[1].radius)

    def test_independent_integral_of_each_tool_and_result(self):
        for radius, drilled in ((0., False), (0., True), (5., True)):
            plan = _stock(radius, drilled)
            j = slot_cgm.journal(plan)
            book = brep.walk(_stream(j))
            area = 80*60-(4-pi)*radius**2-len(plan.bores)*pi*2**2
            for i, slot in enumerate(plan.slots, 1):
                tool = slot.width*dist(slot.start, slot.end)+pi*(slot.width/2)**2
                area -= tool
                result = 'solid' if i == len(plan.slots) else f'slot{i}_result'
                for name, section in ((f'slot{i}_pad', tool), (result, area)):
                    with self.subTest(radius=radius, drilled=drilled, body=name):
                        shape = _body(book, j.ids[name])
                        self.assertEqual(brep.check(shape, book), [])
                        self.assertAlmostEqual(shape.integrate()['volume'], section*plan.length)

    def test_reject_stale_arc_chart_point_or_bounds(self):
        j = slot_cgm.journal(_stock())
        for name, changes in (
            ('skc1', dict(refs=('slot1_supportplane',))),
            ('skpoint2', dict(refs=('slot1_skend1', 'slot1_skstart0'))),
            ('sketch', dict(data=pack('<IB', 1, 1)+bytes(24)+b'\xff\xff')),
            ('skc3', dict(data=pack('<5dBd', -26., -19., 2., pi, 3*pi, 1, 1.))),
        ):
            i = next(i for i, row in enumerate(j.items) if row.name == 'slot1_'+name)
            row = j.items[i]
            j.items[i] = replace(row, **changes)
            with self.subTest(name=name), self.assertRaises(ValueError):
                slot_cgm.read_edges(cgm_check.objects(_stream(j)), j.ids['slot1_sketch'])
            j.items[i] = row

    def test_refuse_crossings_and_tangent_or_unsupported_cuts(self):
        plan = _stock(6., True)
        for slots in (
            (Slot((-30, 12), (30, 12), 2.), Slot((4, 8), (4, 19), 2.)),
            (Slot((-30, 12), (30, 12), 2.), Slot((4, 14), (14, 14), 2.)),
            (Slot((-19, 3), (10, 3), 2.),),  # tangent to a drill
            (Slot((38.9, 28.9), (33, 22), 2.),),  # inside the box, through the corner
            (Slot((0, 10), (0, 10), 4.),),
            (Slot((0, 10), (0, 15), float('nan')),),
        ):
            with self.subTest(slots=slots), self.assertRaises(ValueError):
                slot_cgm.journal(replace(plan, slots=slots))
        for changes in (dict(slots=()), dict(recesses=(object(),)), dict(section=plan.section[::-1]),
                        dict(bores=(Bore(0, (0, 0), 2.),))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                slot_cgm.journal(replace(plan, **changes))

    @skipUnless(find_spec('OCP'), 'requires Open CASCADE')
    def test_exact_cylinder_trims_and_equal_mass_counterexample(self):
        from catre import machining, step_import
        from tools import kernel206

        plan = _stock(5., True)
        j = slot_cgm.journal(plan)
        shape = _body(brep.walk(_stream(j)), j.ids['solid'])
        sewn = step_import._single(kernel206.body(shape, exact_cylinders=True))
        self.assertEqual(machining.compare(plan.local(), sewn)['symmetric_difference_mm3'], 0.)
        # Rotate one slot by 90 degrees about its center. Mass, centroid and
        # stock bounds are unchanged, but two material differences remain.
        moved = Slot((-21.5, -23.5), (-21.5, -14.5), 4.)
        wrong = replace(plan, slots=(moved, *plan.slots[1:])).local()
        self.assertAlmostEqual(step_import._volume(wrong)[0], step_import._volume(sewn)[0])
        self.assertTrue(step_import._same(step_import._volume(wrong)[1], step_import._volume(sewn)[1]))
        self.assertTrue(step_import._same(step_import._bounds(wrong), step_import._bounds(sewn)))
        # Their only common cut area is the 4 by 4 central square.
        for change in kernel206.difference(wrong, sewn):
            self.assertAlmostEqual(change, (9*4+4*pi-16)*plan.length, delta=1e-6)
        with self.assertRaisesRegex(ValueError, 'retains a boundary|material difference'):
            machining.compare(wrong, sewn)

    @skipUnless(find_spec('OCP'), 'requires Open CASCADE')
    def test_exact_mode_refuses_unmatched_parameter_origins(self):
        from OCP.Geom2d import Geom2d_Line
        from OCP.gp import gp_Dir2d, gp_Pnt2d
        from tools import kernel206

        for direction in ((1, 0), (0, 1), (-1, 0), (1, 1)):
            curve = Geom2d_Line(gp_Pnt2d(2, 1), gp_Dir2d(*direction))
            with self.subTest(direction=direction), self.assertRaisesRegex(brep.Open, 'noncanonical'):
                kernel206._cylinder_edge(None, None, curve)
