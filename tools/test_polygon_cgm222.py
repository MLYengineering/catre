"""H-222 · Six sharp sides through the saved sketch wire, Pad and each Hole."""
from dataclasses import replace
from math import hypot
from struct import pack, unpack
from unittest import TestCase

from catre import cgm_check, section_cgm, section_result, section_solid, section_wire
from catre.machining import Bore, Plan
from catre.results import cgm_stream
from catre.section_profile import Corner, indexed_ring


def _plate():
    # A rectangle minus two different triangles on the right. The lower
    # bevel is the hypotenuse of a 5 x 12 triangle and the upper one 8 x 6.
    points = ((-20., 16.), (-20., -16.), (15., -16.), (20., -4.), (20., 10.), (12., 16.))
    holes = ((-10., -7.), (-10., 8.), (9., 7.), (15., -9.))
    return Plan(4., tuple(Corner(xy) for xy in points), (),
                tuple(Bore(2, xy, 3.) for xy in holes), (),
                ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.)))


def _change(name, offset, value):
    j = section_cgm.journal(_plate())
    i = next(i for i, row in enumerate(j.items) if row.name == name)
    row = j.items[i]
    data = row.data[:offset]+value+row.data[offset+len(value):]
    assert data != row.data
    j.items[i] = replace(row, data=data)
    return cgm_stream(j, 0, bytes(16)), j.ids


class PolygonCGM(TestCase):
    def test_wire_and_all_stages(self):
        plan = _plate()
        raw, solid, sketch = section_cgm.build(plan)
        model, body, stages, saved = section_result._recover(raw)
        self.assertEqual(model, plan)
        self.assertEqual((len(stages), stages[-1], saved), (5, solid, sketch))
        wire = section_wire.read_wire(cgm_check.objects(raw), sketch)
        self.assertEqual([s.start for s in wire], [c.xy for c in plan.section])
        self.assertEqual((wire[2].lo, wire[2].hi, wire[2].direction), (0., 13., (5/13, 12/13)))
        self.assertEqual((wire[4].lo, wire[4].hi, wire[4].direction), (0., 10., (-.8, .6)))
        area = sum(s.start[0]*s.end[1]-s.start[1]*s.end[0] for s in wire)/2
        self.assertEqual(area, 40*32-5*12/2-8*6/2)
        for i, tag in enumerate(stages):
            shell = section_solid.read(raw, tag)
            self.assertEqual(shell['ring'], indexed_ring(plan.section))
            self.assertEqual(shell['holes'], sorted((*b.center, b.diameter) for b in plan.bores[:i]))
            self.assertEqual((shell['faces'], shell['edges'], shell['vertices']),
                             (8+2*i, 18+6*i, 12+4*i))

    def test_plane_carrier_and_independent_corruptions(self):
        j = section_cgm.journal(_plate())
        data = next(row.data for row in j.items if row.name == 'wall2')
        self.assertEqual(unpack('<3dB7d', data),
                         (15., -16., 2., 0x5c, 5/13, 12/13, 1., 0., 13., -2., 2.))
        for name, pos, value, why in (
                ('wall2', 25, pack('<d', -5/13), 'side plane direction'),
                ('wall2', 33, pack('<d', .5), 'oblique side plane'),
                ('wall4', 57, pack('<d', 9.), 'side plane bounds'),
                ('topc2', 18, pack('<d', -5/13), 'cap disagreement'),
                ('right4', 2, pack('<d', 8.), 'wall chart trim')):
            raw, ids = _change(name, pos, value)
            with self.subTest(name=name, pos=pos), self.assertRaisesRegex(ValueError, why):
                section_solid.read(raw, ids['solid'])

    def test_hole_clearance_uses_the_bevel(self):
        # The last center is within the bevel's bounding rectangle. The
        # true gap is its signed distance from the infinite support.
        p = _plate()
        x, y = p.bores[-1].center
        gap = (5*(y+16)-12*(x-15))/hypot(5, 12)
        section_cgm.build(replace(p, bores=(Bore(2, (x, y), 2*(gap-.002)),)))
        for xy in ((x, y), (17., -13.)):
            with self.subTest(xy=xy), self.assertRaisesRegex(ValueError, 'bore reaches polygon side'):
                section_cgm.build(replace(p, bores=(Bore(2, xy, 2*gap),)))

    def test_reject_concavity_crossing_and_mixed_corners(self):
        p = _plate()
        bad = replace(p.section[3], xy=(9., -2.))
        for corners in (p.section[::-1], (*p.section[:3], bad, *p.section[4:]),
                        p.section[::2]+p.section[1::2],
                        (replace(p.section[0], radius=2.), *p.section[1:])):
            with self.subTest(corners=corners), self.assertRaises(ValueError):
                section_cgm.build(replace(p, section=corners))
