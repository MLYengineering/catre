"""Falsify the chart checks without any external data."""
from math import pi
from pathlib import Path
from struct import pack
from unittest import TestCase
from unittest.mock import Mock, patch

from catre import section_cgm
from catre.cgm_check import objects
from tools import arcs181
from tools.test_section_solid181 import block


class Charts(TestCase):
    def test_writer_and_shifted_origin(self):
        book = objects(section_cgm.build(block())[0])
        hits = arcs181.charts(book)
        self.assertEqual(hits['quarter_match'], 8)
        self.assertEqual(hits['cylinder_match'], 4)
        self.assertEqual(hits['face_centered'], 4)
        for tag, (kind, body) in book.items():
            if kind == 40 and len(body) == 90:
                book[tag] = (kind, body[:-25]+pack('<2d', 0., 6.)+body[-9:])
                break
        changed = arcs181.charts(book)
        self.assertEqual(changed['face_cylinder'], 4)
        self.assertEqual(changed['face_centered'], 3)

    def test_unwrapped_quarter_and_half_counterexample(self):
        def arc(tag, lo, hi, trailer):
            return 25, bytes([(tag-1)*4+1])+pack('<5dBd', 0., 0., 1., lo, hi, 1, trailer)

        book = {1: (39, b''), 2: arc(2, -pi/2, 0., -5*pi/4), 3: arc(3, 0., pi, 0.),
                4: arc(4, 0., pi/2, 0.)}
        hits = arcs181.charts(book)
        self.assertEqual(hits['quarter_outside_one_turn'], 1)
        self.assertEqual((hits['planar_quarter'], hits['quarter_match']), (2, 1))
        self.assertEqual((hits['half_shift_by_quarter'], hits['half_match']), (1, 0))

    def test_require_complete_development_selection(self):
        manifest = Mock()
        manifest.read_text.return_value = 'split,kind,magic_ok\n'
        with patch.object(arcs181.audit165, 'original') as load:
            with self.assertRaisesRegex(ValueError, 'development selection'):
                arcs181.survey(manifest, Path('.'))
            load.assert_not_called()
