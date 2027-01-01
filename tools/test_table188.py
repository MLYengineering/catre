"""H-188: the table of what CATIA writes, from public parts. Runs without them: shipped parts and the record."""
from collections import Counter
import json
import unittest
import zipfile

from tools import corpus187, rows187, table188

RECORD = table188.recorded()
TABLE = RECORD['table']
SPECS = dict(table188.shipped())
PLATE, HOLE = SPECS['native/K5_13'], SPECS['features/K14_through']


def told(spec, table=TABLE, **more):
    return table188.judge(spec, table, **more)[0]


def of(found, kind='contradiction'):
    return Counter(f[1:5] for f in found if f[0] == kind)


def changed(spec, kind, field, at):
    """One byte of the first field of this name in the first object of this kind, one up."""
    for o, _ in table188.rows_of(spec)[1]:
        for f in o['fields']:
            if o['kind'] == kind and f['name'] == field:
                out = bytearray(spec)
                out[f['marker_at']+at] += 1
                return bytes(out)
    raise AssertionError(field)


def made_of(parts):
    """A table of shipped parts, each standing for a producer of its own."""
    table = table188.Table()
    for i, spec in enumerate(parts):
        found, orders, *_ = table188.facts(spec)
        table.add('R21', i+1, i+1, found, orders)
    return table


class Record(unittest.TestCase):
    def test_nothing_is_named_that_fewer_than_three_producers_share(self):
        """Names of fewer producers would be names of their designs."""
        seen = 0
        for keys in TABLE.values():
            for q, e in keys.items():
                self.assertGreaterEqual(e['support'][1], table188.NAMED, q)
                checks = [v for k, v in e.items() if k not in ('rows', 'support', 'fields', 'order', 'other_fields')]
                for values in checks+[v for f in e['fields'].values() for v in f.values()]:
                    for value, (_, producers) in values.items():
                        seen += 1
                        self.assertTrue(value == 'rare' or producers >= table188.NAMED, (q, value))
        self.assertGreater(seen, 10_000)

    def test_the_short_form_loses_nothing(self):
        plain = made_of([PLATE, HOLE, SPECS['ladder/L2_through'], SPECS['features/K16_thread']]).plain()
        again = table188.unpacked(json.loads(json.dumps(table188.packed(plain))))
        for q, e in plain['R21'].items():
            self.assertEqual(again['R21'][q], json.loads(json.dumps(e)), q)

    def test_our_own_session_against_the_public_table(self):
        """Another installation and a macro: what it wrote breaks few of the rules. Both records are in the repository."""
        got = table188.beside_session(TABLE)
        self.assertEqual(json.loads(json.dumps(got)), RECORD['beside_session'])
        self.assertIn(['HoleLimit', 'present', 'OffsetFromSurface', ['no']], got['detail'])
        self.assertLess(sum(got['rules_broken'].values()), .01*sum(got['rules_asked'].values()))

    def test_the_body_and_the_link_of_the_properties_go_together(self):
        for release, keys in TABLE.items():
            seen = {tuple(v.replace('main body ', '').split(', ResultIN ')) for v in keys['MechanicalPartProperties']['with'] if v != 'rare'}
            self.assertEqual(seen, {('HybridBody', 'HybridBody'), ('MechanicalTool', 'MechanicalTool.ResultOUT')}, release)

    def test_the_releases_agree_on_type_tag_and_marker(self):
        got = {(a, b): table188.compared(TABLE, a, b) for a, b in (('R19', 'R21'), ('R20', 'R21'), ('R21', 'R23+'))}
        self.assertEqual([(g['keys'], g['compared'], g['same'], g['always_in_both']) for g in got.values()],
                         [(134, 2136, 2136, 493), (147, 2575, 2575, 614), (174, 3085, 3082, 747)])


