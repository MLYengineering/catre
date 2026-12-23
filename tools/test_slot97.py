"""Synthetic and optional development regression for the H-097 slot."""
from copy import deepcopy
import json
from math import cos, pi, sin
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.foundation import compact
from tools import audit97, report97, sketch_links94, slot97, wire97

ROOT = Path(__file__).resolve().parents[1]
DEV = os.getenv('CATRE_DEV83')
HAS_DEV = DEV and all((Path(DEV)/k).is_file()
                      for k in json.loads((ROOT/'state/h083_before.json').read_text())['files'])


def example(width=12., r=3.):
    """Two lines first, followed by the return and outgoing arcs."""
    def line(i, a, b):
        return dict(kind='line', a=a, b=b, mid=[width/2, a[1]], start=i, end=i+1)

    def turn(i, x, lo, hi):
        return slot97.arc(dict(a=[x, r*sin(lo)], b=[x, r*sin(hi)], start=i, end=i+1,
                               coefficients=[x, 0, 0, r, lo, hi]))

    return [line(10, [0,-r], [width,-r]), line(12, [width,r], [0,r]),
            turn(14, 0, pi/2, 3*pi/2), turn(16, width, 3*pi/2, pi/2)]


JOINS = [[10,15], [11,16], [12,17], [13,14]]
RANKS = [1,3,4,2]


class SyntheticTests(TestCase):
    def test_position_is_inverse_traversal(self):
        for width, radius in [(12,3), (4.5,3), (61,5.5)]:
            rows = example(width, radius)
            trial = slot97.profile(rows, JOINS[::-1], RANKS)
            self.assertEqual(trial['traversal'], [1,4,2,3])
            self.assertAlmostEqual(trial['area_mm2'], 2*width*radius+pi*radius**2)
            self.assertAlmostEqual(rows[-1]['mid'][0], width+radius)
            # An alternative roster needs the corresponding inverse permutation.
            ordered = [rows[k-1] for k in trial['traversal']]
            self.assertEqual(slot97.profile(ordered, JOINS, [1,2,3,4])['traversal'], [1,2,3,4])

    def test_same_geometry_false_ranks_and_disconnected_pairs(self):
        rows = example()
        for ranks in ([1,2,3,4], [1,4,2,3], [2,3,4,1]):
            with self.assertRaisesRegex(ValueError, 'report order'):
                slot97.profile(rows, JOINS, ranks)
        with self.assertRaisesRegex(ValueError, 'one directed'):
            slot97.cycle(rows, [[10,15],[11,14],[12,17],[13,16]])
        with self.assertRaisesRegex(ValueError, 'coincidence direction'):
            slot97.cycle(rows, [[10,14],[11,15],[12,17],[13,16]])
        rows[3]['start'] = 11
        with self.assertRaisesRegex(ValueError, 'eight distinct'):
            slot97.cycle(rows, JOINS)

    def test_cross_zero_preserves_direction_and_sweep(self):
        direct = dict(a=[12,-3], b=[12,3], coefficients=[12,0,0,3,3*pi/2,pi/2])
        row = slot97.arc(direct)
        self.assertAlmostEqual(row['sweep_rad'], pi)
        call = ['Circle',12,0,3,-pi/2,pi/2]
        self.assertEqual(audit97.compare_plan([row], [call]), [False])
        with self.assertRaisesRegex(ValueError, 'script sweep'):
            audit97.compare_plan([row], [[*call[:-1], 5*pi/2]])
        with self.assertRaisesRegex(ValueError, 'arc endpoint'):
            slot97.arc(dict(direct, coefficients=[12,0,0,3,pi/2,3*pi/2]))
        for limits in ((0,0), (0,2*pi), (0,pi/2), (0,pi+1e-5)):
            with self.assertRaisesRegex(ValueError, 'half turn'):
                slot97.arc(dict(direct, coefficients=[12,0,0,3,*limits]))

    def test_wire_midpoint_disambiguates_equal_endpoints(self):
        rows = example()
        spec = dict(rows=rows, traversal=[1,4,2,3])
        edges = [deepcopy(rows[k-1]) for k in spec['traversal']]
        for arc in edges[1::2]:
            lo = arc['stored_rad'][0]
            arc['angles'] = [lo, lo+pi]
        slot97.compare_wire(spec, dict(edges=edges))
        edges[1]['mid'][0] -= 6
        with self.assertRaisesRegex(ValueError, 'wire geometry'):
            slot97.compare_wire(spec, dict(edges=edges))
        rows[3]['mid'][0] -= 6
        with self.assertRaisesRegex(ValueError, 'wrong slot side'):
            slot97.profile(rows, JOINS, RANKS)

    def test_display_wrong_half_same_center_and_diameter(self):
        calls = [['Circle',0,0,3,-pi/2,pi/2]]
        points = [(3*cos(j*pi/8),3*sin(j*pi/8),z) for j in range(-4,5) for z in (0,4)]
        self.assertEqual(audit97.display_check(points, calls, 4)['samples'], 18)
        with self.assertRaisesRegex(ValueError, 'display rim side'):
            audit97.display_check([(-x,y,z) for x,y,z in points], calls, 4)

    def test_existing_controls_and_duplicate_rank(self):
        for name in ('K5_7', 'K5_9', 'K5_11'):
            raw = (ROOT/'examples/native'/(name+'.CATPart')).read_bytes()
            book = sketch_links94._doc(raw)
            self.assertEqual(report97.compare(book)['ordinals'][:4], [1,2,3,4])
            baseline, candidate = report97.project(book)
            self.assertEqual(baseline, candidate)
            self.assertEqual(candidate == book.regions[30].payload, name == 'K5_11')
            with self.assertRaisesRegex(ValueError, 'slot sketch members'):
                slot97.inspect(raw, 15)
            rank, (a,b) = report97.report(book, 22)
            self.assertEqual(book.data[a:b], compact(rank))
            offset = book.base+a
            changed = raw[:offset]+compact(1)+raw[offset+1:]
            with self.assertRaisesRegex(ValueError, 'ReportName permutation'):
                report97.compare(sketch_links94._doc(changed))

    def test_no_document_or_full_circle_promotion(self):
        raw = (ROOT/'examples/native/K5_11.CATPart').read_bytes()
        for data in (raw[:100], raw):
            with self.assertRaises(ValueError):
                slot97.inspect(data, 53)


