"""Archived observations, CC0 plate and offline Pad height controls."""
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
import struct
import unittest

from tools import save220 as m

PLATE = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()


class Observations(unittest.TestCase):
    def test_returned_controls(self):
        report = m.archive()
        self.assertEqual(report['first_to_resave']['CGMGeom']['state'], 'identical')
        self.assertEqual(report['edited_to_reopened']['CATMFBRP']['bytes_changed'], 4)
        self.assertEqual(len(report['pad_controls']), 4)
        for row in report['pad_controls'].values():
            self.assertTrue(row['solid_identical'] and row['report_identical'])
            self.assertEqual(row['first_up_to_date'], ['true', 'false', 'true', 'true'])
            first, pending, updated, reopened = row['volume_mm3']
            self.assertEqual(first, pending)
            self.assertNotEqual(pending, updated)
            self.assertEqual(updated, reopened)

    def test_plate(self):
        a = m.Snapshot(PLATE, 25)
        self.assertEqual((a.limits, a.span), ((16, 0), 16))
        self.assertTrue(a.current)
        self.assertFalse(any(m.compare(a, a)['changed'].values()))

    def test_no_single_group_on_plate(self):
        self.assertEqual(m.locate(PLATE), [])

    def test_non_pad(self):
        with self.assertRaisesRegex(ValueError, 'not_pad'):
            m.Snapshot(PLATE, 60)

    def test_no_evidence_from_identical_files(self):
        a = m.Snapshot(PLATE, 25)
        with self.assertRaisesRegex(ValueError, 'no_geometric_witness'):
            m.trial(a, a, a, a, a)

    def test_e5_and_older_ab(self):
        tail = (1., 1., -8., 8., -3., 3.)
        a = struct.pack('<B3dB8d', 128, 1, 2, 3, 0x1d, 1, 1, *tail)
        b = struct.pack('<B15d', 128, 1, 2, 3, 0, 1, 0, 0, 0, 1, *tail)
        self.assertEqual(m.plane(a, 'E5'), ((1, 2, 3), (1, 0, 0)))
        self.assertEqual(m.plane(a, 'E5'), m.plane(b, 'AB'))
        with self.assertRaises(ValueError):
            m.plane(a[:-1], 'E5')

    def test_parallel_axes_and_infinite_coordinates(self):
        for origin, mask in [(float('inf'), 0xee), (0., 0xf6)]:
            data = struct.pack('<3dB2d', origin, 0, 0, mask, 1, 1)
            with self.assertRaisesRegex(ValueError, 'plane_frame'):
                m.plane(data, 'compact')

    def test_two_start_faces(self):
        part = m.Part(PLATE)
        tool = part.stage(25)
        for f in tool['faces']:
            cell = part.past['cells'][f['cell']]
            if cell['key'] == '2':
                cell['key'] = '1'
        with self.assertRaisesRegex(ValueError, 'ambiguous_cap'):
            m.thickness(part, tool)

    def test_wrong_owner(self):
        a = m.Snapshot(PLATE, 25)
        b = deepcopy(a)
        b.keys = b.keys[1:]
        with self.assertRaisesRegex(ValueError, 'identity_or_driver'):
            m.compare(a, b)


@unittest.skipUnless(find_spec('scipy'), 'offline generator requires SciPy')
class Witness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from catre import generator
        from tools import pending149

        def build(height, width=140):
            plate = generator.pad(width, 80, height).pocket(15, 10)
            return plate.build(identity=generator.Identity(1797670000, 39713))[0]

        raw = build(16)
        cls.first = m.Snapshot(raw, 25)
        cls.pending = m.Snapshot(pending149.apply(raw, {29: 20.}), 25)
        cls.changed = m.Snapshot(build(20), 25)
        cls.wider = m.Snapshot(build(16, 150), 25)
        cls.restored = m.Snapshot(build(16), 25)

    def test_first_length_changed_but_geometry_did_not(self):
        self.assertEqual(self.pending.limits[0], 20)
        self.assertEqual(self.pending.span, 16)
        self.assertTrue(self.pending.marked)
        with self.assertRaisesRegex(ValueError, 'stale_or_spacing_mismatch'):
            m.trial(self.first, self.first, self.first, self.pending, self.restored)

    def test_height_changed_with_unchanged_report(self):
        r = m.trial(self.first, self.first, self.first, self.changed, self.restored)
        delta = r['versus_original']['changed']
        self.assertFalse(delta['changed']['CATMFBRP'])
        self.assertTrue(delta['changed']['CGMGeom'])
        self.assertTrue(delta['same_tool_tuple_ids'])
        self.assertFalse(delta['same_spacing'])
        self.assertEqual(r['states']['changed']['cap_spacing_mm'], 20)
        self.assertFalse(r['native_verified'])

    def test_simulated_group_appearance(self):
        start = deepcopy(self.first)
        start.separate, start.solid = False, None
        r = m.trial(start, start, start, self.changed, self.restored)
        self.assertEqual(r['first_observed_in_edit_branch'], 'changed')
        self.assertFalse(r['states']['save']['separate_solid'])
        self.assertTrue(r['states']['restored']['separate_solid'])

    def test_unrestored_length(self):
        with self.assertRaisesRegex(ValueError, 'control_changed'):
            m.trial(self.first, self.first, self.first, self.changed, self.changed)

    def test_wrong_profile_same_height(self):
        with self.assertRaisesRegex(ValueError, 'sketch_changed'):
            m.trial(self.first, self.wider, self.first, self.changed, self.restored)

    def test_return_release_and_marker(self):
        changed = deepcopy(self.changed)
        changed.release = 'R19'
        with self.assertRaisesRegex(ValueError, 'mixed_returns'):
            m.trial(self.first, self.first, self.first, changed, self.restored)
        changed = deepcopy(self.changed)
        changed.current = False
        with self.assertRaisesRegex(ValueError, 'stale_or_spacing_mismatch'):
            m.trial(self.first, self.first, self.first, changed, self.restored)

    def test_group_already_present_before_rebuild(self):
        start = deepcopy(self.first)
        start.separate, start.solid = False, None
        r = m.trial(start, self.first, self.first, self.changed, self.restored)
        self.assertEqual(r['separate_group_appears_in'], ['save', 'update', 'changed', 'restored'])
        self.assertFalse(r['native_verified'])
