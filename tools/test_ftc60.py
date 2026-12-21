"""Portable examples for cadmpeg DI-17. All snippets here are synthetic."""
from pathlib import Path
from struct import pack
import json
import os
import unittest

from examples.interop.ftc60 import atom, head, key, run, roster


class NamespaceTests(unittest.TestCase):
    def test_same_type_separate_owner(self):
        # Same type, two real compact-atom boundaries, arbitrary owner IDs.
        nested = b'|\x0a'+pack('<I',7)+b'\xfe'
        for prefix,expected in [('5401a18283',[32,1,2]),('1401a1d1ff',[32,255]),
                                ('1401a1d200',[32,256]),('1401a1d0',[32,79])]:
            b = bytes.fromhex(prefix)+nested
            tokens,p = head(b,0,len(b))
            self.assertEqual([v for v,_,_ in tokens],expected)
            self.assertEqual(p,len(b)-1)
            with self.assertRaises(ValueError):
                head(b,0,len(b)-1)

    def test_collision_and_roster(self):
        # Number 610 can be both a dictionary index and an EA. Select by slot.
        b = bytes.fromhex('3262020000d362')
        self.assertEqual(key(b,0),(610,5))
        self.assertEqual(atom(b,5),(610,7))
        self.assertEqual(roster(bytes.fromhex('3b8381d36281d93e81'),0,9),[610,2110])
        with self.assertRaises(ValueError):
            roster(bytes.fromhex('3b8381d36281d93e82'),0,9)

    @unittest.skipUnless(os.getenv('CATRE_NIST_FTC07'),'FTC-07 not supplied')
    def test_nist(self):
        expected = Path(__file__).resolve().parents[1]/'state'/'h060.json'
        report = run(Path(os.environ['CATRE_NIST_FTC07']).read_bytes())
        self.assertEqual(json.loads(json.dumps(report)),json.loads(expected.read_text()))
        self.assertEqual(len(report['rejections']),9)
