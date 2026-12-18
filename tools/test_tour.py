"""Offline checks for the public walkthrough."""
import unittest

from tools.tour import REFERENCE, describe, inspect


class TourTests(unittest.TestCase):
    def setUp(self):
        self.rectangle = inspect(REFERENCE.with_name("K5_7.CATPart").read_bytes())
        self.circle = inspect(REFERENCE.read_bytes())

    def test_examples(self):
        output = describe(self.rectangle, self.circle)
        for text in ("K5.7 Pad | 4 lines, 4 distinct endpoint IDs, 8 solver entries",
                     "K5.9 Pad | 4 lines, 8 distinct endpoint IDs, 4 solver entries",
                     "radius 15 mm, linked length 15 mm", "172,131.42", "169,021.24",
                     "unverified"):
            self.assertIn(text, output)

    def test_incomplete(self):
        self.rectangle["Pad"]["unresolved"].append("external_reference")
        with self.assertRaises(ValueError):
            describe(self.rectangle, self.circle)

    def test_conflicting_length(self):
        self.circle["Pocket"]["observed"]["ConstraintDYS.1"]["matches"] = False
        with self.assertRaises(ValueError):
            describe(self.rectangle, self.circle)
