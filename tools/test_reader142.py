"""H-142. Synthetic controls sent to the reader over stdin only."""
from os import getenv
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from tools import audit141, reader142

RUST = getenv('CATRE_CADMPEG141')


class Reader(TestCase):
    def test_isolate_each_payload(self):
        for h in (25, 27):
            old, new = (audit141.build(name, h) for name in ('base', 'move'))
            target = read_regions(new)
            for raw, only in zip(reader142.mixed(old, new), (36, 20), strict=True):
                diff = [k for k, v in read_regions(raw).items() if v.payload != target[k].payload]
                self.assertEqual(diff, [only])
                self.assertEqual(read_regions(raw)[only].payload, read_regions(old)[only].payload)

    @skipUnless(RUST, 'optional cadmpeg 1fed334')
    def test_two_sources(self):
        src, dst = (-55, -25), (-50, -25)
        for h in (25, 27):
            old, new = (audit141.build(name, h) for name in ('base', 'move'))
            result = reader142.compare(RUST, old, new, src, dst, h, controls=True)
            self.assertEqual(result['driver'], 'Offset')
            self.assertEqual(result['old_display']['cylinder_and_rim_xy_mm'], list(src))
            self.assertEqual(result['old_cgm']['cgm_and_frame_xy_mm'], list(src))
            for bad in reader142.mixed(old, new):
                with self.assertRaisesRegex(ValueError, 'displaced CGM or display'):
                    reader142.compare(RUST, old, bad, src, dst, h)

    @skipUnless(RUST, 'optional cadmpeg 1fed334')
    def test_y_driver(self):
        old, new = (audit141.build(name, 27) for name in ('base', 'move_y'))
        result = reader142.compare(RUST, old, new, (-55, -25), (-55, -20), 27)
        self.assertEqual(result, dict(driver='Offset#1', rim_xy_mm=[-55, -20]))
