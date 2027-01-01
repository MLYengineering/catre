"""H-163 · Follow each Hole's own wall and floor through every later operation."""
from dataclasses import replace
from itertools import product
from struct import unpack_from
from unittest import TestCase

from catre import mixed_geometry
from catre.bore56 import Blind
from catre.cgm_check import face_cycles, objects, payload
from catre.circle_check import circle, cylinder
from catre.k4 import shell_check
from catre.lineage import confirmed
from catre.pocket import Plate
from catre.results import cgm_stream
from catre.scope import read_graph
from catre.through63 import Through
from tools.test_blind_history import STOCK, UID, build


CENTERS = ((-55, 24), (12, -32), (54, 18))
# Give every opening the same radius and depth so neither identifies its owner.
BLIND = tuple(Blind(x, y, 10, 8) for x, y in CENTERS)
POCKET = Plate(STOCK, 5, 8)


class IndependentExtents(TestCase):
    def test_equal_floors_in_all_occupied_selections(self):
        options = [(None, Through(x, y, 10), bore) for (x, y), bore in zip(CENTERS, BLIND)]
        for pocket in (None, POCKET):
            for selection in product(*options):
                holes = tuple((n, b) for n, b in enumerate(selection, 1) if b)
                if holes:
                    with self.subTest(pocket=bool(pocket), holes=holes):
                        self.check_stages(pocket, holes)

    def check_stages(self, pocket, holes):
        spec, cgm, graph = build(pocket, holes)
        chain = [s for s in confirmed(spec, graph) if s.kind == 'Hole']
        scopes, cells, _ = read_graph(graph)
        by_feature = {s.feature:s for s in scopes.values()}
        book = objects(cgm)

        def tag(cell):
            return int.from_bytes(cells[cell].details[-5:-1], 'little')

        through = 0
        top, bottom = 48, 86 if pocket else 49
        for i, (step, (_, bore)) in enumerate(zip(chain, holes, strict=True), 1):
            section = by_feature[step.sketch].nodes
            cutter = by_feature[step.operation].nodes
            result = by_feature[step.result]
            old = set(by_feature[step.prior].nodes)
            if isinstance(bore, Blind):
                _, left, right, floor = cutter
                depth = bore.depth
                keep = old - {bottom}
                bottom = result.nodes[0]
                self.assertEqual(set(result.nodes[1:]), keep | {left, right, floor})
                self.assertEqual(cells[floor].parents, (section[0],))
                (plane, rim), = face_cycles(book, tag(floor))
                self.assertEqual(unpack_from('<3d', payload(book, plane, 39)), (0, 0, depth))
                self.assertEqual([circle(book, edge[3]) for edge in rim],
                                 [(plane, bore.x, bore.y, bore.diameter/2)]*2)
                axial = section[2]
            else:
                through += 1
                _, _, left, right = cutter
                depth = STOCK.height
                keep = old - {top, bottom}
                top, bottom = result.nodes[:2]
                self.assertEqual(set(result.nodes[2:]), keep | {left, right})
                axial = section[0]
            for half in (left, right):
                self.assertEqual(cells[half].parents, (axial,))
                (surface, _), = face_cycles(book, tag(half))
                self.assertEqual(cylinder(book, surface),
                                 (bore.x, bore.y, depth/2, bore.diameter/2, -depth/2, depth/2))
            outward = {50, 51, 52, 53, top}
            directions = {tag(n):n not in outward for n in result.nodes}
            shell_check(book, result.body, STOCK, directions, through, i+int(bool(pocket)))

    def test_depth_edits_are_local_even_when_all_floors_start_equal(self):
        groups = tuple(enumerate(BLIND, 1))
        spec, cgm, graph = build(POCKET, groups)
        before = objects(cgm)
        scopes, _, _ = read_graph(graph)
        bodies = {s.feature:s.body for s in scopes.values()}
        for n, step in enumerate(confirmed(spec, graph)[-3:], 1):
            edited = tuple((i, replace(b, depth=13) if i == n else b) for i, b in groups)
            _, new, updated = build(POCKET, edited)
            self.assertEqual(graph, updated)
            after = objects(new)
            self.assertEqual(before.keys(), after.keys())
            changed = {t for t in before if before[t] != after[t]}
            self.assertTrue(changed)
            self.assertTrue(all(bodies[step.prior] < t < bodies[step.result] for t in changed))

    def test_swapping_limits_preserves_volume_but_invalidates_history(self):
        first, middle, last = BLIND
        through = tuple(Through(x, y, 10) for x, y in CENTERS)
        spec, _, _ = build(POCKET, ((1, first), (2, middle), (3, through[2])))
        journal = mixed_geometry.journal(POCKET, through[0], middle, last)
        cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
        with self.assertRaisesRegex(ValueError, 'section and caps disagree'):
            mixed_geometry.history(cgm, spec, UID, journal)
