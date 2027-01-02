"""Features switched off in the file, against the files CATIA was given."""
from pathlib import Path
import unittest
import zipfile

from catre import studio
from tools import active224, pending149
from tools.graft172 import Refused
from tools.test_native212 import BLOCK, POCKET, plan

ROOT = Path(__file__).resolve().parents[1]
K5 = (ROOT/'examples/native/K5_13.CATPart').read_bytes()


def ablated(name):
    with zipfile.ZipFile(ROOT/'examples/ablate/catre_ablate.zip') as z:
        return z.read(name)


class Switches(unittest.TestCase):
    def test_the_two_bytes_are_those_of_the_parts_catia_read(self):
        found = active224.switches(K5)
        self.assertEqual([(f['name'], f['kind'], f['on']) for f in found], [('Pad_Block', 'Pad', True), ('Pocket_Circle', 'Pocket', True)])
        pad, pocket = (f['serial'] for f in found)
        self.assertEqual(active224.switched(K5, {pocket: False}, marked=False), ablated('A4_pocket_off.CATPart'))
        self.assertEqual(active224.switched(K5, {pad: False, pocket: False}, marked=False), ablated('A5_all_off.CATPart'))
        # Switched on again it is the same part, but for the count of switches, which never goes back.
        again = active224.switched(ablated('A5_all_off.CATPart'), {pad: True, pocket: True}, marked=False)
        self.assertEqual(sorted((a-b) for a, b in zip(again, K5) if a != b), [2, 2])
        self.assertEqual([f['on'] for f in active224.switches(again)], [True, True])

    def test_the_number_in_front_counts_the_switches(self):
        number = lambda raw, s: next(f['operand'] for f in active224._open(raw).objects[s]['fields'] if f['name'] == 'NewActivity')
        pocket, raw, seen = active224.switches(K5)[1]['serial'], K5, []
        for on in (False, True, False):
            raw = active224.switched(raw, {pocket: on})
            seen.append(number(raw, pocket))
        self.assertEqual(seen, [1021, 1022, 1023])              # even is on, odd is off
        written = studio.write(plan([BLOCK, dict(POCKET, off=True)]), 'specification')[0]
        self.assertEqual([number(written, f['serial']) for f in active224.switches(written)], [1020, 1021])

    def test_marked_it_asks_for_an_update_and_changes_nothing_else(self):
        pad, pocket = (f['serial'] for f in active224.switches(K5))
        for off, stale in (([pocket], {pocket}), ([pad], {pad, pocket})):
            made, plain = active224.switched(K5, dict.fromkeys(off, False)), active224.switched(K5, dict.fromkeys(off, False), marked=False)
            self.assertEqual(len(made), len(K5))
            self.assertTrue(all(a == b or (a ^ b) in (active224.STALE, 0x10) for a, b in zip(made, plain)))
            part = pending149.Part(made)
            self.assertTrue(part.pending)
            doc = active224._open(made)
            self.assertTrue(all(doc.objects[s]['flag'] & active224.STALE for s in stale))
            back, notes = studio.read(made)
            self.assertEqual(([bool(o.get('off')) for o in back['operations']], notes), ([s in off for s in (pad, pocket)], []))

    def test_what_is_refused(self):
        pocket = active224.switches(K5)[1]['serial']
        for wanted, why in (({}, 'no switch'), ({9: False}, 'no switch'), ({pocket: True}, 'already')):
            with self.assertRaisesRegex(Refused, why):
                active224.switched(K5, wanted)

    def test_together_with_other_numbers(self):
        raw = studio.write(plan([BLOCK, POCKET]), 'specification')[0]                      # waits for an Update as it is
        _, pocket = studio.dimensions(raw)['features']
        made, report = studio.changed(raw, {}, {str(pocket['serial']): False})
        self.assertEqual((studio.read(made)[0]['operations'][1]['off'], report['switched']), (True, [dict(name='Pocket.1', on=False)]))
        made, report = studio.changed(K5, {'#64': 9}, {'60': False})
        back = studio.read(made)[0]['operations']
        self.assertEqual((back[1]['off'], back[1]['to']-back[1]['from'], [c['new'] for c in report['changes']]), (True, 9, [9]))
        self.assertIn('pending', report['state'])
        with self.assertRaisesRegex(studio.Refused, 'nothing was changed'):
            studio.changed(K5, {}, {})


if __name__ == '__main__':
    unittest.main()
