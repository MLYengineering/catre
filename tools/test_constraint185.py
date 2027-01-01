"""H-185: kinds of sketch constraint, tangency, and a sketch without its dimensions. Shipped parts stand in."""
import json
import math
from pathlib import Path
from unittest import TestCase, main

from catre.check_document import read_regions
from tools import graft172, outline182, remove183, sketch178

ROOT = Path(__file__).resolve().parents[1]
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
CIRCLE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
RECT = (ROOT/'examples/native/K5_7.CATPart').read_bytes()
RECORD = ROOT/'state/h185.json'
spec_of = lambda raw: read_regions(raw)[16].payload


def sketch_of(raw, name):
    doc = graft172.Doc(spec_of(raw))
    return doc, sketch178.Sketch(doc, doc.find(name))


def kinds(raw, name):
    doc, sketch = sketch_of(raw, name)
    return sorted(outline182.kind_of(doc, c) for c in sketch.constraints)


def slot(cx, cy, length, r):
    points = [(cx-length/2, cy-r), (cx+length/2, cy-r), (cx+length/2, cy+r), (cx-length/2, cy+r)]
    return points, [dict(start=0, end=1, kind='line'), dict(start=1, end=2, kind='arc', via=(cx+length/2+r, cy)),
                    dict(start=2, end=3, kind='line'), dict(start=3, end=0, kind='arc', via=(cx-length/2-r, cy))]


class KindTests(TestCase):
    def test_one_byte_says_the_kind(self):
        self.assertEqual(kinds(HOLED, 'Sketch_Block'), ['coincidence']*4)
        self.assertEqual(kinds(CIRCLE, 'Sketch_Circle'), ['radius'])
        self.assertEqual(kinds(RECT, 'Sketch_Rect'), ['equidistance from a point', 'equidistance from a point', 'horizontal',
                                                     'horizontal', 'length', 'length', 'vertical', 'vertical'])
        # The descriptions of two kinds differ in that byte and in no other.
        doc, sketch = sketch_of(RECT, 'Sketch_Rect')
        by = {}
        for c in sketch.constraints:
            a, b = doc.links[c]['spans']['ftype']
            by[outline182.kind_of(doc, c)] = doc.spec[a:b]
        x, y = by['horizontal'], by['length']
        self.assertEqual((len(x), [i for i in range(52) if x[i] != y[i]]), (52, [outline182.KIND_AT]))


class TangencyTests(TestCase):
    def test_round_corners_get_their_tangencies(self):
        points, edges = outline182.rounded(140, 80, 10)
        made, report = outline182.outline(HOLED, 'Sketch_Block', points, edges, CIRCLE, tangent_too=True)
        self.assertTrue(outline182.check(HOLED, made, 'Sketch_Block', points, edges)['ok'])
        self.assertEqual(report['tangencies_added'], 8)
        doc, sketch = sketch_of(made, 'Sketch_Block')
        found = outline182.tangencies(sketch)
        self.assertEqual(len(found), 8)
        self.assertEqual({tuple(doc.objects[s]['kind'] for s in pair) for pair in found.values()}, {('2DCircle', '2DLine')})
        order, _ = outline182.loop(sketch)
        beside = {frozenset(pair) for pair in zip(order, order[1:]+order[:1])}
        self.assertTrue(all(frozenset(pair) in beside for pair in found.values()))
        self.assertEqual(kinds(made, 'Sketch_Block'), ['coincidence']*8+['tangency']*8)
        with self.assertRaises(graft172.Refused) as caught:
            outline182.tangent(made, 'Sketch_Block')
        self.assertIn('without a tangency', str(caught.exception))
        # With one point for each junction the ties go and the tangencies stay.
        shared, _ = outline182.share(made, 'Sketch_Block')
        self.assertEqual(kinds(shared, 'Sketch_Block'), ['tangency']*8)
        self.assertTrue(outline182.check(HOLED, shared, 'Sketch_Block', points, edges)['ok'])

    def test_a_corner_that_is_not_smooth_gets_none(self):
        # An arc that bulges out of a side meets the lines at an angle.
        points = [(-70, -40), (70, -40), (70, -10), (70, 10), (70, 40), (-70, 40)]
        edges = [dict(start=i, end=(i+1) % 6, kind='line') for i in range(6)]
        edges[2] = dict(start=2, end=3, kind='arc', via=(75, 0))
        made, _ = outline182.outline(HOLED, 'Sketch_Block', points, edges, CIRCLE)
        _, sketch = sketch_of(made, 'Sketch_Block')
        self.assertEqual(outline182.smooth(sketch, outline182.loop(sketch)[0]), [])
        with self.assertRaises(graft172.Refused):
            outline182.tangent(made, 'Sketch_Block')


