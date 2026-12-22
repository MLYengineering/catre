"""Offline controls for the first Pad of the two published circular plates."""
from pathlib import Path
from struct import pack
from unittest import TestCase

from catre.body_modes import modes
from catre.check_document import read_regions
from catre.check_k1 import verify_k1
from catre.foundation import compact
from catre.k59_edit import edit_radius
from catre.lineage import solid_id
from catre.pocket import modes as legacy
from catre.spec_stream import parse, ref

NATIVE = Path(__file__).resolve().parents[1]/'examples/native'


class EndpointTests(TestCase):
    def cases(self):
        for name, rule in [('K5_9', legacy), ('K5_11', modes)]:
            raw = (NATIVE/(name+'.CATPart')).read_bytes()
            region = read_regions(raw)[16]
            stream = parse(region.payload)
            self.assertEqual(verify_k1(raw, blind=True, mode_builder=rule)['dimensions_mm'],
                             [140, 80, 16, 30])
            self.raw, self.region, self.stream, self.rule = raw, region, stream, rule
            yield name

    def change(self, *changes):
        """Replace only the selected EA's bounded link data, keeping byte widths."""
        buf = bytearray(self.raw)
        for ea, old, new in changes:
            row = self.stream.rows[ea-1]
            self.assertEqual(row.data.count(old), 1)
            self.assertEqual(len(old), len(new))
            start = self.region.offset + row.link_end - 1 - len(row.data) + row.data.index(old)
            self.assertEqual(buf[start:start+len(old)], old)
            buf[start:start+len(old)] = new
        return bytes(buf)

    def rejected(self, bad, reason):
        with self.assertRaisesRegex(ValueError, reason):
            verify_k1(bad, blind=True, mode_builder=self.rule)

    def test_links_keep_all_eight_points(self):
        for name in self.cases():
            end, center = [ref(self.stream.words, key) for key in ('EndPoint', 'Center')]
            self.rejected(self.change((21, end, center)), 'Pad endpoint links')
            # A-C-B-D-A crosses at the center. All eight EA serials are still
            # used once. Swapping the two copies of B even preserves every XY.
            for label, edits in [
                ('reused point', [(21, 38, 40)]),
                ('crossing', [(21, 38, 40), (22, 39, 41), (22, 40, 38), (23, 41, 39)]),
                ('same coordinates', [(21, 38, 39), (22, 39, 38)]),
            ]:
                with self.subTest(case=name, control=label):
                    bad = self.change(*[(i, compact(a), compact(b)) for i, a, b in edits])
                    self.rejected(bad, 'Pad endpoint links')
                    if self.rule is legacy:
                        with self.assertRaisesRegex(ValueError, 'Pad endpoint links'):
                            edit_radius(bad, 18)

    def test_wrong_owner_and_coordinates(self):
        for name in self.cases():
            for i in (16, 21, 37):
                for slot in (9, 10):
                    with self.subTest(case=name, owner=i, slot=slot):
                        pos = self.region.offset + self.stream.rows[i-1].link + slot
                        self.assertEqual(self.raw[pos:pos+1], compact(15))
                        self.rejected(self.raw[:pos]+compact(53)+self.raw[pos+1:], 'parent')
            point = self.stream.rows[36]
            pos = self.region.offset + self.region.payload.index(pack('<d', -70),
                                                                point.offset, point.end)
            self.rejected(self.raw[:pos]+pack('<d', -69)+self.raw[pos+8:], 'point/line')

    def test_corner_and_solver_references(self):
        for name in self.cases():
            with self.subTest(case=name):
                # elts and blocs still agree but now join opposite corners.
                edits = []
                for key in ('elts', 'blocs'):
                    prefix = ref(self.stream.words, key)+compact(2)+compact(0)+compact(38)+compact(0)
                    edits.append((46, prefix+compact(39), prefix+compact(41)))
                self.rejected(self.change(*edits), 'Pad corner incidence')
                a, b = [pack('<I', solid_id(self.region.payload, row, self.stream.words))
                        for row in self.stream.rows[44:46]]
                self.rejected(self.change((16, a, b)), 'Pad corner solver')
