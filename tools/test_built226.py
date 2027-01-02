"""H-226. Shipped plates, E29, a tree without results, one control for each stream and for each single link.

The public checks run only where the local index is. Nothing here starts CATIA.
"""
from collections import defaultdict
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

from tools import built226, catalog151, graft172, names190
from tools.built226 import FINE, GAP, NAMES, STREAMS, Part, breaks, check, found_in, streams

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads(built226.RECORD.read_text())
POCKET = 60                     # in K5.13. The Pad is 25
raw = lambda name: (ROOT/'examples'/(name+'.CATPart')).read_bytes()


def with_stream(held, stream, data):
    out = defaultdict(list, held)
    out[NAMES[stream]] = [] if data is None else [data]
    return out


def of(report, serial):
    return next(f for f in report['features'] if f['serial'] == serial)


class Built(unittest.TestCase):
    def test_shipped_plates(self):
        for name, kinds in (('ladder/L1_block', ['Pad']), ('native/K5_13', ['Pad', 'Pocket']), ('features/K14_through', ['Pad', 'Hole']),
                            ('features/K18_two_holes', ['Pad', 'Hole', 'Hole']), ('features/K20_positioned', ['Pad', 'Pocket', 'Hole'])):
            with self.subTest(name):
                found = check(raw(name))
                self.assertEqual([(f['kind'], f['state']) for f in found['features']], [(k, FINE) for k in kinds])
                self.assertEqual((found['verdict'], found['between_the_streams'], found['leads'], found['not_read']), (FINE, {}, {}, {}))
                self.assertTrue(found['checked'] and found['not_checked'])
                self.assertFalse(found['catia_tested'])

    def test_the_two_habits_our_plates_do_not_have(self):
        wrong = 'faces, edges or corners with the wrong mark for shown'
        self.assertEqual(check(raw('ladder/L1_block'))['habits'], {wrong: 2})
        self.assertEqual(check(raw('native/K5_13'))['habits'], {wrong: 2, 'the head of the history names no result': 1})
        self.assertIn('there is no preview', check(raw('features/K14_through'))['habits'])
        self.assertEqual(RECORD['survey']['habits'], {})            # no public part breaks any

    def test_a_block_has_the_numbers_of_the_ring(self):
        p = Part(streams(raw('ladder/L1_block')))
        self.assertEqual((sum(map(len, p.history.values())), len(p.cells)), (10, 37))
        self.assertEqual({(r['results'], r['cells']) for r in RECORD['rings_r21']}, {(10, 37)})

    def test_what_it_does_not_see(self):
        """A mesh or a solid of other dimensions with the same faces: names agree, shapes do not."""
        for name in ('ablate/A1_display', 'ablate/A2_solid_behind'):
            self.assertEqual(check(raw(name))['verdict'], FINE)

    def test_a_feature_switched_off_is_not_judged(self):
        self.assertEqual([f['state'] for f in check(raw('ablate/A4_pocket_off'))['features']], [FINE, 'off'])
        self.assertEqual([f['state'] for f in check(raw('ablate/A8_no_solid'))['features']], ['off', 'off'])


