"""H-176: the table of what CATIA writes and its three classes. Shipped parts stand in for native designs."""
import json
from pathlib import Path
from unittest import TestCase, main

from catre import universal
from tools import rows172, table176

ROOT = Path(__file__).resolve().parents[1]
SPECS = {family: rows172.specification((ROOT/relative).read_bytes()) for family, relative in universal.TEMPLATES.items()}


def table_of(families):
    table = table176.Table()
    for family in families:
        table.add(family, 'up to date', SPECS[family])
    return table


class TableTests(TestCase):
    def test_keys_fields_and_designs(self):
        table = table_of(SPECS)
        plain = table.plain()['R21']
        self.assertIn('LENGTH|Depth', plain)
        self.assertEqual(plain['Pad']['designs'], 12)
        profile, = [f for f in plain['Pocket']['fields'] if f['name'] == 'Profile']
        self.assertEqual((profile['multiplicity'], profile['takes_part_in_update'], profile['direction'], profile['missing_rows']),
                         ('one', True, ['input'], 0))
        self.assertEqual(profile['leads_to'], {'Profile': 7})
        self.assertEqual(profile['marker'], {'up to date': ['d4']})

    def test_a_design_in_the_table_has_no_finding(self):
        table = table_of(SPECS)
        for family, spec in SPECS.items():
            found, _ = table176.judge(spec, table)
            self.assertEqual(found, [], family)

    def test_three_classes(self):
        holes = ('K13', 'K14', 'K15', 'K16', 'K18')
        found, _ = table176.judge(SPECS['K5.13'], table_of(holes))
        classes = {f[0] for f in found}
        # A pocket is unknown to a table of holes. What it does to known kinds is weak or a contradiction.
        self.assertIn(('unknown', 'Pocket', 'kind', '', 'kind and role not in the table'), found)
        self.assertEqual(classes, {'unknown', 'contradiction'})
        self.assertTrue(all('Pocket' in f[4] or '2DCircle' in f[4] or f[0] == 'unknown' or f[2] != 'target' for f in found))
        # With two designs behind it nothing contradicts.
        found, _ = table176.judge(SPECS['K5.13'], table_of(holes[:2]))
        self.assertNotIn('contradiction', {f[0] for f in found})

    def test_one_field_missing_is_one_contradiction(self):
        table = table_of(f for f in SPECS if f != 'K5.13')
        clean, _ = table176.judge(SPECS['K5.13'], table)
        doc = rows172.Spec(SPECS['K5.13'])
        o, _, _, _ = doc.row(24)                       # the pad
        field = next(f for f in o['fields'] if f['name'] == 'ResultOUT')
        wrong = bytearray(SPECS['K5.13'])
        wrong[field['marker_at']+1] = 0x1a             # another type for that field
        found, _ = table176.judge(bytes(wrong), table)
        extra = [f for f in found if f not in clean]
        self.assertEqual([(f[0], f[1], f[2], f[3]) for f in extra], [('contradiction', 'Pad', 'type', 'ResultOUT')])

    def test_checks_that_fire_on_native_designs_do_not_contradict(self):
        entries = {family: [('up to date', spec)] for family, spec in SPECS.items()}
        counts, alarms = table176.leave_one_out(entries)
        # The shipped families are too alike to raise a false alarm. Only unknowns fire.
        self.assertEqual((counts['rows'], counts['contradiction'], len(alarms)), (1139, 0, 0))
        table = table_of(f for f in SPECS if f != 'K5.13')
        doc = rows172.Spec(SPECS['K5.13'])
        o, _, _, _ = doc.row(24)
        field = next(f for f in o['fields'] if f['name'] == 'ResultOUT')
        wrong = bytearray(SPECS['K5.13'])
        wrong[field['marker_at']+1] = 0x1a
        strict, _ = table176.judge(bytes(wrong), table)
        open_, _ = table176.judge(bytes(wrong), table, alarms={('Pad', 'type', 'ResultOUT'): 1})
        pick = lambda found: [f[0] for f in found if (f[1], f[2], f[3]) == ('Pad', 'type', 'ResultOUT')]
        self.assertEqual((pick(strict), pick(open_)), (['contradiction'], ['weak']))


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(table176.RECORD.read_text(encoding='ascii'))
        self.assertEqual((record['learned_from']['designs'], record['learned_from']['keys']), (28, 92))
        loo = record['leave_one_design_out']
        self.assertEqual((loo['rows'], loo['contradiction'], loo['unknown']), (10592, 155, 570))
        self.assertEqual(len(loo['checks_that_fired']), 12)
        plate = record['h175_imported_plate']['imported']
        self.assertEqual((plate['rows'], plate['contradictions'], plate['weak'], plate['unknown']), (215, 19, 10, 10))
        first = [d for d in plate['detail'] if d['found'] == 'contradiction']
        self.assertEqual({d['object'] for d in first}, {'HoleLimit', 'PRTSketch|Sketch', 'MechanicalPartProperties'})
        limit = record['table']['R21']['HoleLimit']
        self.assertEqual(limit['owned_by'], {'Hole': limit['designs']})


if __name__ == '__main__':
    main()
