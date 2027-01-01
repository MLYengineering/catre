"""H-207. Forecast and match, with swapped orientation and equal volume as controls. Standard library only."""
import json
from math import dist
import os
from pathlib import Path
import unittest

from tools import brep206, radius207 as r

ROOT = Path(__file__).resolve().parents[1]


def part(name):
    return brep206.shown((ROOT/'examples'/name).read_bytes())[1]


class Forecast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = r.session2()

    def test_twelve_edits(self):
        self.assertEqual(sorted(self.rows), ['E01', 'E05', 'E08', 'E09', 'E11', 'E16', 'E18', 'E20', 'E22', 'E24', 'E26', 'E31'])
        for name, row in self.rows.items():
            with self.subTest(name):
                self.assertTrue(row['same_boundary'] and row['forecast']['walls_as_named'])
                self.assertEqual((row['radius_changed'], row['carrier_moved'], row['only_trim_changed'],
                                  row['corners_moved'], row['planes_turned']), (2, 0, 2, 4, 0))
                self.assertLess(row['forecast']['corner_error_mm'], 1e-12)
                self.assertLess(row['forecast']['volume_error_mm3'], 1e-9)
                for seen in row['catia'].values():
                    self.assertLess(seen['volume_error_mm3'], 1e-8)
                    self.assertLess(seen['centroid_error_mm'], 1e-12)

    def test_pending_is_still_the_old_body(self):
        """The states are told apart: the old body misses CATIA's updated volume by the whole change."""
        for name, row in self.rows.items():
            old, new = row['volume_mm3']
            self.assertGreater(abs(new-old), 100, name)


class Controls(unittest.TestCase):
    def test_shipped_state_with_the_new_solid(self):
        """A3 holds the 18 mm solid behind the 15 mm specification. A7 holds the number 18 and the 15 mm solid."""
        before, ahead, number = (part('ablate/'+n) for n in ('A4_pocket_off.CATPart', 'A3_solid_ahead.CATPart', 'A7_number_only.CATPart'))
        plan = r.forecast(before, 15, 18)
        good, stale = r.compare(before, ahead, plan), r.compare(before, number, plan)
        self.assertLess(good['forecast']['corner_error_mm'], 1e-12)
        self.assertFalse(stale['forecast']['walls_as_named'])
        self.assertAlmostEqual(stale['forecast']['corner_error_mm'], 3, 9)
        self.assertEqual((stale['radius_changed'], stale['untouched']), (0, 9))

    def test_turned_orientation_has_no_match(self):
        """Run one face the other way round: same faces, same neighbours, no oriented match."""
        before = part('features/K13_blind.CATPart')
        a, b = r.boundary(before), r.boundary(before)
        far = lambda x, y: dist(before.places[a.start[x]], before.places[b.start[y]])
        self.assertTrue(any(True for _ in r.matches(a, b, far)))
        face = next(t for t, loops in b.loops.items() if len(loops) == 2)
        back = {y: x for x, y in b.ring.items()}
        for d in [d for d in b.ring if d[0] == face]:
            b.ring[d] = back[d]
        self.assertFalse(any(True for _ in r.matches(a, b, far)))

    def test_equal_volume_moved_bore(self):
        """K20 and its moved bore keep volume, graph and every carrier class. Position tells."""
        import io, zipfile
        with zipfile.ZipFile(io.BytesIO(r.PACKAGE.read_bytes())) as box:
            a, b = (brep206.shown(box.read(f'E27_{s}.CATPart'))[1] for s in ('original', 'edited'))
        out = r.compare(a, b)
        self.assertAlmostEqual(*out['volume_mm3'], 7)
        self.assertTrue(out['same_boundary'])
        self.assertEqual((out['radius_changed'], out['carrier_moved'], out['corners_moved']), (0, 2, 4))
        self.assertGreater(dist(*out['centroid_mm']), .02)

    def test_other_boundary_is_refused(self):
        blind, through = part('features/K13_blind.CATPart'), part('features/K14_through.CATPart')
        self.assertEqual(r.compare(blind, through), dict(same_boundary=False))

    def test_radius_does_not_name_a_wall(self):
        two = part('features/K18_two_holes.CATPart')
        with self.assertRaisesRegex(brep206.Open, 'more than one cylinder'):
            r.forecast(two, 5, 6)
        self.assertEqual(len(r.forecast(two, 5, 6, (-65., -25., 0.)).faces), 2)
        with self.assertRaisesRegex(brep206.Open, 'no cylinder'):
            r.forecast(two, 9, 10)

    def test_record_matches(self):
        kept = json.loads((ROOT/'state/h207.json').read_text())['session2']
        fresh = r.session2()
        self.assertEqual({k: [v[x] for x in ('faces', 'untouched', 'radius_mm', 'layout')] for k, v in kept.items()},
                         {k: [v[x] for x in ('faces', 'untouched', 'radius_mm', 'layout')] for k, v in fresh.items()})


@unittest.skipUnless(os.getenv('CATRE_DEV206'), 'no development parts')
class Native(unittest.TestCase):
    def test_height_pair(self):
        out = r.native(os.environ['CATRE_DEV206'])
        self.assertEqual([out[k] for k in ('same_boundary', 'faces', 'radius_changed', 'carrier_moved', 'only_trim_changed',
                                           'untouched', 'corners_moved', 'planes_turned')], [True, 23, 0, 1, 6, 16, 6, 0])


class Together(unittest.TestCase):
    def test_two_radii_of_one_body(self):
        """A pocket and a bore in K19, forecast at once, against the sum of both single forecasts."""
        h = part('features/K19_pocket_hole.CATPart')
        one, two = r.forecast(h, 15, 18), r.forecast(h, 5, 7)
        both = r.forecasts(h, [(15, 18, None), (5, 7, None)])
        now = h.integrate()['volume']
        self.assertAlmostEqual(both.volume-now, one.volume+two.volume-2*now, 8)
        self.assertEqual(len(both.faces), 4)
        self.assertEqual(sorted(both.radius.values()), [7, 7, 18, 18])


@unittest.skipUnless(os.getenv('CATRE_N504'), 'no public revision pairs')
class Saves(unittest.TestCase):
    """Both bodies of a pair were written by CATIA."""
    def test_pairs_with_only_radii(self):
        rows = r.saves(os.environ['CATRE_N504'])
        for name, walls, trims, corners in (('part of 68 faces, one bore', 2, 2, 4), ('sleeve, its bore', 2, 2, 4),
                                            ('tube, outside and inside', 4, 2, 8)):
            row = rows[name]
            self.assertEqual((row['radius_changed'], row['only_trim_changed'], row['corners_moved'], row['carrier_moved']),
                             (walls, trims, corners, 0))
            self.assertTrue(row['forecast']['walls_as_named'])
            self.assertLess(row['forecast']['corner_error_mm'], 1e-12)
            self.assertLess(row['forecast']['volume_error_mm3'], 1e-9)
        row = rows['two cross bores through two walls']
        self.assertEqual((row['forecast_refused'], row['same_boundary'], row['radius_changed']), ('wall is not cut square', True, 8))


if __name__ == '__main__':
    unittest.main()
