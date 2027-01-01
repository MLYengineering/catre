"""H-202. All adverse controls are in memory."""
from pathlib import Path
import struct
import unittest

from catre.check_document import read_regions
from tools import ranges202 as r

NATIVE = Path(__file__).resolve().parents[1]/'examples/native'


class RangeTests(unittest.TestCase):
    def test_strict_reader_and_physical_partition(self):
        for name in ('K5_7', 'K5_9', 'K5_11', 'K5_12', 'K5_13'):
            with self.subTest(name=name):
                raw = (NATIVE/(name+'.CATPart')).read_bytes()
                counts, ranges = r.inventory(raw)
                self.assertEqual(counts['gaps'], 0)
                self.assertEqual(sum(v for k, v in counts.items() if k.startswith('bytes.')), len(raw))
                recovered = {}
                for start, end, _, seq, logical in ranges:
                    if seq is not None:
                        recovered.setdefault(seq, []).append((logical, raw[start:end]))
                self.assertEqual({i: b''.join(v for _, v in sorted(chunks))
                                  for i, chunks in recovered.items()},
                                 {i: row.payload for i, row in read_regions(raw).items()})

    def test_backward_split_inside_field(self):
        spans = [(0, 1, 'opaque'), (1, 4, 'field'), (4, 5, 'opaque')]
        pieces = list(r.chunks(spans, [(0, 2, 95), (2, 5, 65)]))
        self.assertEqual(pieces, [(95, 96, 'opaque', 0), (96, 97, 'field', 1),
                                  (65, 67, 'field', 2), (67, 68, 'opaque', 4)])

    def test_gap_and_overlap(self):
        active = [(93, 100, 8), (64, 90, 2)]
        self.assertEqual(list(r.partition(64, 100, active, None)),
                         [(64, 90, 2), (90, 93, None), (93, 100, 8)])
        with self.assertRaises(ValueError):
            list(r.partition(64, 100, active+[(89, 92, 3)], None))

    def test_first_record_has_both_lengths(self):
        tail = bytearray(170)
        struct.pack_into('>II', tail, 64, 106, 1)
        struct.pack_into('>I', tail, 146, 1)
        r.EXTENT.pack_into(tail, 150, 90, 3, 3, 0, 0)
        self.assertTrue(r.check_first(tail, [(90, 93)]))
        for i in (67, 71, 149, 153, 157, 161, 165, 169):
            altered = tail.copy()
            altered[i] ^= 1
            with self.subTest(byte=i), self.assertRaises(ValueError):
                r.check_first(altered, [(90, 93)])

    def test_insert_gap_and_detect_false_length(self):
        raw = (NATIVE/'K5_13.CATPart').read_bytes()
        off, size = struct.unpack_from('>II', raw, 8)
        tail = bytearray(raw[off:])
        # Insert a gap before the catalog. No active payload moves.
        gap = b'abc'
        tail[150:150] = r.EXTENT.pack(off, 3, 3, 0, 0)
        struct.pack_into('>I', tail, 64, 106)
        struct.pack_into('>I', tail, 146, 1)
        struct.pack_into('>I', tail, 31, len(raw)+23)
        struct.pack_into('>I', tail, len(tail)-12, size+20)
        made = bytearray(raw[:off]+gap+tail)
        struct.pack_into('>II', made, 8, off+3, size+20)
        counts, intervals = r.inventory(made)
        self.assertEqual(counts['nonzero_gaps'], 1)
        self.assertIn((off, off+3, 'inactive', None, None), intervals)
        made[off+3+157] ^= 1
        with self.assertRaisesRegex(ValueError, 'disagrees'):
            r.inventory(made)

    def test_ordinary_reader_misses_bad_logical_offset(self):
        raw = bytearray((NATIVE/'K5_13.CATPart').read_bytes())
        cat = r.profile98.be(raw[8:12])
        key = cat+64+r.profile98.be(raw[cat+64:cat+68])+87
        entry = key+2+int.from_bytes(raw[key:key+2], 'little')
        raw[entry+85+15] ^= 1
        self.assertTrue(r.profile98.entries(raw))
        with self.assertRaisesRegex(ValueError, 'logical extent'):
            r.inventory(raw)
