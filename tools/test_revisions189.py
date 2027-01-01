"""H-189: two saves side by side. Shipped generated parts stand in for native ones, the record holds the corpus."""
import json
from pathlib import Path
import re
from unittest import TestCase, main, skipUnless

from tools import corpus187, graft172, revisions189, rows172
from tools.revisions189 import Change, Save, Unread

ROOT = Path(__file__).resolve().parents[1]
spec_of = lambda name: rows172.specification((ROOT/'examples'/name).read_bytes())
HOLED, CIRCLE = 'features/K14_through.CATPart', 'native/K5_13.CATPart'
HAVE = (corpus187.SPEC/'corpus.json').exists()


def grafted():
    made, _ = graft172.transplant(*((ROOT/'examples'/n).read_bytes() for n in (HOLED, CIRCLE)), 'Pocket_Circle')
    return rows172.specification(made)


def other_number(spec, old, new):
    """The same part with a catalogue document under another number, as another CATIA session would number it."""
    save = Save(spec)
    cut, out = save.doc, bytearray(spec)
    for found in re.finditer(re.escape(bytes([0x81+old])+b'\xe5\x2e\0\0\0'), spec):
        if cut.types_at < found.start() < cut.objects_at:
            out[found.start()] = 0x81+new
    return bytes(out)


class PairTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host, cls.made = spec_of(HOLED), grafted()
        cls.change = Change(Save(cls.host), Save(cls.made))

    def test_sorts_of_change(self):
        circle = spec_of(CIRCLE)
        for name, happened in (('native/K5_12.CATPart', set()), ('ablate/A4_pocket_off.CATPart', {'switched'}),
                               ('ablate/A6_pending.CATPart', {'values', 'update state'})):
            self.assertEqual(Change(Save(circle), Save(spec_of(name))).happened(), happened, name)
        self.assertEqual(self.change.happened(), {'features added', 'update state'})
        self.assertTrue(revisions189.clean(self.change.happened()))
        # Read backwards the count falls: no later save of the same part.
        self.assertEqual(Change(self.change.b, self.change.a).happened(), {'another line'})

    def test_switching_off_is_one_value(self):
        change = Change(Save(spec_of(CIRCLE)), Save(spec_of('ablate/A4_pocket_off.CATPart')))
        facts = revisions189.other_acts(change)
        self.assertEqual((facts['features switched on or off'], facts['switched, and no other field or link of the row']), (1, 1))

    def test_an_added_feature(self):
        where, facts = revisions189.outside(self.change)
        for fact in ('the new ones stand last among the solid features', 'ResultOUT of the body led to its result',
                     'the first new one takes the ResultOUT of the one before',
                     'CurrentFeature is the last new solid feature of a list', 'count is the highest serial'):
            self.assertEqual(facts[fact], 1, fact)
        self.assertEqual(facts['inserted in front of an old feature'], 0)
        self.assertEqual({w for w, _ in where}, {'part', 'list it came into', 'properties'})

    def test_new_rows_of_the_transplant_keep_the_date_of_the_donor(self):
        # CATIA dates a new row no earlier than anything in the save before. The transplant does not.
        found = revisions189.stamps(self.change)
        self.assertEqual(found['new rows with one above all earlier'], found['new rows with a new identifier'])
        self.assertEqual(found['new rows dated no earlier than the save before'], 0)

    def test_the_transplant_against_a_part_with_the_feature(self):
        made, moved = revisions189.transplant(self.host, self.made)
        counts, left, done = revisions189.against(self.change.a, Save(made), self.change.b, moved)
        self.assertEqual((counts['rows of the host'], counts['moved rows'], sum(left.values())), (87, 27, 0))
        self.assertEqual(set(done), {'MechanicalPart CurrentFeature', 'MechanicalTool _FtrList, entries', 'MechanicalTool ResultOUT'})

    def test_the_part_proposed_in_h177_keeps_the_forms(self):
        save = self.change.b
        broken = {rule for rule, (kept, asked) in revisions189.rules(
            save, revisions189.order(save), revisions189.forms(save)).items() if kept != asked}
        self.assertEqual(broken, {'the dictionary is in the order of first use'})

    def test_a_link_led_elsewhere_is_seen(self):
        made, moved = revisions189.transplant(self.host, self.made)
        made = Save(made)
        made.rows[made.part()]['link', 'CurrentFeature'] = self.change.a.link(self.change.a.part(), 'CurrentFeature')
        _, left, _ = revisions189.against(self.change.a, made, self.change.b, moved)
        self.assertEqual(dict(left), {'rows of the host: MechanicalPart CurrentFeature': 1})


