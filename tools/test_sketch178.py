"""H-178: the geometry of a sketch, read and written. Shipped parts stand in for native ones."""
import json
from pathlib import Path
from struct import pack_into
from unittest import TestCase, main

from catre import universal
from catre.check_document import read_regions
from tools import graft172, sketch178

ROOT = Path(__file__).resolve().parents[1]
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
POCKET = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
RECT = (ROOT/'examples/native/K5_7.CATPart').read_bytes()
spec_of = lambda raw: read_regions(raw)[16].payload


class ReadTests(TestCase):
    def test_three_codes_are_three_numbers(self):
        self.assertEqual([sketch178.encode(x).hex() for x in (1.0, 0.0, -1.0)], ['e7', 'e8', 'e9'])
        long = sketch178.encode(2.5)
        self.assertEqual((len(long), sketch178.number(long, 0)), (9, 2.5))
        doc = graft172.Doc(spec_of(HOLED))
        sketch = sketch178.Sketch(doc, doc.find('Sketch_Block'))
        first = next(iter(sketch.lines.values()))
        # A point of the line, a direction of length one, and two distances along it.
        self.assertEqual((first['origin'], first['direction'], first['t']), ((-70.0, 0.0), (0.0, -1.0), (-40.0, 40.0)))
        self.assertEqual(sorted(set(sketch.points.values())), [(-70.0, -40.0), (-70.0, 40.0), (70.0, -40.0), (70.0, 40.0)])

    def test_every_line_of_the_shipped_parts_gives_its_end_points(self):
        for family, relative in universal.TEMPLATES.items():
            found = sketch178.measure(spec_of((ROOT/relative).read_bytes()))
            self.assertEqual(found['lines that give their end points'], found['lines with both end points'], family)
            self.assertEqual(found['lines of unit direction'], found['lines with both end points'], family)
            self.assertGreaterEqual(found['lines'], 4, family)

    def test_a_point_moved_alone_is_seen(self):
        doc = graft172.Doc(spec_of(HOLED))
        sketch = sketch178.Sketch(doc, doc.find('Sketch_Block'))
        point = next(iter(sketch.points))
        spec = bytearray(doc.spec)
        at = sketch.places[point][0]
        self.assertEqual(spec[at], sketch178.LONG)
        pack_into('<d', spec, at+1, -71.0)
        before, after = sketch178.measure(doc.spec), sketch178.measure(bytes(spec))
        self.assertEqual(before['lines that give their end points']-after['lines that give their end points'], 1)


class WriteTests(TestCase):
    def test_a_plate_takes_two_scales(self):
        made, report = sketch178.resize(HOLED, 'Sketch_Block', scale=(1.5, 0.75))
        found = sketch178.check(HOLED, made, 'Sketch_Block', scale=(1.5, 0.75))
        self.assertTrue(found['ok'], found)
        doc = graft172.Doc(spec_of(made))
        sketch = sketch178.Sketch(doc, doc.find('Sketch_Block'))
        self.assertEqual(sorted(set(sketch.points.values())), [(-105.0, -30.0), (-105.0, 30.0), (105.0, -30.0), (105.0, 30.0)])
        self.assertTrue(doc.objects[doc.find('Pad_Block')]['flag'] & graft172.STALE)
        self.assertEqual((report['lines'], report['rows_written']), (4, 12))
        a, b = read_regions(HOLED), read_regions(made)
        self.assertEqual([i for i in a if a[i].kind == 2 and a[i].payload != b[i].payload], [12, 16])

    def test_a_pocket_moved_into_a_part_and_then_across_it(self):
        first, _ = graft172.transplant(HOLED, POCKET, 'Pocket_Circle')
        made, report = sketch178.resize(first, 'Sketch_Circle', shift=(40.0, 20.0))
        self.assertTrue(sketch178.check(first, made, 'Sketch_Circle', shift=(40.0, 20.0))['ok'])
        doc = graft172.Doc(spec_of(made))
        circle, = sketch178.Sketch(doc, doc.find('Sketch_Circle')).circles.values()
        self.assertEqual((circle['center'], circle['radius']), ((40.0, 20.0), 15.0))
        # Two zeros of one byte became two numbers of nine: the part grew by sixteen bytes.
        self.assertEqual(len(spec_of(made))-len(spec_of(first)), 16)
        self.assertEqual(graft172.rows172.measure(spec_of(made))['every_row_read'], 1)

    def test_what_could_contradict_the_sketch_is_refused(self):
        for raw, name, kw, why in ((POCKET, 'Sketch_Circle', dict(scale=(2.0, 1.0)), 'circle'),
                                   (RECT, 'Sketch_Rect', dict(scale=(2.0, 2.0)), 'dimension'),
                                   (HOLED, 'Sketch_Block', dict(scale=(0.0, 1.0)), 'positive')):
            with self.assertRaises(graft172.Refused) as caught:
                sketch178.resize(raw, name, **kw)
            self.assertIn(why, str(caught.exception))


