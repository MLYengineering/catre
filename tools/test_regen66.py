"""One driving edit rebuilt across six offline layouts."""
from copy import deepcopy
import unittest

from catre.product import Identity
from catre.regenerate import dimensions
from tools import audit66, k16, regen66


class RegenerationTests(unittest.TestCase):
    def test_matrix(self):
        rows = audit66.audit()
        self.assertEqual(len(rows),6)
        for key,row in rows.items():
            a,b = row['before'],row['after']
            self.assertNotEqual(a['sha256'],b['sha256'])
            self.assertEqual(b['affected'],['Pad'] if key=='Pad' else ['Pad',key])
            self.assertEqual((a['values_mm']['height'],b['values_mm']['height']),(25,27))
            self.assertEqual(a['values_mm'].get('pilot'),b['values_mm'].get('pilot'))

    def test_matches_direct_and_rejects_stale(self):
        s = audit66.example('Tapped')
        original = deepcopy(s)
        a = Identity(1797811200,16001)
        raw,report = regen66.checked(s,a)
        self.assertEqual(raw,k16.build('base'))
        revised,report = regen66.checked(s,a,{'clearance':3})
        self.assertEqual(revised,k16.create(k16.STOCK,k16.CASES['longer_thread'],a))
        self.assertEqual(report['affected'],['Tapped'])
        self.assertEqual(report['changed'],['clearance','thread'])
        self.assertEqual(original,s)
        with self.assertRaises(ValueError):
            regen66.verify(raw,report['features'])

    def test_driver_controls(self):
        for edit in ({'cut':2},{'thread':4},{'absent':42},{'height':False},
                     {'height':float('inf')},{'height':14},{'roof':0},{'clearance':0}):
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                regen66.checked(audit66.example('Tapped'),Identity(1797811200,16001),edit)

    def test_bad_dependencies(self):
        for val in (['thread','+','roof'],['missing','-','roof'],['x','*','y']):
            s = audit66.example('Tapped')
            s['parameters']['cut'] = val
            with self.assertRaises(ValueError):
                dimensions(s)
        s = audit66.example('Tapped')
        with self.assertRaises(ValueError):
            regen66.unique([('height',12),('height',15)])
        s['features'].append(s['features'][1])
        with self.assertRaises(ValueError):
            dimensions(s)
        s = audit66.example('Tapped')
        s['parameters']['unbound'] = 1
        with self.assertRaises(ValueError):
            dimensions(s)

    def test_shared_coordinates(self):
        s = audit66.example('Blind')
        s['features'][1]['x'] = 'y'
        del s['parameters']['x']
        _,plan = dimensions(s,{'y':9})
        self.assertEqual((plan[1]['x'],plan[1]['y']),(9,9))
