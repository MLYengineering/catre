"""Plans of catre CAD written as CATParts and read back."""
import copy
import json
from math import cos, pi, sin
import os
from pathlib import Path
import random
import unittest

from catre import studio, universal
from tools import cad_bundle

rect = lambda x0, y0, x1, y1: dict(points=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
circle = lambda *c: dict(circle=list(c))
op = lambda kind, profile, a, b, **more: {'kind': kind, 'profile': profile, 'from': a, 'to': b, **more}
plan = lambda *ops: dict(schema=studio.SCHEMA, name='Test', operations=list(ops))
PLATE = op('pad', rect(-60, -40, 60, 40), 0, 20)
SLOT = dict(points=[[-40, -25], [-20, -25], [-20, -15], [-40, -15]], edges=[['line'], ['arc', -15, -20], ['line'], ['arc', -45, -20]])


class Writes(unittest.TestCase):
    def both(self, p, route):
        raw, report = studio.write(p)
        self.assertEqual(report['route'], route, report)
        self.assertFalse(report['catia_tested'])
        back, notes = studio.read(raw)
        self.assertEqual((notes, studio.agrees(studio.checked(p), back)), ([], []))
        return raw, back

    def test_a_plate_takes_the_complete_route(self):
        raw, _ = self.both(plan(PLATE, op('pocket', circle(0, 0, 15), 0, 10), dict(kind='hole', x=40, y=20, diameter=8),
                                dict(kind='hole', x=-40, y=20, diameter=8, depth=5)), 'complete')
        from catre import generator
        self.assertEqual(generator.inspect(raw)[1]['solid']['stock_mm'], [120, 80, 20])

    def test_a_flange_with_two_pads_keeps_its_tree(self):
        raw, back = self.both(plan(op('pad', circle(0, 0, 50), 0, 12, name='Disc'), op('pad', circle(0, 0, 25), 0, 40, name='Hub.1'),
                                   op('pocket', circle(0, 0, 15), 0, 40, name='Bore'), *(dict(kind='hole', x=38*x, y=38*y, diameter=9)
                                                                                         for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1)))), 'specification')
        self.assertEqual([o['name'] for o in back['operations']][:3], ['Disc', 'Hub.1', 'Bore'])
        part = universal.open(raw)
        found = {p.name: p.value for p in part.parameters if p.value is not None and p.name}
        self.assertEqual(found['Part1\\PartBody\\Hub.1\\FirstLimit\\Length'], 40)
        doc = studio._doc(raw)
        # Each feature takes the result of the one before it, the first takes none.
        chain = [doc.find(n) for n in ('Disc', 'Hub.1', 'Bore')]
        self.assertEqual([doc.links[s]['links'].get('ResultIN') for s in chain], [None, (chain[0], 'ResultOUT'), (chain[1], 'ResultOUT')])
        self.assertFalse(any(o['role'] == 'Sketch' and doc.alias(s) == 'Sketch_Block' for s, o in doc.objects.items()))

    def test_cuts_from_the_top_and_from_the_side(self):
        self.both(plan(PLATE, op('pocket', rect(-20, -10, 20, 10), 12, 20), op('pocket', SLOT, 0, 20), op('pocket', circle(0, 12, 3), -60, 60, plane='YZ'),
                       op('pocket', circle(30, 12, 3), -40, 40, plane='ZX'), dict(kind='hole', x=40, y=-20, diameter=8, depth=15, counterbore=[14, 5])), 'specification')

    def test_a_thread_keeps_its_sizes_and_is_no_smooth_hole(self):
        m10 = dict(kind='hole', x=40, y=20, diameter=8.376, depth=15, thread=dict(diameter=10, pitch=1.5, depth=10))
        m6 = dict(kind='hole', x=-40, y=0, diameter=4.917, thread=dict(diameter=6, pitch=1, depth=12))
        p = plan(PLATE, m10, m6)
        raw, back = self.both(p, 'specification')
        self.assertEqual(back['operations'][1]['thread'], dict(diameter=10, pitch=1.5, depth=10))
        smooth = copy.deepcopy(p)
        del smooth['operations'][1]['thread']
        self.assertEqual(studio.agrees(studio.checked(p), studio.read(studio.write(smooth)[0])[0]), ['Hole.2: thread'])
        fields = {f['name']: f['value'] for d in [studio._doc(raw)] for f in d.objects[d.find('Hole.3')]['fields']}
        self.assertEqual((fields['ThdBottomType'], fields['ThreadType'], fields['BottomType']), (0, 1, 2))
        # The same fields and parameters as the shipped threaded hole, apart from its table of standards.
        kinds = lambda raw, name: sorted((d.objects[s]['kind'], d.objects[s]['role']) for d in [studio._doc(raw)] for s in d.below(d.find(name)) if d.owner[s] == d.find(name))
        k16 = (Path(__file__).resolve().parents[1]/'examples/features/K16_thread.CATPart').read_bytes()
        self.assertEqual(kinds(raw, 'Hole.2'), kinds(k16, 'Bore_Metric'))

    def test_holes_and_sketches_in_frames(self):
        top = dict(plane='frame', frame=[[0, 0, 20], [1, 0, 0], [0, -1, 0]])
        r = 2**.5/2
        slope = dict(plane='frame', frame=[[0, 0, 20], [1, 0, 0], [0, r, r]])
        hole = lambda x, y, **more: dict(kind='hole', x=x, y=y, diameter=8, **more)
        raw, back = self.both(plan(PLATE, hole(0, 20, depth=9, **top), hole(40, 20, counterbore=[14, 5]), hole(40, -20, depth=15, bottom=118, counterbore=[14, 5], thread=dict(diameter=10, pitch=1.5, depth=9), **top),
                                   hole(-40, 0, depth=12, bottom=90), op('pocket', circle(0, 0, 9), 0, 5, **slope), op('pad', rect(5, 5, 20, 20), -3, 5, **slope)), 'specification')
        doc = studio._doc(raw)
        support = lambda name: doc.links[doc.find(name)]['links'].get('AbsoluteAxis')
        planes = [name for name in ('Sketch.Pad.1', 'Sketch.Pocket.6', 'Sketch.Pad.7') if 'GenerElts' in doc.links[support(name)]['links']]
        self.assertEqual(planes, ['Sketch.Pad.1'])
        wrong = copy.deepcopy(back)
        wrong['operations'][1]['frame'][0][2] = 19
        self.assertEqual(studio.agrees(back, wrong), ['Hole.2: plane'])

    def test_an_outline_is_driven_by_its_constraints(self):
        slot = dict(SLOT, constraints=[['horizontal', 0], ['radius', 1], ['distance', 'c1', 'V'], ['distance', 'c1', 'H'], ['length', 0]])
        raw, _ = self.both(plan(op('pad', rect(5, 5, 90, 60), 0, 20), op('pocket', slot, 0, 9)), 'specification')
        found = sorted((p.name.split('\\')[-1], p.value) for p in universal.open(raw).parameters if p.name and 'Sketch.Pocket' in p.name and p.value is not None)
        self.assertEqual(found, [('Length', 20), ('Offset', 20), ('Offset', 20), ('Radius', 5)])

    def test_limits_of_one_and_zero_are_written_as_one_byte_and_read(self):
        for a, b in ((0, 1), (1, 2), (-1, 1), (-5, -4), (1, 8.25)):
            self.both(plan(op('pad', rect(0, 0, 60, 40), 0, 20), op('pocket', circle(9, 9, 5), a, b)), 'specification')

    def test_designs_at_random(self):
        r = random.Random(195)
        for _ in range(int(os.environ.get('CATRE_STUDIO_RANDOM', 12))):
            n, x, y, size = r.randint(3, 8), r.uniform(-40, 40), r.uniform(-40, 40), r.uniform(5, 30)
            points = [[x+size*cos(2*pi*i/n), y+size*sin(2*pi*i/n)] for i in range(n)]
            edges = [['line']]
            for i in range(1, n):
                a, b = points[i], points[(i+1) % n]
                edges.append(['arc', (a[0]+b[0])/2+.2*(b[1]-a[1]), (a[1]+b[1])/2-.2*(b[0]-a[0])] if r.random() < .4 else ['line'])
            ring = dict(points=points, edges=edges)
            self.both(plan(op('pad', copy.deepcopy(ring), 0, 20, plane=r.choice(['XY', 'YZ', 'ZX'])), op(r.choice(['pad', 'pocket']), ring, 3.5, 30, plane=r.choice(['XY', 'YZ', 'ZX']))),
                      'specification')


