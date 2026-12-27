"""One pinned public input, with no network or disk mutation."""
from importlib.util import find_spec
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from examples.interop import ftc_marks as probe

FTC = os.getenv('CATRE_NIST_FTC07')


class MarkTests(TestCase):
    def test_line_mask_boundaries(self):
        for role, cases in {
            'centerline_construction': (1, 0x11),
            'other_construction': (2, 3, 0x12, 0x4a, 0x5a),
            'unread': (4, 0x10, 0x18, 0x20, 0x80),
            'unmarked_or_known': (0, 8, 0x40, 0x48),
        }.items():
            for bits in cases:
                self.assertEqual(probe.line_role(bits), role, hex(bits))

    def test_requires_source(self):
        with self.assertRaisesRegex(ValueError, 'pinned FTC'):
            probe.sweep(b'')


@skipUnless(FTC and find_spec('catpart'), 'set CATRE_NIST_FTC07 and install catpart')
class FileTests(TestCase):
    def test_full_octet(self):
        result = probe.sweep(Path(FTC).read_bytes())
        self.assertEqual(result['same_evidence_by_role'], dict(
            centerline_construction=64, other_construction=128,
            unread=60, unmarked_or_known=4))

    def test_solver_controls(self):
        raw = Path(FTC).read_bytes()
        self.assertEqual(probe.sha256(raw).hexdigest(), probe.dep.state102.FTC07)
        # EA 2186 -> 2185 in either copy, then both. Leave bloc_children intact.
        for offsets in ((406305,), (406318,), (406305, 406318)):
            with self.subTest(offsets=offsets):
                trial = bytearray(raw)
                for pos in offsets:
                    self.assertEqual(trial[pos-1:pos+1], b'\xd9\x8a')
                    trial[pos] = 0x89
                reason = 'paired constraint targets' if len(offsets) == 1 else 'solver target membership'
                with self.assertRaisesRegex(ValueError, reason):
                    probe.observe(bytes(trial))
