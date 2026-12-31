"""H-173: a schema learned from rows, and the conformance of a part. Shipped parts stand in for native ones."""
import json
from pathlib import Path
from unittest import TestCase, main

from catre import universal
from tools import rows172, schema173

ROOT = Path(__file__).resolve().parents[1]
SPECS = {family: rows172.specification((ROOT/relative).read_bytes()) for family, relative in universal.TEMPLATES.items()}


class SchemaTests(TestCase):
    def test_what_is_learned_for_a_kind(self):
        schema = schema173.learn(SPECS.values())
        self.assertEqual(schema.parts, 12)
        length = schema.summary()['LENGTH']
        self.assertEqual(length['behind_the_fields'], {'value 96 LENGTH': length['rows']})
        pad = schema.kinds['Pad']
        self.assertEqual((pad['rows'], pad['parts'], len(pad['shapes'])), (12, 12, 1))
        self.assertIn('Profile', schema.always('Pad', 'links'))
        self.assertEqual(dict(schema.kinds['Pocket']['links']['Profile']['targets']), {'Profile': 7})

    def test_a_part_conforms_to_a_schema_that_holds_it(self):
        schema = schema173.learn(SPECS.values())
        for family, spec in SPECS.items():
            found, rows = schema173.conform(spec, schema)
            self.assertEqual((sum(found.values()), rows > 70), (0, True), family)

    def test_what_was_never_seen_is_named(self):
        holes = schema173.learn(spec for family, spec in SPECS.items() if family in ('K13', 'K14', 'K15', 'K16', 'K18'))
        found, _ = schema173.conform(SPECS['K5.13'], holes)
        checks = {check for check, _, _ in found}
        self.assertIn(('kind never seen', 'Pocket', ''), found)
        self.assertIn(('kind never seen', '2DCircle', ''), found)
        self.assertNotIn('type of a field never seen', checks)
        # One marker changed in a row is one deviation of exactly that field.
        plates = schema173.learn(spec for family, spec in SPECS.items() if family != 'K5.13')
        clean, _ = schema173.conform(SPECS['K5.13'], plates)
        doc = rows172.Spec(SPECS['K5.13'])
        o, _, _, _ = doc.row(24)
        field = next(f for f in o['fields'] if f['name'] == 'ResultOUT')
        wrong = bytearray(SPECS['K5.13'])
        wrong[field['marker_at']] ^= 0x40
        found, _ = schema173.conform(bytes(wrong), plates)
        self.assertEqual(set(found)-set(clean), {('marker of a field never seen', 'Pad', f'ResultOUT {field["marker"] & ~0x10 ^ 0x40:02x}')})

    def test_the_record(self):
        record = json.loads(schema173.RECORD.read_text(encoding='ascii'))
        self.assertEqual((record['learned_from']['parts'], record['learned_from']['kinds'], record['learned_from']['rows']),
                         (140, 65, 10592))
        generated = record['generated_shipped_parts']
        self.assertEqual((generated['rows'], generated['deviations']), (1139, 333))
        flagged = record['the_32_designs_of_the_session']['with_something_never_seen_at_all_that_not_every_design_has']
        self.assertEqual(sorted(flagged), ['E01', 'E02', 'E13', 'E14', 'E29', 'E30', 'E31'])
        self.assertEqual(flagged['E29'], ['kind never seen: FeatureFSUR', 'link never seen: Pad ResultIN'])
        self.assertIn('HoleLimit', record['kinds'])
        self.assertTrue(record['kinds']['HoleLimit']['fields']['NewLength']['always'])


if __name__ == '__main__':
    main()