class PolygonTests(TestCase):
    SHAPES = {'five': [(-70, -40), (70, -40), (90, 0), (70, 40), (-70, 40)],
              'an L of six': [(-70, -40), (70, -40), (70, 0), (0, 0), (0, 40), (-70, 40)],
              'eight': [(-70, -20), (-50, -40), (50, -40), (70, -20), (70, 20), (50, 40), (-50, 40), (-70, 20)]}

    def test_a_rectangle_becomes_other_shapes(self):
        for label, corners in self.SHAPES.items():
            made, report = sketch178.polygon(HOLED, 'Sketch_Block', corners)
            found = sketch178.check_polygon(HOLED, made, 'Sketch_Block', corners)
            self.assertTrue(found['ok'], (label, found))
            self.assertEqual((len(found['checks']), report['rows_added']), (10, 4*(len(corners)-4)), label)
            doc = graft172.Doc(spec_of(made))
            sketch = sketch178.Sketch(doc, doc.find('Sketch_Block'))
            order, ties = sketch178.ring(sketch)
            self.assertEqual([sketch.points[sketch.lines[s]['start']] for s in order], [(float(x), float(y)) for x, y in corners])
            self.assertEqual((len(sketch.points), len(sketch.constraints), len(ties)), (2*len(corners),)+(len(corners), 2*len(corners)))
            self.assertEqual(graft172.rows172.measure(spec_of(made))['every_row_read'], 1)
            self.assertTrue(doc.objects[doc.find('Pad_Block')]['flag'] & graft172.STALE)

    def test_the_same_corners_leave_the_numbers_as_they_were(self):
        corners = [(-70, -40), (70, -40), (70, 40), (-70, 40)]
        made, report = sketch178.polygon(HOLED, 'Sketch_Block', corners)
        a, b = graft172.Doc(spec_of(HOLED)), graft172.Doc(spec_of(made))
        for s in a.below(a.find('Sketch_Block')):
            self.assertEqual(sketch178.bloc(a, s)[0], sketch178.bloc(b, s)[0])
        self.assertEqual((report['rows_added'], len(spec_of(made))), (0, len(spec_of(HOLED))))

    def test_another_shape_than_asked_for_is_seen(self):
        made, _ = sketch178.polygon(HOLED, 'Sketch_Block', self.SHAPES['five'])
        other = list(self.SHAPES['five'])
        other[2] = (95, 0)
        found = sketch178.check_polygon(HOLED, made, 'Sketch_Block', other)
        self.assertEqual([k for k, v in found['checks'].items() if not v], ['one_closed_ring_through_the_corners_in_order'])

    def test_one_part_from_all_of_it(self):
        # An L with its hole, a round pocket moved in and across, and a rectangular pocket behind it.
        corners = self.SHAPES['an L of six']
        shaped, _ = sketch178.polygon(HOLED, 'Sketch_Block', corners)
        first, _ = graft172.transplant(shaped, POCKET, 'Pocket_Circle')
        self.assertTrue(graft172.check(shaped, POCKET, first, 'Pocket_Circle')['ok'])
        moved, _ = sketch178.resize(first, 'Sketch_Circle', shift=(35.0, -20.0))
        self.assertTrue(sketch178.check(first, moved, 'Sketch_Circle', shift=(35.0, -20.0))['ok'])
        made, _ = graft172.transplant(moved, RECT, 'Pocket_Rect')
        self.assertTrue(graft172.check(moved, RECT, made, 'Pocket_Rect')['ok'])
        doc = graft172.Doc(spec_of(made))
        self.assertEqual([n for n, _ in graft172.features(doc.spec)],
                         ['Sketch_Block', 'Pad_Block', 'Bore_Through', 'Pocket_Circle', 'Sketch_Circle', 'Pocket_Rect', 'Sketch_Rect'])
        self.assertEqual({doc.called(k): [doc.called(x) for x in v] for k, v in graft172.takers(doc).items()},
                         {'Pad_Block': ['Bore_Through'], 'Bore_Through': ['Pocket_Circle'], 'Pocket_Circle': ['Pocket_Rect']})
        sketch = sketch178.Sketch(doc, doc.find('Sketch_Block'))
        self.assertEqual(len(sketch178.ring(sketch)[0]), 6)
        circle, = sketch178.Sketch(doc, doc.find('Sketch_Circle')).circles.values()
        self.assertEqual(circle['center'], (35.0, -20.0))
        self.assertEqual((len(doc.objects), graft172.rows172.measure(doc.spec)['every_row_read']), (162, 1))

    def test_what_is_no_plain_ring_is_refused(self):
        for raw, name, corners, why in ((POCKET, 'Sketch_Circle', self.SHAPES['five'], 'more than lines'),
                                        (RECT, 'Sketch_Rect', self.SHAPES['five'], 'does not tie two points'),
                                        (HOLED, 'Sketch_Block', self.SHAPES['five'][:3], 'fewer corners'),
                                        (HOLED, 'Sketch_Block', [(0, 0), (1, 0), (1, 0), (0, 1), (0, 2)], 'no length')):
            with self.assertRaises(graft172.Refused) as caught:
                sketch178.polygon(raw, name, corners)
            self.assertIn(why, str(caught.exception))


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(sketch178.RECORD.read_text(encoding='ascii'))
        lines = record['reading']['lines']
        self.assertEqual((lines['with_both_end_points'], lines['give_their_end_points']), (5214, 5214))
        self.assertEqual(record['reading']['arcs'], dict(with_both_end_points=150, give_their_end_points=149))
        self.assertEqual(record['codes'], {'e7': 1.0, 'e8': 0.0, 'e9': -1.0})
        p = record['parameters']
        self.assertEqual((p['written_with_e8'], p['listed_by_catia_as_0'], p['written_with_e7'], p['listed_by_catia_as_1']),
                         (514, 514, 356, 356))
        edges = record['new_edges']
        self.assertEqual((edges['rings_of_catia_written_anew']['lines'], edges['rings_of_catia_written_anew']['lines_with_the_same_numbers']), (32, 32))
        self.assertEqual(record['writing']['lines_as_the_writer_would_write_them']['native'], [3872, 3872])
        native = record['writing']['against_sketches_catia_wrote']
        self.assertEqual({k: (v['elements'], v['same_numbers'], v['same_bytes']) for k, v in native.items()},
                         {'the plate at twice its size': (13, 13, 13), 'the plate at 1.4 by 1.33': (13, 13, 13),
                          'the plate unchanged': (13, 13, 13)})


if __name__ == '__main__':
    main()
