"""H-122: what CATIA rewrites when it saves a generated part. The native pairs are local inputs."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from unittest import SkipTest, TestCase, main

from tools import saved122
from tools.ladder121 import NATIVE, SHIPPED
from tools.saved122 import Refused, compare, record, renumbered

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT/'state/h122.json'
RETURN = Path(os.environ.get('CATRE_RETURN1', ROOT/'work/return_r21sp0'))


def part(name):
    return ((NATIVE if name.startswith('K5') else SHIPPED)/name).read_bytes()


class Generated(TestCase):
    """Pairs with a known difference. No native file is needed."""
    def test_a_part_equals_itself(self):
        found = compare(part('K5_13.CATPart'), part('K5_13.CATPart'))
        spec = found['specification']
        self.assertEqual(spec['attributes'], {'attributes': 389, 'identical': 389})
        self.assertEqual((spec['changed'], spec['heads'], spec['rows_with_another_attribute_order']), ({}, {}, {}))
        self.assertEqual(spec['value_block'], {'groups': 79, 'identical': 79})
        self.assertEqual({v['state'] for v in found['streams'].values()}, {'identical'})

    def test_one_radius_is_two_changes(self):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed for the display')
        from tools import k513
        edited, _ = k513.build(18, 10)
        spec = compare(part('K5_13.CATPart'), edited)['specification']
        self.assertEqual(spec['changed'], {'2DCircle: DataBloc': 1, 'LENGTH: suffix': 1})
        self.assertEqual(spec['attributes'], {'attributes': 389, 'identical': 388, 'value changed': 1})

    def test_new_display_attributes_are_named(self):
        found = compare(part('K5_12.CATPart'), part('K5_13.CATPart'))
        spec = found['specification']
        self.assertEqual(spec['dictionary']['only_in_saved'], ['VPLine', 'VPPoint'])
        self.assertEqual(spec['value_block'], {'groups': 79, 'identical': 66, 'changed': 13})
        self.assertEqual({k: v for k, v in spec['changed'].items() if 'display' in k},
                         {'2DCircle: display VPLine': 1, '2DLine: display VPLine': 4, '2DPoint: display VPPoint': 8})
        self.assertEqual(spec['attributes'], {'attributes': 389, 'identical': 389})

    def test_other_objects_are_refused(self):
        with self.assertRaises(Refused):
            compare(part('L1_block.CATPart'), part('L3_blind.CATPart'))
        with self.assertRaises(Refused):
            compare(b'V5_CFV2\0', part('L1_block.CATPart'))

    def test_only_a_moved_selector_counts_as_renumbered(self):
        remap = {7: 15, 8: 7}
        self.assertTrue(renumbered(b'\x3b\x88\x3c', b'\x43\x88\x3b', remap))
        self.assertFalse(renumbered(b'\x3b\x88\x3c', b'\x43\x89\x3b', remap))
        self.assertFalse(renumbered(b'\x3b\x88', b'\x44\x88', remap))
        self.assertFalse(renumbered(b'\x3b', b'\x43\x88', remap))
        # A byte below the selector range never follows the dictionary.
        self.assertFalse(renumbered(b'\x07', b'\x0f', {7: 15}))


class Record(TestCase):
    def setUp(self):
        self.state = json.loads(STATE.read_text(encoding='ascii'))

    def test_the_record_holds_no_value_and_no_identifier(self):
        text = STATE.read_text(encoding='ascii')
        self.assertNotRegex(text, r'[0-9a-f]{8}')
        self.assertEqual(self.state['schema'], saved122.SCHEMA)

    def test_what_the_record_says(self):
        pairs = self.state['generated_to_saved']
        for key in ('l1', 'l2', 'l3'):
            spec, streams = pairs[key]['specification'], pairs[key]['streams']
            # Without an edit CATIA changes no attribute value and no header.
            self.assertEqual(spec['changed'], {}, key)
            self.assertEqual(set(spec['attributes']), {'attributes', 'identical', 'identical but for dictionary indices'})
            self.assertEqual(spec['dictionary']['only_in_input'] + spec['dictionary']['only_in_saved'], [], key)
            self.assertEqual(streams['CGMGeom']['state'], 'identical', key)
            self.assertEqual(streams['CATBRepModeContainer']['state'], 'identical', key)
            self.assertEqual(streams['CameraStartupContainer']['state'], 'added', key)
        for key in ('k513', 'k512', 'k511'):
            spec = pairs[key]['specification']
            self.assertEqual(spec['attributes']['value changed'], 15, key)
            self.assertEqual(spec['changed']['2DCircle: DataBloc'], 1, key)
        self.assertEqual(pairs['k59']['specification']['attributes']['value changed'], 49)
        native = self.state['native_to_native']
        # CATIA changes the order of attributes between two saves of its own part as well.
        first = native['twin_first_to_resave']['specification']
        self.assertEqual((first['changed'], first['rows_with_another_attribute_order']),
                         ({}, {'MechanicalPart': 1, 'ConstraintDYS': 1}))
        self.assertEqual(native['twin_first_to_resave']['streams']['CATStdCont'],
                         pairs['l3']['streams']['CATStdCont'])
        self.assertEqual(native['two_sessions_same_edit']['specification']['attributes']['value changed'], 12)

    def test_the_record_reproduces(self):
        if not (RETURN/'step2_ladder/ladder_l1.CATPart').is_file():
            raise SkipTest('the return of the first native run is a local input')
        self.assertEqual(record(RETURN), self.state)


if __name__ == '__main__':
    main()
