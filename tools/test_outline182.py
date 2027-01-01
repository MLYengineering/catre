"""H-182: a profile of lines and arcs written into a sketch. Shipped parts stand in for native ones."""
import json
import math
from pathlib import Path
from unittest import TestCase, main

from catre.check_document import read_regions
from tools import graft172, outline182, sketch178

ROOT = Path(__file__).resolve().parents[1]
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
CIRCLE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
spec_of = lambda raw: read_regions(raw)[16].payload
HALF = math.sqrt(0.5)


def sketch_of(raw):
    doc = graft172.Doc(spec_of(raw))
    return doc, sketch178.Sketch(doc, doc.find('Sketch_Block'))


class ArcTests(TestCase):
    def test_the_numbers_of_an_arc(self):
        quarter = outline182.arc_values((10, 0), (10*HALF, 10*HALF), (0, 10))
        self.assertEqual([round(x, 9) for x in quarter], [0, 0, 0, 10, 0, round(math.pi/2, 9), 1])
        back = outline182.arc_values((0, 10), (10*HALF, 10*HALF), (10, 0))
        self.assertEqual([round(x, 9) for x in back[4:]], [round(math.pi/2, 9), round(2*math.pi, 9), -1])
        with self.assertRaises(graft172.Refused):
            outline182.arc_values((0, 0), (1, 1), (2, 2))

    def test_a_point_is_on_an_arc_on_one_side_only(self):
        arc = dict(center=(0.0, 0.0), radius=10.0, turn=0.0, angle=(0.0, math.pi/2), sense=1.0)
        self.assertTrue(outline182.on_arc(arc, (10*HALF, 10*HALF)))
        self.assertFalse(outline182.on_arc(arc, (-10*HALF, -10*HALF)))
        self.assertTrue(outline182.on_arc(dict(arc, sense=-1.0), (-10*HALF, -10*HALF)))


