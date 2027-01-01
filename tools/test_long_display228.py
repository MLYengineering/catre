"""H-228. Keep the chords when a section display outgrows byte ranks."""
from dataclasses import replace
from functools import lru_cache
from importlib.util import find_spec
from math import pi, sin
from struct import pack, unpack_from
from types import SimpleNamespace
from unittest import TestCase, skipUnless

from catre import section_cgm, section_display
from catre.check_document import read_regions
from catre.display_check import check
from catre.machining import Bore, Plan
from catre.scope import count
from catre.section_profile import Corner


def _plate(n, sharp):
    profile = ((-40, -20), (40, -20), (40, 20), (-40, 20))
    if sharp:
        profile = ((-40, -20), (32, -20), (40, -12), (40, 12), (32, 20), (-40, 20))
    corners = tuple(Corner(p, 0. if sharp else 3.) for p in profile)
    centers = ((-30, -6), (-10, -6), (10, -6), (30, -6), (-20, 6), (0, 6), (20, 6))
    holes = tuple(Bore(2, p, 4.) for p in centers[:n])
    return Plan(5., corners, (), holes, (), ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.)))


@lru_cache(maxsize=6)
def _render(n, sharp):
    cgm, solid, _ = section_cgm.build(_plate(n, sharp))
    data, stats = section_display.build(cgm, solid)
    return cgm, solid, data, stats


def _rank_offset(scene, stats, *, edge):
    """Find a genuine reference to point 256 within a wall or edge run."""
    _, _, end = section_display._samples(scene)
    p = end+9
    for _ in range(stats['faces']):
        kind, runs = scene[p+1:p+3]
        total = count(scene, p+4)
        p += (8 if kind == 66 else 20)+runs
        refs = unpack_from(f'>{total}H', scene, p)
        if not edge and kind == 66 and 256 in refs:
            return p+2*refs.index(256)
        p += 2*total
    p += 8*stats['faces']
    if edge:
        edges = scene[p+2]
        p += 3
        for _ in range(edges):
            size = scene[p+1]
            p += 2
            refs = unpack_from(f'>{size}H', scene, p)
            if 256 in refs:
                return p+2*refs.index(256)
            p += 2*size
    raise AssertionError('missing point rank 256')


def _external(scene):
    from catpart.geometry.composite import decode_composite_store
    from catpart.geometry.pool import scan_pool_groups
    span = SimpleNamespace(body_lo=0, body_hi=len(scene))
    pools, kinds = scan_pool_groups(scene, 0, len(scene))
    return decode_composite_store(scene, span, pools, kinds)[:3]


@skipUnless(find_spec('scipy'), 'requires SciPy')
class LongDisplay(TestCase):
    def test_chords_and_signed_material(self):
        for sharp in (False, True):
            for n in (5, 6, 7):
                with self.subTest(sharp=sharp, holes=n):
                    cgm, solid, data, stats = _render(n, sharp)
                    self.assertEqual(section_display.verify(cgm, solid, data), stats)
                    self.assertEqual(stats['bores'], sorted([*h.center, 4.] for h in _plate(n, sharp).bores))
                    self.assertEqual(stats['euler_characteristic'], 2-2*n)
                    self.assertEqual(stats['samples'], (12 if sharp else 56)+48*n)
                    self.assertEqual(stats['normals'], (0 if sharp else 56)+48*n)
                    self.assertEqual(stats['triangles'], (20 if sharp else 108)+100*n)
                    # The stock loses two bevels or four rounded corners.
                    loss = 64 if sharp else 9*(4-12*sin(pi/12))
                    area = 80*40-loss-48*n*sin(pi/12)
                    self.assertAlmostEqual(stats['volume_mm3'], 5*area, delta=.001)

    def test_wide_points_and_short_normal_count(self):
        # A larger radius needs 28 chords to stay within the sag limit.
        centers = ((0, -10), (0, 10), (20, -10), (20, 10))
        holes = (Bore(2, (-23, 0), 24.),) + tuple(Bore(2, p, 4.) for p in centers)
        cgm, solid, _ = section_cgm.build(replace(_plate(5, True), bores=holes))
        data, stats = section_display.build(cgm, solid)
        self.assertEqual((stats['samples'], stats['normals'], stats['triangles']), (260, 248, 536))
        self.assertLess(stats['max_sag_mm'], .076)
        scene = read_regions(data)[12].payload
        self.assertEqual(scene[192:198], b'\xff'+pack('<I', 260)+b'\xf8')

    def test_lost_high_byte_in_wall(self):
        _, solid, data, stats = _render(7, False)
        region = read_regions(data)[12]
        i = region.offset+_rank_offset(region.payload, stats, edge=False)
        self.assertEqual(data[i:i+2], b'\x01\x00')
        bad = data[:i]+b'\0'+data[i+1:]
        with self.assertRaisesRegex(ValueError, 'section radial normal'):
            section_display._measure(bad, solid, 0)

    def test_lost_high_byte_in_edge_fails_replay(self):
        cgm, solid, data, stats = _render(7, False)
        region = read_regions(data)[12]
        i = region.offset+_rank_offset(region.payload, stats, edge=True)
        self.assertEqual(data[i:i+2], b'\x01\x00')
        bad = data[:i]+b'\0'+data[i+1:]
        with self.assertRaisesRegex(ValueError, 'stale section display'):
            section_display.verify(cgm, solid, bad)

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_independent_facets_and_edge_adjacency(self):
        from catpart.geometry.composite import parse_strip_records
        from examples.interop.mesh_centroid import measure
        for sharp, n in ((True, 5), (True, 6), (False, 5), (False, 7)):
            with self.subTest(sharp=sharp, holes=n):
                _, _, data, stats = _render(n, sharp)
                regions = read_regions(data)
                scene = regions[12].payload
                report = check(scene, regions[13].payload)
                self.assertEqual(report['normal_matches'], stats['normals'])
                records, _ = parse_strip_records(scene, 0, len(scene), stats['samples'])
                self.assertEqual(len(records), stats['faces'])
                self.assertEqual({r[5] for r in records}, {1 if sharp and n == 5 else 2})
                points, triangles, degenerate = _external(scene)
                self.assertEqual((len(points), len(triangles), degenerate),
                                 (stats['samples'], stats['triangles'], 0))
                self.assertEqual({i for tri in triangles for i in tri}, set(range(len(points))))
                self.assertAlmostEqual(measure(points, triangles)['volume_mm3'], stats['volume_mm3'])

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_lost_high_byte_in_edge_preserves_external_mesh(self):
        _, _, data, stats = _render(7, False)
        regions = read_regions(data)
        scene = regions[12].payload
        i = _rank_offset(scene, stats, edge=True)
        self.assertEqual(scene[i:i+2], b'\x01\x00')
        bad = scene[:i]+b'\0'+scene[i+1:]
        self.assertEqual(_external(bad), _external(scene))
        with self.assertRaisesRegex(ValueError, 'face adjacency'):
            check(bad, regions[13].payload)
