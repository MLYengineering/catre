"""H-218. Read a synthetic stepped plate from the saved curves and shells."""
from dataclasses import replace
from math import pi
from struct import pack
from unittest import TestCase

from catre import cgm_check, section_cgm, section_result, section_solid, section_wire
from catre.machining import Bore, Plan
from catre.results import cgm_stream
from catre.section_profile import Corner


def _plate(radius=5., diameter=5.):
    # Opposite corners of the 60 x 48 blank lose 20 x 16 rectangles.
    corners = ((-30, -24, radius), (10, -24, 3), (10, -8, 6), (30, -8, 2),
               (30, 24, 4), (-10, 24, 2), (-10, 8, 7.5), (-30, 8, 3))
    section = tuple(Corner((x, y), r) for x, y, r in corners)
    centers = ((-4, -17), (20, 15), (-20, -15), (4, 12))
    bores = tuple(Bore(2, xy, diameter) for xy in centers)
    return Plan(5., section, (), bores, (), ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0)))


def _change(names, mutate):
    """Corrupt only selected records, recalculating all relative distances."""
    j = section_cgm.journal(_plate())
    for i, row in enumerate(j.items):
        if row.name in names:
            j.items[i] = mutate(row)
    return cgm_stream(j, 0, bytes(16)), j.ids


class SignedSection(TestCase):
    def test_wire_and_all_five_stored_shells(self):
        for r, d in ((5., 5.), (4., 5.), (5., 6.)):
            plan = _plate(r, d)
            raw, final, sketch = section_cgm.build(plan)
            found, body, stages, tag = section_result._recover(raw)
            self.assertEqual(found, plan)
            self.assertEqual((len(stages), stages[-1], tag), (5, final, sketch))
            wire = section_wire.read_wire(cgm_check.objects(raw), sketch)
            self.assertEqual([(i, s.center, s.radius) for i, s in enumerate(wire) if s.reverse],
                             [(5, (16., -14.), 6.), (13, (-17.5, 15.5), 7.5)])
            self.assertEqual([s.start for s in wire], body['ring']['points'])
            # Compare the signed area of the directed curves to sharp
            # stock minus six outer setbacks plus the two inside fills.
            area = sum((s.start[0]*s.end[1]-s.start[1]*s.end[0])/2
                       + (-1 if s.reverse else 1)*(pi/4-.5)*s.radius**2 for s in wire)
            sharp = 60*48-2*20*16
            setbacks = r**2+3**2+2**2+4**2+2**2+3**2
            self.assertAlmostEqual(area, sharp+(6**2+7.5**2-setbacks)*(1-pi/4))
            for i, tag in enumerate(stages):
                shell = section_solid.read(raw, tag)
                self.assertEqual(shell['ring'], body['ring'])
                self.assertEqual(shell['holes'], sorted((*b.center, d) for b in plan.bores[:i]))
                self.assertEqual((shell['faces'], shell['edges'], shell['vertices']),
                                 (18+2*i, 48+6*i, 32+4*i))

    def test_six_turns_and_no_cut(self):
        p = _plate()
        outline = p.section[:5]+(Corner((-30, 24), 2.),)
        p = replace(p, section=outline, bores=())
        with self.assertRaisesRegex(ValueError, 'rounded corners'):
            section_cgm._stock(p)  # The four-corner writer stays bounded.
        raw, solid, _ = section_cgm.build(p)
        self.assertEqual(section_result._recover(raw)[0], p)
        self.assertEqual(section_solid.read(raw, solid)['faces'], 14)
        with self.assertRaisesRegex(ValueError, 'winding'):
            section_cgm.build(replace(p, section=outline[::-1]))

    def test_reversed_rims_or_shell_and_missing_join(self):
        def invert(row):
            # Change only the first inward trim's sense from 2 to 7.
            bits = int.from_bytes(row.data[2:], 'little') ^ (5 << (3*5))
            return replace(row, data=row.data[:2]+bits.to_bytes(len(row.data)-2, 'little'))

        for name in ('loop4', 'loop5'):
            raw, ids = _change({name}, invert)
            with self.assertRaisesRegex(ValueError, 'open loop'):
                section_solid.read(raw, ids['solid'])

        def flip(row):
            bits = int.from_bytes(row.data, 'little') ^ (16 << row.refs.index('outer13'))
            return replace(row, data=bits.to_bytes(len(row.data), 'little'))

        raw, ids = _change({'cut4_result_shell'}, flip)
        with self.assertRaisesRegex(ValueError, 'wall side'):
            section_solid.read(raw, ids['solid'])
        raw, ids = _change({'cut2_result_shell'}, flip)
        self.assertEqual(section_solid.read(raw, ids['solid'])['faces'], 26)
        with self.assertRaisesRegex(ValueError, 'wall side'):
            section_result._read_stages(raw)
        raw, ids = _change({'right5'}, lambda row: replace(
            row, data=row.data[:2]+pack('<d', 0.)+row.data[10:]))
        with self.assertRaisesRegex(ValueError, 'wall chart trim'):
            section_solid.read(raw, ids['solid'])
        raw, ids = _change({'skpoint5'}, lambda row: replace(row, refs=('skend4', 'skend5')))
        self.assertEqual(section_solid.read(raw, ids['solid'])['faces'], 26)
        with self.assertRaisesRegex(ValueError, 'vertex incidence'):
            section_result._read_stages(raw)

    def test_bore_clearance_uses_finite_lines_and_inside_quadrants(self):
        def drill(xy, d):
            return section_cgm.build(replace(_plate(), bores=(Bore(2, xy, d),)))

        # A small bore fits in the material added by the R6 round.
        drill((11., -9.), 1.8)
        with self.assertRaisesRegex(ValueError, 'rounded corner'):
            drill((11., -9.), 2.2)
        with self.assertRaisesRegex(ValueError, 'reaches side'):
            drill((9., -17.), 2.)
        with self.assertRaisesRegex(ValueError, 'outside rounded profile'):
            drill((22., -17.), 5.)
        # A closed cylindrical wall and both of its cap trims agree, but
        # their common center is in the empty lower right cutout.
        raw, ids = _change({'cut_mantle', 'cut_bcap', 'cut_tcap'},
                           lambda row: replace(row, data=pack('<d', 22.)+row.data[8:]))
        with self.assertRaisesRegex(ValueError, 'outside rounded profile'):
            section_solid.read(raw, ids['solid'])
