"""Synthetic regression controls plus the optional private R21 comparison."""
from contextlib import redirect_stdout
from dataclasses import replace
from importlib.util import find_spec
from io import StringIO
import json
from math import pi
import os
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre import editor
from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.k59_measure import measure
from catre.synchro import STALE, flag_at
from tools import ancestry105, mesh133, regen133 as r, topology133 as topology
from tools.test_returned import change_dimension_only, change_mode_only, change_solver_id

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'examples/native/K5_13.CATPart'
PENDING = ROOT/'examples/ablate/A6_pending.CATPart'
A7 = ROOT/'examples/ablate/A7_number_only.CATPart'
BASE, A6 = SOURCE.read_bytes(), PENDING.read_bytes()
RECORD = json.loads((ROOT/'state/h133.json').read_text())
TWIN = os.getenv('CATRE_TWIN133')
MESH = find_spec('catpart') is not None
SOLID = find_spec('cadquery') is not None


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.facts = r.rebuild(BASE, A6)

    def test_driver_moves_the_wire_result_and_display(self):
        # The synchronized reader deliberately refuses the stale profile links.
        old = r.pending131.report(A6)['generated']['radius_mm']
        self.assertEqual(old, dict(length=18, circle=15, cgm=15, scene=15, surfaces=15))
        self.assertEqual(set(measure(self.raw)['radius_mm'].values()), {18})
        self.assertEqual(self.facts['markers'], 14)
        self.assertFalse(self.facts['native_edit_verified'])
        for key in ('allocations', 'changed_allocations', 'topology', 'radius_mm', 'flags',
                    'clearance_mm', 'roof_mm', 'volume_mm3', 'centroid_z_mm'):
            self.assertEqual(self.facts[key], RECORD[key])
        self.assertNotEqual(read_regions(self.raw)[2].name, read_regions(A6)[2].name)
        self.assertEqual(editor.inspect(self.raw)['editable_mm'],
                         {'pocket.depth': 10, 'pocket.radius': 18})

    def test_second_target_uses_the_driver_and_leaves_the_r18_protocol_fixed(self):
        pending = change_dimension_only(A6, 18, 20)
        self.assertFalse(r.returned.pending_length_matches_resave(BASE, pending))
        raw, facts = r.rebuild(BASE, pending)
        self.assertAlmostEqual(facts['volume_mm3'], 179200-pi*400*10, places=5)
        self.assertEqual(set(measure(raw)['radius_mm'].values()), {20})
        self.assertEqual(set(measure(raw)['depth_mm'].values()), {10})
        self.assertEqual(facts['topology'], self.facts['topology'])
        edited = editor.edit(self.raw, 'pocket.radius', 20)
        self.assertEqual(topology.projection(edited), topology.projection(raw))
        self.assertEqual(set(measure(edited)['radius_mm'].values()), {20})

    def test_unchanged_unmarked_switched_off_and_conflicting_inputs(self):
        for i, raw in enumerate((BASE, A7.read_bytes(), change_mode_only(A6, 0x83),
                                 change_solver_id(A6), self.raw,
                                 change_dimension_only(A6, 18, 15),
                                 change_dimension_only(A6, 18, 40))):
            with self.subTest(case=i), self.assertRaises(r.returned.ERRORS):
                r.rebuild(BASE, raw)
        off = (ROOT/'examples/ablate/A5_all_off.CATPart').read_bytes()
        with self.assertRaisesRegex(ValueError, 'activity'):
            r.rebuild(off, A6)
        with self.assertRaises(ValueError):
            r.rebuild(BASE, A6, uid=r.k513.IDENTITY)

    def test_two_paths_and_stale_or_wrong_depth_counterexamples(self):
        _, roots, old = topology.projection(A6)
        result = topology.resize(old, 15, 18)
        self.assertEqual((roots, result), topology.projection(self.raw)[1:])
        self.assertEqual(topology.resize(result, 18, 15), old)
        self.assertEqual(len(result), 423)
        self.assertEqual(sum(a != b for a, b in zip(old, result, strict=True)), 18)
        self.assertTrue(all(a[:3] == b[:3] for a, b in zip(old, result, strict=True)))
        for stale in (A6, r.k513.build(radius=18, depth=9)[0]):
            with self.assertRaisesRegex(ValueError, 'solid or adjacency'):
                r.compare(self.raw, stale)

    def test_swapped_arc_parents_change_no_cgm_or_mesh_bytes(self):
        regions = read_regions(self.raw)
        history, cgm = regions[23], regions[20]
        a, b = ancestry105.trace(history.payload, objects(cgm.payload))
        broken = bytearray(self.raw)
        for left, right in ((a, b), (b, a)):
            pack_into('<I', broken, history.offset+left['offset'], right['parent'])
        bad = bytes(broken)
        self.assertEqual(measure(self.raw), measure(bad))
        with self.assertRaises(ValueError):
            topology.inspect(bad)

    def test_correct_wall_does_not_clear_stale_reference_flags(self):
        a = r.pad125.Snapshot(self.raw)
        operation = a.e.rows[a.e.chain[1].operation]
        for i, pos in [(12, a.product_offset), (16, flag_at(operation))]:
            broken = bytearray(self.raw)
            broken[a.regions[i].offset+pos] ^= STALE
            with self.subTest(region=i), self.assertRaisesRegex(ValueError, 'pending reference'):
                r.compare(self.raw, bytes(broken))

    def test_bad_mapping_and_incomplete_regeneration_stop_the_build(self):
        with patch.object(topology, 'resize', side_effect=lambda old, *args: old):
            with self.assertRaisesRegex(ValueError, 'CGM disagreement'):
                r.rebuild(BASE, A6)
        with self.assertRaises(ValueError):
            topology._map_limits(b'wrong')

    def test_cli_writes_an_exclusive_copy_and_keeps_paths_private(self):
        with TemporaryDirectory() as name:
            path = Path(name)/'new.CATPart'
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(r.main([str(SOURCE), str(PENDING), '--output', str(path)]), 0)
                data = path.read_bytes()
                self.assertEqual(set(measure(data)['radius_mm'].values()), {18})
                self.assertEqual(r.main([str(SOURCE), str(PENDING), '--output', str(path)]), 2)
                self.assertEqual(path.read_bytes(), data)
                self.assertEqual(r.main([str(SOURCE), str(path)+'-absent']), 2)
                self.assertNotIn(name, out.getvalue())

    @skipUnless(MESH, 'optional pinned mesh reader')
    def test_group_order_winding_and_group_membership(self):
        from catpart.geometry.export import export_mesh_with_faces
        _, v, t, g = export_mesh_with_faces(self.raw)
        result = mesh133.analyze(v, t, g[::-1], 18)
        self.assertEqual(result['group_order'], self.facts['mesh']['group_order'][::-1])
        i = next(i for i, tri in enumerate(t) if all(v[k][2] == 0 for k in tri))
        flipped = list(t)
        flipped[i] = t[i][::-1]
        with self.assertRaises(ValueError):
            mesh133.analyze(v, flipped, g, 18)
        a, b = g[0].triangles, g[1].triangles
        swapped = [replace(g[0], triangles=(b[0], *a[1:])),
                   replace(g[1], triangles=(a[0], *b[1:])), *g[2:]]
        with self.assertRaisesRegex(ValueError, 'face group'):
            mesh133.analyze(v, t, swapped, 18)
        self.assertTrue(r.compare(self.raw, self.raw)['display_clean'])

    @skipUnless(SOLID, 'optional CadQuery')
    def test_independent_solid_and_stale_wall(self):
        self.assertEqual(r.solid_check(self.raw, 18), [0, 0])
        with self.assertRaisesRegex(ValueError, 'solid difference'):
            r.solid_check(A6, 18)


