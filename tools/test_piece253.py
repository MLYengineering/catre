"""H-253. Check location ordering in CATPrtCont independently of the rebuild."""
import unittest

from catre import studio
from tools import native212 as native, piece253 as piece


class Limits(unittest.TestCase):
    def test_limit_fields_and_duplicate_insertion(self):
        for kind in piece.KINDS:
            with self.subTest(kind=kind):
                raw = piece.build(kind)
                plan, names, ranges = piece.inspect(raw)
                r = native.Rows(raw)
                edge = piece.label_of(r)
                self.assertEqual(len(plan['operations']), 4 if kind == 'arc' else 3)
                self.assertEqual([q[0] - edge for q in names], [5, 6])
                self.assertEqual([q[1] - r.ident(edge) for q in names], [-2, -1])
                for field, location, spans in zip(piece.FIELDS, names, ranges):
                    t = location[0]
                    self.assertEqual(r.link(edge, field), [t])
                    self.assertEqual(r.rows[t]['flag'], 12)
                    self.assertNotIn('position', r.rows[t]['link'])
                    for row, key, typ, operand in ((edge, field, 26, 1), (t, '_Label', 10, 34), (t, '_SpecList', 23, 2)):
                        f = r.field(row, key)
                        self.assertEqual((f['type'], f['marker'], f['seen']), (typ, 0xe0, operand))
                    self.assertEqual(r.field(t, '_SpecList')['mode'], 8)
                    self.assertTrue(all(0 <= lo < hi <= len(r.regions[r.spec].payload) for lo, hi in spans.values()))
                with self.assertRaisesRegex(ValueError, 'unused pair'):
                    piece.insert(r, piece.design(kind, False)[1])

    def test_arc_changes_only_the_order_of_the_two_names(self):
        normal, reverse = [piece.inspect(piece.build('arc', side)) for side in (False, True)]
        self.assertEqual(normal[0]['operations'], reverse[0]['operations'])
        self.assertEqual([r[2:] for r in normal[1]], [r[2:] for r in reversed(reverse[1])])
        self.assertNotEqual(normal[1], reverse[1])

    def test_one_wall_twice_is_refused_before_allocating_rows(self):
        plan, (first, _) = piece.design('fillet', False)
        r = native.Rows(studio._specification(studio.checked(plan)))
        initial = r.raw()
        with self.assertRaisesRegex(ValueError, 'distinct walls'):
            piece.insert(r, [first, first])
        self.assertEqual(initial, r.raw())
