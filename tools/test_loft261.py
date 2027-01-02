"""H-261: a loft in a body. The rows are made here with the fields that public parts have.

    python3 -m unittest tools.test_loft261
"""
import unittest

from catre import studio
from tools import body224, loft261, test_wire224


class Loft(unittest.TestCase):
    setUp, add, point, line, home = test_wire224.Wires.setUp, test_wire224.Wires.add, test_wire224.Wires.point, test_wire224.Wires.line, test_wire224.Wires.home

    def loft(self, *curves, values=None, **links):
        rows = [self.add('GSMLoftSection', SectionCurve=c, SectionPoint=self.point(1, 0, 0)) for c in curves]
        return self.add('GSMLoft', dict(dict(BooleanOperation=2, Activity2=1, SectionCoupling=3), **(values or {})), Sections=rows, ShapeFeatureIn=self.doc.find('Pad.1'), ShapeFeatureOut=self.add('Solid'), **links)

    def test_two_sketches(self):
        one, two = self.home('Pad.1'), self.home('B')
        op, = loft261.read(self.doc, self.loft(one, two), 'L')
        self.assertEqual((op['kind'], op['name'], len(op['sections'])), ('loft', 'L', 2))
        self.assertEqual([len(s['profile']['points']) for s in op['sections']], [4, 4])
        self.assertEqual(loft261.read(self.doc, self.loft(one, two, values=dict(BooleanOperation=3)), 'L')[0]['kind'], 'removedloft')

    def test_the_order_of_the_sections_stays(self):
        one, two = self.home('Pad.1'), self.home('B')
        there, back = (loft261.read(self.doc, self.loft(*q), 'L')[0]['sections'] for q in ((one, two), (two, one)))
        self.assertEqual(there, back[::-1])

    def test_what_is_not_read_says_so(self):
        one, two = self.home('Pad.1'), self.home('B')
        for why, s in (('guide curves', self.loft(one, two, Guides=[self.line((0, 0, 0), (0, 0, 9))])), ('more than two', self.loft(one, two, one)),
                       ('in a way that is not read', self.loft(one, two, values=dict(BooleanOperation=7)))):
            with self.assertRaisesRegex(studio.Refused, why):
                loft261.read(self.doc, s, 'L')

    def test_then_it_is_taken_as_it_is_stored(self):
        one, two = self.home('Pad.1'), self.home('B')
        held = dict(shells=[[]], area=1., width=0., free=0)
        self.doc.solid = lambda s: held
        guided = self.loft(one, two, Guides=[self.line((0, 0, 0), (0, 0, 9))])
        self.assertEqual(loft261.read(self.doc, guided, 'L'), [dict(kind='close', name='L', skin=held)])
        self.assertEqual(loft261.read(self.doc, self.loft(one, two, one, values=dict(BooleanOperation=3)), 'L'), [dict(kind='close', name='L', skin=held, remove=True)])
        self.assertEqual(loft261.read(self.doc, self.loft(one, two), 'L')[0]['kind'], 'loft')          # the rows go first

    def test_off_and_what_it_stands_between(self):
        one, two = self.home('Pad.1'), self.home('B')
        on, off = self.loft(one, two), self.loft(one, two, values=dict(Activity2=0))
        self.assertEqual((body224.off(self.doc, on), body224.off(self.doc, off)), (False, True))
        self.assertEqual(loft261.takes(self.doc, on), self.doc.find('Pad.1'))
        self.assertEqual(self.doc.objects[loft261.gives(self.doc, on)]['kind'], 'Solid')
        surface = self.add('GSMLoft', dict(Activity2=1), Sections=[])
        self.assertEqual((loft261.is_one(self.doc, on), loft261.is_one(self.doc, surface)), (True, False))


if __name__ == '__main__':
    unittest.main()
