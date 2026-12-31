"""H-167: a pending edit in the older form, on a container built here and on the record."""
import json
import os
from pathlib import Path
import struct
from unittest import SkipTest, TestCase, main

from tools import elder167, links164, older162
from tools.older162 import STALE, SYNCED
from tools.test_links164 import whole


def split(raw):
    """A stand-in for the container: two streams between three marks."""
    _, spec, product, _ = raw.split(b'<<>>')
    return spec, product


def container(spec=None, product=None):
    # Two versions, so that the two streams differ.
    return b'head<<>>'+(spec or whole(19))+b'<<>>'+(product or whole(20))+b'<<>>tail'


RAW = container()


class EditTests(TestCase):
    def test_the_parameter_is_listed_and_editable(self):
        item, = elder167.parameters(RAW, split)
        self.assertEqual((item['serial'], item['value'], item['editable'], item['on_the_way']), (3, 20.0, True, 1))
        self.assertEqual(item['used_by'], [(2, 'CurrentFeature')])

    def test_an_edit_changes_the_value_one_marker_and_two_flags(self):
        made = elder167.edit(RAW, 3, 26.0, split)
        found = elder167.verify(RAW, made, 3, 26.0, split)
        self.assertTrue(found['ok'], found)
        self.assertNotIn(None, found['checks'].values())
        self.assertEqual((found['markers'], found['flags']), (1, 1))
        a, b = elder167.Part(RAW, split), elder167.Part(made, split)
        self.assertEqual(b.model.objects[3]['value'], 26.0)
        field = lambda part: next(f for f in part.model.objects[2]['fields'] if f['name'] == 'CurrentFeature')
        self.assertEqual(field(b)['marker'], field(a)['marker'] & ~SYNCED)
        self.assertTrue(b.model.stale(2) and b.product.stale(2))
        # Eight bytes of a double may differ, one marker, one flag, and one flag in the product.
        self.assertLessEqual(sum(x != y for x, y in zip(RAW, made)), 11)
        self.assertEqual(elder167.consequences(b.model)['objects_with_an_open_input'], 1)
        # The copy is pending now and takes no second edit.
        self.assertEqual(elder167.parameters(made, split)[0]['reason'], 'part is already pending')

    def test_refusals(self):
        with self.assertRaises(elder167.Refused):
            elder167.edit(RAW, 3, 20.0, split)
        with self.assertRaises(elder167.Refused):
            elder167.edit(RAW, 2, 5.0, split)
        astray = container(spec=whole(19, target=7))
        self.assertEqual(elder167.parameters(astray, split)[0]['reason'], 'nothing depends on it')
        # A product whose only object of the first kind has an owner has no node.
        product = whole(20)
        at = product.rfind(bytes([1 << 4])+b'\xfe'+bytes([0x34+3]))
        owned = product[:at]+bytes([1 << 4 | 4])+b'\x84'+product[at+1:]
        self.assertEqual(elder167.parameters(container(product=owned), split)[0]['reason'], 'product node not found')


class VerifyTests(TestCase):
    def setUp(self):
        self.made = elder167.edit(RAW, 3, 26.0, split)
        self.part = elder167.Part(RAW, split)

    def wrong(self, change):
        made = bytearray(self.made)
        change(made)
        return {k for k, v in elder167.verify(RAW, bytes(made), 3, 26.0, split)['checks'].items() if v is False}

    def test_a_flag_left_clear(self):
        at = self.part.spec_at+self.part.model.objects[2]['flag_at']
        failed = self.wrong(lambda m: m.__setitem__(at, m[at] & ~STALE))
        self.assertIn('every_object_with_an_open_input_is_stale', failed)
        self.assertIn('part_object_is_stale_with_the_product', failed)

    def test_a_marker_left_synchronized(self):
        field = next(f for f in self.part.model.objects[2]['fields'] if f['name'] == 'CurrentFeature')
        at = self.part.spec_at+field['marker_at']
        failed = self.wrong(lambda m: m.__setitem__(at, m[at] | SYNCED))
        self.assertIn('every_new_stale_object_has_a_new_open_input_and_the_reverse', failed)

    def test_the_product_left_alone(self):
        at = self.part.product_at+self.part.product.objects[2]['flag_at']
        failed = self.wrong(lambda m: m.__setitem__(at, m[at] & ~STALE))
        self.assertIn('product_node_is_stale_and_nothing_else', failed)

    def test_one_more_byte(self):
        at = self.part.spec_at+self.part.model.objects[2]['fields'][1]['marker_at']
        failed = self.wrong(lambda m: m.__setitem__(at, m[at] ^ 0x40))
        self.assertIn('every_changed_byte_is_a_value_a_marker_or_a_flag', failed)
        failed = self.wrong(lambda m: m.__setitem__(2, 0x58))
        self.assertIn('same_length_and_same_bytes_outside_the_two_streams', failed)

    def test_another_value(self):
        at = self.part.spec_at+self.part.model.objects[3]['value_at']+1
        failed = self.wrong(lambda m: m.__setitem__(slice(at, at+8), struct.pack('<d', 27.0)))
        self.assertEqual(failed, {'value_is_the_new_number'})


class RuleTests(TestCase):
    def test_the_rule_of_h102(self):
        d4, d8, c4 = dict(marker=0xd4), dict(marker=0xd8), dict(marker=0xc4)
        refs = {(2, 'in'): (d4, {3}), (2, 'out'): (d8, {5}), (6, 'in'): (d4, {5}), (7, 'in'): (d4, {9}),
                (8, 'in'): (c4, {3}), (8, 'out'): (d8, {9})}
        cleared, stale = elder167.plan(None, {3}, refs)
        # 2 takes the change, hands it on through its output to 5, and 6 takes it from there.
        self.assertEqual((set(cleared), stale), ({(2, 'in'), (2, 'out'), (6, 'in')}, {2, 6}))
        # 8 was open before. It is not made stale by this edit, so 9 and 7 stay.
        self.assertNotIn(7, stale)


class RecordTests(TestCase):
    def setUp(self):
        self.record = json.loads(elder167.RECORD.read_text(encoding='ascii'))['survey']

    def test_the_survey(self):
        found = self.record['all']
        self.assertEqual((found['parts'], found['read'], found['parts_with_a_verified_edit']), (263, 229, 176))
        self.assertEqual((found['edits_tried'], found['edits_verified']), (397, 397))
        self.assertEqual(self.record['failed_checks'], {})

    def test_the_states_catia_saved(self):
        saved = self.record['states_catia_saved']
        self.assertEqual((saved['pending_parts'], saved['pending_parts: synchronized_inputs'],
                          saved['pending_parts: of_them_at_an_object_with_an_open_input']), (16, 705, 0))
        self.assertEqual((saved['pending_parts: outputs_of_objects_with_an_open_input'],
                          saved['pending_parts: of_them_synchronized']), (46, 0))


class LocalTests(TestCase):
    def test_the_public_parts(self):
        folder = os.environ.get('CATRE_PUBLIC98')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_PUBLIC98 is not set')
        record = json.loads(elder167.RECORD.read_text(encoding='ascii'))
        self.assertEqual(elder167.survey(folder), record['survey'])


if __name__ == '__main__':
    main()
