"""H-166. Check the rectangle and Hole drivers in CATPrtCont without a CGM or display."""
from dataclasses import replace
from itertools import product
from unittest import TestCase

from catre.bore56 import Blind
from catre.construct import Block, integer, scalar
from catre.feature_groups import compose, read_chain, read_groups, read_window
from catre.foundation import compact
from catre.graph import decode
from catre.pocket import Plate, Window
from catre.product import Identity
from catre.spec_stream import parse, ref
from catre.synchro import links
from catre.through63 import Through
from tools import key80, solver77


class WindowGroups(TestCase):
    uid = Identity(1797811200, 19001)
    stock = Block(180, 110, 20)
    pocket = Window(stock, Block(50, 30, 6))
    groups = ((1, Blind(-65, 24, 10, 8)), (2, Blind(-35, 24, 10, 13)), (3, Through(54, 18, 10)))

    def build(self, pocket, groups):
        return compose(pocket.base if pocket else self.stock, identity=self.uid.sketch,
                       pocket=pocket, positioned=True, groups=groups)

    def test_constraints_and_profile(self):
        data = self.build(self.pocket, self.groups)
        stream = parse(data)
        self.assertEqual(len(stream.rows), 215)
        self.assertEqual(len(key80.bindings(data)), 66)
        sketches = solver77.Sketches(data, 0).all()
        self.assertEqual([(r['operation'], r['sketch'], len(r['constraints'])) for r in sketches],
                         [(25, 15, 8), (65, 55, 8), (106, 95, 2), (106, 119, 0),
                          (147, 136, 2), (147, 160, 0), (188, 177, 2), (188, 201, 0)])

        def node(i):
            row = stream.rows[i-1]
            return decode(data, row.offset, row.end, stream.words)

        self.assertEqual([node(i).xy for i in range(77, 81)],
                         [(-25, -15), (25, -15), (25, 15), (-25, 15)])
        self.assertEqual([links(r, stream.words) for r in stream.rows[60:64]],
                         [dict(StartPoint=i, EndPoint=j) for i, j in
                          ((77, 78), (78, 79), (79, 80), (80, 77))])
        self.assertEqual([node(i).value for i in (47, 49, 29, 87, 89, 69)], [180, 110, 20, 50, 30, 6])

    def test_combined_edit_changes_only_expected_driver_and_section_rows(self):
        edited = Window(replace(self.stock, height=24), replace(self.pocket.cutter, height=9))
        groups = ((1, replace(self.groups[0][1], depth=12)), *self.groups[1:])
        before, after = self.build(self.pocket, self.groups), self.build(edited, groups)
        self.assertEqual(read_window(after), edited)
        self.assertEqual(read_groups(after), groups)
        changed = []
        for a, b in zip(parse(before).rows, parse(after).rows, strict=True):
            self.assertEqual(before[a.link:a.link_end], after[b.link:b.link_end])
            if before[a.offset:a.end] != after[b.offset:b.end]:
                changed.append(a.serial)
        # Through Hole 3 carries the Pad height twice. Hole 2 retains its own floor.
        self.assertEqual(changed, [29, 69, 104, 110, 125, 126, 127, 128, 186, 192])

    def test_all_26_nonempty_layouts_keep_numbered_ids(self):
        options = [(None, Through(h.x, h.y, h.diameter), Blind(h.x, h.y, h.diameter, 8))
                   for _, h in self.groups]
        for states in product(*options):
            groups = tuple((n, h) for n, h in enumerate(states, 1) if h is not None)
            if not groups:
                continue
            with self.subTest(states=states):
                data = self.build(self.pocket, groups)
                self.assertEqual(read_chain(data), (groups, self.pocket))
                stream = parse(data)
                operations = [decode(data, r.offset, r.end, stream.words)
                              for r in stream.rows if r.kind == 'Hole']
                self.assertEqual([n.ident for n in operations],
                                 [self.uid.line_id+140+60*(i-1) for i, _ in groups])
                self.assertEqual(operations[0].refs['ResultIN'], self.uid.line_id-70+49)

    def test_misdirected_profile_points_owners_and_depth(self):
        data = self.build(self.pocket, self.groups)
        stream = parse(data)

        def mutate(serial, old, new, *, relation=False):
            row = stream.rows[serial-1]
            start, end = (row.link, row.link_end) if relation else (row.offset, row.end)
            self.assertEqual(len(old), len(new))
            at = data.index(old, start, end)
            return data[:at]+new+data[at+len(old):]

        def key(name):
            return ref(stream.words, name)

        length = self.uid.line_id-70+41
        sketch = self.uid.line_id-70+39
        cases = {
            'axis support': mutate(58, key('PlanarSupport')+compact(57),
                                   key('PlanarSupport')+compact(17), relation=True),
            'direction': mutate(74, key('Direction')+compact(73), key('Direction')+compact(33),
                                relation=True),
            'point': mutate(77, scalar(-25), scalar(-26)),
            'edge': mutate(64, key('EndPoint')+compact(77), key('EndPoint')+compact(78), relation=True),
            'point parent': mutate(80, compact(55)*2, compact(15)*2, relation=True),
            'width': mutate(87, scalar(50), scalar(51)),
            'sketch ID': mutate(73, integer(sketch), integer(sketch+70), relation=True),
            'depth owner': mutate(69, compact(67), compact(70), relation=True),
            'depth ID': mutate(67, integer(length), integer(length+70)),
            'depth serial': mutate(67, key('Length')+compact(69), key('Length')+compact(72),
                                   relation=True),
        }
        for reason, damaged in cases.items():
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                read_chain(damaged)

    def test_requires_separate_cuts_and_blind_rectangular_profile(self):
        with self.assertRaisesRegex(ValueError, 'intersects'):
            self.build(self.pocket, ((3, Through(29, -10, 10)),))
        with self.assertRaises(ValueError):
            self.build(Window(self.stock, Block(50, 30, 20)), self.groups)
        for pocket in (None, Plate(self.stock, 15, 6)):
            with self.assertRaisesRegex(ValueError, 'rectangular Pocket'):
                read_window(self.build(pocket, self.groups))
