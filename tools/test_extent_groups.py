"""H-163 · Independently numbered through and flat-bottom Hole specifications."""
from itertools import product
from unittest import TestCase

from catre.bore56 import Blind
from catre.construct import Block, integer
from catre.feature_groups import compose, read_groups
from catre.foundation import compact
from catre.graph import decode, word
from catre.pocket import Plate
from catre.product import Identity
from catre.spec_stream import parse
from catre.synchro import links
from catre.through63 import Through


class ExtentGroups(TestCase):
    uid = Identity(1797811200, 19001)
    stock = Block(180, 110, 20)
    pocket = Plate(stock, 15, 10)
    centers = ((-55, 24), (12, -32), (54, 18))

    def build(self, groups, pocket):
        return compose(self.stock, identity=self.uid.sketch, positioned=True,
                       groups=groups, pocket=pocket)

    def test_every_selection_has_separate_live_lengths(self):
        for choices in product((None, Through, Blind), repeat=3):
            if not any(choices):
                continue
            groups = tuple((n, Through(x, y, 10) if kind is Through else Blind(x, y, 10, 8))
                           for n, (kind, (x, y)) in enumerate(zip(choices, self.centers), 1) if kind)
            for pocket, prefix, previous in ((None, 54, 25), (self.pocket, 81, 62)):
                with self.subTest(pocket=bool(pocket), groups=groups):
                    data = self.build(groups, pocket)
                    self.assertEqual(read_groups(data), groups)
                    stream = parse(data)
                    start, prior = prefix, previous
                    for n, bore in groups:
                        blind = isinstance(bore, Blind)
                        rows = stream.rows[start:start+(41 if blind else 39)]
                        nodes = [decode(data, r.offset, r.end, stream.words) for r in rows]
                        suffix = '' if n == 1 else f'_{n}'
                        self.assertEqual(nodes[0].alias, 'Position_Bore'+suffix)
                        self.assertEqual(nodes[11].alias, ('Bore_Blind' if blind else 'Bore_Through')+suffix)
                        fields = links(rows[11], stream.words)
                        self.assertEqual(fields['ResultIN'], (prior, 'ResultOUT'))
                        self.assertEqual(fields['StartLimit'], start+14)
                        self.assertEqual(links(rows[13], stream.words)['Length'], start+16)
                        self.assertEqual(links(rows[-5], stream.words)['MAvalue'], start+16)
                        op = self.uid.line_id + 140 + 60*(n-1)
                        self.assertEqual((nodes[11].ident, nodes[15].ident, nodes[19].ident),
                                         (op, op-32, op-28))
                        self.assertEqual(nodes[13].refs.get('Length'), op-32 if blind else None)
                        self.assertEqual(nodes[15].value, 8 if blind else 20)
                        start, prior = start+len(rows), start+12
                    self.assertEqual(start, len(stream.rows))

    def test_equal_blind_depths_cannot_exchange_owners(self):
        groups = tuple((n, Blind(x, y, 10, 8)) for n, (x, y) in enumerate(self.centers, 1))
        data = self.build(groups, self.pocket)
        stream = parse(data)
        # Hole 3's driver is on row 179. Replace a single reference with
        # the same role on Hole 2, whose driver is on row 138.
        limit = stream.rows[177-1]
        for field, offset, reason in (('Length', 228, 'blind Hole depth'),
                                      ('BottomAngle', 229, 'Hole bottom angle owner')):
            with self.subTest(field=field):
                ident = self.uid.line_id+offset
                old, new = integer(ident), integer(ident-60)
                at = data.index(old, limit.offset, limit.end)
                with self.assertRaisesRegex(ValueError, reason):
                    read_groups(data[:at]+new+data[at+len(old):])
        param = stream.rows[200-1]
        at = data.index(compact(179), param.link, param.link_end)
        with self.assertRaisesRegex(ValueError, 'Hole parameter links'):
            read_groups(data[:at]+compact(138)+data[at+len(compact(179)):])

        # Even with correct serials and IDs a duplicate active ordinal
        # would give two features the same limit number.
        for serial in (175, 177):
            _, p = word(data, stream.rows[serial-1].offset+15, stream.words)
            _, p = word(data, p, stream.words)
            at = p+11
            self.assertEqual(data[at:at+1], compact(3))
            with self.assertRaisesRegex(ValueError, 'Hole or limit ordinal'):
                read_groups(data[:at]+compact(2)+data[at+1:])
