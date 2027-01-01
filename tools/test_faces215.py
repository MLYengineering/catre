"""CC0 examples and small in-memory negative controls. No part is written."""
from pathlib import Path
import struct
import unittest

from tools import faces215 as f

ROOT = Path(__file__).resolve().parents[1]
PLATE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
HOLE = (ROOT/'examples/features/K20_positioned.CATPart').read_bytes()


def replace_tag(raw, offset, old, new):
    history = f.dev209.stream(raw, 'CATMFBRP')
    assert raw.count(history) == 1
    p = raw.index(history)+offset
    assert struct.unpack_from('<I', raw, p)[0] == old
    return raw[:p]+struct.pack('<I', new)+raw[p+4:]


class Trace(unittest.TestCase):
    def test_pocket(self):
        item = f.Part(PLATE)
        trace = item.trace(60)
        out = trace['output']
        self.assertEqual((out['serial'], out['result'], out['group']), (61, 85, 537))
        self.assertEqual(f.face_ids(trace['previous']), f.face_ids(item.output(25)))
        self.assertEqual([len(trace[k]['faces']) for k in ('previous', 'feature_group', 'output')],
                         [6, 4, 9])
        self.assertEqual(sum(r['reused_from'] == ['previous'] for r in out['faces']), 5)
        self.assertEqual(sum(r['reused_from'] == ['feature_group'] for r in out['faces']), 3)
        new, = [r for r in out['faces'] if not r['reused_from']]
        self.assertEqual((new['cell'], new['path'][-1], new['sources_from']),
                         (86, 533, {'previous': [49]}))
        for r in out['faces']:
            a, b = r['span']
            self.assertEqual(item.cgm[a+2], 0x5f)
            self.assertLess(a, b)

    def test_hole_previous_is_pocket(self):
        part = f.Part(HOLE)
        trace = part.trace(93)
        self.assertEqual(trace['previous']['serial'], 63)
        self.assertEqual(len(f.face_ids(trace['output'])), 11)
        self.assertEqual(len(f.face_ids(trace['feature_group'])), 4)

    def test_group_only_cannot_identify_a_stage(self):
        part = f.Part(PLATE)
        a, b = part.stage(25), part.output(25)
        self.assertNotEqual(a['group'], b['group'])
        self.assertEqual(f.face_ids(a), f.face_ids(b))
        self.assertNotEqual(a['result'], b['result'])

    def test_equal_count_wrong_member(self):
        stage = f.Part(PLATE).output(60)
        new, = [r for r in stage['faces'] if r['cell'] == 86]
        changed = replace_tag(PLATE, new['cell_tag_offset'], 533, 281)
        self.assertEqual(f.Part(changed).trace(60)['output'], {'open': 'face_mismatch'})

    def test_wrong_group_and_missing_group(self):
        for tag, reason in [(470, 'face_mismatch'), (501, 'group_class'), (0, 'no_group')]:
            with self.subTest(tag=tag):
                changed = replace_tag(PLATE, 1079, 537, tag)
                self.assertEqual(f.Part(changed).trace(60)['output'], {'open': reason})

    def test_ambiguity_is_not_resolved_by_order(self):
        part = f.Part(PLATE)
        part.part.results_of[61].append(80)
        with self.assertRaisesRegex(f.Open, 'ambiguous_group'):
            part.output(60)

    def test_earlier_missing_group_and_repeated_marker(self):
        part = f.Part(PLATE)
        part.part.results_of[61].insert(0, 80)
        part.tags[80] = [(989, 0)]
        self.assertEqual(part.output(60)['history_rows'], 2)
        part.tags[86] = [part.tags[86][0]]*2
        with self.assertRaisesRegex(f.Open, 'cell_tags'):
            part.output(60)

    def test_prior_pending_and_number_only_keep_faces(self):
        expected = f.Part(PLATE).output(60)
        for stem in ('A6_pending', 'A7_number_only'):
            part = f.Part((ROOT/'examples/ablate'/(stem+'.CATPart')).read_bytes())
            self.assertEqual(part.output(60), expected)

    def test_explicit_id_order_and_class(self):
        for family in ('E5', 'AB'):
            chain = f.CHAINS[family]
            ids = [12, 4, 7, 9, 1]
            data = b''.join(bytes([129, 128+t]) for t in ids[1:])
            records = {t: f.Record(k, 2*i, 2*i, 2*i+2) for i, (k, t) in enumerate(zip(chain, ids))}
            self.assertEqual(f.roster(data, family, records, 12), [tuple(ids)])
            records[1] = records[7]
            with self.assertRaisesRegex(f.Open, 'wrong_class'):
                f.roster(data, family, records, 12)
            with self.assertRaisesRegex(f.Open, 'count'):
                f.roster(bytes([130])+data[1:], family, records, 12)

    def test_equal_size_wrong_group_rejected(self):
        # Both groups have four faces. The Hole group cannot replace the Pocket tool.
        item = f.Part(HOLE)
        pocket, hole = item.stage(62), item.stage(93)
        self.assertEqual(len(pocket['faces']), len(hole['faces']))
        changed = replace_tag(HOLE, pocket['result_tag_offset'], pocket['group'], hole['group'])
        modified = f.Part(changed)
        row = modified.trace(62)
        self.assertEqual(row['feature_group'], {'open': 'face_mismatch'})
        self.assertEqual(modified.output(62), item.output(62))
        self.assertFalse(any('feature_group' in face['reused_from'] for face in row['output']['faces']))

    def test_absent_result_never_falls_back_to_tool(self):
        item = f.Part(PLATE)
        item.part.results_of[61] = []
        row = item.trace(60)
        self.assertEqual(row['output'], {'open': 'no_result'})
        self.assertEqual(len(row['feature_group']['faces']), 4)

    def test_bad_span_and_version_are_refused(self):
        part = f.Part(PLATE)
        report = f.dev209.stream(PLATE, 'CATMFBRP')
        changed = bytearray(report)
        struct.pack_into('<I', changed, 17, len(report))
        with self.assertRaises(f.Open):
            f.tags(changed, part.past)
        with self.assertRaisesRegex(f.Open, 'release'):
            f.book(part.cgm, 'R24')
