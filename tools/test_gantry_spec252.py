"""H-252. Independent R21 roster, driver and private identifier controls."""
from unittest import TestCase

from catre import feature_groups, rounded_spec, section_cgm, section_ids
from catre.construct import integer
from catre.product import Identity
from tools import constraints191, graft172
from tools.test_gantry_cgm252 import gantry


_UID = Identity(1600000000, 2048)


def _spec(n):
    plan = gantry(n)
    block = section_cgm._stock(plan, rounded_stock=True)
    return rounded_spec.compose(block, identity=_UID.sketch, plan=plan, tangencies=True,
                                constrain_outline=True, allocation=section_ids.allocate(n))


class Allocation(TestCase):
    def test_existing_intervals_and_closed_bounds(self):
        for polygon, maximum in ((False, 7), (True, 11)):
            for n in range(maximum+1):
                for slots in range(1, 6):
                    ids = section_ids.allocate(n, slots, polygon=polygon)
                    self.assertEqual(len(ids.holes), n)
                    self.assertEqual(ids.slots[0], 1000 if polygon else 600)
                    self.assertLess(ids.slots[-1]+80, ids.product)
            with self.assertRaises(ValueError):
                section_ids.allocate(maximum+1, 1, polygon=polygon)
        for args in [(14, 0), (0, 0), (0, 6), (-1, 1)]:
            with self.assertRaises(ValueError):
                section_ids.allocate(*args)

    def test_all_new_counts_include_two_private_sketches_per_hole(self):
        for n in range(8, 14):
            with self.subTest(holes=n):
                spec = _spec(n)
                doc = graft172.Doc(spec)
                ids = [row['ident'] for row in doc.objects.values() if row['ident']]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertLess(max(ids), _UID.line_id+section_ids.allocate(n).product)
                part = constraints191.Part(spec)
                checks, ranks = constraints191.check(part)
                self.assertFalse(part.unread)
                self.assertEqual(checks['the geometry fits the constraint'], [28+2*n, 28+2*n, []])
                _, pad, *holes = doc.links[3]['links']['_FtrList']
                self.assertEqual(len(holes), n)
                seen = set()
                for i, op in enumerate(holes):
                    f = doc.links[op]['links']
                    self.assertEqual(f['ResultIN'], (holes[i-1] if i else pad, 'ResultOUT'))
                    self.assertEqual(ranks[f['Sketch']]['free'], 0)
                    self.assertEqual(ranks[f['Sketch']]['rank'], 2)
                    for key in ('Sketch', 'Profile', 'Diameter'):
                        self.assertEqual(doc.owner[f[key]], op)
                        self.assertNotIn(f[key], seen)
                        seen.add(f[key])
                with self.assertRaisesRegex(ValueError, 'roster'):
                    feature_groups.read_chain(spec)  # legacy reader stays bounded

    def test_wrong_profile_id_and_last_alias_do_not_change_any_diameter(self):
        spec = _spec(13)
        doc = graft172.Doc(spec)
        first, last = (doc.find(f'Bore_Through_{i}') for i in (7, 13))
        a, b = [doc.objects[doc.links[h]['links']['Profile']] for h in (first, last)]
        start, stop = b['frames'][1]
        bad = spec[:start]+spec[start:stop].replace(integer(b['ident']), integer(a['ident']))+spec[stop:]
        with self.assertRaisesRegex(ValueError, 'duplicate object identifier'):
            feature_groups.read_chain(bad, max_through=13)
        bad = spec.replace(b'Position_Bore_13', b'Position_Bore_12')
        with self.assertRaisesRegex(ValueError, 'aliases'):
            feature_groups.read_chain(bad, max_through=13)