class StripTests(TestCase):
    def test_a_sketch_without_its_dimensions(self):
        made, report = outline182.strip(RECT, 'Sketch_Rect')
        self.assertEqual((report['constraints_removed'], report['rows_removed']), (8, 10))
        self.assertEqual(report['kinds'], {'length': 2, 'equidistance from a point': 2, 'vertical': 2, 'horizontal': 2})
        doc, sketch = sketch_of(made, 'Sketch_Rect')
        order, ties = outline182.loop(sketch)
        self.assertEqual((len(order), ties, len(sketch.constraints)), (4, {}, 0))
        self.assertEqual(remove183.measure(doc.spec)['links_to_a_missing_row'], 0)
        with self.assertRaises(graft172.Refused) as caught:
            outline182.strip(HOLED, 'Sketch_Block')
        self.assertIn('nothing but ties', str(caught.exception))

    def test_a_pocket_moved_in_takes_any_outline(self):
        moved, _ = graft172.transplant(HOLED, RECT, 'Pocket_Rect')
        free, _ = outline182.strip(moved, 'Sketch_Rect')
        hexagon = ([(30+12*math.cos(i*math.pi/3), -15+12*math.sin(i*math.pi/3)) for i in range(6)],
                   [dict(start=i, end=(i+1) % 6, kind='line') for i in range(6)])
        triangle = ([(20, -25), (45, -25), (30, -5)], [dict(start=i, end=(i+1) % 3, kind='line') for i in range(3)])
        for label, (points, edges), smooth, rows in (('slot', slot(30, -15, 30, 8), 4, (6, 4)), ('hexagon', hexagon, 0, (4, 0)),
                                                     ('triangle', triangle, 0, (0, 2))):
            made, report = outline182.outline(free, 'Sketch_Rect', points, edges, CIRCLE, tangent_too=bool(smooth))
            self.assertTrue(outline182.check(free, made, 'Sketch_Rect', points, edges)['ok'], label)
            self.assertEqual((report['rows_added'], report['rows_removed'], report['tangencies_added']), (*rows, smooth), label)
            doc, sketch = sketch_of(made, 'Sketch_Rect')
            self.assertEqual(outline182.loop(sketch)[1], {}, label)        # every junction is one point
            self.assertEqual(graft172.rows172.measure(doc.spec)['every_row_read'], 1, label)
            # The list of constraints was empty. With its first entries its field is that of a filled list again.
            solve = doc.links[doc.find('Sketch_Rect')]['links']['SolveManager']
            field, = [f for f in doc.objects[solve]['fields'] if f['name'] == 'Constraints']
            self.assertEqual((field['mode'], 'Constraints' in doc.links[solve]['links']), (None, True) if smooth else (4, False), label)
            self.assertTrue(doc.objects[doc.find('Pocket_Rect')]['flag'] & graft172.STALE, label)


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(RECORD.read_text(encoding='ascii'))
        kind = record['kind']
        self.assertEqual((kind['constraints'], kind['with_a_description_of_52_bytes'], kind['the_other_51_bytes_are_the_same']),
                         (9292, 8945, [8945, 8945]))
        self.assertEqual(record['by_kind']['tangency']['constraints'], 102)
        self.assertEqual(record['tangency']['rows_with_exactly_the_fields_written_here'], 23)
        self.assertEqual(record['the_number_in_front_of_a_field']['start_point_of_a_line_in_the_session_parts'], {'1091': 3892})


if __name__ == '__main__':
    main()