@skipUnless(TWIN and MESH, 'authorized R21 return and pinned mesh reader')
class NativePair(TestCase):
    def test_updated_reference_warning_blocks_output_but_preserves_the_measurements(self):
        base, pending, updated = (Path(TWIN)/f'twin_{s}.CATPart'
                                  for s in ('resave', 'pending', 'updated'))
        with TemporaryDirectory() as name, redirect_stdout(StringIO()) as out:
            path = Path(name)/'new.CATPart'
            args = [str(base), str(pending), '--against', str(updated), '--output', str(path)]
            if SOLID:
                args.append('--solid')
            self.assertEqual(r.main(args), 1)
            self.assertFalse(path.exists())
            self.assertNotIn(TWIN, out.getvalue())
            expected = json.loads(json.dumps(RECORD))
            if not SOLID:
                del expected['solid_difference_mm3'], expected['comparison']['solid_difference_mm3']
            self.assertEqual(json.loads(out.getvalue()), expected)
        with self.assertRaisesRegex(ValueError, 'mesh quality'):
            mesh133.inspect(updated.read_bytes(), 18)

    def test_same_reference_mode_corruption_in_both_saves(self):
        pair = [change_mode_only((Path(TWIN)/f'twin_{s}.CATPart').read_bytes(), 0x83)
                for s in ('resave', 'pending')]
        with self.assertRaisesRegex(ValueError, 'driving'):
            r.rebuild(*pair)
