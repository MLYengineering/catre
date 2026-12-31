"""H-169: the completeness of pending marks, on the shipped plate and on the record."""
import json
import os
from pathlib import Path
from unittest import SkipTest, TestCase, main

from catre.synchro import SYNCED
from tools import complete169, editor156
from tools.pending149 import Part

ROOT = Path(__file__).resolve().parents[1]
PLATE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
WAYS = ('links', 'identifier', 'writer')


class PlateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        radius, = [p for p in editor156.parameters(PLATE) if p['role'] == 'Radius']
        cls.made = editor156.edit(PLATE, radius['serial'], 18.0)

    def test_calm_and_edited_leave_nothing(self):
        for raw, changed in ((PLATE, 2), (self.made, 11)):
            found = complete169.measure(Part(raw))
            self.assertEqual(sorted(found), sorted(WAYS))
            for way in WAYS:
                self.assertEqual(complete169.left(found[way]), (0, 0), way)
                self.assertEqual(found[way]['objects_with_an_open_input'], changed)
        # The two ways that share no decision with the writer do resolve references.
        found = complete169.measure(Part(self.made))
        self.assertEqual((found['links']['resolved'], found['identifier']['resolved']), (39, 30))

    def test_a_mark_put_back_shows(self):
        cleared = [i for i in range(len(PLATE)) if PLATE[i] & SYNCED and self.made[i] == PLATE[i] & ~SYNCED]
        self.assertEqual(len(cleared), 14)
        seen = []
        for at in cleared:
            wrong = bytearray(self.made)
            wrong[at] = PLATE[at]
            found = complete169.measure(Part(bytes(wrong)))
            self.assertEqual(len({complete169.left(found[way]) for way in WAYS}), 1)
            seen.append(complete169.left(found['links']))
        # Eight inputs and three outputs show. Three marks belong to objects that have no other open input.
        self.assertEqual((seen.count((1, 0)), seen.count((0, 1)), seen.count((0, 0))), (8, 3, 3))


class RecordTests(TestCase):
    def setUp(self):
        self.record = json.loads(complete169.RECORD.read_text(encoding='ascii'))

    def test_what_catia_saved_leaves_nothing(self):
        for source in ('native_session', 'public_originals'):
            for way in WAYS:
                row = self.record[source]['pending'][way]
                self.assertEqual((row['at_an_object_with_an_open_input'], row['of_them_synchronized'],
                                  row['parts_with_a_gap']), (0, 0, 0), (source, way))
        native = self.record['native_session']
        self.assertEqual((native['pending']['links']['parts'], native['not_pending']['links']['parts']), (65, 617))
        self.assertEqual(native['not_pending']['identifier']['parts_with_a_gap'], 0)
        self.assertEqual(self.record['public_originals']['pending']['links']['parts'], 11)

    def test_seventy_two_of_our_edits_left_something(self):
        ours = self.record['our_edits_before_the_check']
        self.assertEqual(ours['edits']['links']['parts'], 1067)
        # Asked the way the writer asks, and by links alone, nothing is left. Asked by identifier, 72 edits.
        self.assertEqual(ours['edits_with_more_left_than_their_original'], dict(links=0, identifier=72, writer=0))
        self.assertEqual(ours['edits']['identifier']['inputs_left_beyond_the_original'], 472)
        now = self.record['editor_with_the_check']
        self.assertEqual((now['edits_tried'], now['edits_verified'], now['parts_with_a_verified_edit']), (1067, 995, 372))


class LocalTests(TestCase):
    def test_the_native_session(self):
        folder = os.environ.get('CATRE_RETURN2')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_RETURN2 is not set')
        record = json.loads(complete169.RECORD.read_text(encoding='ascii'))
        self.assertEqual(complete169.saved(folder), record['native_session'])


if __name__ == '__main__':
    main()
