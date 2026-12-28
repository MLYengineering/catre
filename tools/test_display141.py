"""H-141. Offline display edits on generated, synthetic K20 inputs only."""
from struct import pack
from unittest import TestCase

from catre.check_document import read_regions
from tools import audit141, display141 as d


class Display(TestCase):
    @classmethod
    def setUpClass(cls):
        sources = {case: audit141.build(case, 25) for case in audit141.CASES}
        cls.trials = {case: (raw, d.rebuild(raw, 25, 27)) for case, raw in sources.items()}

    def test_exact_display_and_inverse(self):
        for case, (raw, raised) in self.trials.items():
            with self.subTest(case=case):
                region = read_regions(raised)[36]
                self.assertTrue(region == read_regions(audit141.build(case, 27))[36])
                self.assertTrue(d.rebuild(raised, 27, 25) == raw)
                diff = [i for i, (a, b) in enumerate(zip(raw, raised, strict=True)) if a != b]
                self.assertEqual(len(diff), 113)
                self.assertTrue(all(region.offset <= p < region.offset+len(region.payload) for p in diff))

    def test_omit_each_scalar(self):
        for case, (raw, raised) in self.trials.items():
            sites = d._plan(raw, 25, 27)
            self.assertEqual(len(sites), 97)
            for p in sites:
                broken = raised[:p]+raw[p:p+4]+raised[p+4:]
                with self.subTest(case=case, at=p), self.assertRaises(ValueError):
                    d._plan(broken, 27, 25)

    def test_unchanged_or_wrong_center(self):
        raw, _ = self.trials['base']
        with self.assertRaisesRegex(ValueError, 'stock bounds'):
            d.rebuild(raw, 27, 25)
        with self.assertRaisesRegex(ValueError, 'unsupported display height'):
            d.rebuild(raw, 25, 31)
        # Flip the X coordinate on one half of the stored cylinder chart.
        charts = [at-8 for at, word in d._plan(raw, 25, 27).items() if word == pack('>f', 13.5)]
        self.assertEqual(len(charts), 2)
        p = charts[0]
        self.assertEqual(raw[p:p+4], pack('>f', -55))
        mixed = raw[:p]+pack('>f', 55)+raw[p+4:]
        with self.assertRaisesRegex(ValueError, 'through wall'):
            d.rebuild(mixed, 25, 27)
