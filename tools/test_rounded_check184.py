"""H-184. Corrupt the specification while leaving the saved wire and solids intact."""
from dataclasses import replace
from functools import partial
from math import pi
from struct import pack
from unittest import TestCase

from catre import body_modes, q2, rounded_check, rounded_history, rounded_spec, section_cgm
from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.construct import Block
from catre.document import project
from catre.foundation import compact
from catre.graph import decode
from catre.lineage import serial_fields
from catre.product import Identity
from catre.section_wire import read_wire
from catre.spec_stream import parse, ref
from tools import report97
from tools.test_section_solid181 import block


def specimen(plan):
    """Assemble up to the mode stream. These checks do not require a display or SciPy."""
    uid = Identity(1600000000, 184)
    entries = project(uid, 'Rounded.CATPart', Block(36.3, 29., plan.length), check=parse,
                      make=partial(rounded_spec.compose, plan=plan),
                      product_id=uid.line_id+146+60*(len(plan.bores)-1))
    journal = section_cgm.journal(plan)
    raw = q2.pack_result(uid, entries, journal, mode_builder=body_modes.modes,
                         graph_builder=partial(rounded_history.history, j=journal))
    wire = read_wire(objects(read_regions(raw)[20].payload), journal.ids['sketch'])
    return raw, wire


class Specification(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = block()
        cls.raw, cls.wire = specimen(cls.plan)
        cls.regions = read_regions(cls.raw)

    def test_intermediate_cut_order(self):
        for count in range(1, 5):
            plan = block(count)
            raw, wire = specimen(plan)
            self.assertEqual(rounded_check.check(raw, plan, wire),
                             dict(sketch=15, edges=8, point_ties=8, radius_constraints=4,
                                  holes=count, height_mm=6.))
        # The same final four bores in a different order still change the saved stages.
        a, b, *others = self.plan.bores
        with self.assertRaisesRegex(ValueError, 'Hole 1 and cut'):
            rounded_check.check(self.raw, replace(self.plan, bores=(b, a, *others)), self.wire)
        with self.assertRaisesRegex(ValueError, 'Hole 1 and cut'):
            changed = replace(self.plan, bores=(replace(a, diameter=3.5), b, *others))
            rounded_check.check(self.raw, changed, self.wire)

    def reject(self, offset, old, new, reason):
        self.assertEqual(len(old), len(new))
        self.assertEqual(self.raw[offset:offset+len(old)], old)
        bad = self.raw[:offset]+new+self.raw[offset+len(old):]
        with self.assertRaisesRegex(ValueError, reason):
            rounded_check.check(bad, self.plan, self.wire)

    def test_reuse_the_line_endpoint_as_the_arc_start(self):
        # The coordinates still match but one of the two tied handles is orphaned.
        spec = self.regions[16]
        stream = parse(spec.payload)
        line, arc = stream.rows[20:22]
        new = compact(serial_fields(line, stream.words)['EndPoint'])
        old = compact(serial_fields(arc, stream.words)['StartPoint'])
        at = spec.offset + arc.link_end-1-len(arc.data) + len(ref(stream.words, 'StartPoint'))
        self.reject(at, old, new, 'reused or unreferenced')

    def test_reversed_sweep_with_the_same_endpoints(self):
        spec = self.regions[16]
        arc = parse(spec.payload).rows[21]
        # Negate only the seventh DataBloc number after the upper angle.
        data = spec.payload[arc.offset:arc.end]
        at = data.index(pack('<d', 1.5*pi))+8
        self.reject(spec.offset+arc.offset+at, b'\xe7', b'\xe9', 'geometry extent')

    def test_duplicated_mode_rank(self):
        modes = self.regions[30]
        start, _ = report97.ordinal_span(report97.vectors(modes.payload), 15)
        self.reject(modes.offset+start, pack('<I', 1), pack('<I', 2), 'mode geometry disagreement')

    def test_driver_only_changes_leave_the_same_saved_shape(self):
        spec = self.regions[16]
        stream = parse(spec.payload)
        # A tiny Radius change still passes the tolerant solver comparison.
        # The exact scalar must agree too, or regeneration would lose the edit.
        for role, before, after, reason in (('Radius', 2.5, 2.5+1e-9, 'radius constraint coverage'),
                                             ('Diameter', 3.2, 3.5, 'Hole section line')):
            with self.subTest(role=role):
                row = next(r for r in stream.rows if r.kind == 'LENGTH' and r.role == role)
                node = decode(spec.payload, row.offset, row.end, stream.words)
                self.reject(spec.offset+node.payload, pack('<d', before), pack('<d', after), reason)

    def test_equal_volume_other_corner(self):
        a, b, c, d = self.plan.section
        wrong = replace(self.plan, section=(replace(a, radius=2.), b, replace(c, radius=2.5), d))
        _, wire = specimen(wrong)
        with self.assertRaisesRegex(ValueError, 'wire endpoints differ'):
            rounded_check.check(self.raw, self.plan, wire)
