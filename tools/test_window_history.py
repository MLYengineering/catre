"""H-166 · Keep a rectangular Pocket in the history of later Hole cuts."""
from dataclasses import replace
from importlib.util import find_spec
from struct import unpack_from
from unittest import TestCase, skipUnless

from catre import k1, mixed_geometry
from catre.bore56 import Blind
from catre.cgm_check import face_cycles, objects, payload
from catre.construct import Block
from catre.feature_groups import compose
from catre.k4 import shell_check
from catre.lineage import confirmed
from catre.pocket import Plate, Window
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import read_graph
from catre.sketch_plane import require_local, separate_profile
from catre.through63 import Through


UID = Identity(1797811200, 19001)
WINDOW = Window(Block(180, 110, 20), Block(50, 30, 6))
A, B, C = Blind(-65, 24, 10, 8), Blind(-35, 24, 10, 13), Through(54, 18, 10)


class WindowHistory(TestCase):
    def test_journal_extends_the_local_plane_k5_prefix(self):
        prefix = separate_profile(k1.journal(WINDOW), WINDOW.cutter)
        for count in range(1, 4):
            current = mixed_geometry.journal(WINDOW, *(A, B, C)[:count])
            self.assertTrue(current.encode().startswith(prefix.encode()))
            prefix = current

    def test_carry_all_four_walls_and_floor_through_each_shell(self):
        edited = Window(Block(180, 110, 24), Block(50, 30, 9))
        for part, holes in ((WINDOW, (A, B, C)), (edited, (replace(A, depth=12), B, C)),
                            (WINDOW, (C, A)), (WINDOW, (C,))):
            with self.subTest(part=part, holes=holes):
                self.check_shells(part, holes)

    def check_shells(self, part, holes):
        spec = compose(part.base, identity=UID.sketch, pocket=part, positioned=True,
                       groups=tuple(enumerate(holes, 1)))
        journal = mixed_geometry.journal(part, *holes)
        cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
        graph = mixed_geometry.history(cgm, spec, UID, journal)
        chain = confirmed(spec, graph)
        self.assertEqual([s.kind for s in chain], ['Pad', 'Pocket']+['Hole']*len(holes))
        scopes, cells, _ = read_graph(graph)
        by = {s.feature:s for s in scopes.values()}
        book = objects(cgm)

        def tag(n):
            return int.from_bytes(cells[n].details[-5:-1], 'little')

        sketch = by[chain[1].sketch]
        require_local(book, by[57].body, sketch.body)
        opening, *walls, floor = by[chain[1].operation].nodes
        self.assertEqual([cells[n].parents for n in walls], [(n,) for n in reversed(sketch.nodes)])
        (plane, rim), = face_cycles(book, tag(floor))
        self.assertEqual(len(rim), 4)
        self.assertEqual(unpack_from('<d', payload(book, plane, 39), 16)[0], part.cutter.height)
        exit_face, through = 48, 0
        for i, stage in enumerate(chain[1:]):
            result = by[stage.result]
            self.assertNotIn(opening, result.nodes)
            self.assertTrue({*walls, floor}.issubset(result.nodes))
            if i and isinstance(holes[i-1], Through):
                through += 1
                exit_face, entry = result.nodes[:2]
            else:
                entry = result.nodes[0]
            self.assertEqual([len(loop) for _, loop in face_cycles(book, tag(entry))],
                             [4]+[2]*i+[4])
            self.assertEqual([len(loop) for _, loop in face_cycles(book, tag(exit_face))],
                             [4]+[2]*through)
            outward = {50, 51, 52, 53, exit_face}
            directions = {tag(n):n not in outward for n in result.nodes}
            shell_check(book, result.body, part.base, directions, through, i+1, sides=(4,)+(2,)*i)

    def test_same_operation_count_different_pocket_profile(self):
        circle = Plate(WINDOW.base, 15, 6)
        for actual, wrong in ((WINDOW, circle), (circle, WINDOW)):
            spec = compose(WINDOW.base, identity=UID.sketch, pocket=wrong, positioned=True,
                           groups=((1, A),))
            journal = mixed_geometry.journal(actual, A)
            cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
            with self.assertRaisesRegex(ValueError, 'Pocket profile shape'):
                mixed_geometry.history(cgm, spec, UID, journal)

    def test_reject_breakthrough_or_contact(self):
        with self.assertRaisesRegex(ValueError, 'blind rectangular Pocket'):
            mixed_geometry.journal(Window(WINDOW.base, Block(50, 30, 20)), A)
        for hole in (Through(30, 12, 10), Blind(-28, 19, 10, 8)):
            with self.assertRaisesRegex(ValueError, 'intersects rectangular Pocket'):
                mixed_geometry.journal(WINDOW, hole)

    @skipUnless(find_spec('scipy'), 'optional triangulator')
    def test_curved_display_budgets_two_boxes_and_three_round_cuts(self):
        from catre.generator import Design
        from catre.plate_measure import check
        part = Design(WINDOW.base, WINDOW, tuple(enumerate((A, B, C), 1)), positioned=True)
        mesh = check(part._render(UID), **part.geometry())['display']
        # Six complete rims at 36 samples each. A single through cut gives
        # Euler characteristic zero, so a closed triangulation has F = 2V.
        self.assertEqual(mesh['points'], 16+6*36)
        self.assertEqual(mesh['triangles'], 2*mesh['points'])
        self.assertEqual(mesh['faces'], 19)
