"""Controls for the read-only H-262 survey."""
import importlib.util
import unittest

from catre import studio
from tools import names190, order262 as survey


class Limits:
    """Only the edge, label and location links that by_limits may use."""
    def __init__(self):
        self.ends = {1: ([10, 11], []), 2: ([20, 21], []), 3: ([30, 31], [])}
        self.trees = {10: 'A', 11: 'B', 20: 'C', 21: 'D', 30: 'C', 31: 'D'}

    def link(self, s, name):
        if name == 'Label':
            return s
        return self.ends[s][('_BeginLimits', '_EndLimits').index(name)]

    def stored(self, s):
        return self.trees[s]


class Order(unittest.TestCase):
    def test_require_one_source_not_just_one_direction(self):
        pair = ('L', 'R')
        self.assertEqual(survey.match(pair, {1: pair}), (1, 'same'))
        self.assertEqual(survey.match(pair, {2: pair[::-1]}), (2, 'reverse'))
        self.assertEqual(survey.match(pair, {}), (None, 'missing'))
        for other in (pair, pair[::-1]):
            self.assertEqual(survey.match(pair, {1: pair, 2: other}), (None, 'ambiguous'))
        self.assertEqual(survey.match(('L', 'L'), {1: ('L', 'L')}), (None, 'ambiguous'))

    def test_only_a_distinct_nonempty_oriented_limit_pair_breaks_a_tie(self):
        p = Limits()
        q = ('L', 'R')
        def choose(src=q, face='L'):
            return survey.by_limits(p, 3, q, {1: q, 2: src}, 1, face)
        self.assertEqual(choose(), 2)
        self.assertIsNone(choose(q[::-1]))
        self.assertIsNone(choose(face='R'))
        for ends in (([], []), ([], [30, 31]), ([31, 30], []), ([30], []), ([99], [])):
            p.ends[3] = ends
            self.assertIsNone(choose())
        p.ends[3] = p.ends[1]
        self.assertEqual(choose(), 1)
        p.ends[2] = p.ends[1]
        self.assertIsNone(choose())
        p.ends[2] = ([], [])
        self.assertIsNone(choose())

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "the generated chain needs SciPy")
    def test_generated_chain_is_recognised_when_child_order_changes(self):
        # H-258. A source Chamfer uses the reverse order inside F. The later Fillet does not.
        points = [[0, 0], [60, 0], [60, 40], [0, 40]]
        pad = {'kind': 'pad', 'name': 'A', 'plane': 'XY', 'from': 0, 'to': 20,
               'profile': dict(points=points, edges=[['line']]*4)}
        top = dict(feature='A', face='end')
        f = dict(feature='F', between=[dict(feature='A', face='side', at=points[:2]), top])
        g = dict(feature='G', between=[f, top])
        for other, expected in ((f, 'generated'), (top, 'ordinary')):
            ops = [pad, dict(kind='chamfer', name='F', length=6, edges=[f['between']]),
                   dict(kind='chamfer', name='G', length=2, length2=2, first=[1], edges=[g['between']]),
                   dict(kind='fillet', name='H', radius=1, edges=[[g, other]])]
            raw, _ = studio.write(dict(schema=studio.SCHEMA, name='Test', operations=ops), 'specification')
            counts = survey.observe(names190.Part.read(raw))
            self.assertEqual(counts['identity change / missing to same'], 1)
            self.assertEqual(counts['side / '+expected+' / kept'], 1 if other == f else 2)
            self.assertEqual(counts['nested / Chamfer in Chamfer / wrapped / ribbon / outer missing / inner same'], 1)
