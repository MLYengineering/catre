"""H-164: the links of the older form, on streams built here and on the record."""
import json
import os
from pathlib import Path
from unittest import SkipTest, TestCase, main

from tools import links164, older162
from tools.older162 import Stop
from tools.test_older162 import name, number, stream


def records(version, owner=2, kind=1, target=3):
    """The records for the three objects of test_older162.stream: manager, part, length."""
    shift = 4 if version >= links164.SHIFT_FROM else 3
    out = b'\x04\xfe\xfe'+name('CATCatalogManager')+b'\xfe\xfe\xfe'
    # CurrentFeature is the fourth name of the stream: index 3.
    out += bytes([1 << shift])+b'\xfe'+bytes([0x34+3])+number(target)+b'\xfe'
    out += bytes([kind << shift | 4])+number(owner)+b'\xfe'+b'\xfe'
    return out


def whole(version, **changes):
    return stream(version, end=False)+older162.END[:1]+records(version, **changes)+number(3)


VERSIONS = (8, 12, 14, 15, 19, 24)


class GrammarTests(TestCase):
    def test_owner_links_and_users(self):
        for version in VERSIONS:
            model = links164.Model(whole(version))
            self.assertEqual(model.owner, {1: None, 2: None, 3: 2}, version)
            self.assertEqual(model.record[1]['kind_name'], 'CATCatalogManager')
            self.assertEqual(model.record[2]['links'], dict(CurrentFeature=3))
            self.assertEqual((model.part(), model.roots()), (2, [2]))
            self.assertEqual(model.chain(3), [3, 2])
            parameter, = model.parameters()
            self.assertEqual((parameter['name'], parameter['value'], parameter['under_the_part']),
                             ('Part1\\Points', 20.0, True))
            self.assertEqual(parameter['used_by'], [(2, 'CurrentFeature')])
            # The reader stands behind the last record.
            self.assertEqual(model.reader.b[model.reader.p:], number(3))

    def test_a_record_out_of_step_is_refused(self):
        with self.assertRaises(Stop) as caught:
            links164.Model(whole(19, kind=2))
        self.assertEqual(caught.exception.why, 'kind of the record')
        # Version 14 writes the kind times 8, version 15 times 16.
        made = bytearray(whole(15))
        made[4] = 0x81+14
        with self.assertRaises(Stop):
            links164.Model(bytes(made))

    def test_the_three_checks_can_fail(self):
        lost = links164.Model(whole(19, owner=9))
        self.assertNotIn(lost.owner[3], lost.objects)
        self.assertFalse(lost.parameters()[0]['under_the_part'])
        astray = links164.Model(whole(19, target=7))
        self.assertNotIn(7, astray.objects)
        self.assertEqual(astray.parameters()[0]['used_by'], [])

    def test_the_root_property(self):
        calm = links164.Model(whole(19))
        stale = bytearray(whole(19))
        stale[calm.objects[2]['flag_at']] |= older162.STALE
        stale = links164.Model(bytes(stale))
        self.assertEqual(links164.marks(calm, calm), dict(pending=False, root_agrees=True, part_stale=False,
                                                          product_stale=False))
        self.assertTrue(links164.marks(stale, stale)['pending'])
        self.assertEqual(links164.marks(stale, calm), dict(pending=False, root_agrees=False, part_stale=True,
                                                           product_stale=False))


class RecordTests(TestCase):
    def test_the_survey(self):
        found = json.loads(links164.RECORD.read_text(encoding='ascii'))['survey']['all']
        self.assertEqual((found['parts'], found['objects_read'], found['links_read'], found['records']),
                         (263, 250, 242, 33441))
        self.assertEqual((found['owners'], found['targets']), (found['owners_that_exist'], found['targets_that_exist']))
        self.assertEqual((found['owners'], found['targets']), (30848, 32224))
        self.assertEqual((found['lengths_and_angles'], found['of_them_under_the_part']), (3287, 3287))
        self.assertEqual((found['set_and_used_by_another_object'], found['parts_with_a_set_and_used_length_or_angle']),
                         (1958, 220))
        self.assertEqual((found['parts_with_part_and_product_node'], found['root_agrees'], found['pending'],
                          found['only_the_product_stale'], found['only_the_part_stale']), (220, 213, 13, 5, 2))


class LocalTests(TestCase):
    def test_the_public_parts(self):
        folder = os.environ.get('CATRE_PUBLIC98')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_PUBLIC98 is not set')
        record = json.loads(links164.RECORD.read_text(encoding='ascii'))
        self.assertEqual(links164.survey(folder), record['survey'])


if __name__ == '__main__':
    main()
