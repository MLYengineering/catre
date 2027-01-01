"""Small invented CGM journals. No CATIA file or native input required."""
import unittest
from struct import pack

from tools import journal210 as j


def sample(e5, count=2, listed=5, second=3, cut=0):
    # The first payload imitates the beginning of another record.
    if e5:
        payload = b'\xe5\r\x03'
        first = pack('<BBB HII', 229, 13, 3, 0x1f4, len(payload), 5)+payload
        last = pack('<BBB HII H', 229, 15, 11, 0xc8, 1, second, 0)+b'x'
        prefix = bytes.fromhex('0300')
        envelope = bytes.fromhex('e50d06010053000000')
    else:
        payload = b'\xb5\x03\x5b'
        first = pack('<BBBBI', 181, 3, 91, len(payload), 5)+payload
        last = pack('<BBBII', 168, 19, 39, 1, second)+b'x'
        prefix = bytes.fromhex('0b00')
        envelope = bytes.fromhex('a8067a54000000')
    v = pack('<I', 1)+b'v'
    blob = v*(1 if e5 else 2)+prefix+bytes([128+count, 129, 128+listed, 23, 0])
    blob += envelope+pack('<I', len(first+last)+cut)+first+last+b'tail'
    return b'\1'+pack('<I', len(blob))+blob


class Journal(unittest.TestCase):
    def test_count_id_order_and_payload(self):
        for e5 in (True, False):
            data = sample(e5)
            h = j.header(data)
            rows = list(j.records(data, h))
            self.assertEqual([r[3] for r in rows], [5, 3])
            self.assertEqual(rows[0][2], rows[1][0])
            self.assertEqual(rows[-1][2], len(data)-4)
            self.assertEqual(j.inspect(data)[1]['resolved_groups'], 1)
            self.assertEqual(j.inspect(data)[1]['decreases'], 1)

    def test_missing_and_wrong_kind_are_distinct(self):
        for e5 in (True, False):
            self.assertEqual(j.inspect(sample(e5, listed=3))[1]['wrong_class'], 1)
            self.assertEqual(j.inspect(sample(e5, listed=4))[1]['missing'], 1)

    def test_bad_boundaries_and_duplicate(self):
        for e5 in (True, False):
            for args in [dict(count=1), dict(count=3), dict(second=5), dict(cut=-1), dict(cut=1)]:
                with self.subTest(e5=e5, args=args), self.assertRaises(ValueError):
                    j.inspect(sample(e5, **args))
            with self.assertRaises(ValueError):
                j.inspect(sample(e5)[:-1])

    def test_mask_and_short_tokens(self):
        self.assertEqual(j.token(bytes.fromhex('280304'), 0), (0x40003, 3))
        for bad in [b'', b'\0', b'\x08', b'\x38ab', b'\x39']:
            with self.assertRaises(ValueError):
                j.token(bad, 0)

    def test_unanchored_envelope(self):
        data = bytearray(sample(True))
        data[10] ^= 16
        with self.assertRaises(ValueError):
            j.inspect(data)

    def test_result_rows_are_a_separate_check(self):
        for version in (10, 11, 12):
            head = pack('<HBII', version, 1, 0, 1)
            body = pack('<BIIHIB', 0, 0, 0, 4, 9, 0)
            body += bytes(2 if version == 10 else 4)
            body += pack('<HHHI', 0, 1, 4, 5)
            if version == 12:
                body += bytes(2)
            report = head+pack('<HII', 2, 1, len(body))+body
            self.assertEqual(j.result_tags(report), [5])
            self.assertEqual(j.inspect(sample(True), report)[1]['listed_presence_mismatch'], 0)
            changed = report.replace(pack('<HI', 4, 5), pack('<HI', 4, 3))
            counts = j.inspect(sample(False), changed)[1]
            self.assertEqual((counts['listed_presence_mismatch'], counts['result_wrong_class']), (1, 1))
            with self.assertRaises(ValueError):
                j.result_tags(report[:-1])
