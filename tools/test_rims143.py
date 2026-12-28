"""H-143. R21 display-only observations from the shipped controls."""
from struct import pack, pack_into
from unittest import TestCase

from catre.check_document import read_regions
from tools import display90, features123, rims143


def _part(key):
    rung = features123.BY_KEY[key]
    return (rung.folder/rung.file).read_bytes()


class Rims(TestCase):
    def test_feature_layouts(self):
        for key, xy, radius, h in [('through', [-22, 13], 7, 16), ('two', [-30, -25], 5, 25),
                                   ('mixed', [-55, -25], 5, 25), ('positioned', [-55, -25], 5, 25)]:
            with self.subTest(key=key):
                self.assertEqual(rims143.read(_part(key)), dict(
                    entry_mm=xy, exit_mm=xy, radius_mm=radius, z_mm=[0, h]))
        for key in ('rect', 'blind', 'thread', 'counterbore'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                rims143.read(_part(key))

    def test_no_model_required(self):
        raw = _part('positioned')
        cut = bytearray(raw)
        for key in (16, 20, 23):
            row = read_regions(raw)[key]
            cut[row.offset:row.offset+len(row.payload)] = bytes(len(row.payload))
        self.assertEqual(rims143.read(bytes(cut)), rims143.read(raw))

    def test_compact_counts_are_opt_in_and_checked(self):
        scene = read_regions(read_regions(_part('through'))[36].payload)[12].payload
        start = scene.index(b'\x95\xff')+41
        with self.assertRaisesRegex(ValueError, 'wide count'):
            display90._coordinates(scene, start)
        _, _, end = display90._coordinates(scene, start, compact=True)
        for stop in (start+11, end-1):
            with self.assertRaises(ValueError):
                display90._coordinates(scene[:stop], start, compact=True)

    def test_stale_arc_chart_sample_or_endpoint(self):
        raw = _part('positioned')
        # Absolute offsets on K20. Keep all other records, including the solid.
        for at, fmt, value in [(57633, '>f', -50), (57714, '>f', -50),
                               (57148, '>f', -50), (53143, '<f', float('nan')),
                               (53159, '<f', -59), (56710, '<f', -50)]:
            with self.subTest(at=at), self.assertRaises(ValueError):
                data = bytearray(raw)
                pack_into(fmt, data, at, value)
                rims143.read(bytes(data))

    def test_twisted_strip_keeps_every_sample_and_edge(self):
        data = bytearray(_part('positioned'))
        data[55732], data[55748] = data[55748], data[55732]
        with self.assertRaisesRegex(ValueError, 'wall strip'):
            rims143.read(bytes(data))

    def test_crossed_seams_keep_every_endpoint(self):
        data = bytearray(_part('positioned'))
        # Exchange only the two exit ranks on the vertical seam edges.
        self.assertEqual((data[56466], data[56470]), (95, 1))
        data[56466], data[56470] = data[56470], data[56466]
        with self.assertRaisesRegex(ValueError, 'seam coverage'):
            rims143.read(bytes(data))

    def test_both_rims_are_measured_separately(self):
        from tools.display142 import _replace

        raw = _part('positioned')
        outer = read_regions(raw)
        nested = read_regions(outer[36].payload)
        scene, reps = (bytearray(nested[i].payload) for i in (12, 13))
        # Deliberately separate the exit by 5 mm. Store explicit triples so
        # the exit samples no longer share the entry samples' XY prefix.
        inner = scene.index(b'\x95\xff')
        start = inner+41
        points, fields, _ = display90._coordinates(scene, start)
        for i, (x, y, z) in enumerate(points):
            if x < -20 and x != -90 and z == 25:
                points[i] = (x+5, y, z)
        off = outer[36].offset
        for at in (57687, 57714):
            pack_into('>f', reps, at-off-nested[13].offset, -50)
        for at, x in ((56695, -45), (56710, -55)):
            pack_into('<f', scene, at-off-nested[12].offset, x)
        at, words = fields[-1]
        scene[start+11:at+4*words] = (bytes((len(points)+3)//4)+b'\xff'+pack('<I', len(points)*3)
                                     + b''.join(pack('<3f', *p) for p in points))
        pack_into('<I', scene, inner+2, len(scene)-inner-6)
        pack_into('<I', scene, 2, len(scene)-2)
        display = _replace(nested, {12: bytes(scene), 13: bytes(reps)}, True)
        from tools import consistency143
        result = consistency143.inspect(_replace(outer, {36: display}, False))
        self.assertEqual((result['status'], result['outlier']), ('disagree', 'display'))
        self.assertEqual(result['differences']['entry_vs_exit'], ['x'])
        self.assertEqual(result['differences']['cgm_vs_display'], ['exit_x'])
        row = result['display']
        self.assertEqual(row['entry_mm'], [-55, -25])
        self.assertEqual(row['exit_mm'], [-50, -25])
