"""H-174 legacy graph checks using only synthetic specification streams."""
from struct import pack
from unittest import TestCase

from catre._older_graph import decode
from catre.spec_stream import descriptor
from tools.test_links164 import whole
from tools.test_older162 import name, number


def target(encoded):
    # CurrentFeature uses word 4. Leave the field and the other records intact.
    raw = whole(19)
    start = raw.rindex(b'\x37' + number(3) + b'\xfe') + 1
    return raw[:start] + encoded + raw[start+1:]


class LegacyGraph(TestCase):
    def test_exact_descriptor_names_only_the_matching_object(self):
        desc = descriptor('LENGTH')[6:52]
        # Give the length its own descriptor and select it in its link
        # record. Keep the part's descriptor unknown.
        original = whole(19, kind=2)
        for last in (desc[-1], desc[-1] ^ 1):
            payload = desc[:-1] + bytes([last])
            raw = original.replace(b'\xfd'+number(1)+b'\xfe'+number(3)+b'\x96',
                                   b'\xe5'+pack('<I', 46)+payload+number(5)+b'\xfe'+number(3)+b'\x96')
            manager, part, length = decode(raw).nodes
            self.assertEqual(manager.kind, 'CATCatalogManager')
            self.assertIsNone(part.kind)
            self.assertEqual(length.kind, 'LENGTH' if last == desc[-1] else None)
            # The magnitude is explicit, independently of the object type.
            self.assertEqual(length.scalar.kind, 'LENGTH')

    def test_offsets_point_to_encoded_values(self):
        for magic, version in ((b'SPEC', 8), (b'SPEC', 19), (b'OSMN', 22), (b'OSMB', 24)):
            spec = magic + whole(version)[4:]
            g = decode(spec)
            self.assertEqual((g.dialect, g.version), (magic.decode(), version))
            manager, part, length = g.nodes
            self.assertEqual(manager.kind, 'CATCatalogManager')
            self.assertIsNone(part.kind)  # all-zero catalogue descriptor
            self.assertEqual((part.end, length.end), (length.start, spec.index(b'\xde\x04')))
            self.assertEqual((length.serial, length.owner), (3, 2))
            self.assertEqual((length.scalar.kind, length.scalar.value), ('LENGTH', 20.0))
            at = length.scalar.offset
            self.assertEqual(spec[at-1:at+8], b'\xe6' + pack('<d', 20.0))
            ref, = g.references
            self.assertEqual((ref.source, ref.field, ref.targets), (2, 'CurrentFeature', (3,)))
            self.assertEqual((ref.resolution, ref.marker, spec[ref.offset]), ('direct', 0xd4, 0xd4))
            self.assertEqual(g.lineage(3), (length, part))
            self.assertEqual(g.users(3), (ref,))
            self.assertEqual(g.impact(3).objects, (2,))

    def test_compact_scalar_and_empty_reference(self):
        raw = whole(19).replace(b'\xe6'+pack('<d', 20.0), b'\xe7')
        raw = raw.replace(b'\xe8\xd4\x17\x01', b'\xe9\xd4\x17\x00\x01')
        g = decode(raw)
        self.assertEqual(g.nodes[-1].scalar.value, 1.0)
        self.assertIsNone(g.nodes[-1].scalar.offset)
        ref, = g.references
        self.assertTrue(ref.stored_only)
        self.assertEqual(ref.targets, (3,))
        self.assertEqual(g.users(3), ())
        self.assertEqual(g.users(3, include_stored=True), (ref,))
        self.assertEqual(g.impact(3).objects, ())

    def test_list_order_and_unresolved_member(self):
        for last in (2, 9):
            raw = target(number(2) + number(0) + number(3) + number(last))
            ref, = decode(raw.replace(b'\xe8\xd4\x17', b'\xe8\xf4\x17')).references
            self.assertEqual((ref.resolution, ref.targets),
                             ('list', (3, 2)) if last == 2 else ('unresolved', ()))

    def test_indirect_resolution_requires_a_real_field(self):
        # Give Count a reference to 3, then route CurrentFeature through it.
        raw = target(b'\xfd'+number(2)+b'\x38\x38'+number(3))
        raw = raw.replace(name('Count')+number(0)+b'\xe8\xc0\x1c\x01'+number(7),
                          name('Count')+number(7)+b'\xe8\xd4\x17\x01\xfe')
        first, second = decode(raw).references
        self.assertEqual((first.resolution, first.targets), ('indirect', (3,)))
        self.assertEqual(second.resolution, 'direct')
        # A stored link remains on Count but its field is now empty.
        empty_count = raw.replace(number(7)+b'\xe8\xd4\x17', number(7)+b'\xe9\xd4\x17\x00')
        first, second = decode(empty_count).references
        self.assertEqual((first.resolution, first.targets), ('unresolved', ()))
        self.assertTrue(second.stored_only)
        for bad in (number(9), b'\xfd'+number(2)+b'\x37', b'\xfd'+number(2)+b'\x38',
                    b'\x7f'+number(3)*5, b'\xe5'+bytes(4)+number(3)):
            ref, = decode(target(bad)).references
            self.assertEqual((ref.resolution, ref.targets), ('unresolved', ()))

    def test_reject_ambiguous_or_malformed_records(self):
        raw = whole(19)
        for malformed, reason in (
            (raw.replace(b'\xea'+pack('<I', 3), b'\xea'+pack('<I', 2)), 'duplicate serial'),
            (target(number(3) + b'\x37' + number(2)), 'duplicate link'),
            (target(b'\xfd'*33 + number(2) + b'\x37'*33), 'target depth'),
            (whole(19, owner=7), 'missing owner'),
            (raw.replace(pack('<d', 20.0), pack('<d', float('nan'))), 'nonfinite scalar'),
        ):
            with self.assertRaisesRegex(ValueError, reason):
                decode(malformed)
        with self.assertRaises(ValueError):
            decode(raw[:-4])
