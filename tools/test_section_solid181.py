"""H-181. Inspect only the selected final CGM body, including both cap embeddings."""
from importlib.util import find_spec
from itertools import product
from struct import pack
from unittest import TestCase, skipUnless

from catre import section_cgm, section_solid
from catre.cgm_check import counted, decode_targets, face_cycles, objects, payload
from catre.machining import Bore, Plan, compare
from catre.scope import allocations
from catre.section_profile import Corner


def block(count=4, radius=2.5):
    outline = tuple(Corner((x, y), radius if i == 0 else 2.) for i, (x, y) in enumerate(
        ((-18.15, -14.5), (18.15, -14.5), (18.15, 14.5), (-18.15, 14.5))))
    cuts = tuple(Bore(2, xy, 3.2) for xy in product((-10., 10.), repeat=2))
    return Plan(6., outline, (), cuts[:count], (), ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0)))


class FinalBody(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.tag, _ = section_cgm.build(block())
        cls.book = objects(cls.raw)
        cls.frames = {f.tag: f for f in allocations(cls.raw)}
        shell = cls.tag
        for kind in (91, 101, 96):
            (shell,), _ = counted(shell, payload(cls.book, shell, kind))
        cls.shell = shell
        cls.faces, _ = counted(shell, payload(cls.book, shell, 97))
        cls.paths = [face_cycles(cls.book, f) for f in cls.faces]

    def reject(self, tag, tail_bytes, data, reason):
        pos = self.frames[tag].end-tail_bytes
        changed = self.raw[:pos]+data+self.raw[pos+len(data):]
        self.assertNotEqual(changed, self.raw)
        with self.assertRaisesRegex(ValueError, reason):
            section_solid.read(changed, self.tag)

    def test_selected_shell_after_each_bore(self):
        for count in range(5):
            plan = block(count)
            cgm, tag, _ = section_cgm.build(plan)
            found = section_solid.read(cgm, tag)
            self.assertEqual(found['height'], 6.)
            self.assertEqual(found['holes'], [(*b.center, b.diameter) for b in plan.bores])
            self.assertEqual((found['faces'], found['edges'], found['vertices']),
                             (10+2*count, 24+6*count, 16+4*count))
            self.assertEqual([e['kind'] for e in found['ring']['edges']], ['line', 'arc']*4)

    def test_one_wall_moved_without_changing_its_curvature(self):
        # A cylinder still has the right radius, angle, height and trim interval.
        for paths in self.paths:
            wall = paths[0][0]
            if self.book[wall][0] == 40:
                self.reject(wall, len(self.book[wall][1]), pack('<d', 1.), 'cylinder disagrees')
                if len(self.book[wall][1]) == 90:
                    self.reject(wall, 8, pack('<d', 0.), 'quarter cylinder chart')

    def test_wrong_side_of_a_closed_shell(self):
        i = next(i for i, p in enumerate(self.paths) if len(p) > 1)
        byte = (4+i)//8
        shift = (4+i)%8
        _, flags = counted(self.shell, payload(self.book, self.shell, 97))
        self.reject(self.shell, len(flags)-byte, bytes([flags[byte] ^ (1 << shift)]), 'cap placement')

    def test_cap_trim_was_not_rebuilt(self):
        rim = next(p[0][1] for p in self.paths if len(p) > 1)
        edge, _, _, curve, _ = rim[1]
        self.reject(curve, 49, pack('<d', 0.), 'cap disagreement')
        # Conflicting copies of one incidence must fail even with unchanged surfaces.
        (_, _, left, _), _ = decode_targets(edge, payload(self.book, edge, 94), 4)
        self.reject(left, 24, pack('<d', .125), 'parameter copies')

    def test_inconsistent_wall_mapping_with_unchanged_endpoints(self):
        rim = next(p[0][1] for p in self.paths if len(p) > 1)
        for i, size, reason in ((0, 24, 'line mapping offset'), (1, 16, 'arc mapping interval')):
            edge = rim[i][0]
            (_, _, first, _), _ = decode_targets(edge, payload(self.book, edge, 94), 4)
            (mapping, _), _ = counted(first, payload(self.book, first, 6))
            self.reject(mapping, size, pack('<d', .125), reason)

    @skipUnless(find_spec('OCP'), 'optional solid comparison')
    def test_edit_moves_only_the_expected_corner(self):
        from tools.riser180 import control

        for r in (2., 2.5):
            raw, tag, _ = section_cgm.build(block(radius=r))
            report = section_solid.read(raw, tag)
            shape = section_solid.solid_from_readback(report)
            self.assertEqual(compare(shape, control(r))['symmetric_difference_mm3'], 0.)
            if r != 2.:
                with self.assertRaisesRegex(ValueError, 'centroid'):
                    compare(shape, control(r, side=1))