class SaveTests(TestCase):
    def test_every_shipped_part_has_the_form_of_its_kind_of_body(self):
        for folder in ('native', 'features', 'ladder'):
            for path in sorted((ROOT/'examples'/folder).glob('*.CATPart')):
                save = Save(rows172.specification(path.read_bytes()))
                order, forms = revisions189.order(save), revisions189.forms(save)
                broken = {rule for rule, (kept, asked) in revisions189.rules(save, order, forms).items() if kept != asked}
                # Generated parts number their dictionary otherwise. CATIA opened K5.13, so it does not insist.
                self.assertEqual(broken, {'the dictionary is in the order of first use'}, path.name)

    def test_the_wrong_form_for_a_body_is_refused(self):
        save = Save(spec_of(CIRCLE))
        body = next(s for s in save.rows if save.kind(s) == 'MechanicalTool')
        save.rows[body]['kind'] = 'HybridBody'          # the links of the one form under the name of the other
        broken = {rule for rule, (kept, asked) in revisions189.rules(
            save, revisions189.order(save), revisions189.forms(save)).items() if kept != asked}
        self.assertLessEqual({'HybridBody: no ResultOUT', 'HybridBody: the feature owns its sketch',
                              'HybridBody: the properties read the body'}, broken)

    def test_a_document_keeps_the_number_of_the_host(self):
        host, donor = spec_of(HOLED), spec_of(CIRCLE)
        foreign = other_number(donor, 13, 23)
        self.assertNotEqual(donor, foreign)
        self.assertTrue(revisions189.order(Save(foreign))['one_number_per_document'])
        # graft172 takes the type record with the number of the donor: one document then has two numbers.
        h, d = revisions189.donor_doc(host), revisions189.donor_doc(foreign)
        self.assertFalse({*d.cut.types} <= {*h.cut.types})
        ours, theirs = Save(host), Save(foreign)
        numbers = revisions189.document_numbers(ours, theirs)
        self.assertEqual({numbers[body[2:18]] for n, body in theirs.doc.types if n == 23}, {13})
        # A document the host has not gets a number that neither a type nor a catalogue has.
        ours.doc.types = [t for t in ours.doc.types if t[0] != 13]
        taken = {n for n, _ in ours.doc.types}
        fresh = revisions189.document_numbers(ours, theirs)
        new = {fresh[body[2:18]] for n, body in theirs.doc.types if n == 23}
        self.assertEqual(len(new), 1)
        self.assertFalse(new & taken)

    def test_a_transplant_between_parts_numbered_otherwise_breaks_the_rule(self):
        # Corpus wrote this to show that it broke the rule. Since H-208 the transplant gives a type the number
        # the host has for its catalogue, and Fable changed the expectation: the rule holds.
        host = spec_of(HOLED)
        foreign = other_number(grafted(), 13, 23)
        made, _ = revisions189.transplant(host, foreign)
        self.assertTrue(revisions189.order(Save(made))['one_number_per_document'])
        made, _ = revisions189.transplant(host, grafted())
        self.assertTrue(revisions189.order(Save(made))['one_number_per_document'])

    def test_the_display_section_is_read_to_its_end(self):
        save = Save(spec_of(CIRCLE))
        found = revisions189.display(save)
        self.assertEqual(set(found), set(save.rows))
        self.assertEqual({n for group in found.values() for n, _ in group}, {'VPGlobal', 'VPLine', 'VPPoint', 'FromArtToShape'})
        cut = bytearray(save.doc.data)
        cut[save.doc.visual_at+6] = 0x82                # one attribute claimed where there is none
        save.doc.data = bytes(cut)
        with self.assertRaises(Unread):
            revisions189.display(save)


class RecordTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(revisions189.RECORD.read_text(encoding='utf8'))

    def test_counts_add_up(self):
        survey, single, bench = (self.record[k] for k in ('pairs', 'single_saves', 'transplant'))
        self.assertEqual(sum(v[0] for v in survey['classes'].values()), survey['read'][0])
        self.assertLessEqual(survey['read'][0], survey['pairs'])
        for half in single['rules'].values():
            for rule, (kept, asked, designs, producers) in half.items():
                self.assertLessEqual(kept, asked, rule)
        rows = bench['rows']
        self.assertEqual(rows['moved rows'], rows['moved rows as CATIA wrote them'])
        self.assertLess(rows['rows of the host as CATIA wrote them'], rows['rows of the host'])
        self.assertFalse(self.record['catia_tested'])

    def test_nothing_private(self):
        text = json.dumps(self.record)
        for bad in ('/home', 'http', '.CATPart', 'work/', 'github', '@'):
            self.assertNotIn(bad, text)

    @skipUnless(HAVE, 'the public parts are not here')
    def test_a_sample_of_the_corpus_keeps_the_rules(self):
        held = corpus187.parts(['R21'], most=60_000)
        last = {held[k]['design_number']: k for k in sorted(held)}
        asked = 0
        for key in sorted(last.values())[:40]:
            try:
                save = Save(corpus187.spec(key))
            except Unread:
                continue
            order = revisions189.order(save)
            self.assertTrue(order['types_in_order'] and order['one_number_per_document'] and order['numbers_apart_from_catalogues'])
            self.assertTrue(order['words_in_order'] or order['short_rows'])
            forms = revisions189.forms(save)
            self.assertEqual(forms['HybridBody', 'ResultOUT leads to', 'nothing'], forms['HybridBody', 'bodies with solids'])
            asked += 1
        self.assertGreater(asked, 20)


if __name__ == '__main__':
    main()
