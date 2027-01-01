"""H-193. Shipped generated parts and the record. The corpus check runs only where the local index is."""
import json
from pathlib import Path
import unittest

from catre.synchro import STALE, SYNCED
from tools import graft172, unbuilt193

ROOT = Path(__file__).resolve().parents[1]
HOST = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
DONOR = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
RECORD = json.loads(unbuilt193.RECORD.read_text())
AT_TARGET = 'open|identifier of the target|target up to date'


def without_reason(raw):
    p = unbuilt193.State.of(raw)
    return [x for x in p.open_inputs() if p.reason(*x) is None]


class Shipped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made, _ = graft172.transplant(HOST, DONOR, 'Pocket_Circle')
        cls.first = unbuilt193.State.of(HOST).doc.count+1
        cls.settled = unbuilt193.settle(cls.made, cls.first)

    def test_a_built_part_has_a_result_for_every_feature(self):
        for raw in (HOST, DONOR):
            p = unbuilt193.State.of(raw)
            self.assertEqual(p.unread, 0)
            self.assertEqual(p.pending_class(), 'up to date')
            self.assertEqual(len(p.features()), 2)
            self.assertTrue(all(p.scopes(p.target(s, 'ResultOUT')[0]) for s in p.features()))
            self.assertEqual(p.unsolved()+p.never_built(), [])
            self.assertTrue(all(s in p.objects for s in p.history))
            self.assertEqual(without_reason(raw), [])

    def test_the_moved_feature_is_seen_as_never_built(self):
        found = unbuilt193.describe(self.made)
        self.assertEqual(found['state'], 'a feature was never built')
        self.assertEqual([x['name'] for x in found['features_never_built']], ['Pocket_Circle'])
        self.assertEqual([x['name'] for x in found['sketches_never_solved']], ['Sketch_Circle'])

    def test_what_the_transplant_leaves_that_catia_does_not(self):
        never = unbuilt193.compare(self.made)['never_seen']
        self.assertIn('Limit.Length|stale|'+AT_TARGET, never)
        self.assertIn('SketchSupport|up to date|no result', never)
        self.assertEqual(len(without_reason(self.made)), 8)

    def test_settled_changes_marks_and_identifiers_only(self):
        self.assertEqual(len(self.settled), len(self.made))
        self.assertEqual(without_reason(self.settled), [])
        a, b = unbuilt193.State.of(self.made), unbuilt193.State.of(self.settled)
        self.assertEqual(list(a.objects), list(b.objects))
        for s, o in a.objects.items():
            other = b.objects[s]
            self.assertEqual(a.links[s]['links'], b.links[s]['links'])
            self.assertEqual(o.get('value'), other.get('value'))
            self.assertEqual(o['flag'] & ~STALE, other['flag'] & ~STALE)
            self.assertEqual([(f['name'], f['marker'] & ~SYNCED, f['value']) for f in o['fields']],
                             [(f['name'], f['marker'] & ~SYNCED, f['value']) for f in other['fields']])
            if s < self.first:
                self.assertEqual(o['ident'], other['ident'])
        idents = [o['ident'] for o in b.objects.values() if o['ident']]
        self.assertEqual(len(idents), len(set(idents)))
        self.assertEqual(b.pending_class(), 'a feature was never built')
        self.assertNotIn('SketchSupport|up to date|no result', unbuilt193.compare(self.settled)['never_seen'])

    def test_settle_refuses_a_part_without_a_pending_feature(self):
        with self.assertRaises(unbuilt193.Refused):
            unbuilt193.settle(HOST, 1)

    def test_an_input_opened_by_hand_is_found(self):
        """The counterexample: the mark taken from one reference of a part that is up to date."""
        p = unbuilt193.State.of(HOST)
        pad = next(s for s in p.features() if p.kind(s) == 'Pad')
        raw = bytearray(HOST)
        at = raw.find(p.doc.data)+p.fields[pad]['EndLimit']['marker_at']
        raw[at] &= ~SYNCED & 0xff
        self.assertEqual(without_reason(bytes(raw)), [(pad, 'EndLimit')])

    def test_a_broken_history_does_not_read(self):
        from tools import profile98
        blob = next(e['payload'] for e in profile98.catalog(DONOR)[0] if e['type'] == 'CATMFBRP')
        self.assertIsNotNone(unbuilt193.history(blob))
        self.assertIsNone(unbuilt193.history(blob[:200]))
        self.assertIsNone(unbuilt193.history(blob[:7]+b'\xff\xff\0\0'+blob[11:]))
        self.assertIsNone(unbuilt193.history(b''))


class Record(unittest.TestCase):
    def test_the_numbers_the_note_stands_on(self):
        parts, back = RECORD['parts'], RECORD['recoveries']
        self.assertEqual(parts['pending feature that is on']['rows']-parts['pending feature that is on, with an older result']['rows'], 1)
        off = 'off, the feature before has a result'
        self.assertEqual(parts[off]['rows'], parts[off+': a result with the cells of the one before']['rows'])
        self.assertEqual(parts['open input without a reason, at a Solid'], parts['open input: no reason'])
        self.assertNotIn('a feature was never built', RECORD['pending'])
        self.assertEqual(back['all: recoveries']['count'], RECORD['next_save']['pending, then up to date']['pairs'])
        self.assertEqual(back['objects: of them built in the next save, never built before']['count'], 1)
        self.assertFalse(RECORD['catia_tested'])
        new = {k: v['features'] for k, v in RECORD['new_in_a_pending_save'].items()}
        self.assertEqual(new, {'up to date, has a result': 67, 'stale, has a result': 2, 'stale, no result': 1})
        self.assertEqual(RECORD['writers']['pending edit']['such_inputs'], 0)
        self.assertEqual(RECORD['writers']['transplant, settled']['such_inputs'], 0)

    def test_names_come_from_three_producers(self):
        seen = {}
        for k, (_, _, producers) in RECORD['states'].items():
            seen.setdefault(k.split('|')[0], []).append(producers)
        self.assertGreater(len(seen), 100)
        self.assertTrue(all(v[2] <= 50 for v in RECORD['states'].values()))

    def test_no_state_opens_a_dimension_that_was_seen(self):
        for name in ('Limit.Length', 'Hole.Diameter', 'RectPattern.Step1', 'SolveManager.AbsoluteAxis', 'SketchSupport.GenerElts'):
            self.assertNotIn(f'{name}|stale|{AT_TARGET}', RECORD['states'])


class Corpus(unittest.TestCase):
    def test_r20_again(self):
        from tools import corpus187
        if not (corpus187.SPEC/'corpus.json').exists():
            self.skipTest('the public parts are not here')
        off = passes = 0
        for r in corpus187.parts({'R20'}).values():
            try:
                p = unbuilt193.State.of((ROOT/'work'/r['file']).read_bytes())
            except (ValueError, IndexError):
                continue
            if p.part is None or p.history is None:
                continue
            self.assertEqual(p.never_built(), [])
            self.assertTrue(all(p.reason(*x) for x in p.open_inputs()))
            for s in p.features():
                mine, before = p.scopes(p.target(s, 'ResultOUT')[0]), p.scopes(p.target(s, 'ResultIN')[0])
                if p.active(s) == 0 and not p.stale(s) and before:
                    off += 1
                    passes += any(set(a['nodes']) == set(b['nodes']) for a in mine for b in before)
        self.assertEqual(off, passes)
        self.assertGreater(off, 0)


if __name__ == '__main__':
    unittest.main()
