"""H-172: rows read to their last byte, and a feature moved between parts. Shipped parts only."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from unittest import TestCase, main

from catre import universal
from catre.check_document import read_regions
from tools import graft172, rows172
from tools.graft172 import Refused

ROOT = Path(__file__).resolve().parents[1]
PLATE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
SUNK = (ROOT/'examples/features/K15_counterbore.CATPart').read_bytes()
THREAD = (ROOT/'examples/features/K16_thread.CATPart').read_bytes()


class RowTests(TestCase):
    def test_every_row_of_every_shipped_part_reads_to_its_end(self):
        rows = 0
        for relative in universal.TEMPLATES.values():
            found = rows172.measure(rows172.specification((ROOT/relative).read_bytes()))
            self.assertEqual((found['rows'], found['every_row_read']), (found['rows_read'], 1), relative)
            rows += found['rows']
        self.assertEqual(rows, 1139)

    def test_tokens_cover_what_a_row_refers_to(self):
        doc = rows172.Spec(rows172.specification(PLATE))
        o, link, tokens, link_tokens = doc.row(59)           # the pocket
        self.assertEqual((o['kind'], o['serial'], link['owner']), ('Pocket', 60, 3))
        self.assertEqual(link['links']['ResultIN'], (25, 'ResultOUT'))
        self.assertEqual(sorted({t.kind for t in tokens}), ['ident', 'number', 'serial', 'stamp', 'tag', 'word'])
        self.assertEqual([t.value for t in link_tokens if t.role == 'owner'], [3])
        # A length keeps its number where the reader says.
        o, _, _, _ = doc.row(63)
        self.assertEqual((o['magnitude'], o['value']), ('LENGTH', 10.0))

    def test_a_damaged_row_does_not_read(self):
        spec = bytearray(rows172.specification(PLATE))
        doc = rows172.Spec(bytes(spec))
        a, b = doc.spans[59]
        spec[a+2] += 1                                      # the frame claims one byte more
        with self.assertRaises(rows172.Stop):
            rows172.Spec(bytes(spec)).row(59)


class TransplantTests(TestCase):
    def test_a_pocket_into_a_plate_with_a_hole(self):
        made, report = graft172.transplant(HOLED, PLATE, 'Pocket_Circle')
        self.assertEqual((report['rows_moved'], report['rows_before'], report['rows_after']), (27, 87, 114))
        self.assertEqual(report['bound'], {'PartBody': 'body', 'Part1': 'part', 'Pad_Block': 'previous',
                                           'xy-plane': 'plane xy-plane'})
        self.assertTrue(report['part_is_marked'])
        found = graft172.check(HOLED, PLATE, made, 'Pocket_Circle')
        self.assertTrue(found['ok'], found)
        self.assertEqual(len(found['checks']), 17)
        # Only the specification and one bit of the product differ. Solid and display are the host's.
        a, b = read_regions(HOLED), read_regions(made)
        self.assertEqual([i for i in a if a[i].kind == 2 and a[i].payload != b[i].payload], [12, 16])
        self.assertEqual(graft172.features(b[16].payload)[-2:], [('Pocket_Circle', 'Pocket'), ('Sketch_Circle', 'PRTSketch')])

    def test_four_features_in_a_row(self):
        raw = HOLED
        for relative, feature in (('examples/native/K5_13.CATPart', 'Pocket_Circle'),
                                  ('examples/features/K15_counterbore.CATPart', 'Bore_Counterbored'),
                                  ('examples/features/K13_blind.CATPart', 'Bore_Blind'),
                                  ('examples/native/K5_7.CATPart', 'Pocket_Rect')):
            donor = (ROOT/relative).read_bytes()
            made, _ = graft172.transplant(raw, donor, feature)
            self.assertTrue(graft172.check(raw, donor, made, feature)['ok'], feature)
            raw = made
        names = [n for n, _ in graft172.features(read_regions(raw)[16].payload)]
        self.assertEqual(names, ['Sketch_Block', 'Pad_Block', 'Bore_Through', 'Pocket_Circle', 'Sketch_Circle',
                                 'Bore_Counterbored', 'Bore_Blind', 'Pocket_Rect', 'Sketch_Rect'])
        self.assertEqual(rows172.measure(read_regions(raw)[16].payload)['every_row_read'], 1)

    def test_a_second_feature_takes_the_result_of_the_first(self):
        # H-177: in parts CATIA built, the current feature of the part is not the last one of the body.
        from tools import k24
        pocket = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
        rect = (ROOT/'examples/native/K5_7.CATPart').read_bytes()
        first, _ = graft172.transplant(HOLED, pocket, 'Pocket_Circle')
        regions = read_regions(first)
        doc = graft172.Doc(regions[16].payload)
        part = doc.part()
        a, b = doc.links[part]['spans']['CurrentFeature']
        token, = [t for t in doc.rows[doc.index[part]][3] if a <= t.start < b and t.kind == 'serial']
        spec = bytearray(regions[16].payload)
        self.assertEqual(token.end-token.start, 2)
        spec[token.start:token.end] = bytes([0xd1, doc.find('Bore_Through')])      # the same number in two bytes
        first = k24.assemble(regions, {16: bytes(spec)})
        doc = graft172.Doc(read_regions(first)[16].payload)
        self.assertEqual(doc.called(doc.links[doc.part()]['links']['CurrentFeature']), 'Bore_Through')

        second, _ = graft172.transplant(first, rect, 'Pocket_Rect')
        doc = graft172.Doc(read_regions(second)[16].payload)
        chain = {doc.called(k): [doc.called(t) for t in v] for k, v in graft172.takers(doc).items()}
        self.assertEqual(chain, {'Pad_Block': ['Bore_Through'], 'Bore_Through': ['Pocket_Circle'],
                                 'Pocket_Circle': ['Pocket_Rect']})
        self.assertTrue(graft172.check(first, rect, second, 'Pocket_Rect')['ok'])
        keep = graft172.last_result
        graft172.last_result = lambda doc, body: None      # the binding before H-177: the current feature
        try:
            wrong, _ = graft172.transplant(first, rect, 'Pocket_Rect')
        finally:
            graft172.last_result = keep
        found = graft172.check(first, rect, wrong, 'Pocket_Rect')
        failed = [k for k, v in found['checks'].items() if not v]
        self.assertIn('no_result_is_taken_twice', failed)
        self.assertIn('the_feature_takes_the_result_before_it', failed)

    def test_what_catia_does_when_it_adds_a_feature(self):
        # H-208, after H-188 and H-189 of Corpus. The donor's pocket is not its last feature, so the donor's
        # body and part say nothing about it that the host could repeat.
        donor = (ROOT/'examples/features/K19_pocket_hole.CATPart').read_bytes()
        made, _ = graft172.transplant(HOLED, donor, 'Pocket_Circle')
        self.assertTrue(graft172.check(HOLED, donor, made, 'Pocket_Circle')['ok'])
        doc = graft172.Doc(read_regions(made)[16].payload)
        body = doc.links[doc.part()]['links']['MainTool']
        self.assertEqual(doc.called(doc.links[doc.part()]['links']['CurrentFeature']), 'Pocket_Circle')
        self.assertEqual((doc.objects[body]['kind'], doc.called(doc.links[body]['links']['ResultOUT'][0])),
                         ('MechanicalTool', 'Pocket_Circle'))
        # The list of the body still names the hole before the pocket: only the one link was led elsewhere.
        self.assertEqual([n for n, _ in graft172.features(doc.spec)][-3:], ['Bore_Through', 'Sketch_Circle', 'Pocket_Circle'])

    def test_a_feature_that_was_first_takes_a_result_here(self):
        made, _ = graft172.transplant(PLATE, HOLED, 'Pad_Block')
        found = graft172.check(PLATE, HOLED, made, 'Pad_Block')
        self.assertTrue(found['ok'], found)
        doc = graft172.Doc(read_regions(made)[16].payload)
        chain = {doc.called(k): [doc.called(t) for t in v] for k, v in graft172.takers(doc).items()}
        self.assertEqual(chain, {'Pad_Block': ['Pocket_Circle'], 'Pocket_Circle': ['Pad_Block_2']})
        donor = graft172.Doc(read_regions(HOLED)[16].payload)
        self.assertNotIn('ResultIN', donor.links[donor.find('Pad_Block')]['links'])
        self.assertEqual(rows172.measure(doc.spec)['every_row_read'], 1)

    def test_a_donor_that_numbers_its_catalogues_otherwise(self):
        from tools import k24
        regions = read_regions(PLATE)
        doc = graft172.Doc(regions[16].payload)
        spec = bytearray(doc.spec)
        at = spec.index(doc.cut.types[0])
        one = doc.cut.types[0][0]
        kinds = [r for r in doc.cut.types if r[0] == one]
        for k, record in enumerate(doc.cut.types):
            if record[0] == one:
                spec[at+sum(map(len, doc.cut.types[:k]))] = one+0x10      # the same catalogue under another number
        donor = k24.assemble(regions, {16: bytes(spec)})
        self.assertEqual(len({r[0] for r in graft172.Doc(read_regions(donor)[16].payload).cut.types}),
                         len({r[0] for r in doc.cut.types}))
        made, _ = graft172.transplant(HOLED, donor, 'Pocket_Circle')
        self.assertTrue(graft172.check(HOLED, donor, made, 'Pocket_Circle')['checks']['one_number_for_each_catalogue'])
        result = graft172.Doc(read_regions(made)[16].payload)
        self.assertNotIn(one+0x10, {r[0] for r in result.cut.types})
        self.assertTrue(kinds)

    def test_a_long_word_is_written_as_catia_writes_one(self):
        self.assertEqual(graft172.entry('a'*48)[:1], bytes([49]))
        self.assertEqual(graft172.entry('a'*49)[:5], b'\x00\x31\x00\x00\x00')
        name = 'Pocket_'+'x'*60
        made, report = graft172.transplant(HOLED, PLATE, 'Pocket_Circle', {'Pocket_Circle': name})
        doc = graft172.Doc(read_regions(made)[16].payload)
        self.assertEqual(doc.alias(doc.find(name)), name)
        self.assertEqual(rows172.measure(doc.spec)['every_row_read'], 1)

    def test_two_forms_of_a_feature_that_was_never_built(self):
        # H-193 of Corpus: CATIA leaves an input open only where it has a reason. The settled form follows that.
        count = lambda raw, first: sum(1 for s, o in graft172.Doc(read_regions(raw)[16].payload).objects.items() if s >= first
                                       for f in o['fields'] if f['marker'] & 0x0c and not f['marker'] & 0x10)
        opened, report = graft172.transplant(HOLED, PLATE, 'Pocket_Circle')
        settled, other = graft172.transplant(HOLED, PLATE, 'Pocket_Circle', form='settled')
        self.assertEqual((report['form'], other['form'], len(opened)), ('open', 'settled', len(settled)))
        first = report['new_serials'][0]
        self.assertEqual((count(opened, first), count(settled, first)), (28, 20))
        self.assertTrue(graft172.check(HOLED, PLATE, opened, 'Pocket_Circle')['ok'])
        self.assertTrue(graft172.check(HOLED, PLATE, settled, 'Pocket_Circle', form='settled')['ok'])
        # Each form fails the checks of the other where they differ, and only there.
        found = graft172.check(HOLED, PLATE, settled, 'Pocket_Circle')
        self.assertEqual([k for k, v in found['checks'].items() if not v],
                         ['the_group_means_what_it_meant_in_the_donor', 'the_feature_itself_is_pending'])
        for raw in (opened, settled):
            doc = graft172.Doc(read_regions(raw)[16].payload)
            self.assertTrue(doc.objects[doc.find('Pocket_Circle')]['flag'] & graft172.STALE)
        with self.assertRaises(Refused):
            graft172.transplant(HOLED, PLATE, 'Pocket_Circle', form='other')

    def test_a_name_the_host_has_gets_a_number(self):
        made, report = graft172.transplant(PLATE, PLATE, 'Pocket_Circle')
        self.assertEqual(report['renamed'], {'Pocket_Circle': 'Pocket_Circle_2', 'Sketch_Circle': 'Sketch_Circle_2'})
        self.assertTrue(graft172.check(PLATE, PLATE, made, 'Pocket_Circle')['ok'])
        made, report = graft172.transplant(PLATE, PLATE, 'Pocket_Circle', {'Pocket_Circle': 'Second'})
        self.assertEqual(report['feature'], 'Second')
        with self.assertRaises(Refused):
            graft172.transplant(PLATE, PLATE, 'Pocket_Circle', {'Pocket_Circle': 'Pad_Block'})

    def test_refusals(self):
        with self.assertRaises(Refused) as caught:
            graft172.transplant(PLATE, THREAD, 'Bore_Metric')
        self.assertIn('DesignTable', str(caught.exception))      # a table the host has no counterpart for
        for feature in ('Nothing', 'FirstLimit'):                # not there, and not standing in the body
            with self.assertRaises(Refused):
                graft172.transplant(PLATE, HOLED, feature)
        with self.assertRaises(Refused):
            graft172.transplant(b'not a part', PLATE, 'Pocket_Circle')

    def test_the_checks_notice_a_wrong_row(self):
        made, _ = graft172.transplant(HOLED, PLATE, 'Pocket_Circle')
        regions = read_regions(made)
        doc = graft172.Doc(regions[16].payload)
        # One link of the moved pocket is pointed at another row.
        o, link, _, tokens = doc.rows[doc.index[95]]
        self.assertEqual(o['kind'], 'Pocket')
        target = next(t for t in tokens if t.role == 'target')
        spec = bytearray(regions[16].payload)
        spec[target.end-1] ^= 1
        from tools import k24
        wrong = k24.assemble(regions, {16: bytes(spec)})
        found = graft172.check(HOLED, PLATE, wrong, 'Pocket_Circle')
        self.assertFalse(found['checks']['the_group_means_what_it_meant_in_the_donor'])


class UniversalTests(TestCase):
    def test_add(self):
        host = universal.open(HOLED)
        self.assertEqual(host.features, [('Sketch_Block', 'PRTSketch'), ('Pad_Block', 'Pad'), ('Bore_Through', 'Hole')])
        part = universal.add(host, universal.open(SUNK), 'Bore_Counterbored', name='Senkung')
        self.assertEqual(part.features[-1], ('Senkung', 'Hole'))
        self.assertEqual(part.find('Senkung\\HoleCounterBoredType.1\\Diameter').value, 18.0)
        self.assertIn('Never shown to CATIA', part.added['evidence']['native'])
        self.assertTrue(all(part.added['checks'].values()))
        self.assertEqual(host.raw, HOLED)
        with self.assertRaises(universal.Refused):
            universal.add(host, universal.open(THREAD), 'Bore_Metric')

    def test_the_tree_as_plain_data(self):
        tree = universal.open(PLATE).tree()
        json.dumps(tree)
        part, = [n for n in tree if n['kind'] == 'MechanicalPart']
        body, = [n for n in part['owns'] if n['kind'] == 'MechanicalTool']
        self.assertEqual([n.get('name') for n in body['owns']], ['Sketch_Block', 'Pad_Block', 'Sketch_Circle', 'Pocket_Circle'])
        pocket = body['owns'][3]
        self.assertEqual(pocket['links']['Profile'][0], '#')
        depth = [n for limit in pocket['owns'] if limit.get('name') == 'FirstLimit' for n in limit['owns'] if n.get('magnitude') == 'LENGTH']
        self.assertEqual((depth[0]['magnitude'], depth[0]['value']), ('LENGTH', 10.0))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/'Both.CATPart'
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = universal.main(['add', str(ROOT/'examples/features/K14_through.CATPart'),
                                       str(ROOT/'examples/native/K5_13.CATPart'), 'Pocket_Circle', str(target)])
            report = json.loads(out.getvalue())
            self.assertEqual((code, report['rows_after']), (0, 114))
            self.assertEqual([f for f, _ in universal.open(target).features][-2:], ['Pocket_Circle', 'Sketch_Circle'])


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(graft172.RECORD.read_text(encoding='ascii'))
        native = record['rows']['native_session']
        self.assertEqual((native['parts'], native['rows'], native['rows_read'], native['every_row_read']),
                         (682, 67910, 67910, 682))
        moved = record['transplants']['from_parts_catia_built']
        self.assertEqual(moved['features_tried'], 22)
        self.assertEqual((moved['into_a_generated_plate']['pass_every_check'], moved['into_a_native_plate']['pass_every_check']),
                         (18, 18))
        self.assertEqual(sorted(moved['kinds_that_pass']),
                         ['Chamfer', 'EdgeFillet', 'Hole', 'Mirror', 'Pocket', 'RectPattern', 'Shaft', 'Shell'])
        shipped = record['transplants']['between_shipped_parts']
        self.assertEqual((shipped['tried'], shipped['pass_every_check']), (165, 154))


if __name__ == '__main__':
    main()