class OutlineTests(TestCase):
    def test_a_plate_gets_four_round_corners(self):
        points, edges = outline182.rounded(140, 80, 10)
        made, report = outline182.outline(HOLED, 'Sketch_Block', points, edges, CIRCLE)
        found = outline182.check(HOLED, made, 'Sketch_Block', points, edges)
        self.assertTrue(found['ok'], found)
        self.assertEqual((len(found['checks']), report['rows_added'], report['arcs']), (13, 20, 4))
        doc, sketch = sketch_of(made)
        arcs = [c for s, c in sketch.circles.items() if outline182.is_arc(sketch, s)]
        self.assertEqual((len(sketch.lines), len(arcs), len(sketch.points), len(sketch.constraints)), (4, 4, 20, 8))
        self.assertEqual(sorted((tuple(round(x, 9) for x in c['center']), round(c['radius'], 9), c['sense']) for c in arcs),
                         [((-60.0, -30.0), 10.0, 1.0), ((-60.0, 30.0), 10.0, 1.0), ((60.0, -30.0), 10.0, 1.0), ((60.0, 30.0), 10.0, 1.0)])
        self.assertTrue(all(0 <= c['angle'][0] < 2*math.pi and 0 < c['angle'][1] <= 2*math.pi for c in arcs))
        self.assertEqual(graft172.rows172.measure(doc.spec)['every_row_read'], 1)
        self.assertTrue(doc.objects[doc.find('Pad_Block')]['flag'] & graft172.STALE)
        a, b = read_regions(HOLED), read_regions(made)
        self.assertEqual([i for i in a if a[i].kind == 2 and a[i].payload != b[i].payload], [12, 16])

    def test_one_corner_changes_and_nothing_is_added(self):
        # The profile Astra handed over in H-180: 36.3 x 29 mm with four corners of 2 mm, one of them made 2.5.
        points, edges = outline182.rounded(36.3, 29, 2)
        self.assertEqual([tuple(round(x, 9) for x in p) for p in points[:3]], [(-18.15, 12.5), (-18.15, -12.5), (-16.15, -14.5)])
        first, _ = outline182.outline(HOLED, 'Sketch_Block', points, edges, CIRCLE)
        points[1], points[2] = (-18.15, -12.0), (-15.65, -14.5)
        k = 2.5*(1-HALF)
        edges[1] = dict(edges[1], via=(-18.15+k, -14.5+k))
        made, report = outline182.outline(first, 'Sketch_Block', points, edges)
        self.assertTrue(outline182.check(first, made, 'Sketch_Block', points, edges)['ok'])
        self.assertEqual((report['rows_added'], len(made)), (0, len(first)))
        (_, before), (_, after) = sketch_of(first), sketch_of(made)
        moved = [s for s in before.points if not sketch178.near(before.points[s], after.points[s])]
        # Two junctions of two points each, and the centre of the arc between them.
        self.assertEqual(len(moved), 5)
        self.assertEqual(sorted(round(c['radius'], 9) for c in after.circles.values()), [2.0, 2.0, 2.0, 2.5])

    def test_an_arc_that_runs_with_the_clock(self):
        k = 10-10*HALF
        points = [(-70, -40), (70, -40), (70, 0), (10, 0), (0, 10), (0, 40), (-70, 40)]
        edges = [dict(start=i, end=(i+1) % 7, kind='line') for i in range(7)]
        edges[3] = dict(start=3, end=4, kind='arc', via=(k, k))
        made, report = outline182.outline(HOLED, 'Sketch_Block', points, edges, CIRCLE)
        self.assertTrue(outline182.check(HOLED, made, 'Sketch_Block', points, edges)['ok'])
        _, sketch = sketch_of(made)
        arc, = sketch.circles.values()
        self.assertEqual((arc['center'], arc['sense'], report['rows_added']), ((10.0, 10.0), -1.0, 13))
        # Told to pass on the other side, the same part fails that check and no other.
        wrong = [dict(e) for e in edges]
        wrong[3]['via'] = (10+10*HALF, 10+10*HALF)
        found = outline182.check(HOLED, made, 'Sketch_Block', points, wrong)
        self.assertEqual([name for name, ok in found['checks'].items() if not ok], ['every_arc_passes_where_it_was_told_to'])

    SLOT = ([(-30, -40), (30, -40), (30, 40), (-30, 40)],
            [dict(start=0, end=1, kind='line'), dict(start=1, end=2, kind='arc', via=(70, 0)),
             dict(start=2, end=3, kind='line'), dict(start=3, end=0, kind='arc', via=(-70, 0))])

    def test_a_slot_needs_two_lines_fewer(self):
        # H-183: the plate has four lines, the slot two. Two lines go with their points and ties.
        made, report = outline182.outline(HOLED, 'Sketch_Block', *self.SLOT, CIRCLE)
        self.assertTrue(outline182.check(HOLED, made, 'Sketch_Block', *self.SLOT)['ok'])
        self.assertEqual((report['rows_added'], report['rows_removed']), (10, 8))
        doc, sketch = sketch_of(made)
        self.assertEqual((len(sketch.lines), len(sketch.circles), len(sketch.points), len(sketch.constraints)), (2, 2, 10, 4))
        self.assertEqual(sorted(round(c['radius'], 9) for c in sketch.circles.values()), [40.0, 40.0])
        self.assertEqual(graft172.rows172.measure(doc.spec)['every_row_read'], 1)

    def test_a_triangle_needs_one_line_fewer(self):
        points = [(-70, -40), (70, -40), (0, 40)]
        edges = [dict(start=i, end=(i+1) % 3, kind='line') for i in range(3)]
        made, report = outline182.outline(HOLED, 'Sketch_Block', points, edges)
        self.assertTrue(outline182.check(HOLED, made, 'Sketch_Block', points, edges)['ok'])
        self.assertEqual((report['rows_added'], report['rows_removed']), (0, 4))
        # A feature can still be moved into the part. Its rows get serials above the count, not the freed ones.
        pocket, moved = graft172.transplant(made, CIRCLE, 'Pocket_Circle')
        self.assertTrue(graft172.check(made, CIRCLE, pocket, 'Pocket_Circle')['ok'])
        self.assertEqual(moved['new_serials'][0], 88)

    def test_every_junction_as_one_point(self):
        points, edges = outline182.rounded(140, 80, 10)
        tied, _ = outline182.outline(HOLED, 'Sketch_Block', points, edges, CIRCLE)
        made, report = outline182.outline(HOLED, 'Sketch_Block', points, edges, CIRCLE, shared=True)
        self.assertTrue(outline182.check(HOLED, made, 'Sketch_Block', points, edges)['ok'])
        # Eight rows of the plate go, and eight of the twenty that were added for the arcs.
        self.assertEqual((report['junctions_joined'], report['rows_added'], report['rows_removed']), (8, 20, 8))
        (_, before), (doc, after) = sketch_of(tied), sketch_of(made)
        self.assertEqual((len(before.points), len(before.constraints), len(after.points), len(after.constraints)), (20, 8, 12, 0))
        found = outline182.edges_of(after)
        order, ties = outline182.loop(after)
        self.assertEqual(ties, {})
        self.assertTrue(all(found[a][2] == found[b][1] for a, b in zip(order, order[1:]+order[:1])))
        # The list of constraints is empty now, and its field says so the way CATIA writes an empty list.
        solve = doc.links[doc.find('Sketch_Block')]['links']['SolveManager']
        field, = [f for f in doc.objects[solve]['fields'] if f['name'] == 'Constraints']
        self.assertEqual((field['mode'], 'Constraints' in doc.links[solve]['links']), (4, False))
        with self.assertRaises(graft172.Refused) as caught:
            outline182.share(made, 'Sketch_Block')
        self.assertIn('one point already', str(caught.exception))

    def test_what_cannot_be_written_is_refused(self):
        points, edges = outline182.rounded(140, 80, 10)
        for args, why in (((points, edges, None), 'needs a part to take a circle from'),
                          ((points, edges[1:]+edges[:1], CIRCLE), 'has to start with'),
                          ((points, edges[:-1], CIRCLE), 'do not form one ring'),
                          ((points, edges, HOLED), 'no full circle')):
            with self.assertRaises(graft172.Refused) as caught:
                outline182.outline(HOLED, 'Sketch_Block', *args)
            self.assertIn(why, str(caught.exception))


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(outline182.RECORD.read_text(encoding='ascii'))
        arcs = record['arcs_catia_wrote']
        self.assertEqual((arcs['arcs'], arcs['start_at_their_first_angle']), (150, 150))
        self.assertEqual((arcs['without_a_turn'], arcs['as_the_writer_would_write_them']), (106, 98))
        self.assertEqual(arcs['rows_with_exactly_the_fields_written_here'], 41)


if __name__ == '__main__':
    main()
