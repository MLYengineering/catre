"""H-162 companion · Track a flat blind floor through surviving Hole groups."""
from dataclasses import replace
from struct import unpack_from
from unittest import TestCase

from catre import hole_spec, k13, k18, mixed_geometry
from catre.bore56 import Blind
from catre.cgm_check import face_cycles, objects, payload
from catre.construct import Block
from catre.feature_groups import compose
from catre.k4 import shell_check
from catre.lineage import confirmed
from catre.pocket import Plate
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import read_graph
from catre.through63 import Through


UID = Identity(1797811200, 19001)
STOCK = Block(180, 110, 20)
POCKET = Plate(STOCK, 15, 10)
A, B, C = Through(-55, 24, 10), Blind(12, -32, 10, 8), Through(54, 18, 10)


def build(pocket, groups):
    spec = compose(STOCK, identity=UID.sketch, pocket=pocket, positioned=True, groups=groups)
    journal = mixed_geometry.journal(pocket or STOCK, *(hole for _, hole in groups))
    cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
    return spec, cgm, mixed_geometry.history(cgm, spec, UID, journal)


class BlindHistory(TestCase):
    def test_existing_k13_and_k18_streams(self):
        for last in (None, C):
            expected = k18.journal(STOCK, B, C) if last else k13.journal(STOCK, B)
            spec = hole_spec.make_spec((STOCK, B), identity=UID.sketch, second=last)
            journal = mixed_geometry.journal(STOCK, B, last)
            self.assertEqual(journal.encode(), expected.encode())
            cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
            self.assertEqual(mixed_geometry.history(cgm, spec, UID, journal),
                             k13.history(cgm, spec, UID, expected))

    def test_surviving_floor_and_successive_caps(self):
        for pocket in (None, POCKET):
            for slots in ((2,), (1, 2), (2, 3), (1, 2, 3)):
                with self.subTest(pocket=bool(pocket), slots=slots):
                    groups = tuple((n, (A, B, C)[n-1]) for n in slots)
                    spec, cgm, graph = build(pocket, groups)
                    chain = confirmed(spec, graph)
                    scopes, cells, _ = read_graph(graph)
                    by_feature = {s.feature:s for s in scopes.values()}
                    book = objects(cgm)

                    def tag(node):
                        return int.from_bytes(cells[node].details[-5:-1], 'little')

                    exit_face, entry = 48, 86 if pocket else 49
                    through = 0
                    for i, step in enumerate(chain[-len(slots):], 1):
                        section = by_feature[step.sketch].nodes
                        cutter = by_feature[step.operation].nodes
                        previous = set(by_feature[step.prior].nodes)
                        result = by_feature[step.result]
                        if slots[i-1] == 2:
                            radial, _, axial, _ = section
                            opening, left, right, floor = cutter
                            new_entry, *rest = result.nodes
                            self.assertEqual([cells[n].parents for n in (opening, new_entry)],
                                             [(entry,), (entry,)])
                            self.assertEqual(cells[floor].parents, (radial,))
                            (plane, rim), = face_cycles(book, tag(floor))
                            self.assertEqual(len(rim), 2)
                            self.assertEqual(unpack_from('<d', payload(book, plane, 39), 16)[0],
                                             B.depth)
                            self.assertEqual(set(rest), (previous-{entry}) | {left, right, floor})
                            entry = new_entry
                        else:
                            through += 1
                            axial, _, _ = section
                            top, bottom, left, right = cutter
                            new_exit, new_entry, *rest = result.nodes
                            for a, b in ((top, bottom), (new_exit, new_entry)):
                                self.assertEqual((cells[a].parents, cells[b].parents),
                                                 ((exit_face,), (entry,)))
                            kept = previous - {entry, exit_face}
                            self.assertEqual(set(rest), kept | {left, right})
                            exit_face, entry = new_exit, new_entry
                        self.assertEqual([cells[n].parents for n in (left, right)], [(axial,)]*2)
                        outward = {50, 51, 52, 53, exit_face}
                        signs = {tag(n):n not in outward for n in result.nodes}
                        shell_check(book, result.body, STOCK, signs, through, i+int(bool(pocket)))

    def test_middle_depth_leaves_both_through_stages_intact(self):
        for pocket in (None, POCKET):
            groups = tuple(enumerate((A, B, C), 1))
            spec, cgm, graph = build(pocket, groups)
            _, new, updated = build(pocket, (groups[0], (2, replace(B, depth=13)), groups[2]))
            self.assertEqual(graph, updated)
            before, after = objects(cgm), objects(new)
            self.assertEqual(before.keys(), after.keys())
            change = {t for t in before if before[t] != after[t]}
            first, middle, _ = confirmed(spec, graph)[-3:]
            scopes, cells, _ = read_graph(graph)
            by_feature = {s.feature:s for s in scopes.values()}
            first_body, middle_body = by_feature[first.result].body, by_feature[middle.result].body
            self.assertTrue(change)
            self.assertTrue(all(first_body < t < middle_body for t in change))
            floor = by_feature[middle.operation].nodes[-1]
            tag = int.from_bytes(cells[floor].details[-5:-1], 'little')
            for book, depth in ((before, B.depth), (after, 13)):
                (plane, _), = face_cycles(book, tag)
                self.assertEqual(unpack_from('<d', payload(book, plane, 39), 16)[0], depth)

    def test_reject_stale_mode_and_floor_breakthrough(self):
        for holes in ((B, A, B), (A, B, replace(B, x=15)), (B, B)):
            with self.assertRaisesRegex(ValueError, 'intersecting or tangent tools'):
                mixed_geometry.journal(POCKET, *holes)
        through = Through(B.x, B.y, B.diameter)
        for hole, wrong in ((B, through), (through, B)):
            spec = compose(STOCK, identity=UID.sketch, positioned=True, groups=((2, wrong),))
            journal = mixed_geometry.journal(STOCK, hole)
            cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
            with self.assertRaisesRegex(ValueError, 'section and caps disagree'):
                mixed_geometry.history(cgm, spec, UID, journal)
        for depth in (0, 19.999, 20, 21):
            with self.assertRaises(ValueError):
                mixed_geometry.journal(POCKET, A, replace(B, depth=depth), C)
