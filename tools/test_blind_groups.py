"""Positioned blind Hole 2 in a generated CATPrtCont, without a solid or display."""
from dataclasses import replace
from unittest import TestCase

from catre.bore56 import Blind
from catre.construct import Block, integer, scalar
from catre.feature_groups import compose, read_groups, read_holes, read_positioned
from catre.foundation import compact
from catre.graph import compact_at, decode, word
from catre.pocket import Plate
from catre.product import Identity
from catre.spec_stream import parse, ref
from catre.synchro import links
from catre.through63 import Through


class BlindGroups(TestCase):
    uid = Identity(1797811200, 19001)
    block = Block(180, 110, 20)
    pocket = Plate(block, 15, 10)
    a = 1, Through(-55, 24, 10)
    b = 2, Blind(12, -32, 10, 8)
    c = 3, Through(54, 18, 10)

    def build(self, groups, pocket=None):
        return compose(self.block, identity=self.uid.sketch, positioned=True,
                       groups=groups, pocket=pocket)

    def test_blind_members_and_ordinals_after_compaction(self):
        a, b, c = self.a, self.b, self.c
        for pocket, prefix, prior in ((None, 54, 25), (self.pocket, 81, 62)):
            for groups in ((a, b, c), (a, b), (b, c), (b,)):
                with self.subTest(pocket=bool(pocket), groups=groups):
                    data = self.build(groups, pocket)
                    self.assertEqual(read_groups(data), groups)
                    stream = parse(data)
                    self.assertEqual(len(stream.rows), prefix+39*len(groups)+2)
                    start = prefix+39*groups.index(b)
                    rows = stream.rows[start:start+41]
                    nodes = [decode(data, r.offset, r.end, stream.words) for r in rows]
                    op = self.uid.line_id+200
                    expected = list(range(op-47, op-6))
                    expected[11:13] = [op, op+1]
                    for i in (8, 14, 23):  # two default limit literals and a String
                        expected[i] = None
                    self.assertEqual([n and n.ident for n in nodes], expected)
                    self.assertEqual((nodes[11].alias, nodes[0].alias),
                                     ('Bore_Blind_2', 'Position_Bore_2'))
                    self.assertEqual(links(rows[11], stream.words)['ResultIN'],
                                     (prefix+12 if a in groups else prior, 'ResultOUT'))
                    self.assertEqual(links(rows[0], stream.words)['_FtrList'][-2:], [start+39, start+41])
                    self.assertEqual([nodes[j].value for j in (9, 15, 19, 37, 39)], [8, 8, 10, 12, 32])
                    self.assertEqual(nodes[13].refs['Length'], op-32)
                    for reader in (read_positioned, read_holes):
                        with self.assertRaises(ValueError):
                            reader(data)
                    # Check document ordinals in physical order across both Hole forms.
                    for kind in ('Hole', 'SimpleLimit', 'PRTSketch', 'MFparameter', 'ConstraintDYS'):
                        members = (r for r in stream.rows if r.kind == kind)
                        for k, row in enumerate(members, 1):
                            _, at = word(data, row.offset+15, stream.words)
                            _, at = word(data, at, stream.words)
                            self.assertEqual(compact_at(data, at+11)[0], k)  # EA + serial + stamp

    def test_depth_edit_changes_only_two_depth_values_and_four_section_entities(self):
        # A depth of 12 equals the fixed Through section extent.
        for pocket, op in ((None, 105), (self.pocket, 132)):
            groups = self.a, self.b, self.c
            edited = self.a, (2, replace(self.b[1], depth=12)), self.c
            before, after = self.build(groups, pocket), self.build(edited, pocket)
            self.assertEqual(read_groups(after), edited)
            old, new = parse(before), parse(after)
            changed = []
            for i, j in zip(old.rows, new.rows, strict=True):
                self.assertEqual(before[i.link:i.link_end], after[j.link:j.link_end])
                if before[i.offset:i.end] != after[j.offset:j.end]:
                    changed.append((i.serial-op, i.role))
            self.assertEqual(changed, [(-2, 'Depth'), (4, 'Depth'), (19, 'Line'),
                                       (20, 'Point'), (21, 'Point'), (22, 'Line')])
            self.assertEqual(before[old.last:], after[new.last:])

    def test_stale_depth_geometry_aliases_and_links(self):
        data = self.build((self.a, self.b, self.c), self.pocket)
        stream = parse(data)
        op = 132
        uid = self.uid.line_id

        def mutate(serial, old, new, *, relation=False):
            row = stream.rows[serial-1]
            start, end = (row.link, row.link_end) if relation else (row.offset, row.end)
            at = data.index(old, start, end)
            self.assertEqual(len(old), len(new))
            return data[:at]+new+data[at+len(old):]

        for offset, value in ((-2, 8), (4, 8), (19, 8), (20, 8), (21, 8), (22, -8),
                              (26, 12), (28, 32)):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                read_groups(mutate(op+offset, scalar(value), scalar(value+1)))
        alias = ref(stream.words, 'MMAlias')+b'\xd4\xc9\xe8\xc0\x12\x37'
        for offset, old, new in ((0, 'Bore_Blind_2', 'Bore_Through'),
                                 (-11, 'Position_Bore_2', 'Position_Bore_3')):
            with self.assertRaisesRegex(ValueError, 'Hole aliases'):
                read_groups(mutate(op+offset, alias+ref(stream.words, old), alias+ref(stream.words, new)))
        with self.assertRaisesRegex(ValueError, 'Hole limit type'):
            read_groups(mutate(op+3, b'\x81\x81\x49', b'\x84\x81\x49'))
        with self.assertRaisesRegex(ValueError, 'blind Hole depth'):
            read_groups(mutate(op+2, integer(uid+168), integer(uid+162)))
        # Even a coordinated ID change across the driver and its incoming link fails.
        with self.assertRaisesRegex(ValueError, 'Hole group identifiers'):
            read_groups(data.replace(integer(uid+168), integer(uid+198)))
        with self.assertRaisesRegex(ValueError, 'parent'):
            read_groups(mutate(op+4, compact(op+2), compact(op-4), relation=True))
        with self.assertRaisesRegex(ValueError, 'Hole parameter links'):
            read_groups(mutate(op+25, compact(op+4), compact(op-2), relation=True))
        with self.assertRaisesRegex(ValueError, 'Hole solver axes'):
            read_groups(mutate(op+14, integer(uid+182), integer(uid+158), relation=True))
        with self.assertRaisesRegex(ValueError, 'Hole section line'):
            read_groups(mutate(op+19, compact(op+21), compact(op+20), relation=True))
        with self.assertRaisesRegex(ValueError, 'operation predecessor'):
            read_groups(mutate(op+41, integer(uid+201), integer(uid+141)))

    def test_blind_requires_valid_number_depth_and_both_offsets(self):
        bore = self.b[1]
        for number in (0, 4, True):
            with self.assertRaises(ValueError):
                self.build(((number, bore),))
        for depth in (0, None, -1, True, 19.999, 20, 21, float('nan')):
            with self.subTest(depth=depth), self.assertRaises(ValueError):
                self.build(((2, replace(bore, depth=depth)),))
        for x, y in ((0, 3), (12, -.001), (91, 24), (-55, 24)):
            with self.assertRaises(ValueError):
                self.build((self.a, (2, replace(bore, x=x, y=y))))
        with self.assertRaises(ValueError):
            compose(self.block, identity=self.uid.sketch, positioned=True, hole=bore, slot=2)
        with self.assertRaises(ValueError):
            compose(self.block, identity=self.uid.sketch, positioned=True, hole=self.a[1], second=bore)
