"""H-186: horizontal, vertical and dimensions written into a sketch. Shipped parts stand in for native ones."""
import json
from pathlib import Path
from unittest import TestCase, main

from catre.check_document import read_regions
from tools import constrain186, editor156, graft172, k24, outline182, sketch178

ROOT = Path(__file__).resolve().parents[1]
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
CIRCLE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
RECT = (ROOT/'examples/native/K5_7.CATPart').read_bytes()
PLACED = (ROOT/'examples/features/K20_positioned.CATPart').read_bytes()
spec_of = lambda raw: read_regions(raw)[16].payload


def sketch_of(raw, name):
    doc = graft172.Doc(spec_of(raw))
    return doc, sketch178.Sketch(doc, doc.find(name))


def kinds(raw, name):
    doc, sketch = sketch_of(raw, name)
    return sorted(outline182.kind_of(doc, c) for c in sketch.constraints)


def slot_pocket():
    """The plate with the pocket of another part, stripped and given a slot about (30, -15)."""
    moved, _ = graft172.transplant(HOLED, RECT, 'Pocket_Rect')
    free, _ = outline182.strip(moved, 'Sketch_Rect')
    points = [(15, -23), (45, -23), (45, -7), (15, -7)]
    edges = [dict(start=0, end=1, kind='line'), dict(start=1, end=2, kind='arc', via=(53, -15)),
             dict(start=2, end=3, kind='line'), dict(start=3, end=0, kind='arc', via=(7, -15))]
    made, _ = outline182.outline(free, 'Sketch_Rect', points, edges, CIRCLE, tangent_too=True)
    return made


class MeasureTests(TestCase):
    def test_a_dimension_stores_what_its_geometry_measures(self):
        found = constrain186.measure(spec_of(RECT))
        self.assertEqual((found['constraints'], found['blocs name what elts name'], found['dimensions']), (16, 16, 4))
        self.assertEqual((found['length measured'], found['length is what the geometry measures']), (4, 4))
        found = constrain186.measure(spec_of(PLACED))
        self.assertEqual((found['distance measured'], found['distance is what the geometry measures']), (2, 2))
        self.assertEqual((found['radius measured'], found['radius is what the geometry measures']), (1, 1))


class AddTests(TestCase):
    def test_one_of_each_kind_on_a_plate(self):
        doc, sketch = sketch_of(HOLED, 'Sketch_Block')
        lines, point = sorted(sketch.lines), sorted(sketch.points)[0]
        flat = [s for s in lines if abs(sketch.lines[s]['direction'][1]) < 1e-9][0]
        upright = [s for s in lines if abs(sketch.lines[s]['direction'][0]) < 1e-9][0]
        for kind, elements, donor, value, rows in (('horizontal', [flat], RECT, None, 1), ('vertical', [upright], RECT, None, 1),
                                                   ('length', [flat], RECT, 140.0, 2), ('distance', [point, 'V'], PLACED, 70.0, 2),
                                                   ('distance', [point, 'H'], PLACED, 40.0, 2)):
            made, report = constrain186.add(HOLED, 'Sketch_Block', kind, elements, donor)
            found = constrain186.check(HOLED, made, 'Sketch_Block', kind, elements, report['constraint'])
            self.assertTrue(found['ok'], (kind, found))
            self.assertEqual((report['value'], report['rows_added'], len(found['checks'])), (value, rows, 11), kind)
            self.assertEqual(graft172.rows172.measure(spec_of(made))['every_row_read'], 1, kind)
            self.assertEqual(kinds(made, 'Sketch_Block'), sorted(['coincidence']*4+[kind]), kind)

    def test_what_does_not_fit_is_refused(self):
        doc, sketch = sketch_of(HOLED, 'Sketch_Block')
        lines = sorted(sketch.lines)
        flat = [s for s in lines if abs(sketch.lines[s]['direction'][1]) < 1e-9][0]
        once, _ = constrain186.add(HOLED, 'Sketch_Block', 'horizontal', [flat], RECT)
        for raw, kind, elements, donor, why in ((HOLED, 'vertical', [flat], RECT, 'is not vertical'),
                                                (once, 'horizontal', [flat], RECT, 'holds this constraint already'),
                                                (HOLED, 'length', [flat], None, 'no part at hand'),
                                                (HOLED, 'radius', [flat], CIRCLE, 'not measured'),
                                                (HOLED, 'angle', [flat], RECT, 'is not written')):
            with self.assertRaises(graft172.Refused) as caught:
                constrain186.add(raw, 'Sketch_Block', kind, elements, donor)
            self.assertIn(why, str(caught.exception))

    def test_another_kind_than_asked_for_is_seen(self):
        doc, sketch = sketch_of(HOLED, 'Sketch_Block')
        flat = [s for s in sorted(sketch.lines) if abs(sketch.lines[s]['direction'][1]) < 1e-9][0]
        made, report = constrain186.add(HOLED, 'Sketch_Block', 'horizontal', [flat], RECT)
        regions = read_regions(made)
        after = graft172.Doc(regions[16].payload)
        spec = bytearray(after.spec)
        spec[outline182.kind_at(after, report['constraint'])] = 0x32          # vertical
        wrong = k24.assemble(regions, {16: bytes(spec)})
        found = constrain186.check(HOLED, wrong, 'Sketch_Block', 'horizontal', [flat], report['constraint'])
        self.assertEqual([name for name, ok in found['checks'].items() if not ok], ['it_is_of_the_kind_asked_for'])

    def test_every_line_that_lies_flat_or_upright(self):
        made, report = constrain186.align(HOLED, 'Sketch_Block', RECT)
        self.assertEqual((report['horizontal'], report['vertical']), (2, 2))
        self.assertEqual(kinds(made, 'Sketch_Block'), ['coincidence']*4+['horizontal']*2+['vertical']*2)
        with self.assertRaises(graft172.Refused):
            constrain186.align(made, 'Sketch_Block', RECT)


