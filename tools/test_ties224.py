"""The constraints of the sketches of a part, as `read` gives them beside the operations."""
from pathlib import Path
import unittest

from catre import studio
from tools import sketch197, ties224
from tools.test_native212 import BLOCK, POCKET, plan

ROOT = Path(__file__).resolve().parents[1]


def kinds(held):
    return sorted(c['type'] for c in held['constraints'] if not c.get('minted'))


class Ties(unittest.TestCase):
    def test_each_operation_names_its_sketch(self):
        back, notes = studio.read((ROOT/'examples/features/K20_positioned.CATPart').read_bytes())
        self.assertEqual((notes, sorted(back['drawn'])), ([], ['Bore_Through', 'Pad_Block', 'Pocket_Circle']))
        held = {name: back['sketches'][key] for name, key in back['drawn'].items()}
        self.assertEqual(kinds(held['Pad_Block']), ['equidistant']*2+['horizontal']*2+['length']*2+['vertical']*2)
        self.assertEqual([c['value'] for c in held['Bore_Through']['constraints']], [55, 25])
        self.assertEqual([(c['type'], c['value']) for c in held['Pocket_Circle']['constraints'] if 'value' in c], [('diameter', 30)])

    def test_they_change_nothing_about_the_design(self):
        raw = studio.write(plan([BLOCK, POCKET]), 'specification')[0]
        back, _ = studio.read(raw)
        bare = {k: v for k, v in back.items() if k not in ('sketches', 'drawn')}
        self.assertTrue(back['sketches'])
        self.assertEqual(studio.agrees(studio.checked(back), bare), [])
        self.assertEqual(studio.write(back, 'specification')[1]['constraints'], studio.write(bare, 'specification')[1]['constraints'])


class Learned(unittest.TestCase):
    """What the solver of the program had no word for when H-197 was written. Rows made by hand, in the shape of that reader."""
    def part(self, number, elements, value=None):
        R, rows = sketch197.Row, []
        blank = dict(owner=1, flag=0, model=None, value=None, marks={}, number=None)
        rows.append(R(**{**blank, 'owner': 0}, serial=1, kind='PRTSketch', fields={}, links={'AbsoluteAxis': 2}))
        rows.append(R(**blank, serial=2, kind='Axis', fields={'DataBloc': [1., 0., 0., 0., 1., 0., 0., 0., 0.]}, links={}))
        for s, (kind, numbers) in enumerate(elements, 10):
            rows.append(R(**blank, serial=s, kind=kind, fields={'DataBloc': numbers} if numbers else {}, links={}))
        rows.append(R(**{**blank, 'number': number}, serial=50, kind='ConstraintDYS', fields={'mode_integer': 1},
                      links={'elts': list(range(10, 10+len(elements))), **({'values': [51]} if value is not None else {})}))
        rows.append(R(**{**blank, 'owner': 50, 'value': value}, serial=51, kind='LENGTH', fields={}, links={}))
        return sketch197.Part.made(rows)

    def line(self, x, y, dx, dy, size):
        return '2DLine', [x, y, dx, dy, 0., size, 1.]

    def circle(self, x, y, r):
        return '2DCircle', [x, y, 0., r, 0., 6.283185307179586, 1.]

    def found(self, *args):
        held = ties224.of(self.part(*args), 1)
        return [{k: v for k, v in c.items() if k not in ('id', 'refs')} for c in held['constraints'] if not c.get('minted')], held.get('left', 0)

    def test_two_lines_about_a_third_and_two_about_a_point(self):
        pair = [self.line(-5, 0, 0, 1, 10), self.line(5, 0, 0, 1, 10)]
        self.assertEqual(self.found(0x2d, [*pair, self.line(0, 0, 0, 1, 10)]), ([dict(type='symmetric')], 0))
        self.assertEqual(self.found(0x2e, [*pair, ('2DPoint', [0., 3.])]), ([dict(type='equidistant')], 0))

    def test_the_edge_of_a_circle(self):
        two = [self.circle(0, 0, 3), self.circle(20, 0, 5)]
        for value, rim in ((12, [-1, -1]), (28, [1, 1]), (22, [-1, 1]), (17, [-1, 0]), (25, [0, 1])):
            self.assertEqual(self.found(0x21, two, float(value)), ([dict(type='distance', value=value, rim=rim)], 0))
        self.assertEqual(self.found(0x21, [self.line(0, -7, 1, 0, 30), two[0]], 4.), ([dict(type='distance', value=4, rim=[0, -1])], 0))
        self.assertEqual(self.found(0x21, two, 13.)[1], 1)         # no edge lies there, so it is counted and left


if __name__ == '__main__':
    unittest.main()
