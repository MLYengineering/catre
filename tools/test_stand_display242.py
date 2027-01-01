"""H-242. Signed polygon moments and perforated caps on synthetic slotted blanks."""
from dataclasses import replace
from functools import lru_cache
from importlib.util import find_spec
from math import dist, pi, sin
from struct import pack
from unittest import TestCase, skipUnless

from catre import display_check, slot_display, slot_part
from catre.check_document import read_regions
from catre.machining import Bore, Slot
from catre.product import Identity
from catre.section_profile import Corner
from tools import brep206, display232
from tools.test_slot_cgm238 import _stock


@lru_cache(maxsize=4)
def _render(sides, holes, cuts):
    # Clip successive corners of a 240 by 180 blank. The largest case has
    # more than 64 runs per cap with either ordinary fans or ordinary strips.
    stock = _stock()
    tips = (((-120, -75), (-105, -90)), ((105, -90), (120, -75)),
            ((120, 75), (105, 90)), ((-105, 90), (-120, 75)))

    def scale(p):
        return tuple(v*3 for v in p)

    section = tuple(Corner(p) for i, c in enumerate(stock.section)
                    for p in (tips[i] if i < sides-4 else (scale(c.xy),)))
    bores = tuple(Bore(2, (x, 0), 12.) for x in range(-90, 91, 18))
    slots = tuple(Slot(scale(s.start), scale(s.end), 3*s.width) for s in stock.slots[:cuts])
    plan = slot_part._local(replace(stock, section=section, bores=bores[:holes], slots=slots))
    raw = slot_part._render(plan, Identity(1600000000, 242, line_id=5120))
    return plan, raw, slot_display.verify(raw, plan)


@skipUnless(find_spec('scipy'), 'requires SciPy')
class StandDisplay(TestCase):
    def test_signed_material_and_stored_shell(self):
        for sides, holes, slots in ((5, 0, 1), (6, 1, 2), (7, 8, 3), (8, 11, 5)):
            with self.subTest(sides=sides, holes=holes, slots=slots):
                plan, raw, report = _render(sides, holes, slots)
                self.assertEqual(report['faces'], sides+2+2*holes+4*slots)
                self.assertEqual(report['euler_characteristic'], 2-2*(holes+slots))
                self.assertEqual(report['samples']-report['normals'], 2*sides)
                area = 240*180-(sides-4)*15*15/2-holes*10*36*sin(pi/10)
                for slot, n in zip(plan.slots, (10, 10, 12, 10, 8)):
                    area -= dist(slot.start, slot.end)*slot.width+n*(slot.width/2)**2*sin(pi/n)
                self.assertAlmostEqual(report['volume_mm3'], area*plan.length, delta=.01)
                (view,), failures = display232.read(display232.unpacked(read_regions(raw)[36].payload))
                self.assertFalse(failures)
                self.assertEqual(display232.check(view, brep206.shown(raw)[1], view.tags.group), [])

    def test_opposite_bevel_hides_in_volume_and_bounds(self):
        plan, raw, report = _render(5, 0, 1)
        other = tuple(Corner((c.xy[0], -c.xy[1])) for c in reversed(plan.section))
        reflected = replace(plan, section=other)
        volume, center = slot_display._material(reflected, report['bounds_mm'])
        self.assertAlmostEqual(report['predicted_volume_mm3'], volume)
        self.assertGreater(dist(center, report['centroid_mm']), .1)
        with self.assertRaisesRegex(ValueError, 'display stock corners'):
            slot_display.verify(raw, reflected)

    def test_mixed_cap_count_cannot_consume_the_next_strip(self):
        plan, raw, _ = _render(8, 11, 5)
        nested = read_regions(raw)[36]
        scene = read_regions(nested.payload)[12]
        (view,), _ = display232.read(display232.unpacked(nested.payload))
        cap = next(f for f in display232.decode_block(view.block)['faces'] if f['kind'] == 0x4b)
        header = bytes((1, 0x4b, cap['how'][1], cap['how'][2], 255))+pack('<I', len(cap['ranks']))
        at = nested.offset+scene.offset+scene.payload.index(header)+2
        wrong = raw[:at]+bytes([raw[at]+1])+raw[at+1:]
        with self.assertRaisesRegex(ValueError, 'display strip lengths'):
            slot_display.verify(wrong, plan)

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_independent_mixed_mesh(self):
        from catpart.geometry.export import export_mesh_with_faces
        from examples.interop.mesh_centroid import measure
        from tools.test_long_display228 import _external

        _, raw, report = _render(8, 11, 5)
        nested = read_regions(read_regions(raw)[36].payload)
        scene = nested[12].payload
        check = display_check.check(scene, nested[13].payload)
        self.assertEqual(check['normal_matches'], report['normals'])
        self.assertEqual(_external(scene)[2], 0)
        _, points, triangles, groups = export_mesh_with_faces(raw)
        self.assertEqual((len(points), len(triangles), len(groups)),
                         (report['samples'], report['triangles'], report['faces']))
        self.assertAlmostEqual(measure(points, triangles)['volume_mm3'], report['volume_mm3'])
