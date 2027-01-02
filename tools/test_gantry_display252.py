"""H-252. Perforated caps of a synthetic rounded plate, including mixed triangle runs."""
from dataclasses import replace
from functools import lru_cache
from importlib.util import find_spec
from math import pi, sin
from struct import pack
from unittest import TestCase, skipUnless

from catre import section_cgm, section_display
from catre.check_document import read_regions
from catre.machining import Bore
from tools import display232
from tools.test_long_display228 import _plate


def _plan(n, reflected=False):
    plate = _plate(7, False)
    centers = [(x, y) for x in range(-30, 31, 10) for y in (-7, 7)]
    holes = tuple(Bore(2, (x, -y if reflected else y), 4.) for x, y in centers[:n])
    return replace(plate, bores=holes)


@lru_cache(maxsize=2)
def _render(n, reflected=False):
    cgm, solid, _ = section_cgm.build(_plan(n, reflected), rounded_stock=True)
    data, stats = section_display.build(cgm, solid)
    return cgm, solid, data, stats


@skipUnless(find_spec('scipy'), 'requires SciPy')
class GantryDisplay(TestCase):
    def test_smooth_caps_keep_every_chord(self):
        for n in range(8, 14):
            with self.subTest(holes=n):
                _, _, data, stats = _render(n)
                section_display.check_material(_plan(n), stats)
                (view,), failures = display232.read(display232.unpacked(data))
                self.assertFalse(failures)
                volume, torn = display232.volume(view.mesh)
                self.assertEqual(torn, 0)
                # The four outer quadrants make one 24-gon of radius 3.
                # Each bore subtracts a 24-gon of radius 2.
                area = 80*40 - 4*9 + (9-4*n)*12*sin(pi/12)
                self.assertAlmostEqual(volume, 5*area, delta=.002)
                self.assertAlmostEqual(volume, stats['volume_mm3'])
                self.assertEqual(stats['samples'], 56+48*n)
                self.assertEqual(stats['samples'], stats['normals'])
                self.assertEqual(stats['triangles'], 108+100*n)
                self.assertEqual(stats['euler_characteristic'], 2-2*n)

    def test_bad_mixed_cap_cannot_consume_the_next_strip(self):
        _, solid, data, _ = _render(13)
        (view,), _ = display232.read(display232.unpacked(data))
        caps = [f for f in display232.decode_block(view.block)['faces'] if f['kind'] == 0x4b]
        self.assertEqual(len(caps), 2)
        scene = read_regions(data)[12]
        for cap in caps:
            singles, strips = cap['how'][1], cap['how'][2]
            header = bytes((1, 0x4b, singles, strips, 255))+pack('<I', len(cap['ranks']))
            i = scene.offset+scene.payload.index(header)+2
            bad = data[:i]+bytes([singles+1])+data[i+1:]
            with self.assertRaisesRegex(ValueError, 'display strip lengths'):
                section_display._measure(bad, solid, 0)

    def test_equal_volume_stale_bore(self):
        cgm, solid, _, stats = _render(13)
        _, other, data, stale = _render(13, True)
        self.assertEqual(solid, other)
        self.assertAlmostEqual(stale['volume_mm3'], stats['volume_mm3'])
        self.assertNotEqual(stale['bores'], stats['bores'])
        with self.assertRaisesRegex(ValueError, 'drilled display material'):
            section_display.check_material(_plan(13), stale)
        with self.assertRaisesRegex(ValueError, 'stale section display'):
            section_display.verify(cgm, solid, data)