class NotBuilt(unittest.TestCase):
    """One control per stream. L1 is the same block without the pocket, as the save before the pocket was made."""
    @classmethod
    def setUpClass(cls):
        cls.whole, cls.before = streams(raw('native/K5_13')), streams(raw('ladder/L1_block'))

    def verdict(self, stream, data):
        return Part(with_stream(self.whole, stream, data)).report()

    def test_specification(self):
        found = check(raw('ablate/A6_pending'))
        self.assertEqual(of(found, 25)['state'], FINE)
        self.assertEqual(of(found, POCKET)['missing'], {'specification': 'it waits for an update'})

    def test_each_other_stream_of_the_part_before(self):
        want = dict(history='no result for its tool', solid='no body for its tool', modes='the feature is not listed',
                    shown='its solid is shown and its body is not in the list', display='its solid is shown and has no mesh')
        for stream in want:
            with self.subTest(stream):
                f = of(self.verdict(stream, self.before[NAMES[stream]][0]), POCKET)
                self.assertEqual((f['state'], f['first'], f['missing'][stream]), (GAP, stream, want[stream]))

    def test_the_catalogue_of_the_part_before(self):
        """It has every place the Pocket needs. Only the use counts are of the block."""
        found = self.verdict('catalogue', self.before[NAMES['catalogue']][0])
        self.assertEqual((found['verdict'], list(found['leads'])), (FINE, ['use counts below the number of rows']))

    def test_each_other_stream_gone(self):
        for stream in STREAMS[1:]:
            with self.subTest(stream):
                f = of(self.verdict(stream, None), POCKET)
                self.assertEqual((f['first'], f['missing'][stream]), (stream, 'the stream is not there'))

    def test_a_stream_that_does_not_read_is_open_and_not_built(self):
        for stream in STREAMS[1:]:
            with self.subTest(stream):
                data = self.whole[NAMES[stream]][0]
                found = self.verdict(stream, data[:-2 if stream == 'shown' else -40])
                f = of(found, POCKET)
                self.assertEqual((found['verdict'], f['state'], f['first']), ('open', 'open', None))
                self.assertIn(stream, f['open'])

    def test_one_old_identifier_in_the_modes(self):
        data = self.whole[NAMES['modes']][0]
        head, _ = built226.vectors(data)
        at = head[1].__len__()+head[6].index(POCKET)
        before = sum(4+4*len(v) for v in head[:5])+4+4*at
        made = data[:before]+(head[5][at]-1).to_bytes(4, 'little')+data[before+4:]
        found = self.verdict('modes', made)
        self.assertEqual(of(found, POCKET)['missing'], {'modes': 'the feature is listed with an old identifier'})
        self.assertEqual(found['between_the_streams'], {'modes hold old identifiers': 1})

    def test_one_face_of_the_mesh_under_another_tag(self):
        data = self.whole[NAMES['display']][0]
        p = Part(self.whole)
        _, result = p.scopes(POCKET, p.state.target(POCKET, 'ResultOUT')[0])
        tag = min(p.faces(result)).to_bytes(4, 'little')
        places = [i for i in range(len(data)-8) if data[i:i+4] == tag and data[i+5:i+7] == b'\0\x33']
        self.assertEqual(len(places), 1)
        made = data[:places[0]]+(int.from_bytes(tag, 'little')+1).to_bytes(4, 'little')+data[places[0]+4:]
        self.assertEqual(of(self.verdict('display', made), POCKET)['missing'], {'display': 'the mesh belongs to another body'})

    def test_one_face_less_in_the_history(self):
        """The list of the last solid repeats one face in place of another. Nothing else changes."""
        data = self.whole[NAMES['history']][0]
        p = Part(self.whole)
        _, result = p.scopes(POCKET, p.state.target(POCKET, 'ResultOUT')[0])
        faces = [n for n in result['nodes'] if p.solids.kernel.kind(p.cells[n][0]) == built226.FACE]
        pair = b''.join(n.to_bytes(4, 'little') for n in faces[:2])
        at = data.rindex(pair)
        found = self.verdict('history', data[:at]+pair[:4]*2+data[at+8:])
        self.assertEqual(of(found, POCKET)['first'], 'solid')
        self.assertIn('display', of(found, POCKET)['missing'])

    def test_a_moved_feature_has_only_its_rows(self):
        made, _ = graft172.transplant(raw('features/K14_through'), raw('native/K5_13'), 'Pocket_Circle')
        found = check(made)
        self.assertEqual([f['state'] for f in found['features']][:2], [FINE, FINE])
        # Its types have a place all the same.
        self.assertEqual(set(found['features'][2]['missing']), set(STREAMS)-{'catalogue'})


class Catalogue(unittest.TestCase):
    """E29 opened in CATIA, failed at Update, and every save warned (docs/NATIVE-RUN-2.md, H-151)."""
    def test_e29_is_flagged_and_the_repaired_trial_is_not(self):
        words = 'types without a place in the catalogue'
        with ZipFile(catalog151.PACKAGE) as z:
            for name in ('E29_original', 'E29_edited', 'M29_mixed'):
                found = check(z.read(name+'.CATPart'))
                self.assertEqual((found['verdict'], found['between_the_streams']), (GAP, {words: 2}))
                self.assertEqual([f['missing'] for f in found['features']], [{}, {'catalogue': '2 rows have a type without a place in the catalogue'}])
        for side in ('original', 'edited'):
            self.assertEqual(check(catalog151.candidate(side)[1])['verdict'], FINE)

    def test_the_whole_package(self):
        """Of 112 parts only E29 and A6, which is marked as pending on purpose, are flagged."""
        flagged = set()
        with ZipFile(catalog151.PACKAGE) as z:
            for name in z.namelist():
                if name.endswith('.CATPart') and check(z.read(name))['verdict'] != FINE:
                    flagged.add(name.split('.')[0])
        self.assertEqual(flagged, {'E29_original', 'E29_edited', 'M29_mixed', 'A6_pending'})

    def test_two_readers_of_the_places(self):
        for data in (catalog151.candidate('original')[1], raw('native/K5_13'), raw('ladder/L1_block')):
            prop = catalog151.streams(data)[1]
            self.assertEqual(built226.places(prop), {i: (x.family, x.usage) for i, x in enumerate(catalog151.locators(prop))})