@skipUnless(HAS_DEV, 'set CATRE_DEV83 to the frozen local H-083 development inputs')
class DevelopmentTests(TestCase):
    def test_cohort_and_corruptions(self):
        expected = json.loads((ROOT/'state/h097.json').read_text())
        del expected['slots'][0]['display']
        trial = audit97.audit(Path(DEV))
        self.assertEqual(trial, expected)
        self.assertEqual(trial['named'], dict(total=105, before=102, with_slot=103))
        slot, = trial['slots']
        self.assertEqual(len(slot['controls']['rejected']), 5)
        self.assertAlmostEqual(slot['spec']['area_mm2'], 36*16+64*pi)
        self.assertEqual(slot['literal_limits'], [True, False])
        self.assertEqual(slot['spec']['ranks'], [1,3,4,2])
        self.assertEqual(trial['modes']['full_match']-trial['modes']['previous_full_match'], 1)

    def test_wire_needs_no_specification(self):
        example, = json.loads((ROOT/'state/h097.json').read_text())['slots']
        raw = (Path(DEV)/example['digest']).read_bytes()
        region = read_regions(raw)[16]
        erased = raw[:region.offset]+bytes(len(region.payload))+raw[region.offset+len(region.payload):]
        self.assertEqual(wire97.read_wire(erased, 129, 131), example['wire'])
        with self.assertRaises(ValueError):
            slot97.inspect(erased, 129)
