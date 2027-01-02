"""Public controls for position changes, turnover and ties after cap selection."""
from dataclasses import replace
from importlib.util import find_spec
from itertools import product
from unittest import TestCase, skipUnless

from catre import hole_match, rounded_part
from catre.machining import Bore
from tools.test_section_solid181 import block


class Registration(TestCase):
    def test_all_rectangle_frames_and_an_independent_row_permutation(self):
        plan = block()  # One distinct corner, four equal diameters.
        for swap, sx, sy in product((False, True), (1, -1), (1, -1)):
            def move(x, y):
                u, v = (y, x) if swap else (x, y)
                return u*sx, v*sy
            corners = tuple(replace(c, xy=move(*c.xy)) for c in plan.section)
            holes = tuple(replace(b, center=move(*b.center)) for b in plan.bores)
            mirrored = (sx != sy) != swap
            moved = replace(plan, section=corners[::-1] if mirrored else corners,
                            bores=(holes[2], holes[0], holes[3], holes[1]))
            matches = list(hole_match._registrations(plan, moved))
            self.assertEqual(matches, [('opposite' if mirrored else 'same', (1, 3, 0, 2))])

    def test_whole_part_must_correspond(self):
        plan = block()
        last = plan.bores[-1]
        different = [
            replace(plan, length=plan.length+.001),
            replace(plan, section=plan.section[:-1]+(replace(plan.section[-1], radius=3.),)),
            replace(plan, bores=plan.bores[:-1]),
            replace(plan, bores=plan.bores[:-1]+(plan.bores[0],)),
            replace(plan, bores=plan.bores[:-1]+(replace(last, diameter=last.diameter+.001),)),
            replace(plan, bores=plan.bores[:-1]+(replace(last, center=(10., 9.999)),)),
        ]
        for other in different:
            self.assertEqual(list(hole_match._registrations(plan, other)), [])
            self.assertEqual(list(hole_match._registrations(other, plan)), [])


@skipUnless(find_spec('scipy'), 'requires SciPy')
class Selection(TestCase):
    def test_cap_disambiguates_a_pair_but_center_does_not_need_it(self):
        plan = replace(block(radius=2.), bores=(Bore(2, (0., 0.), 3.),
                                               Bore(2, (8., -6.), 4.), Bore(2, (8., 6.), 4.)))
        raw = rounded_part.build(plan)[0]
        other = rounded_part.build(replace(plan, bores=plan.bores[::-1]))[0]
        self.assertEqual(hole_match.candidates(raw, other)['choices']['bore2.diameter'],
                         ['bore1.diameter', 'bore2.diameter'])
        center = hole_match.resolve(raw, other, 'bore1.diameter')
        self.assertEqual((center['target'], center['registrations']), ('bore3.diameter', 2))
        key = 'bore2.diameter'
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            hole_match.resolve(raw, other, key)
        for side, index in [('same', 2), ('opposite', 1)]:
            answer = hole_match.resolve(raw, other, key, face=side)
            self.assertEqual(answer['target'], f'bore{index}.diameter')
            self.assertEqual(answer['registrations'], 1)

    def test_cap_alone_is_insufficient_for_half_turn_symmetry(self):
        raw = rounded_part.build(block(radius=2.))[0]
        for face in ('same', 'opposite'):
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                hole_match.resolve(raw, raw, 'bore1.diameter', face=face)
        for key in ('pad.height', 'bore0.diameter', 'bore1.offset_x'):
            with self.assertRaisesRegex(ValueError, 'diameter'):
                hole_match.resolve(raw, raw, key)
        with self.assertRaisesRegex(ValueError, 'face'):
            hole_match.resolve(raw, raw, 'bore1.diameter', face='auto')
        with self.assertRaises(ValueError):
            hole_match.resolve(raw, raw[:-1], 'bore1.diameter')
