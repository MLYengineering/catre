"""Rank, displacement, dependency and stale result controls for H-068."""
import json
import unittest

from catre.product import Identity
from catre.regenerate import dimensions
from tools import audit66, audit68, regen66, k16


class PositionTests(unittest.TestCase):
    def setUp(self):
        self.src = json.loads(audit68.SOURCE.read_text())
        self.hole = self.src['features'][1]
        self.eq = self.hole['position']
        self.ident = Identity(1797811200,16001)

    def test_rebuilds(self):
        for case,(edits,w,l,x,y) in audit68.CASES.items():
            with self.subTest(case=case):
                raw,report = regen66.checked(self.src,self.ident,edits)
                self.assertEqual(k16.check(raw)['wall']['xy'],[x,y])
                self.assertEqual(report['affected'],(['Pad','Tapped'] if w!=180 or l!=100
                                 else ['Tapped'] if edits else []))
                if case=='base':
                    self.assertEqual(raw,k16.build('base'))

    def test_axis_equivalence(self):
        for kind in ('Blind','Through','Counterbore','Tapped'):
            src = audit66.example(kind)
            direct,_ = regen66.checked(src,self.ident)
            cut = src['features'][1]
            cut['position'] = [{'from':'horizontal','distance':cut.pop('y')},
                               {'from':'vertical','distance':cut.pop('x')}]
            solved,_ = regen66.checked(src,self.ident)
            self.assertEqual(direct,solved)

    def test_missing_duplicate_conflict(self):
        for i,axis in enumerate(('x','y')):
            self.hole['position'] = self.eq[:i]+self.eq[i+1:]
            with self.assertRaisesRegex(ValueError,'rank 1 of 2, free '+axis):
                dimensions(self.src)
            self.hole['position'] = self.eq+[self.eq[i]]
            with self.assertRaisesRegex(ValueError,'redundant '+axis):
                dimensions(self.src)
            other = ('left','top')[i]
            self.hole['position'] = self.eq+[dict(self.eq[i],**{'from':other})]
            with self.assertRaisesRegex(ValueError,'conflicting '+axis):
                dimensions(self.src)

    def test_input_guards(self):
        for row in (None,{'from':'floor','distance':'right_gap'},
                    {'from':'left','distance':'no_such_key'}):
            self.hole['position'] = [row,self.eq[1]]
            with self.assertRaises(ValueError):
                dimensions(self.src)
        self.hole['position'] = self.eq
        with self.assertRaises(ValueError):
            dimensions(self.src,{'right_gap':-1})
        self.hole['x'] = 'right_gap'
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            dimensions(self.src)

    def test_wrong_center_with_same_volume(self):
        raw,_ = regen66.checked(self.src,self.ident)
        _,plan = dimensions(self.src,{'right_gap':55})
        with self.assertRaisesRegex(ValueError,'stale hole'):
            regen66.verify(raw,plan)
