"""H-131. Omission, wrong-driver, cached-geometry and optional private-pair checks."""
from contextlib import redirect_stdout
from dataclasses import replace
from importlib.util import find_spec
from io import StringIO
import json
from math import pi
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre.construct import integer
from catre.k59_measure import measure
from tools import k24, pending131 as p
from tools.test_returned import change_dimension_only

ROOT = Path(__file__).resolve().parents[1]
BASE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
RECORD = json.loads((ROOT/'state/h131.json').read_text())
TWIN = os.getenv('CATRE_TWIN131')


def changed(data, at, patch):
    return data[:at] + patch + data[at+len(patch):]


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = p._Plan(BASE, 'MechanicalTool')
        cls.pending = p.build()
        cls.unmarked = p.build(marked=False)
        cls.fresh = p.k513.build(radius=18)[0]

    def test_only_the_driver_advances(self):
        report = p.report(self.pending)
        self.assertEqual(report, {k: v for k, v in RECORD.items() if k != 'native_pair'})
        self.assertFalse(report['native_edit_verified'])
        self.assertEqual(report['generated']['radius_mm'],
                         dict(length=18, circle=15, cgm=15, scene=15, surfaces=15))
        self.assertEqual(set(measure(self.fresh)['radius_mm'].values()), {18})
        result = p.twin124.pending(BASE, self.pending)
        self.assertTrue(result['holds'] and result['retained_operands_and_spread'])
        self.assertFalse(result['strict_binding'])
        self.assertEqual((result['reference_markers_changed'], result['flags_changed']), (14, 9))
        before, after = map(p.read_regions, (BASE, self.pending))
        self.assertEqual([i for i in before if before[i].payload != after[i].payload], [12, 16])

    def test_reverse_every_changed_byte_separately(self):
        diff = [i for i, (x, y) in enumerate(zip(BASE, self.pending, strict=True)) if x != y]
        self.assertEqual(len(diff), 27)
        for i in diff:
            with self.subTest(offset=i), self.assertRaises(p.pad125.ERRORS):
                self.plan.compare(changed(self.pending, i, BASE[i:i+1]))

    def test_number_only_and_other_edits(self):
        self.assertEqual(self.unmarked, change_dimension_only(BASE, 15, 18))
        self.assertFalse(p.returned.pending_length_matches_resave(BASE, self.unmarked))
        pad = k24.edit(BASE, 20, epoch=1900000000)[0]
        for trial in (BASE, self.unmarked, pad, self.fresh):
            with self.assertRaises(p.pad125.ERRORS):
                self.plan.compare(trial)
        with self.assertRaises(p.pad125.ERRORS):
            p._Plan(self.unmarked, 'MechanicalTool')

    def test_binding_alone_misses_product_collision_and_time(self):
        a = self.plan.before
        pos = a.regions[16].offset
        product = a.regions[12].offset+a.product_offset
        clock = pos+self.plan.clock
        for trial in (changed(self.pending, product, BASE[product:product+1]),
                      changed(self.pending, pos+self.plan.pos, integer(a.product_id)),
                      changed(self.pending, clock, BASE[clock:clock+5])):
            self.assertTrue(p.returned.pending_length_matches_resave(BASE, trial))
            with self.assertRaises(ValueError):
                self.plan.compare(trial)

    def test_extra_changes_and_rebound_id(self):
        a = self.plan.before
        f = self.plan.markers[a.e.owners[self.plan.length], 'values']
        start = a.regions[16].offset + f.offset
        trial = bytearray(self.pending)
        trial[start-2] ^= 1
        self.assertFalse(p.returned.pending_length_matches_resave(BASE, bytes(trial)))
        with self.assertRaises(p.pad125.ERRORS):
            self.plan.compare(bytes(trial))
        for i in (12, 16, 20, 23, 30, 36):
            trial = bytearray(self.pending)
            trial[a.regions[i].offset+len(a.regions[i].payload)-1] ^= 1
            with self.subTest(region=i), self.assertRaises(p.pad125.ERRORS):
                self.plan.compare(bytes(trial))

    def test_separate_generated_identity(self):
        uid = replace(p.k513.IDENTITY, nonce=41071)
        source = p.k513.build(uid=uid)[0]
        candidate = p.build(uid)
        self.assertNotEqual(source, BASE)
        self.assertTrue(p.returned.pending_length_matches_resave(source, candidate))
        with self.assertRaises(p.pad125.ERRORS):
            self.plan.compare(candidate)

    def test_exclusive_publication_and_private_path(self):
        with TemporaryDirectory() as name, redirect_stdout(StringIO()) as out:
            path = Path(name)/'pending.CATPart'
            self.assertEqual(p.main(['--output', str(path)]), 0)
            self.assertEqual(path.read_bytes(), self.pending)
            path.write_bytes(b'keep')
            self.assertEqual(p.main(['--output', str(path)]), 2)
            self.assertEqual(path.read_bytes(), b'keep')
            self.assertEqual(p.main(['--twin', name]), 2)
            self.assertNotIn(name, out.getvalue())

    @skipUnless(find_spec('cadquery'), 'optional CadQuery')
    def test_solid_volume_before_and_after_a_separate_full_rebuild(self):
        from tools.audit48 import recorded
        for raw, radius in [(BASE, 15), (self.pending, 15), (self.fresh, 18)]:
            pad, pocket = recorded(raw)
            self.assertAlmostEqual(pad.Volume(), 179200, places=6)
            self.assertAlmostEqual(pocket.Volume(), 179200-pi*radius**2*10, places=6)

    @skipUnless(find_spec('catpart'), 'optional catpart-parser')
    def test_cached_mesh(self):
        from catpart.geometry.export import export_mesh_with_faces
        points, triangles = export_mesh_with_faces(self.pending)[1:3]
        self.assertEqual((len(points), len(triangles)), (104, 204))
        self.assertEqual((points, triangles), tuple(export_mesh_with_faces(BASE)[1:3]))


@skipUnless(TWIN, 'local authorized resave and pending files')
class NativePair(TestCase):
    def test_pair_and_product_controls(self):
        folder = Path(TWIN)
        actual = p.observe_twin(folder)
        if actual['display_matches'] is None:
            self.skipTest('catpart-parser needed for the reordered native display')
        self.assertEqual(actual, RECORD['native_pair'])
        plan = p._Plan((folder/'twin_resave.CATPart').read_bytes(), 'HybridBody')
        pending = (folder/'twin_pending.CATPart').read_bytes()
        self.assertNotIn((3, 'ResultOUT'), plan.markers)
        self.assertFalse(actual['next_after_product'])
        for i, at, mask in plan.bits():
            data = bytearray(pending)
            data[plan.before.regions[i].offset+at] ^= mask
            with self.assertRaises(p.pad125.ERRORS):
                plan.compare(bytes(data))
