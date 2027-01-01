"""The synthetic control for the sense of a thin fillet, examples/interop/torus_sense.py."""
import unittest

from examples.interop.torus_sense import readings


class ThinFillet(unittest.TestCase):
    def test_centroid_turns_where_the_sagitta_exceeds_the_tube(self):
        for side, turned in ((6, False), (12, False), (24, True)):
            centroid, corners = readings(249.8, .2, side)
            self.assertEqual(centroid < 0, turned, side)
            self.assertGreater(corners, .9)

    def test_a_thick_fillet_is_safe(self):
        self.assertGreater(readings(245., 5., 24)[0], .9)


if __name__ == '__main__':
    unittest.main()
