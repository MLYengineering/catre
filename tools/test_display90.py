"""Independent geometry and malformed display controls for H-090."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from struct import pack_into
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from tools import display90 as d

ROOT = Path(__file__).resolve().parents[1]
DEV = os.getenv('CATRE_DEV48')
COHORT = os.getenv('CATRE_DEV83')
PAIR = d.PAIRS['version']


class SyntheticTests(TestCase):
    def test_select_duplicate_on_primary_face(self):
        points = [(1, 0, 0), (1, 0, 0), (0, 1, 0)]
        self.assertEqual(d.face_rank(points, {0, 2}, 1), 0)
        self.assertEqual(d.face_rank(points, {1, 2}, 0), 1)
        for ambiguous in ({0, 1}, {2}):
            with self.assertRaisesRegex(ValueError, 'ambiguous seam'):
                d.face_rank(points, ambiguous, 1)

    def test_facet_lengths_and_ranks(self):
        # A smooth triangle strip over four distinct ranks.
        raw = bytes(4) + bytes((0, 4, 2, 10, 1, 1, 66, 1, 255))
        strip = bytearray(raw + d.LE(4) + bytes((4, 1, 2, 0, 3)) + bytes(8))
        faces, end = d._facets(strip, 0, 4)
        self.assertEqual((faces, end), ([set(range(4))], len(strip)))
        with self.assertRaisesRegex(ValueError, 'face ranks'):
            d._facets(strip, 0, 3)
        strip[len(raw)] = 3
        with self.assertRaisesRegex(ValueError, 'facet extent'):
            d._facets(strip, 0, 4)


@skipUnless(DEV and all((Path(DEV)/k).is_file() for k in PAIR), 'local version pair')
class VersionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = [(Path(DEV)/k).read_bytes() for k in PAIR]

    def test_outer_context_has_no_display_dependency(self):
        region = read_regions(self.after)[36]
        without = bytearray(self.after)
        without[region.offset:region.offset+len(region.payload)] = bytes(len(region.payload))
        context = d.save_from_outer(without)
        self.assertEqual(d.predict(self.before, save=context), region.payload)
        self.assertNotEqual(d.predict(self.before), region.payload)
        with self.assertRaisesRegex(ValueError, 'parameter set'):
            d.predict(self.after)

    def test_wrong_height_and_seam(self):
        outer = read_regions(self.before)[36]
        inner = read_regions(outer.payload)
        bad = bytearray(self.before)
        pack_into('<f', bad, outer.offset+inner[9].offset+47, 26)
        with self.assertRaisesRegex(ValueError, 'stock bounds'):
            d.predict(bytes(bad))
        # Same XYZ and a different incident face. A coordinate-only check misses this.
        bad = bytearray(self.before)
        bad[outer.offset+inner[12].offset+4458] -= 1
        with self.assertRaisesRegex(ValueError, 'primary face'):
            d.predict(bytes(bad))

    @skipUnless(find_spec('catpart'), 'comparison reader')
    def test_measured_geometry_and_bytes(self):
        expected = json.loads((ROOT/'state/h090.json').read_text())
        self.assertEqual(d.audit(Path(DEV)), expected['version'])


class CohortTests(TestCase):
    @skipUnless(COHORT and find_spec('catpart') and
                all((Path(COHORT)/digest).is_file() for digest in
                    json.loads((ROOT/'state/h083_before.json').read_text())['files']),
                'local H-083 inputs and comparison reader')
    def test_parameter_set_and_order_controls(self):
        expected = json.loads((ROOT/'state/h090.json').read_text())
        self.assertEqual(d.cohort(Path(COHORT)), expected['cohort'])