class OneLink(unittest.TestCase):
    """One number or one record changed in memory, everything else as it was. Each has to be named in its stream."""
    parts = [('native/K5_13', 40), ('features/K14_through', 40), ('features/K18_two_holes', 40), ('features/K20_positioned', 40), ('ladder/L1_block', 34)]

    def broken(self, data, count):
        links = list(breaks(streams(data)))
        self.assertEqual((len(links), len({link for link, *_ in links})), (count, count))
        for link, stream, held in links:
            with self.subTest(link):
                found = Part(held).report()
                self.assertTrue(found_in(found, stream), found)
                self.assertEqual(found['verdict'], FINE if stream == 'leads' else GAP)

    def test_shipped_parts(self):
        for name, count in self.parts:
            with self.subTest(name):
                self.broken(raw(name), count)

    def test_a_part_that_names_a_face(self):
        data = catalog151.candidate('original')[1]
        self.assertTrue(any(link.startswith('specification') for link, *_ in breaks(streams(data))))
        self.broken(data, 41)

    def test_the_controls_change_what_they_say(self):
        """Seen by the other reader of the history, names190."""
        held = streams(raw('native/K5_13'))
        was = names190.history(held['CATMFBRP'][0])
        made = {link: names190.history(now['CATMFBRP'][0]) for link, stream, now in breaks(held) if link.startswith('history') and 'gone' not in link}
        cells = made['history: a cut face comes from another face of the solid before']['cells']
        self.assertEqual([n for n in cells if cells[n] != was['cells'][n]], [86])
        results = made['history: the solid is not made from the solid before']['results']
        self.assertEqual({n: (was['results'][n]['sources'], r['sources']) for n, r in results.items() if r != was['results'][n]}, {85: ([80, 54], [80, 80])})


class Tree(unittest.TestCase):
    """What catre.studio writes by way of the specification. Needs what that route needs."""
    @classmethod
    def setUpClass(cls):
        try:
            from catre import studio
        except ImportError as stop:
            raise unittest.SkipTest(str(stop))
        rect = lambda x, y, u, v: dict(points=[[x, y], [u, y], [u, v], [x, v]])
        op = lambda kind, profile, a, b: {'kind': kind, 'profile': profile, 'from': a, 'to': b}
        design = dict(schema=studio.SCHEMA, name='Test', operations=[
            op('pad', rect(-60, -40, 60, 40), 0, 20), op('pocket', rect(-20, -10, 20, 10), 12, 20), op('pad', dict(circle=[40, 20, 10]), 0, 40)])
        # As it is before its last step, unbuilt229.consistent, and after it.
        cls.draft = studio._specification(studio.checked(design))
        cls.raw, cls.report = studio.write(design)

    def test_no_feature_is_built(self):
        self.assertEqual(self.report['route'], 'specification')
        found = check(self.draft)
        self.assertEqual([f['kind'] for f in found['features']], ['Pad', 'Pocket', 'Pad'])
        self.assertEqual({(f['state'], f['first']) for f in found['features']}, {(GAP, 'specification')})
        for f in found['features'][1:]:
            self.assertEqual(set(f['missing']), set(STREAMS)-{'catalogue'})
        # The first Pad took the place of the stock. What is stored for it is the body of the stock.
        self.assertEqual(set(found['features'][0]['missing']), {'specification'})
        found = check(self.raw)
        self.assertEqual({(f['state'], f['first']) for f in found['features']}, {(GAP, 'specification')})
        for f in found['features']:             # the modes know each of them, and nothing else does
            self.assertEqual(set(f['missing']), set(STREAMS)-{'catalogue', 'modes'})

    def test_the_streams_contradict_each_other_until_the_last_step(self):
        self.assertEqual(check(self.raw)['between_the_streams'], {})
        self.assertEqual(set(check(self.draft)['between_the_streams']), {
            'history names rows that do not exist', 'modes name rows that do not exist', 'modes name another current feature'})


@unittest.skipUnless((ROOT/'work/spec/corpus.json').exists(), 'the public parts are not here')
class Public(unittest.TestCase):
    def test_one_design_in_twenty(self):
        index, last = built226._last()
        states, verdicts = defaultdict(int), defaultdict(int)
        for k in last[::20]:
            _, found = built226._survey(index['parts'][k])
            if not isinstance(found, str) and found['state'] == 'up to date':
                self.assertEqual(found['habits'], {})
                verdicts[found['verdict']] += 1
                for f in found['features']:
                    states[f['state']] += 1
        self.assertGreater(states[FINE], 150)
        self.assertGreater(states[FINE], 20*states[GAP])
        self.assertGreater(verdicts[FINE], 9*verdicts[GAP])

    def test_one_link_in_a_few_public_parts(self):
        index, last = built226._last()
        met = 0
        for k in last[::90]:
            got = built226._controls(index['parts'][k])
            if got:
                met += 1
                self.assertEqual({verdict for _, verdict in got[1]}, {'named'})
        self.assertGreater(met, 5)

    def test_an_added_feature_needs_every_stream(self):
        from tools import corpus187
        parts = corpus187._index()['parts']
        met = 0
        for a, b in corpus187.pairs(most=400_000)[::8]:
            got = built226._swap((parts[a], parts[b]))
            if got:
                met += 1
                for stream, shown, verdict in got[3]:
                    if stream != 'catalogue':
                        self.assertIn(verdict, ('caught', 'open') if stream not in ('shown', 'display') or shown else ('passes', 'open'))
            if met == 6:
                break
        self.assertEqual(met, 6)


if __name__ == '__main__':
    unittest.main()
