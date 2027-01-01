"""H-158 · Verify all intermediate CGM shells and their history without a display."""
from dataclasses import replace
from pathlib import Path
from unittest import TestCase

from catre import mixed_geometry
from catre.cgm_check import check_solid, counted, objects
from catre.check_document import read_regions
from catre.construct import Block
from catre.feature_groups import compose
from catre.k4 import shell_check
from catre.lineage import confirmed
from catre.pocket import Plate
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import allocations, read_graph
from catre.through63 import Through


class MixedHistory(TestCase):
    uid = Identity(1797811200, 19001)
    pocket = Plate(Block(140, 80, 16), 15, 10)
    first = Through(-44, 21, 10)
    second = Through(32, -19, 10)

    def geometry(self, pocket, first, second=None):
        journal = mixed_geometry.journal(pocket, first, second)
        saved = replace(self.uid, epoch=self.uid.epoch+self.uid.elapsed)
        return journal, cgm_stream(journal, saved.epoch, saved.uid(0x100))

    def build(self, second):
        journal, cgm = self.geometry(self.pocket, self.first, second)
        spec = compose(self.pocket.base, identity=self.uid.sketch, pocket=self.pocket,
                       hole=self.first, second=second, positioned=True)
        return spec, cgm, mixed_geometry.history(cgm, spec, self.uid, journal)

    def test_existing_mixed_streams_are_unchanged(self):
        journal, cgm = self.geometry(Plate(Block(180, 100, 25), 15, 10), Through(-55, -25, 10))
        examples = Path(__file__).resolve().parents[1]/'examples/features'
        for name in ('K19_pocket_hole', 'K20_positioned'):
            regions = read_regions((examples/(name+'.CATPart')).read_bytes())
            self.assertEqual(cgm, regions[20].payload)
            history = mixed_geometry.history(cgm, regions[16].payload, self.uid, journal)
            self.assertEqual(history, regions[23].payload)

    def test_solid_chain_and_face_directions(self):
        spec, cgm, history = self.build(self.second)
        chain = confirmed(spec, history)
        self.assertEqual([(s.operation, s.result, s.sketch) for s in chain],
                         [(25, 26, 15), (62, 63, 55), (93, 94, 106), (132, 133, 145)])
        scopes, cells, _ = read_graph(history)
        self.assertEqual([s.feature for s in scopes.values() if s.flag], [9, 11, 13, 133])
        self.assertEqual(len(check_solid(cgm, scopes[54].body)), 6)
        book = objects(cgm)
        # Reversed faces include all prior concave walls, the floor and the new entry.
        for n, key, reverse in [(1, 85, {82, 83, 84, 86}),
                                (2, 141, {82, 83, 84, 139, 140, 143}),
                                (3, 198, {82, 83, 84, 139, 140, 196, 197, 200})]:
            bits = {int.from_bytes(cells[i].details[-5:-1], 'little'): int(i in reverse)
                    for i in scopes[key].nodes}
            report = shell_check(book, scopes[key].body, self.pocket.base, bits, n-1, n)
            self.assertEqual((report['faces'], report['euler']), (7+2*n, 4-2*n))
        self.assertEqual([cells[i].parents for i in (194, 195, 199, 200)],
                         [(142,), (143,), (142,), (143,)])
        self.assertEqual([cells[i].parents for i in (139, 140, 196, 197)],
                         [(133,), (133,), (190,), (190,)])

    def test_second_diameter_leaves_the_first_solid_intact(self):
        _, old, graph = self.build(self.second)
        _, new, updated = self.build(replace(self.second, diameter=14))
        self.assertEqual(graph, updated)
        first = read_graph(graph)[0][141].body
        stop = next(f.end for f in allocations(old) if f.tag == first)
        self.assertEqual(old[:stop], new[:stop])
        self.assertNotEqual(old[stop:], new[stop:])

    def test_thirteenth_face_needs_the_third_direction_byte(self):
        _, cgm, history = self.build(self.second)
        scopes, cells, _ = read_graph(history)
        body = scopes[198].body
        book = objects(cgm)
        shell = body
        for _ in range(3):
            (shell,), _ = counted(shell, book[shell][1])
        faces, control = counted(shell, book[shell][1])
        # Four header bits leave room for twelve face directions in two bytes.
        # The next bit belongs to a carried wall of the first Hole.
        self.assertEqual(len(faces), 13)
        self.assertEqual(faces[12], int.from_bytes(cells[139].details[-5:-1], 'little'))
        self.assertEqual(control[2:], b'\x01\xff\xff')
        damaged = bytearray(cgm)
        damaged[next(f.end for f in allocations(cgm) if f.tag == shell)-3] ^= 1
        reverse = {82, 83, 84, 139, 140, 196, 197, 200}
        bits = {int.from_bytes(cells[i].details[-5:-1], 'little'): int(i in reverse)
                for i in scopes[198].nodes}
        with self.assertRaisesRegex(ValueError, 'face direction'):
            shell_check(objects(damaged), body, self.pocket.base, bits, 2, 3)

    def test_reject_second_hole_without_a_matching_stage(self):
        spec, _, _ = self.build(self.second)
        single, cgm = self.geometry(self.pocket, self.first)
        with self.assertRaisesRegex(ValueError, 'Hole history count'):
            mixed_geometry.history(cgm, spec, self.uid, single)
        for bad in (self.first, Through(12, 4, 10), Through(-34, 21, 10)):
            with self.assertRaises(ValueError):
                self.geometry(self.pocket, self.first, bad)
