"""H-224: what a domain of a MultiPad takes out of lines that cross or branch. Each area is worked out by hand."""
from math import pi
import unittest

from catre import studio
from tools import forms224, native212, regions224, sketch197
from tools.forms224 import regions
from tools.test_forms224 import curve, line
from tools.test_native212 import BLOCK, plan

HOME = 1


def sketch(*elements):
    """A sketch whose elements have their serial as report number too."""
    return sketch197.Part.made([(r := e(HOME))._replace(fields=dict(r.fields, ReportName=[0, r.serial])) for e in elements])


def box(x, y, w, h, first):
    q = [(x, y), (x+w, y), (x+w, y+h), (x, y+h)]
    return [line(first+i, a, b) for i, (a, b) in enumerate(zip(q, q[1:]+q[:1]))]


def area(outline):
    return sketch197.area(studio.traced(outline, 400))


class Regions(unittest.TestCase):
    def one(self, elements, picked, want, places=3):
        part = sketch(*elements)
        found, mine, self.entire = regions224.bounded(part, HOME, picked)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(area(found[0]), want, places)
        return part, found[0], mine

    def refused(self, elements, picked, why='does not pick one outline'):
        with self.assertRaisesRegex(native212.Refused, why):
            regions224.bounded(sketch(*elements), HOME, picked)

    def test_lines_that_cross(self):
        grid = [line(10, (-50, 0), (50, 0)), line(11, (50, 20), (-50, 20)), line(12, (0, -50), (0, 50)), line(13, (30, 50), (30, -50))]
        _, found, _ = self.one(grid, {10, 11, 12, 13}, 600)
        self.assertEqual(sorted(map(tuple, found['points'])), [(0, 0), (0, 20), (30, 0), (30, 20)])
        self.assertEqual((found['edges'], self.entire), ([['line']]*4, False))     # pieces, which no record shows
        self.refused(grid[:3], {10, 11, 12})
        # Another line through the cell: which part is meant is not said by the three that have a piece of both.
        part, _, mine = self.one([*grid, line(14, (-50, 10), (50, 10))], {10, 11, 12, 13}, 600)
        self.refused([*grid, line(14, (-50, 10), (50, 10))], {10, 11, 12, 13, 14})
        self.assertEqual(regions224.others(part, HOME, mine, found, lambda e: studio._drawn(type('D', (), dict(curves=part)), e, 'N')), ([], True))

    def test_a_line_that_branches_off(self):
        left = [*box(0, 0, 40, 20, 10), line(14, (15, 0), (15, 20))]
        for picked, want in (({13, 14, 10, 12}, 300), ({11, 14, 10, 12}, 500), ({10, 11, 12, 13}, 800)):
            part, found, mine = self.one(left, picked, want)
            self.assertEqual(len(found['points']), 4)
            self.assertEqual(regions224.others(part, HOME, mine, found, None), ([], 14 not in picked))

    def test_arcs(self):
        disc = [curve(10, 'circle', 0, 0, 0, 10, 0, 2*pi, 1), line(11, (-20, 0), (20, 0))]
        self.refused(disc, {10, 11})                # the upper half or the lower one
        cut = [curve(10, 'circle', 0, 0, .3, 10, 0, 2*pi, 1), line(11, (-20, 6), (20, 6)), line(12, (-20, -6), (20, -6))]
        _, found, _ = self.one(cut, {10, 11, 12}, 2*(6*8+100*.6435011087932844), 2)
        self.assertEqual([e[0] for e in found['edges']].count('arc'), 2)
        # A rounded corner, where an arc leaves along the line: as it would for a Pad.
        slot = [line(10, (0, 0), (30, 0)), curve(11, 'circle', 30, 5, 0, 5, -pi/2, pi/2, 1), line(12, (30, 10), (0, 10)), curve(13, 'circle', 0, 5, 0, 5, pi/2, 3*pi/2, 1)]
        self.one(slot, {10, 11, 12, 13}, 300+25*pi, 2)
        self.assertTrue(self.entire)
        self.one([*slot, line(14, (30, -5), (30, 15))], {10, 14, 12, 13}, 300+12.5*pi, 2)
        self.one([*slot, line(14, (30, -5), (30, 15))], {11, 14}, 12.5*pi, 2)
        lens = [curve(10, 'circle', 0, 0, 0, 10, 0, 2*pi, 1), curve(11, 'circle', 10, 0, 0, 10, 0, 0, 1)]
        self.refused(lens, {10, 11})

    def test_outlines_in_outlines_and_beside_each_other(self):
        sketched = [*box(0, 0, 40, 40, 10), *box(10, 10, 5, 5, 20), *box(60, 0, 10, 10, 30), *box(30, 30, 20, 20, 50)]
        part = sketch(*sketched)
        found, mine, _ = regions224.bounded(part, HOME, {*range(10, 14), *range(20, 24), *range(30, 34)})
        self.assertEqual([(area(a), [area(r) for r in b]) for a, b in regions(found)], [(1600, [25]), (100, [])])
        big, mine, _ = regions224.bounded(part, HOME, set(range(10, 14)))
        drawn = lambda e: studio._drawn(type('D', (), dict(curves=part)), e, 'N')
        inner, runs = regions224.others(part, HOME, mine, big[0], drawn)
        self.assertEqual(([area(r) for r in inner], runs), ([25], True))    # the last one reaches out of it
        part = sketch(*sketched[:12])
        self.assertEqual(regions224.others(part, HOME, mine, big[0], drawn)[1], False)

    def test_what_is_not_there_or_not_cut(self):
        self.refused(box(0, 0, 9, 9, 10), {10, 11, 12, 99}, 'does not hold once')
        self.refused([*box(0, 0, 9, 9, 10), line(20, (20, 0), (30, 0))], {10, 11, 12, 13, 20})
        self.refused(box(0, 0, 9, 9, 10)[:3], {10, 11, 12})
        oval = [curve(10, 'ellipse', 0, 0, 0, 10, 5, 0, 2*pi, 1), line(11, (-20, 0), (20, 0))]
        self.refused(oval, {10, 11}, 'a spline or an ellipse that another curve runs into')
        self.one([curve(10, 'ellipse', 0, 0, 0, 10, 5, 0, pi, 1), line(11, (-10, 0), (10, 0))], {10, 11}, 25*pi, 2)
        self.one([curve(10, 'ellipse', 0, 0, .2, 10, 5, 0, 2*pi, 1)], {10}, 50*pi, 2)

    def test_a_line_drawn_twice(self):
        twice = [*box(0, 0, 40, 20, 10), line(20, (40, 0), (0, 0))]
        self.one(twice, {10, 11, 12, 13}, 800)
        self.one(twice, {20, 11, 12, 13}, 800)
        self.one(twice, {10, 11, 12, 13, 20}, 800)

    def test_domains_of_a_multipad(self):
        raw = studio.write(plan([BLOCK]), 'specification')[0]
        doc = studio._opened(raw)
        s = doc.find('Pad.1')
        home, = doc.serials(doc.links[doc.links[s]['links']['Profile']]['links']['ProfileList'])
        doc.links[s]['links'].update(Profile=home, DomainList=[s])
        doc.links[doc.links[s]['links']['Direction']]['links']['Direction'] = home
        middle = line(14, (15, 0), (15, 20))
        taken = sketch197.taken
        try:
            for more, picked, want in (([middle], (13, 14, 10, 12), [(300, [], True)]), ([middle], (10, 11, 12, 13), [(800, [], True)]),
                                       ([], (10, 11, 12, 13), [(800, [], False)]), (box(50, 0, 5, 5, 20), (10, 20), [(800, [], True), (25, [], True)]),
                                       ([middle, *box(3, 3, 5, 5, 20)], (13, 14, 10, 12), [(300, [25], True)])):
                part = sketch(*box(0, 0, 40, 20, 10), *more)
                if len(picked) == 2:
                    picked = (*range(10, 14), *range(20, 24))
                doc.curves = part
                part.rows = {k: v._replace(owner=home) for k, v in part.rows.items()}
                part.owned = {home: part.owned[HOME]}
                sketch197.taken = lambda p, d: [(home, str(n)) for n in picked]
                ops = forms224.domains(doc, s, 'pad', 'N')
                self.assertEqual([(area(o['profile']), [area(q) for q in o.get('inner', ())], 'either' in o) for o in ops], want)
                self.assertEqual((ops[0]['from'], ops[0]['to']), (0, 20))
        finally:
            sketch197.taken = taken


if __name__ == '__main__':
    unittest.main()
