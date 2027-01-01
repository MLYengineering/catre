"""H-162-holes · Hole ownership and selector widths, without a CGM or display dependency."""
from itertools import combinations
from unittest import TestCase

from catre.construct import Block, integer
from catre.feature_groups import compose, read_groups, read_holes, read_positioned
from catre.graph import decode
from catre.pocket import Plate
from catre.product import Identity
from catre.spec_stream import parse, ref
from catre.synchro import links
from catre.through63 import Through


class OrderedGroups(TestCase):
    block = Block(180, 110, 20)
    pocket = Plate(block, 15, 10)
    uid = Identity(1797811200, 19001)
    groups = ((1, Through(-55, 24, 10)), (2, Through(12, -32, 10)), (3, Through(54, 18, 10)))

    def build(self, groups, pocket=None):
        return compose(self.block, identity=self.uid.sketch, positioned=True,
                       groups=groups, pocket=pocket)

    def check_members(self, data, stream, start, prior, number):
        rows = stream.rows[start:start+39]
        nodes = [decode(data, r.offset, r.end, stream.words) for r in rows]
        self.assertEqual(links(rows[11], stream.words)['ResultIN'], (prior, 'ResultOUT'))
        op = self.uid.line_id + {1:140, 2:200, 3:260}[number]
        self.assertEqual(nodes[11].ident, op)
        self.assertEqual(nodes[19].ident, op-28)
        expected = list(range(op-47, op-8))
        expected[8], expected[11], expected[12], expected[23] = None, op, op+1, None
        self.assertEqual([n and n.ident for n in nodes], expected)
        return rows[11].serial

    def test_all_subsets_preserve_members_and_relink_their_predecessors(self):
        for pocket, prefix, previous in ((None, 54, 25), (self.pocket, 81, 62)):
            for count in (1, 2, 3):
                for groups in combinations(self.groups, count):
                    with self.subTest(pocket=bool(pocket), groups=groups):
                        data = self.build(groups, pocket)
                        self.assertEqual(read_groups(data), groups)
                        stream = parse(data)
                        self.assertEqual(len(stream.rows), prefix+39*count)
                        prior = previous
                        for k, (number, _) in enumerate(groups):
                            prior = self.check_members(data, stream, prefix+39*k, prior, number)
                        if groups[-1][0] == 3:
                            for reader in (read_positioned, read_holes):
                                with self.assertRaises(ValueError):
                                    reader(data)
                        else:
                            original = compose(self.block, identity=self.uid.sketch, positioned=True,
                                               pocket=pocket, hole=groups[0][1], slot=groups[0][0],
                                               second=groups[1][1] if count == 2 else None)
                            self.assertEqual(data, original)

    def test_hide_both_private_sketches_across_the_fixed_selector_boundary(self):
        for groups, key in ((self.groups, '32cc000000'), (self.groups[1:], '32cc000000'),
                            (self.groups[::2], 'fd')):
            stream = parse(self.build(groups, self.pocket))
            self.assertEqual(ref(stream.words, 'VPGlobal'), bytes.fromhex(key))
            hidden = bytes.fromhex('82'+key+'8eea84c4ff00')
            for k in range(len(groups)):
                for sketch in (82+39*k, 106+39*k):
                    self.assertEqual(stream.rows[sketch-1].kind, 'PRTSketch')
                    self.assertEqual(stream.attrs[sketch-1], hidden)

    def test_third_group_cannot_reuse_deleted_ids(self):
        data = self.build(self.groups[::2], self.pocket)
        # Replace the diameter ID in all incoming links as well as its own record.
        bad = data.replace(integer(self.uid.line_id+232), integer(self.uid.line_id+172))
        with self.assertRaisesRegex(ValueError, 'Hole group identifiers'):
            read_groups(bad)
        # Restore Hole 2's solid ID in a single link, retaining the current serial.
        for serial, reason in ((132, 'operation predecessor'), (138, 'Hole limit predecessor')):
            row = parse(data).rows[serial-1]
            old = integer(self.uid.line_id+141)
            at = data.index(old, row.offset, row.end)
            bad = data[:at]+integer(self.uid.line_id+201)+data[at+len(old):]
            with self.assertRaisesRegex(ValueError, reason):
                read_groups(bad)

    def test_reject_ambiguous_numbers_and_mixed_calling_conventions(self):
        a, b, c = self.groups
        for groups in ((), [a], (a, a), (a, c, b), (a, b, c, c), (a, (4, c[1])),
                       ((True, a[1]),), ((0, a[1]),), ((1, None),), (a, (2,))):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                self.build(groups)
        for kw in (dict(positioned=False), dict(positioned=True, hole=a[1]),
                   dict(positioned=True, second=b[1]), dict(positioned=True, slot=2)):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                compose(self.block, identity=self.uid.sketch, groups=self.groups, **kw)
