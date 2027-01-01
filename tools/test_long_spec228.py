"""H-228. Exercise both specification layouts with synthetic Hole series only."""
from hashlib import sha256
from unittest import TestCase

from catre import feature_groups, polygon_spec, rounded_spec
from catre.construct import Block, integer
from catre.links import vector
from catre.machining import Bore, Plan
from catre.product import Identity
from catre.section_profile import Corner
from tools import constraints191, graft172


def _plan(n, sharp):
    points = (((-32, -20), (23, -20), (32, -15), (32, 12), (21, 20), (-32, 20)) if sharp
              else ((-32, -20), (32, -20), (32, 20), (-32, 20)))
    section = tuple(Corner(p, 0 if sharp else 4.) for p in points)
    # Omit both position lengths on Hole 2, one each on Holes 4, 5 and 6.
    spots = ((-20., -10.), (0., 0.), (20., 10.), (8., 0.), (0., 10.), (-20., 0.), (10., -10.), (-20., 10.))
    holes = tuple(Bore(2, xy, 3.+i/10) for i, xy in enumerate(spots[:n]))
    return Plan(5., section, (), holes, (), ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.)))


def _spec(plan, sharp):
    block = Block(64, 40, plan.length)
    uid = Identity(1600000000, 2048, line_id=5120 if sharp else 4096)
    if sharp:
        return polygon_spec.compose(block, identity=uid.sketch, plan=plan)
    return rounded_spec.compose(block, identity=uid.sketch, plan=plan, tangencies=True, constrain_outline=True)


def redirect_y(data):
    """Copy the seventh Y references to a point on another sketch at equal distance."""
    doc = graft172.Doc(data)
    y = doc.links[doc.find('Position_Bore_7')]['links']['_FtrList'][-1]
    # Both Y offsets are 10 mm. Redirect both copies to Hole 3's point.
    wrong = doc.links[doc.find('Position_Bore_3')]['links']['_FtrList'][2]
    link = doc.links[y]
    axis, point = link['links']['elts']
    bad = bytearray(data)
    for key in ('elts', 'blocs'):
        a, b = link['spans'][key]
        if data[a:b] != vector(axis, point) or len(vector(axis, wrong)) != b-a:
            raise ValueError('unexpected position encoding')
        bad[a:b] = vector(axis, wrong)
    return bytes(bad), y


class LongSpec(TestCase):
    def test_short_series_bytes_and_upper_bound(self):
        # Concatenated CATPrtCont streams for counts 1..4 before H-228.
        for sharp, digest in ((False, 'ad4bfbcb35b86dcd6ab8d1d64c580bf847ad402202b920465cf101e9fa8a3ab9'),
                              (True, '5ec471a2cd64b5cab6c5a7d33ff02393f377ab3da1f455725a5dac1122539976')):
            streams = b''.join(_spec(_plan(n, sharp), sharp) for n in range(1, 5))
            self.assertEqual(sha256(streams).hexdigest(), digest)
            with self.assertRaisesRegex(ValueError, 'one to seven'):
                _spec(_plan(8, sharp), sharp)

    def test_links_ids_and_solver_targets(self):
        for sharp in (False, True):
            for n in (5, 6, 7):
                with self.subTest(sharp=sharp, holes=n):
                    plan = _plan(n, sharp)
                    data = _spec(plan, sharp)
                    groups = feature_groups.read_groups(data)
                    self.assertEqual([(i, h.x, h.y, h.diameter) for i, h in groups],
                                     [(i, *b.center, b.diameter) for i, b in enumerate(plan.bores, 1)])
                    # Read the object headers and both serial lists independently.
                    doc = graft172.Doc(data)
                    ids = [r['ident'] for r in doc.objects.values() if r['ident']]
                    self.assertEqual(len(ids), len(set(ids)))
                    part = constraints191.Part(data)
                    self.assertFalse(part.unread)
                    checks, ranks = constraints191.check(part)
                    self.assertEqual(ranks[15]['free'], 0)
                    count = (18 if sharp else 28)+2*n
                    self.assertEqual(checks['the geometry fits the constraint'], [count, count, []])
                    prior = 25
                    for i, hole in enumerate(doc.links[3]['links']['_FtrList'][2:], 1):
                        op = doc.links[hole]['links']
                        self.assertEqual(op['ResultIN'], (prior, 'ResultOUT'))
                        sketch = op['Sketch']
                        self.assertEqual(doc.owner[sketch], hole)
                        self.assertEqual(ranks[sketch]['rank'], 2)
                        self.assertEqual(ranks[sketch]['free'], 0)
                        solver, support, point, x, y = doc.links[sketch]['links']['_FtrList']
                        self.assertEqual(doc.links[solver]['links']['Constraints'], [x, y])
                        _, h, v = doc.links[support]['links']['_FtrList']
                        for key, axis, mm in zip((x, y), (v, h), plan.bores[i-1].center, strict=True):
                            self.assertEqual(doc.links[key]['links']['elts'],
                                             [axis, point] if mm else [point, axis])
                        prior = hole
                    self.assertEqual(prior, doc.find(f'Bore_Through_{n}'))
                    self.assertEqual(doc.links[3]['links']['ResultOUT'], (prior, 'ResultOUT'))

    def test_legacy_polygon_allocation_would_collide(self):
        data = _spec(_plan(7, True), True)
        doc = graft172.Doc(data)
        sketch_id = doc.objects[doc.find('Position_Bore_7')]['ident']
        self.assertEqual(sketch_id, 5120+400+53)
        line = doc.objects[53]
        a, b = line['frames'][1]
        bad = data[:a]+data[a:b].replace(integer(line['ident']), integer(sketch_id))+data[b:]
        with self.assertRaisesRegex(ValueError, 'duplicate object identifier'):
            feature_groups.read_groups(bad)

    def test_equal_distance_to_a_different_sketch(self):
        data = _spec(_plan(7, False), False)
        bad, _ = redirect_y(data)
        checks, _ = constraints191.check(constraints191.Part(bad))
        self.assertEqual(checks['the geometry fits the constraint'], [42, 42, []])
        with self.assertRaisesRegex(ValueError, 'Hole axis binding'):
            feature_groups.read_groups(bad)
