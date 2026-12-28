"""H-142. Independent display controls on synthetic K20 inputs only."""
from importlib.util import find_spec
from math import dist
from unittest import TestCase, skipUnless

from examples.interop.mesh_centroid import measure
from tools import audit141, mesh142


@skipUnless(find_spec('catpart') and find_spec('vtkmodules'), 'pinned mesh reader and VTK')
class Mesh(TestCase):
    def test_both_rims_and_fixed_pocket(self):
        for h in (25, 27):
            base = audit141.build('base', h)
            for name in ('move', 'move_y'):
                target = audit141.CASES[name]
                row = mesh142.compare(base, audit141.build(name, h), (-55, -25), target, h)
                self.assertEqual(row['fixed_triangles'], 150)
                self.assertLess(dist(row['entry_mm'], target), 1e-5)
                self.assertLess(dist(row['exit_mm'], target), 1e-5)
                self.assertGreater(row['min_cap_triangle_mm2'], 0)

    def test_equal_volume_stale_or_wrong_axis(self):
        base = audit141.build('base', 27)
        for trial in (base, audit141.build('move_y', 27), audit141.build('mirror', 27)):
            with self.assertRaisesRegex(ValueError, 'wrong signed rim'):
                mesh142.compare(base, trial, (-55, -25), (-50, -25), 27)

    def test_crossed_cap_preserves_closed_shell_moments(self):
        from catpart.geometry.export import export_mesh_with_faces

        _, points, triangles, _ = export_mesh_with_faces(audit141.build('move', 27))
        cap = [t for t in triangles if all(points[i][2] == 27 for i in t)]
        # Flip a diagonal in a concave pair, retaining all outside edges.
        pairs = {(i, j): (k, t) for t in cap
                 for i, j, k in (t, t[1:]+t[:1], t[2:]+t[:2])}
        for (i, j), (k, a) in pairs.items():
            if (j, i) not in pairs:
                continue
            u, b = pairs[j, i]
            if (k, u) in pairs or (u, k) in pairs:
                continue
            other = [(i, u, k), (j, k, u)]
            if min(mesh142._areas(points, other, 27)) < 0:
                break
        else:
            self.fail('missing nonconvex pair')
        changed = [t for t in triangles if t not in (a, b)]+other
        self.assertEqual(measure(points, triangles), measure(points, changed))
        with self.assertRaisesRegex(ValueError, 'inverted cap'):
            mesh142._cap(points, [t for t in cap if t not in (a, b)]+other, 27, (-50, -25))
