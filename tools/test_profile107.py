"""Whole-sketch identity and independent in-memory corruptions. No CAD runtime."""
import json
import os
from pathlib import Path
from struct import pack
from types import SimpleNamespace
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.foundation import compact
from tools import audit83, profile107 as probe, revisions85

DEV = os.getenv('CATRE_DEV83')
EXPECTED = json.loads((probe.ROOT/'state/h107.json').read_text(encoding='utf-8'))


class SyntheticTests(TestCase):
    def test_independent_key_widths_and_bounded_member(self):
        words = ['Profile', 'ProfileList', 'ResultOUT']
        for selector in (b'\x34', b'\x32'+pack('<I', 1)):
            # The integer contains the compact key and a plausible target.
            decoy = b'\x36\x80\x34\xa2\0\0'
            op = SimpleNamespace(data=decoy + selector + compact(33))
            self.assertEqual(probe._profile_key(op, words), (len(decoy), len(decoy)+len(selector)))
            for key in (b'\x35', b'\x32'+pack('<I', 2)):
                member = key + compact(1) + compact(0) + compact(15) + compact(1355)
                self.assertEqual(probe._member(member, words),
                                 ((15, 1355), len(key), len(key)+2, len(key)+3))
                with self.assertRaisesRegex(ValueError, 'single complete'):
                    probe._member(member + compact(1), words)
        with self.assertRaisesRegex(ValueError, 'single direct'):
            probe._profile_key(SimpleNamespace(data=decoy), words)

    def test_synthetic_controls(self):
        for name, expected in EXPECTED['synthetic'].items():
            with self.subTest(name=name):
                raw = (probe.ROOT/'examples/native'/f'{name}.CATPart').read_bytes()
                report = probe.inspect(raw)
                self.assertEqual([p['before'] for p in report['paths']], [True, False])
                counts, checks = probe.measure(raw, report)
                self.assertEqual(dict(summary=counts, controls=checks), expected)
                self.assertEqual(checks['joint_rejected_by_ancestry'], 1)
                self.assertEqual(checks['tag_order_rejected'], 2)

    def test_reusing_an_intact_target_fails_before_history(self):
        raw = (probe.ROOT/'examples/native/K5_7.CATPart').read_bytes()
        first, second = probe.inspect(raw, stage='spec')['paths']
        spec = bytearray(read_regions(raw)[16].payload)
        for field in ('ea', 'oid', 'repeated'):
            a, b = first['spans'][field]
            c, d = second['spans'][field]
            self.assertEqual(b-a, d-c)
            spec[c:d] = spec[a:b]
        with self.assertRaisesRegex(ValueError, 'sketch reused'):
            probe.specification(bytes(spec))

    def test_equal_edge_counts_do_not_identify_a_sketch(self):
        raw = (probe.ROOT/'examples/native/K5_7.CATPart').read_bytes()
        first, second = probe.inspect(raw)['paths']
        self.assertEqual([first['edges'], second['edges']], [4, 4])
        history = read_regions(raw)[23]
        data = bytearray(raw)
        probe._exchange(data, history.offset, first['input_span'], second['input_span'])
        self.assertEqual(probe.inspect(bytes(data), stage='spec'), probe.inspect(raw, stage='spec'))
        with self.assertRaisesRegex(ValueError, 'history sketch input'):
            probe.inspect(bytes(data))


@skipUnless(DEV, 'CATRE_DEV83 with the frozen development inputs required')
class DevelopmentTests(TestCase):
    def test_frozen_audit(self):
        actual = probe.audit(Path(DEV))
        self.assertEqual(actual, EXPECTED)
        for digest in revisions85.PAIRS['version']:
            ops = actual['version'][digest]['paths']
            self.assertEqual([(p['operation'], p['profile'], p['sketch']) for p in ops],
                             [(25, 33, 15), (60, 68, 53), (83, 91, 76), (106, 114, 98), (130, 138, 122)])
            self.assertEqual([p['before'] for p in ops], [True, False, False, False, False])

    def test_private_hole_sketch_with_its_correct_id_is_excluded(self):
        for digest, _, raw in audit83.inputs(Path(DEV)):
            if digest not in revisions85.PAIRS['plate']:
                continue
            spec = read_regions(raw)[16].payload
            result, rows, words, owners = probe.specification(spec)
            self.assertEqual(result['private_hole_sketches'], 10)
            target = rows[53]
            self.assertEqual((target.kind, rows[owners[53]].kind), ('PRTSketch', 'Hole'))
            oid = audit83.own_id(spec, target, words)
            changed = bytearray(spec)
            for field, value in [('ea', 53), ('oid', oid), ('repeated', oid)]:
                a, b = result['paths'][0]['spans'][field]
                self.assertEqual(len(compact(value)), b-a)
                changed[a:b] = compact(value)
            with self.assertRaisesRegex(ValueError, 'sketch outside operation body'):
                probe.specification(bytes(changed))
