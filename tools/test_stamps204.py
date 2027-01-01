"""Synthetic controls for H-204. No local CAD files required."""
import unittest

from tools.stamps204 import predict, source


class StampTest(unittest.TestCase):
    def test_heads(self):
        self.assertEqual(source(bytes.fromhex('14 00 8a 86')), (9, 5))
        self.assertEqual(source(bytes.fromhex('56 91 8a 86 83')), (9, 5))
        self.assertEqual(source(bytes.fromhex('14 01 8a 86')), (None, None))
        with self.assertRaises(ValueError):
            source(bytes.fromhex('14 00 8a 86 81'))
        with self.assertRaises(ValueError):
            source(bytes.fromhex('54 00 8a 86'))

    def test_same_target_different_sender(self):
        # Equality inside the target alone makes a wrong prediction here.
        self.assertEqual(predict('R21', (4, 5), (5, 5), 7), 8)
        self.assertEqual(predict('R21', (4, 6), (5, 5), 7), 0)
        self.assertEqual(predict('R21', (4, 6), (4, 5), 7), 8)

    def test_release_and_missing_source(self):
        self.assertEqual(predict('R19', (4, 6), (4, 5), None), 0)
        self.assertEqual(predict('R20', (4, 6), (4, 5), 1), 2)
        self.assertIsNone(predict('R20', (4, 6), (4, 5), None))
        self.assertIsNone(predict('R22', (4, 6), (5, 5), 1))