class DrivenTests(TestCase):
    def test_a_slot_pocket_driven_by_four_dimensions(self):
        part, _ = constrain186.align(slot_pocket(), 'Sketch_Rect', RECT)
        doc, sketch = sketch_of(part, 'Sketch_Rect')
        order, _ = outline182.loop(sketch, only_ties=False)
        arc = next(s for s in order if s in sketch.circles)
        line = next(s for s in order if s in sketch.lines)
        centre = sketch.circles[arc]['point']
        added = {}
        for kind, elements, donor in (('radius', [arc], CIRCLE), ('length', [line], RECT),
                                      ('distance', [centre, 'V'], PLACED), ('distance', [centre, 'H'], PLACED)):
            step, report = constrain186.add(part, 'Sketch_Rect', kind, elements, donor)
            self.assertTrue(constrain186.check(part, step, 'Sketch_Rect', kind, elements, report['constraint'])['ok'], kind)
            added[kind, elements[-1]], part = report, step
        self.assertEqual(kinds(part, 'Sketch_Rect'), ['distance']*2+['horizontal']*2+['length', 'radius']+['tangency']*4)
        self.assertEqual([added[k]['value'] for k in (('radius', arc), ('length', line), ('distance', 'V'), ('distance', 'H'))],
                         [8.0, 30.0, 45.0, 15.0])
        # The editor of dimensions lists them under the names CATIA would show.
        listed = {p['name'].split('\\', 3)[-1]: p['value'] for p in editor156.parameters(part) if 'Sketch_Rect' in (p['name'] or '')}
        self.assertEqual(sorted(listed.values()), [8.0, 15.0, 30.0, 45.0])
        self.assertEqual(sorted(name.rsplit('\\', 1)[-1] for name in listed), ['Length', 'Offset', 'Offset', 'Radius'])
        found = constrain186.measure(spec_of(part))
        self.assertEqual(found['radius measured'], found['radius is what the geometry measures'])

        # Another radius: the value changes, the geometry waits for CATIA, as in a save without Update.
        radius = added['radius', arc]['constraint']
        driven, report = constrain186.drive(part, 'Sketch_Rect', radius, 9.5)
        self.assertEqual((report['was'], report['now']), (8.0, 9.5))
        doc, sketch = sketch_of(driven, 'Sketch_Rect')
        self.assertEqual(doc.objects[report['parameter']]['value'], 9.5)
        self.assertEqual(sketch.circles[arc]['radius'], 8.0)
        now = constrain186.measure(spec_of(driven))
        self.assertEqual(now['radius measured']-now['radius is what the geometry measures'], 1)
        self.assertEqual(graft172.rows172.measure(doc.spec)['every_row_read'], 1)


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(constrain186.RECORD.read_text(encoding='ascii'))
        found = record['measured']
        self.assertEqual((found['constraints'], found['blocs_name_what_elts_name']), (8786, 8786))
        self.assertEqual((found['father_is_the_sketch'], found['father_is_an_element_it_names']), (7440, 1346))
        self.assertEqual({k: (v['agree'], v['of']) for k, v in found['value_is_what_the_geometry_measures'].items()},
                         {'length': (823, 824), 'radius': (495, 508), 'distance': (406, 409)})


if __name__ == '__main__':
    main()
