"""H-168 · The cut changes the Pocket floor and exit, leaving the stock entry intact."""
from dataclasses import replace
from struct import unpack, unpack_from
from unittest import TestCase

from catre.cgm_check import counted, decode_targets, face_cycles, objects, payload
from catre.circle_check import circle, cylinder
from catre.construct import Block
from catre.k1 import cut_journal
from catre.k4 import shell_check
from catre.pocket import Plate, Window
from catre.results import cgm_stream


class FloorJournal(TestCase):
    def test_floor_moves_but_sketch_remains_on_xy(self):
        for height, floor, blind in ((20, 6, 8), (24, 9, 12)):
            base = Block(180, 110, height)
            pocket = Window(base, Block(50, 30, floor))
            final = Plate(base, 5, None, 10, 4)
            a, b = Plate(base, 5, blind, -65, 24), Plate(base, 5, 13, -35, 24)
            # Include an earlier through Hole so the exit already has an inner loop.
            for other in ((), (a,), (a, b), (replace(a, depth=None), b)):
                with self.subTest(height=height, other=other):
                    self.check_cut(pocket, other, final)

    def check_cut(self, pocket, other, final):
        base, floor = pocket.base, pocket.cutter.height
        prefix = f'cut{len(other)+2}_'
        earlier = f'cut{len(other)+1}_' if other else ''
        prior = cut_journal((pocket, *other))
        journal = cut_journal((pocket, *other, final), on_floor=True)
        self.assertTrue(journal.encode().startswith(prior.encode()))
        ids = journal.ids
        book = objects(cgm_stream(journal, 1797811200, bytes(16)))

        def refs(name, kind):
            tag = ids[name]
            return counted(tag, payload(book, tag, kind))[0]

        # Two inherited faces retire. The former stock entrance and all
        # earlier cylindrical walls must still be in the resulting shell.
        old = set(refs(earlier+'result_shell', 97))
        new = set(refs(prefix+'result_shell', 97))
        old_exit = prior.ids.get('cut2_ttrim', ids['face5'])
        self.assertEqual(old-new, {old_exit, ids['cut_face5']})
        self.assertEqual(new-old, {ids[prefix+k] for k in ('face0', 'face1', 'btrim', 'ttrim')})
        self.assertIn(ids[earlier+'btrim'], old & new)
        self.assertEqual(refs(prefix+'btrim', 95),
                         [ids['cut_top'], ids['cut_loop5'], ids[prefix+'floor_inner']])
        outer, inner = face_cycles(book, ids[prefix+'btrim'])
        self.assertEqual([outer], face_cycles(book, ids['cut_face5']))
        self.assertEqual([(edge, sense) for edge, _, _, _, sense in inner[1]],
                         [(ids[prefix+'be0'], 2), (ids[prefix+'be1'], 2)])
        outward = {ids[f'face{i}'] for i in range(4)} | {ids[prefix+'ttrim']}
        shell_check(book, ids['solid'], base, {f:f not in outward for f in new},
                    1+sum(c.through for c in other), 2+len(other), sides=(4,)+(2,)*(1+len(other)))

        # Lift the cylindrical chart, both transverse curves and their seam
        # incidences. Local v must no longer span the entire stock thickness.
        x, y, z, r, lo, hi = cylinder(book, ids[prefix+'mantle'])
        self.assertEqual((x, y, z+lo, z+hi, r), (10, 4, floor, base.height, 5))
        for side, plane, v in (('b', 'cut_top', lo), ('t', 'top', hi)):
            self.assertEqual(circle(book, ids[prefix+side+'cap']), (ids[plane], x, y, r))
            self.assertEqual(unpack_from('<d', payload(book, ids[plane], 39), 16)[0], z+v)
            iso = ids[prefix+side+'iso']
            (wall,), raw = decode_targets(iso, payload(book, iso, 24), 1)
            self.assertEqual(wall, ids[prefix+'mantle'])
            self.assertEqual(unpack('<H3d', raw)[:2], (2, v))
            for seam in '01':
                tag = ids[prefix+side+'z'+seam]
                _, data = counted(tag, payload(book, tag, 6))
                self.assertEqual(unpack('<dIdI', data), (v, 1, v, 1))
        self.assertEqual(unpack_from('<d', payload(book, ids[prefix+'supportplane'], 39), 16)[0], 0.)

    def test_no_blind_contact_or_multiple_floor_openings(self):
        base = Block(180, 110, 20)
        pocket = Window(base, Block(50, 30, 6))
        hole = Plate(base, 5, None, 10, 4)
        for cuts in ((pocket, replace(hole, depth=14)), (pocket, replace(hole, x=20)),
                     (pocket, replace(hole, x=21)), (pocket, replace(hole, x=45)),
                     (pocket, replace(hole, x=-10), hole), (hole,)):
            with self.assertRaisesRegex(ValueError, 'through cut in floor'):
                cut_journal(cuts, on_floor=True)