class Solids(unittest.TestCase):
    def test_the_stored_solid_of_shipped_parts(self):
        root = Path(__file__).resolve().parents[1]/'examples'
        k13 = studio.solid((root/'native/K5_13.CATPart').read_bytes())
        self.assertEqual((k13['faces'], [f['kind'] for f in k13['shells'][0]].count('cylinder')), (9, 2))
        self.assertAlmostEqual(k13['volume'], 140*80*16-pi*15**2*10, 6)
        json.dumps(k13)

    def test_a_part_that_waits_for_an_update_stores_no_solid(self):
        raw, report = studio.write(plan(op('pad', rect(0, 0, 40, 30), 0, 20), op('pocket', circle(9, 9, 4), 0, 20)), 'specification')
        with self.assertRaisesRegex(studio.Refused, 'it shows no volume'):      # the plate it was begun with is gone (H-229)
            studio.solid(raw)
        self.assertNotIn('streams', report)
        self.assertTrue(studio.read(raw)[0]['pending'])

    def test_what_is_no_part_is_refused(self):
        with self.assertRaisesRegex(studio.Refused, 'stored solid is not read'):
            studio.solid(b'no part')


class Refuses(unittest.TestCase):
    def test_plans_outside_the_writer(self):
        for bad, why in ((plan(op('pocket', circle(0, 0, 5), 0, 5)), 'first operation'), (plan(op('pad', circle(0, 0, 5), 5, 5)), 'thickness'),
                         (plan(op('pad', circle(0, 0, float('nan')), 0, 5)), 'number'), (plan(op('pad', dict(points=[[0, 0], [1, 1]]), 0, 5)), 'enclose'),
                         (plan(PLATE, dict(kind='draft')), 'cannot be written'), (plan(PLATE, dict(kind='shaft', profile=circle(3, 0, 5))), 'crosses the axis'), ({}, 'schema')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(bad)
        with self.assertRaises(studio.Refused):
            studio.read(b'no part')

    def test_the_comparison_finds_each_difference(self):
        a = studio.checked(plan(PLATE, op('pocket', SLOT, 2, 20), dict(kind='hole', x=40, y=20, diameter=8)))
        self.assertEqual(studio.agrees(a, a), [])
        for change in (lambda o: o[1].update({'from': 3}), lambda o: o[1]['profile']['points'][0].__setitem__(0, -41), lambda o: o[1]['profile']['edges'][1].__setitem__(1, -14),
                       lambda o: o[2].update(x=-40), lambda o: o[2].update(depth=5), lambda o: o.pop(), lambda o: o[1].update(kind='pad')):
            b = copy.deepcopy(a)
            change(b['operations'])
            self.assertEqual(len(studio.agrees(a, b)), 1)

    def test_the_same_outline_from_another_corner_or_backwards_is_no_difference(self):
        a = studio.checked(plan(PLATE, op('pocket', SLOT, 2, 20)))['operations'][1]['profile']
        turned = {k: v[2:]+v[:2] for k, v in a.items()}
        back = dict(points=a['points'][::-1], edges=[a['edges'][(2-i) % 4] for i in range(4)])
        self.assertTrue(studio._same(a, turned) and studio._same(a, back))


class Browser(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('CATRE_ARCHIVE'), 'the archive is renewed with the program, not by every change of a reader')
    def test_the_archive_of_the_page_is_this_checkout(self):
        self.assertEqual(cad_bundle.main(['--check']), 0)

    def test_the_page_loads_only_its_own_files(self):
        root = Path(__file__).resolve().parents[1]/'docs/cad'
        for path in [root/'index.html', root/'cad.css', *(root/'js').glob('*.js')]:
            text = path.read_text(encoding='utf-8')
            for word in ('cdn.', 'unpkg', 'googleapis', 'fetch("http', "fetch('http", "from 'http", '@import'):
                self.assertNotIn(word, text, path.name)


if __name__ == '__main__':
    unittest.main()
