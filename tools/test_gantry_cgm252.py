"""H-252. Round stock, thirteen equal tools, and an independent shell check."""
from dataclasses import replace
from itertools import product
from math import pi
from struct import pack_into
from unittest import TestCase

from catre import cgm_check, mixed_geometry, results, section_cgm, section_result, section_solid
from catre.lineage import confirmed
from catre.machining import Bore
from catre.product import Identity
from catre.scope import allocations, read_graph
from tools import brep206
from tools.test_section_solid181 import block
from tools.test_stand_cgm242 import _result


def gantry(count=13):
    grid = product((-12., -4., 4., 12.), (-9., -3., 3., 9.))
    bores = tuple(Bore(2, xy, 3.2) for xy in grid)
    return replace(block(radius=2.), bores=bores[:count])


class RoundedSeries(TestCase):
    def test_all_stored_stages(self):
        plan = gantry()
        journal = section_cgm.journal(plan, rounded_stock=True)
        self.assertEqual(len({journal.ids[p+'section'] for p in mixed_geometry._ROUNDED_WIRES}), 13)
        raw = results.cgm_stream(journal, 0, bytes(16))
        read, last, tags, _ = section_result._read_stages(raw)
        self.assertEqual(read.bores, plan.bores)
        self.assertEqual(len(tags), 14)
        self.assertEqual((last['faces'], last['edges'], last['vertices']), (36, 102, 68))
        book = brep206.walk(raw)
        stock = 36.3*29 - (4-pi)*2**2
        for index, tag in enumerate(tags):
            with self.subTest(stage=index):
                shape = _result(book, tag)
                self.assertEqual(brep206.check(shape, book), [])
                self.assertAlmostEqual(shape.integrate()['volume'], 6*(stock-index*pi*1.6**2))

    def test_highest_wall_sense_is_checked(self):
        raw, solid, _ = section_cgm.build(gantry(), rounded_stock=True)
        book = cgm_check.objects(raw)
        tag = solid
        for kind in (91, 101, 96):
            (tag,), _ = cgm_check.counted(tag, cgm_check.payload(book, tag, kind))
        faces, tail = cgm_check.counted(tag, cgm_check.payload(book, tag, 97))
        self.assertEqual((len(faces), len(tail)), (36, 7))
        # Face 36 uses bit 39, at the end of the fifth mask byte.
        damaged = bytearray(raw)
        shell = next(frame for frame in allocations(raw) if frame.tag == tag)
        damaged[shell.end-3] ^= 0x80
        with self.assertRaisesRegex(ValueError, 'wall side'):
            section_solid.read(damaged, solid)

    def test_equal_drills_must_keep_their_own_axis(self):
        from catre import rounded_history, rounded_spec, section_ids

        plan = gantry()
        uid = Identity(1600000000, 252)
        stock = section_cgm._stock(plan, rounded_stock=True)
        journal = section_cgm.journal(plan, rounded_stock=True)
        raw = results.cgm_stream(journal, uid.epoch+uid.elapsed, uid.uid(0x100))
        spec = rounded_spec.compose(stock, identity=uid.sketch, plan=plan, tangencies=True,
                                    constrain_outline=True, allocation=section_ids.allocate(len(plan.bores)))
        graph = rounded_history.history(raw, spec, uid, journal)
        history = rounded_history.verify(raw, spec, graph)
        self.assertEqual(history['face_counts'], tuple(range(10, 37, 2)))
        self.assertEqual(history['result_bodies'], section_result._read_stages(raw)[2])
        scopes, cells, _ = read_graph(graph)
        by_feature = {s.feature: s for s in scopes.values()}
        chain = confirmed(spec, graph)
        # Bind both final half walls to the seventh drill's axis. The
        # operation chain, face selections and every cylinder are untouched.
        wrong_axis = by_feature[chain[7].sketch].nodes[0]
        bad = bytearray(graph)
        for wall in by_feature[chain[-1].operation].nodes[2:]:
            pack_into('<I', bad, cells[wall].offset+16, wrong_axis)
        self.assertEqual(confirmed(spec, bad), chain)
        with self.assertRaisesRegex(ValueError, 'Hole wall generator'):
            rounded_history.verify(raw, spec, bad)

    def test_limit_is_local_to_rounded_document_stock(self):
        small = gantry(7)
        self.assertEqual(section_cgm.build(small), section_cgm.build(small, rounded_stock=True))
        with self.assertRaisesRegex(ValueError, 'seven bores'):
            section_cgm.journal(gantry(8))
        with self.assertRaisesRegex(ValueError, 'thirteen bores'):
            section_cgm.journal(gantry(14), rounded_stock=True)
