"""H-168 · The inner Hole rims belong to the Pocket floor and stock exit."""
from collections import Counter
from importlib.util import find_spec
from math import sin, tau
from struct import pack
from unittest import TestCase, skipUnless

from catre import display_check, display_mesh, generator
from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.product import Identity


def build(height, floor, first, others):
    part = generator.pad(180, 110, height).rectangular_pocket(50, 30, floor)
    if others:
        part = part.blind_hole(-65, 24, 10, first, number=1)
    if others == 2:
        part = part.blind_hole(-35, 24, 10, 13, number=2)
    return part.floor_hole(10, 4, 10, number=3)._render(Identity(1797811200, 19001))


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class FloorMesh(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {(h, z, n): build(h, z, first, n)
                     for h, z, first in ((20, 6, 8), (24, 9, 12)) for n in range(3)}

    def test_chart_and_rims_follow_the_floor(self):
        for (height, floor, n), raw in self.cases.items():
            with self.subTest(height=height, others=n):
                nested = read_regions(read_regions(raw)[36].payload)
                faces, edges, *_ = display_check.records(nested[13].payload)
                walls = {i for i, (_, chart, _) in enumerate(faces)
                         if chart == (10, 4, (height+floor)/2, 0, 0, -5)}
                self.assertEqual(len(walls), 2)
                rims = [(arc, set(pair)) for _, arc, pair in edges if arc and arc[:2] == (10, 4)]
                self.assertEqual(len(rims), 4)
                for z, direction in ((floor, 255), (height, 1)):
                    pairs = [pair for arc, pair in rims if arc == (10, 4, z, 5)]
                    self.assertEqual(len(pairs), 2)
                    cap, = pairs[0] & pairs[1]
                    self.assertEqual(pairs[0] ^ pairs[1], walls)
                    self.assertEqual(faces[cap][1:], (None, direction))

    def test_refuse_a_wall_extended_through_empty_space(self):
        for (height, floor, n), raw in self.cases.items():
            with self.subTest(height=height, others=n):
                regions = read_regions(raw)
                cgm = regions[20].payload
                chart, = [data for kind, data in objects(cgm).values()
                          if kind == 40 and data.startswith(pack('<2d', 10, 4))]
                self.assertEqual(cgm.count(chart), 1)
                # Reset only the chart midpoint and axial limits. The floor
                # plane, loop references, radius and exit all stay fixed.
                stale = bytearray(chart)
                stale[16:24] = pack('<d', height/2)
                stale[65:81] = pack('<dd', -height/2, height/2)
                with self.assertRaisesRegex(ValueError, 'rim outside horizontal plane'):
                    display_mesh.shell(cgm.replace(chart, stale), regions[23].payload)

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_decoded_signed_horizontal_areas(self):
        from catpart.geometry.export import export_mesh_with_faces

        for (height, floor, n), raw in self.cases.items():
            with self.subTest(height=height, others=n):
                _, points, triangles, _ = export_mesh_with_faces(raw)
                steps = 36 if n == 2 else 48
                self.assertEqual(len(points), 16+2*steps*(n+1))
                self.assertEqual(len(triangles), 2*len(points))
                area = Counter()
                for tri in triangles:
                    (x, y, z), (u, v, b), (p, q, c) = (points[i] for i in tri)
                    if z == b == c:
                        area[z] += ((u-x)*(q-y)-(v-y)*(p-x))/2
                polygon = steps*sin(tau/steps)*25/2
                self.assertAlmostEqual(area[0], -(180*110-50*30-n*polygon), delta=1e-4)
                self.assertAlmostEqual(area[floor], -(50*30-polygon), delta=1e-4)
                self.assertAlmostEqual(area[height], 180*110-polygon, delta=1e-4)
