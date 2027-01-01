"""Read the H-184 Pad via the object, solver and link readers."""
from dataclasses import replace
from importlib.util import find_spec
from math import dist
from pathlib import Path
from struct import pack_into
from unittest import TestCase, skipUnless

from catre import rounded_sketch, rounded_spec
from catre.check_document import read_regions
from catre.construct import Block, frame, vocabulary
from catre.foundation import PREFIX, prefix
from catre.links import references
from catre.product import Identity
from catre.section_profile import indexed_ring
from catre.sections import end_of
from catre.spec_stream import assemble, dictionary, parse
from tools import graft172, solver77
from tools.test_section_solid181 import block


STOCK = Block(36.3, 29., 6.)
UID = Identity(1600000000, 18004)
WORDS = tuple(dict.fromkeys(PREFIX+vocabulary(False)+('Sketch_Block', 'Pad_Block', '2DCircle', 'Circle', 'Center')))


def pad(section):
    """Undimensioned control to exercise the H-182 loop walker, which expects only point ties."""
    base, root = UID.sketch({w: 52+i for i, w in enumerate(WORDS)})
    objects, links = rounded_sketch.rows(STOCK, base, section)
    objects = list(prefix(base, root).values())+objects
    links = references(base, root)[:14]+links
    return assemble(frame(4, b''.join(objects)+b'\xde')+frame(8, b''.join(links))+dictionary(WORDS))


class RoundedSketch(TestCase):
    def test_eight_distinct_joins_and_their_report_order(self):
        plan = block()
        data = pad(plan.section)
        doc = graft172.Doc(data)
        result = solver77.Sketches(data, 0).inspect(15)
        self.assertEqual(result['types'], [34]*8)
        self.assertEqual(len(set(result['children'])), 16)
        roster = doc.links[15]['links']['_FtrList']
        order = [s for s in roster if doc.objects[s]['kind'] in ('2DLine', '2DCircle')]
        self.assertEqual([doc.objects[s]['kind'] for s in order], ['2DLine', '2DCircle']*4)
        for i, s in enumerate(order):
            attrs = {f['name']: f['value'] for f in doc.objects[s]['fields']}
            self.assertEqual(attrs['ReportName'], [i+1])
            if i % 2:
                self.assertEqual(list(attrs), ['_FtrList', 'StartPoint', 'Center', 'DataBloc',
                                               'EndPoint', 'Sense', 'ReportName'])
            pair = doc.links[result['constraints'][i]]['links']['elts']
            self.assertEqual(pair, [doc.links[s]['links']['EndPoint'],
                                    doc.links[order[(i+1) % 8]]['links']['StartPoint']])
        if find_spec('tools.outline182') is not None:
            from tools import outline182
            sketch = outline182.Sketch(doc, 15)
            self.assertEqual(outline182.loop(sketch)[0], order)
            for s, edge in zip(order, indexed_ring(plan.section)['edges'], strict=True):
                if s in sketch.circles:
                    self.assertLess(dist(outline182.middle(sketch.circles[s]), edge['via']), 1e-8)

    @skipUnless(find_spec('tools.outline182'), 'requires the H-182 sketch writer')
    def test_interchange_with_the_h182_sketch_writer(self):
        """Compare two stored outlines. The K14 solid is not part of this control."""
        from tools import outline182

        examples = Path(__file__).resolve().parents[1]/'examples'
        host = (examples/'features/K14_through.CATPart').read_bytes()
        donor = (examples/'native/K5_13.CATPart').read_bytes()
        original = block(radius=2.)
        for change in ({}, {'round1.radius': 2.5}, {'round3.radius': 2.5},
                       {'round1.radius': 2.5, 'bore1.diameter': 3.5}, {'round2.radius': 2.2}):
            with self.subTest(change=change):
                plan = original.edit(change) if change else original
                ring = indexed_ring(plan.section)
                args = 'Sketch_Block', ring['points'], ring['edges']
                made, _ = outline182.outline(host, *args, donor)
                self.assertTrue(outline182.check(host, made, *args)['ok'])
                ref = graft172.Doc(read_regions(made)[outline182.SPEC].payload)
                reference = outline182.Sketch(ref, ref.find('Sketch_Block'))
                expected, _ = outline182.loop(reference)
                doc = graft172.Doc(rounded_spec.compose(STOCK, identity=UID.sketch, plan=plan))
                direct = outline182.Sketch(doc, 15)
                order = [s for s in doc.links[15]['links']['_FtrList']
                         if s in direct.circles or s in direct.lines]
                self.assertEqual(len(order), 8)
                for i, j in zip(expected, order, strict=True):
                    self.assertEqual([f['name'] for f in ref.objects[i]['fields']],
                                     [f['name'] for f in doc.objects[j]['fields']])
                    if i in reference.circles:
                        a, b = reference.circles[i], direct.circles[j]
                        self.assertLess(dist(a['center'], b['center']), 1e-8)
                        self.assertLess(abs(a['radius']-b['radius']), 1e-8)
                        self.assertLess(dist(a['angle'], b['angle']), 1e-8)
                        self.assertLess(dist(outline182.middle(a), outline182.middle(b)), 1e-8)
                    else:
                        a, b = reference.lines[i], direct.lines[j]
                        for k in ('origin', 'direction', 't'):
                            self.assertLess(dist(a[k], b[k]), 1e-8)
                    self.assertEqual(a['sense'], b['sense'])
                    for k in ('start', 'end'):
                        self.assertLess(dist(reference.points[a[k]], direct.points[b[k]]), 1e-8)

    def test_pad_type_relocation_and_distinct_radius_bindings(self):
        plan = block()
        radii = [2.2, 1., 3., 1.5]
        plan = replace(plan, section=tuple(replace(c, radius=r) for c, r in zip(plan.section, radii, strict=True)))
        data = rounded_spec.compose(STOCK, identity=UID.sketch, plan=plan)
        stream = parse(data)
        for row in stream.rows[14:88]:
            slot = stream.kinds.index(row.kind)+1
            header = end_of(data, row.offset+7, row.end, 6)
            self.assertEqual(data[header-1], 129+slot)
            self.assertEqual(data[row.link+8], 129+slot)
        result = solver77.Sketches(data, 0).inspect(15)
        self.assertEqual(result['types'], [34]*8+[44]*4)
        self.assertEqual([d['mm'] for d in result['dimensions']], radii)
        self.assertEqual([d['targets'] for d in result['dimensions']], [[22], [24], [54], [56]])
        # Change only a LENGTH. The actual arc still holds the old radius.
        stale = bytearray(data)
        pack_into('<d', stale, result['dimensions'][0]['span'][0], 2.5)
        with self.assertRaisesRegex(ValueError, 'radius length'):
            solver77.Sketches(stale, 0).inspect(15)

    def test_refuse_wrong_stock_and_duplicate_constraint(self):
        plan = block()
        base, _ = UID.sketch({w: 52+i for i, w in enumerate(WORDS)})
        with self.assertRaisesRegex(ValueError, 'stock'):
            rounded_sketch.rows(Block(38., 29., 6.), base, plan.section)
        with self.assertRaisesRegex(ValueError, 'bindings'):
            rounded_sketch.rows(STOCK, base, plan.section, constraints=[(74, 5123)]*4)
