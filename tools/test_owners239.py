"""Small byte layouts and in-memory counterexamples for H-239."""
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest

from tools import allowance239 as z, owners239 as m


PLATE = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()


def compact(records, count=None):
    journal = b''.join(records)
    prefix = (struct.pack('<I', 1)+b'x')*2+b'\xb5\x77'
    prefix += bytes([128+(len(records) if count is None else count), 129, 133])
    prefix += b'\x17\0\xa8\x06\x7a'+struct.pack('<II', 79, len(journal))
    return b'\1'+struct.pack('<I', len(prefix)+len(journal))+prefix+journal


class Framing(unittest.TestCase):
    def test_backward_step_skips_previous(self):
        raw = compact([b'\xb2\x13\x5b\1\x15\x80', b'\xb2\3\x27\0\3',
                       b'\xb2\3\x27\0\7'])
        records, ids, backward, extended = m.compact(raw)
        self.assertEqual(list(records), [5, 4, 2])
        self.assertEqual((ids, backward, extended), ((5,), 2, 0))

    def test_wide_delta_and_opaque_bytes(self):
        raw = compact([b'\xb3\3\x27\0\4\x80', b'\xb5\x0b\x5e\1\6\x7a\x70\x70\x80'])
        records, _, back, extra = m.compact(raw)
        self.assertEqual((back, extra), (1, 1))
        self.assertEqual(list(records), [128, 5])
        self.assertEqual(raw[records[5].payload:records[5].end], b'\x80')

    def test_step_to_existing_id(self):
        with self.assertRaisesRegex(m.f.Open, 'allocation_id'):
            m.compact(compact([b'\xb2\3\x27\0\x15', b'\xb2\3\x27\0\5', b'\xb2\3\x27\0\3']))

    def test_count_is_independent_of_size(self):
        with self.assertRaisesRegex(m.f.Open, 'count'):
            m.compact(compact([b'\xb2\3\x27\0\x15']*2, 1))

    def test_no_short_extended_frame(self):
        with self.assertRaisesRegex(m.f.Open, 'allocation'):
            m.compact(compact([b'\xb2\x0b\x5e\0\5']))

    def test_example_agrees_with_older_reader(self):
        x = m.Document(PLATE)
        family, records, _ = m.f.book(x.cgm, x.release)
        self.assertEqual((x.family, x.records), (family, records))

    def test_pointer_can_contain_type_marker(self):
        b = bytearray(m.dev209.stream(PLATE, 'CATPrtCont'))
        original = m.f.rows187.Spec(bytes(b))
        pos = original.types_at
        # The earlier candidate has no valid dictionary behind it.
        b[pos-10:pos-8] = b'\x7c\x0c'
        self.assertEqual(m.Sections(bytes(b)).spans, original.spans)


class Owners(unittest.TestCase):
    def setUp(self):
        self.x = m.Document(PLATE)

    def test_result_key_and_chain(self):
        obs = m.inspect(self.x)
        row, = obs['shown']
        self.assertEqual([o['kind'] for o in row['owners']],
                         ['Solid', 'Pocket', 'MechanicalTool', 'MechanicalPart'])
        self.assertEqual((row['serial'], row['key'], row['group']), (61, 85, 537))
        self.assertEqual(len(row['volumes'][536]), 9)
        self.assertTrue(obs['same_volumes'])

    def test_last_group_cannot_silence_a_result(self):
        self.x.listed = (232,)
        obs = m.inspect(self.x)
        self.assertFalse(obs['same_volumes'])
        self.assertEqual(obs['last_missing'], 1)
        self.assertEqual(obs['shown'][0]['serial'], 61)

    def test_partial_membership_leaves_face_unnamed(self):
        self.x.past['results'][85]['cells'].pop()
        row, = m.inspect(self.x)['shown']
        self.assertEqual(sum(f['cell'] is None for f in row['volumes'][536]), 1)

    def test_competing_scope(self):
        rows = m.roots227.report_rows(self.x.report)
        at = 11+sum(len(row) for key, row in rows.items() if key < 47)
        self.x.report = self.x.report[:at+25]+b'\1'+self.x.report[at+26:]
        self.x.tags[47] = self.x.tags[85]
        with self.assertRaisesRegex(m.f.Open, 'shown_claim'):
            m.inspect(self.x)

    def test_hidden_row_without_a_tag_is_separate(self):
        self.x.tags[47] = []
        self.assertEqual(m.inspect(self.x)['hidden_without_tag'], 1)
        self.x.tags[85] = []
        with self.assertRaisesRegex(m.f.Open, 'shown_tag'):
            m.inspect(self.x)

    def test_cycle(self):
        self.x.part.rows[60][1]['owner'] = 61
        with self.assertRaisesRegex(m.f.Open, 'owner_cycle'):
            m.inspect(self.x)

    def test_many_children_in_a_group(self):
        x = SimpleNamespace(family='E5', cgm=bytes([132, 129, 130, 131, 132]),
                            records={9: m.f.Record(0x1f4, 0, 0, 5)})
        for i in range(1, 5):
            x.records[i] = m.f.Record(0x20d, 0, 0, 0)
        self.assertEqual(m.groups(x, [9]), {9: [1, 2, 3, 4]})
        del x.records[3]
        with self.assertRaisesRegex(m.f.Open, 'mixed_group'):
            m.groups(x, [9])


class Clipping(unittest.TestCase):
    def test_linear_section(self):
        points = ((0, 0, 0, 1), (10, 0, 0, 1))
        a, b = z.restrict(points, .25, .75)
        self.assertAlmostEqual(a[0], 2.5)
        self.assertAlmostEqual(b[0], 7.5)
        with self.assertRaisesRegex(m.f.Open, 'trim'):
            z.restrict(points, .2, 1.01)

    def test_two_axis_partial_rectangle(self):
        # A bilinear surface with interior knots in both directions.
        knots = (0, 0, .5, 1, 1)
        poles = tuple(tuple((u, v, u*v, 1) for v in (0, .5, 1)) for u in (0, .5, 1))
        surface = SimpleNamespace(domain=(0, 1, 0, 1), degree=(1, 1), flat=(knots, knots),
                                  poles=poles, at=lambda u, v: (u, v, u*v))
        boxes = list(z.trimmed(surface, (.25, .75, .125, .625)))
        self.assertEqual(len(boxes), 4)
        self.assertEqual(z.env.envelope(boxes), (.25, .75, .125, .625, .03125, .46875))
        surface.at = lambda u, v: (u, v, 0.)
        with self.assertRaisesRegex(m.f.Open, 'trim_crosscheck'):
            list(z.trimmed(surface, (.25, .75, .125, .625)))

    def test_rational_curve_preserves_weight(self):
        curve = ((0, 0, 0, 1), (4, 0, 0, 2), (0, 0, 0, 1))
        point = z.restrict(curve, .5, 1)[0]
        self.assertEqual(point, (2, 0, 0, 1.5))
        self.assertAlmostEqual(z.env.xyz(point)[0], 4/3)


class Reach(unittest.TestCase):
    def test_axis_reversal_and_scale(self):
        low, high = (z.pole(12, 3, sign, .4) for sign in (-1, 1))
        self.assertAlmostEqual(low+high, 24)
        self.assertAlmostEqual(high-12, 3*z.pole(0, 1, 1, .4))
        self.assertGreater(high, 15)

    def test_bad_cap(self):
        for bad in (0., -1., 2.):
            with self.assertRaisesRegex(m.f.Open, 'cap'):
                z.pole(0, 1, 1, bad)


if __name__ == '__main__':
    unittest.main()
