"""H-162-holes · Third wire, inherited shells, and signed checks on the saved display."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from catre import generator, mixed_geometry, plate_measure
from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.construct import Block
from catre.feature_groups import compose
from catre.k4 import shell_check
from catre.lineage import confirmed
from catre.pocket import Plate
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import read_graph
from catre.through63 import Through
from tools import k24, plate_reference


UID = Identity(1797811200, 19001)
STOCK = Block(180, 110, 20)
POCKET = Plate(STOCK, 15, 10)
A, B, C = (-55, 24, 10), (12, -32, 10), (54, 18, 10)
HOLES = tuple(Through(*cut) for cut in (A, B, C))


class ThirdHistory(TestCase):
    def test_caps_and_carried_cells_cross_255(self):
        for pocket in (None, POCKET):
            with self.subTest(pocket=bool(pocket)):
                spec = compose(STOCK, identity=UID.sketch, pocket=pocket, positioned=True,
                               groups=tuple(enumerate(HOLES, 1)))
                journal = mixed_geometry.journal(pocket or STOCK, *HOLES)
                cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
                graph = mixed_geometry.history(cgm, spec, UID, journal)
                scopes, cells, _ = read_graph(graph)
                earlier, last = confirmed(spec, graph)[-2:]
                end = 255 if pocket else 223
                result = scopes[end]
                tool, prior = result.inputs
                self.assertEqual((scopes[prior].feature, result.feature, result.body),
                                 (earlier.result, last.result, journal.ids['solid']))
                top, bottom, left, right, *walls = result.nodes
                self.assertEqual((top, bottom), (end+1, end+2))
                self.assertEqual((cells[top].parents, cells[bottom].parents),
                                 ((prior+1,), (prior+2,)))
                self.assertEqual(walls, list(scopes[prior].nodes[2:]))
                section = scopes[tool].inputs[1]
                self.assertEqual((scopes[section].feature, scopes[section].body),
                                 (last.sketch, journal.ids['third_section']))
                for wall in (left, right):
                    self.assertEqual((cells[wall].owner, cells[wall].parents), (tool, (section+1,)))
                # The only outward faces are the four sides and the top cap.
                outward = {50, 51, 52, 53, top}
                directions = {int.from_bytes(cells[n].details[-5:-1], 'little'): n not in outward
                              for n in result.nodes}
                topology = shell_check(objects(cgm), result.body, STOCK, directions,
                                       3, 3+int(bool(pocket)))
                self.assertEqual((topology['faces'], topology['euler']), (15 if pocket else 12, -4))

    def test_third_wire_leaves_the_complete_pair_prefix_unchanged(self):
        for base in (STOCK, POCKET):
            pair = mixed_geometry.journal(base, *HOLES[:2]).encode()
            for third in (HOLES[2], replace(HOLES[2], diameter=14)):
                triple = mixed_geometry.journal(base, *HOLES[:2], third)
                self.assertTrue(triple.encode().startswith(pair))
        for cuts in ((*HOLES, HOLES[0]), (HOLES[0], None, HOLES[2]), (*HOLES[:2], HOLES[0])):
            with self.assertRaises(ValueError):
                mixed_geometry.journal(STOCK, *cuts)
        with self.assertRaisesRegex(ValueError, 'requires a second'):
            plate_measure.check(b'', width=180, length=110, height=20, hole=A, third=C)


@skipUnless(find_spec('scipy'), 'optional triangulator')
class ThirdDisplay(TestCase):
    def test_equal_volume_mirrored_third_hole(self):
        for pocket in (None, (15, 10)):
            stock = generator.pad(180, 110, 20)
            if pocket:
                stock = stock.pocket(*pocket)
            pair = stock.hole_pair(A, B)
            target = dict(width=180, length=110, height=20, pocket=pocket, hole=A, second=B, third=C)
            current = pair.hole(*C)._render(UID)
            measured = plate_measure.check(current, **target)
            self.assertAlmostEqual(measured['solid']['volume_mm3'],
                                   396000-pi*(3750 if pocket else 1500))
            display = measured['display']
            self.assertEqual((display['points'], display['triangles']),
                             (232, 472) if pocket else (248, 504))
            mirror = (54, -18, 10)
            old = pair.hole(*mirror)._render(UID)
            stale = plate_measure.check(old, **dict(target, third=mirror))
            self.assertEqual(stale['solid']['volume_mm3'], measured['solid']['volume_mm3'])
            for source in ('solid', 'display'):
                self.assertGreater(stale[source]['centroid_mm'][1], measured[source]['centroid_mm'][1])
            for layer, reason in ((20, 'CGM cut center'), (36, 'display wall chart')):
                hybrid = k24.assemble(read_regions(current), {layer: read_regions(old)[layer].payload})
                with self.assertRaisesRegex(ValueError, reason):
                    plate_measure.check(hybrid, **target)

    def test_preserve_sag_limit_when_ranks_run_out(self):
        plan = generator.pad(400, 320, 20).pocket(40, 10)
        plan = plan.hole_pair((-120, 80, 80), (120, 80, 80)).hole(100, -80, 80)
        with self.assertRaisesRegex(ValueError, 'unsupported points'):
            plan._render(UID)

    @skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
    def test_third_diameter_against_separate_solid(self):
        wider = (54, 18, 14)
        design = generator.pad(180, 110, 20).pocket(15, 10).hole_pair(A, B).hole(*wider)
        dims = dict(width=180, length=110, height=20, pocket=(15, 10), hole=A, second=B, third=wider)
        observed = plate_measure.check(design._render(UID), **dims)
        independent = plate_reference.check(observed, **dims)
        self.assertEqual((len(independent['rims']), independent['rims'][-1]), (8, [54, 18, 7, 20]))
        wrong = dict(dims, second=(12, -32, 14), third=C)
        with self.assertRaisesRegex(ValueError, 'centroid'):
            plate_reference.check(observed, **wrong)