class Judge(unittest.TestCase):
    def test_plates_hold_nothing_the_table_contradicts(self):
        for name, spec in SPECS.items():
            if name.startswith(('native/', 'ladder/L1', 'ablate/')):
                self.assertEqual(told(spec), [], name)

    def test_what_is_left_of_the_holes(self):
        found = of(told(HOLE))
        self.assertEqual(found.pop(('HoleLimit', 'owner', '', 'no owner')), 1)
        self.assertEqual(found.pop(('Hole', 'state', 'ThdBottomType', 'empty E9 04')), 1)
        self.assertEqual(found.pop(('String|ThreadDescription', 'present', 'ListOfValues', 'no')), 1)
        self.assertEqual(found.pop(('HoleLimit', 'present', 'OffsetFromSurface', 'no')), 2)
        self.assertEqual(found, {('HoleLimit', 'present', f, 'no'): 1 for f in ('Init', 'NewType', 'NewLength', 'NewBottomAngle')})
        self.assertEqual({name: table188.summary(*table188.judge(spec, TABLE))['contradiction'] for name, spec in SPECS.items()},
                         {name: e['contradiction'] for name, e in RECORD['shipped'].items()})

    def test_the_design_catia_refused_passes(self):
        """The limit of the table: E29 failed in CATIA and holds nothing that public parts do not."""
        with zipfile.ZipFile(table188.ROOT/'examples/session2/catre_session2.zip') as z:
            spec = table188.rows172.specification(z.read('E29_original.CATPart'))
        self.assertEqual(told(spec), [])

    def test_a_changed_type_and_a_changed_marker_are_refused(self):
        """The counterexample: one byte of a field that every producer writes one way."""
        self.assertEqual(of(told(changed(PLATE, 'Pad', 'ResultOUT', 1))), {('Pad', 'type', 'ResultOUT', '18'): 1})
        self.assertEqual(of(told(changed(PLATE, 'Pad', 'ResultOUT', 0))), {('Pad', 'marker', 'ResultOUT', 'c9'): 1})

    def test_two_numbers_for_one_catalogue_are_refused(self):
        """What a transplant makes that copies the type records of a donor with other numbers."""
        doc = rows187.Spec(PLATE)
        at = doc.types_count_at[1]                  # the number of the first type
        self.assertEqual(len(next(iter(table188.catalogues(doc).values()))), 1)
        wrong = bytearray(PLATE)
        wrong[at] += 1
        self.assertIn(('', 'catalogue', '', '2 numbers for one catalogue'), of(told(bytes(wrong))))

    def test_a_transplant_from_a_part_that_numbers_otherwise(self):
        """The transplant of H-172 copied the number of a type from the donor. Since H-208 it gives the host's number.

        Corpus wrote this test to show the defect: the second donor then gave one violation. Fable changed the
        expectation to none when the transplant was fixed."""
        from tools import graft172
        raw = {name: (table188.ROOT/'examples'/(name+'.CATPart')).read_bytes() for name in ('features/K14_through', 'native/K5_13')}
        host, donor = raw.values()
        doc, spec = rows187.Spec(PLATE), bytearray(PLATE)
        at = doc.types_count_at[1]
        for number, body in doc.types:
            if body[2:18].hex() == '09dc6411000000e935dc497800000001':
                spec[at] += 1                   # a legal part: every type of the catalogue has the next number
            at += 8+len(body)
        other = donor.replace(PLATE, bytes(spec))
        self.assertEqual(of(told(bytes(spec))), {})
        for source, wrong in (donor, 0), (other, 0):
            made, report = graft172.transplant(host, source, 'Pocket_Circle')
            self.assertTrue(all(graft172.check(host, source, made, 'Pocket_Circle')['checks'].values()))
            found = of(told(table188.rows172.specification(made)))
            self.assertEqual(sum(n for k, n in found.items() if k[1] == 'catalogue'), wrong)

    def test_few_producers_are_weak_and_strange_kinds_unknown(self):
        wrong = changed(PLATE, 'Pad', 'ResultOUT', 1)
        self.assertEqual(of(told(wrong, producers=99)), {})
        self.assertEqual(of(told(wrong, producers=99), 'weak'), {('Pad', 'type', 'ResultOUT', '18'): 1})
        without = {'R21': {q: e for q, e in TABLE['R21'].items() if not q.startswith('Pocket')}}
        found = told(PLATE, without)
        self.assertEqual(of(found), {})
        self.assertIn(('Pocket', 'kind', '', 'kind'), of(found, 'unknown'))

    def test_a_part_of_another_release_is_not_judged(self):
        self.assertEqual([f[0] for f in told(PLATE.replace(b'V5R21SP', b'V5R18SP'))], ['unknown'])


class LeftOut(unittest.TestCase):
    def test_a_producer_that_differs_is_one_false_alarm(self):
        odd = changed(PLATE, 'Pad', 'ResultOUT', 1)
        grid = lambda parts: {(e['producers'], e['closed']): e for e in table188.left_out(made_of(parts), (1, 3, 5), (1, 3))['R21']['grid']}
        self.assertEqual(grid([PLATE]*4), {})
        got = grid([PLATE]*4+[odd])
        self.assertEqual(got[3, 1]['by_check'], {'type': 1})
        self.assertNotIn((5, 1), got)
        # two that differ vouch for each other, and with the closed set asked for the check is open
        self.assertEqual(grid([PLATE]*4+[odd]*2), {})
        other = changed(odd, 'Pad', 'ResultOUT', 1)
        got = grid([PLATE]*4+[odd, other])
        self.assertEqual(got[3, 1]['by_check'], {'type': 2})
        self.assertNotIn((3, 3), got)

    def test_the_same_by_judging(self):
        odd = changed(PLATE, 'Pad', 'ResultOUT', 1)
        table = made_of([PLATE]*5+[odd])
        self.assertEqual(of(told(odd, table.plain(without=6))), {('Pad', 'type', 'ResultOUT', '18'): 1})
        self.assertEqual(of(told(odd, table.plain())), {})


@unittest.skipUnless((corpus187.SPEC/'corpus.json').exists(), 'the public parts are not here')
class Corpus(unittest.TestCase):
    def test_a_sample_of_public_parts(self):
        """Parts in the table: rules no producer breaks are not broken, and a catalogue has one number."""
        held = corpus187.parts({'R19', 'R20', 'R21'})
        read = rows = broken = 0
        for k in sorted(held)[::60]:
            try:
                found, n = table188.judge(corpus187.spec(k), TABLE)
            except table188.ERRORS:
                continue
            read += 1
            rows += n
            broken += sum(f[0] == 'contradiction' for f in found)
        self.assertGreater(read, 50)
        self.assertEqual(broken, 0, rows)


if __name__ == '__main__':
    unittest.main()
