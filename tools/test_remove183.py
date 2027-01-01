"""H-183: rows taken out of a part. Shipped parts stand in for native ones."""
import json
from pathlib import Path
from unittest import TestCase, main

from catre.check_document import read_regions
from tools import graft172, outline182, remove183, rows172, sketch178

ROOT = Path(__file__).resolve().parents[1]
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
spec_of = lambda raw: read_regions(raw)[16].payload


def corner(raw):
    """The second line of the plate, its start point, the end before it and the tie between them."""
    doc = graft172.Doc(spec_of(raw))
    sketch = sketch178.Sketch(doc, doc.find('Sketch_Block'))
    order, ties = outline182.loop(sketch)
    end, start = sketch.lines[order[0]]['end'], sketch.lines[order[1]]['start']
    return doc, order[1], start, end, ties[end][1]


class RemoveTests(TestCase):
    def test_a_shipped_part_has_no_gap(self):
        found = remove183.measure(spec_of(HOLED))
        self.assertEqual(found, dict(rows=87, highest=87, count=87, missing=0, rising=True, links_to_a_missing_row=0))

    def test_a_point_and_its_tie_go_and_nothing_is_renumbered(self):
        doc, line, start, end, tie = corner(HOLED)
        made, report = remove183.remove(HOLED, [start, tie], {(line, start): end})
        self.assertTrue(remove183.check(HOLED, made, [start, tie])['ok'])
        self.assertEqual((report['rows_removed'], report['lists_made_shorter'], report['links_led_elsewhere'], report['count']), (2, 3, 1, 87))
        self.assertEqual(remove183.measure(spec_of(made)),
                         dict(rows=85, highest=87, count=87, missing=2, rising=True, links_to_a_missing_row=0))
        after = graft172.Doc(spec_of(made))
        self.assertEqual(after.links[line]['links']['StartPoint'], end)
        sketch = after.find('Sketch_Block')
        was, now = doc.links[sketch]['links']['bloc_children'], after.links[sketch]['links']['bloc_children']
        self.assertEqual(now, [s for s in was if s != start])
        # Every row that stays keeps its bytes: serial, identifier and all.
        for s in after.objects:
            a, b = doc.cut.spans[doc.index[s]], after.cut.spans[after.index[s]]
            self.assertEqual(doc.spec[a[0]:a[1]], after.spec[b[0]:b[1]])

    def test_a_row_something_leads_to_stays(self):
        doc, line, start, end, tie = corner(HOLED)
        for serials, why in (([start], 'leads to a row that is taken out'),
                             ([doc.find('Sketch_Block')], 'owns a row that would stay'),
                             ([doc.part()], 'owns a row that would stay'),
                             ([999], 'is not there')):
            with self.assertRaises(graft172.Refused) as caught:
                remove183.remove(HOLED, serials)
            self.assertIn(why, str(caught.exception))

    def test_a_wrong_claim_is_seen(self):
        doc, line, start, end, tie = corner(HOLED)
        made, _ = remove183.remove(HOLED, [start, tie], {(line, start): end})
        found = remove183.check(HOLED, made, [start])
        self.assertEqual([name for name, ok in found['checks'].items() if not ok],
                         ['the_rows_are_gone_and_no_other', 'every_list_holds_the_rest_in_the_same_order'])
        # A display entry left behind for a row that is gone shifts every entry after it.
        cut = rows172.Spec(spec_of(HOLED))
        self.assertEqual(len(cut.visual()), 87)
        self.assertEqual(len(rows172.Spec(spec_of(made)).visual()), 85)

    def test_a_display_attribute_says_its_own_length(self):
        # 8E, then E6 plus the number of bytes that follow: a colour of four bytes, a symbol of three.
        cut = rows172.Spec(spec_of(HOLED))
        sizes = {b-a for a, b, _ in cut.visual()}
        self.assertTrue({1} < sizes)
        data = spec_of(HOLED)
        at = next(a for a, b, _ in cut.visual() if b-a > 1)
        self.assertGreater(data[at], 0x81)


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(remove183.RECORD.read_text(encoding='ascii'))
        gaps = record['gaps_catia_left']
        self.assertEqual((gaps['native']['parts'], gaps['native']['with_gaps'], gaps['native']['links_to_a_missing_row']), (682, 158, 0))
        same = record['what_catia_removed_removed_here']
        self.assertEqual((same['pairs_of_saves'], same['rows'], same['removed_here_too'], same['pass_every_check']), (44, 236, 44, 44))
        self.assertEqual((same['lists_made_shorter'], same['the_same_entries_as_catia_kept_in_its_order']), (44, 44))


if __name__ == '__main__':
    main()
