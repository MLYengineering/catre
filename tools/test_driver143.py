"""H-143 specification independence, active depth, section and driver controls."""
from importlib.util import find_spec
from struct import pack
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.synchro import STALE, flag_at
from tools import audit78, driver143, features123, key80
from tools.mixed55 import Experiment


def _shipped(key):
    rung = features123.BY_KEY[key]
    return (rung.folder/rung.file).read_bytes()


class Driver(TestCase):
    def test_feature_layouts(self):
        for name, xy, radius, h in [('through', [-22, 13], 7, 16), ('two', [-30, -25], 5, 25),
                                    ('mixed', [-55, -25], 5, 25), ('positioned', [-55, -25], 5, 25)]:
            with self.subTest(case=name):
                self.assertEqual(driver143.read(_shipped(name)), dict(
                    xy_mm=xy, radius_mm=radius, z_mm=[0, h],
                    axis_distances_mm=[55, 25] if name == 'positioned' else []))
        for name in ('blind', 'thread', 'counterbore', 'rect'):
            with self.subTest(case=name), self.assertRaises(ValueError):
                driver143.read(_shipped(name))

    def test_neither_solid_nor_display_needed(self):
        raw = _shipped('positioned')
        data = bytearray(raw)
        for key in (20, 36):
            r = read_regions(raw)[key]
            data[r.offset:r.offset+len(r.payload)] = bytes(len(r.payload))
        self.assertEqual(driver143.read(bytes(data)), driver143.read(raw))

    def test_limit_section_and_driver_controls(self):
        raw = _shipped('positioned')
        e = Experiment(raw)
        cut = e.run()['records'][-1]
        for offset in (cut['length']['offset'], cut['diameter']['offset'],
                       cut['section_points'][0]['span'][0]+1, e.base+e.nodes[119].payload):
            with self.subTest(position=offset), self.assertRaises(ValueError):
                driver143.read(raw[:offset]+pack('<d', 27)+raw[offset+8:])
        for key in (118, 120):
            mode, = [v for v in key80.bindings(e.s) if v['ea'] == key and v['expected'] == 'mode']
            p = e.base+mode['span'][0]-len(key80.TRAILER)-1
            with self.subTest(reference=key), self.assertRaisesRegex(ValueError, 'not driving'):
                driver143.read(raw[:p]+b'\x83'+raw[p+1:])
            pending = bytearray(raw)
            pending[e.base+flag_at(e.rows[key])] |= STALE
            with self.subTest(stale=key), self.assertRaises(ValueError):
                driver143.read(bytes(pending))

    @skipUnless(find_spec('scipy'), 'generating equal-distance K20 controls needs SciPy')
    def test_equal_axes_and_stale_section(self):
        from tools import k20

        raw = k20.build('equal')
        for label, edits in audit78.faults(raw):
            trial = bytearray(raw)
            for pos, data in edits:
                trial[pos:pos+len(data)] = data
            if label == 'other_solid':
                self.assertEqual(driver143.read(bytes(trial)), driver143.read(raw))
            else:
                with self.subTest(fault=label), self.assertRaises(ValueError):
                    driver143.read(bytes(trial))
