from pathlib import Path
import tempfile
import unittest
from catre.check_document import verify, read_regions
from catre.construct import Block
from catre.document import create
from catre.product import Identity


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.uid=Identity(1797282000,0x4432)
        self.b=create(Block(140,80,16),'Q1.CATPart',self.uid)
        self.r=read_regions(self.b)

    def test_roundtrip(self):
        result=verify(self.b)
        self.assertEqual(list(result['dimensions_mm'].values()),[140,80,16])
        self.assertFalse(result['catia_tested'])
        self.assertFalse(result['geometry_cache'])
        self.assertEqual(result['part_objects'],52)

    def test_multiple_sizes(self):
        for dims in [(40,30,12),(180,100,27),(2.5,35,3.75)]:
            data=create(Block(*dims),'Probe_V9.CATPart',self.uid)
            self.assertEqual(list(verify(data)['dimensions_mm'].values()),list(dims))

    def test_identity(self):
        b=create(Block(140,80,16),'Q1.CATPart',Identity(1797282000,0x4433))
        self.assertNotEqual(b,self.b)
        self.assertEqual(verify(self.b)['dimensions_mm'],verify(b)['dimensions_mm'])

    def test_reject_foreign_paths(self):
        for name in ('../Q1.CATPart','a/b.CATPart','Q1.txt'):
            with self.assertRaises(ValueError):
                create(Block(1,2,3),name,self.uid)

    def corrupt(self,i):
        data=bytearray(self.b)
        data[i]^=1
        with self.assertRaises(ValueError):
            verify(bytes(data))

    def test_bad_tail(self):
        for i in (0,10,14,-6,-12,-29):
            self.corrupt(i)

    def test_bad_directory_child(self):
        self.corrupt(self.r[3].offset+19)

    def test_bad_object_id(self):
        self.corrupt(self.r[12].offset+self.r[12].payload.index(self.uid.uid(0x51)))

    def test_bad_index(self):
        self.corrupt(self.r[6].offset+24)

    def test_bad_symbol(self):
        r=self.r[20]
        p=r.payload.index(b';\x01M;\x01e;\x01c;\x01h')
        self.assertGreater(p,0)
        # Flip a byte in the actual catalog UUID of the fourth symbol.
        import re
        m=list(re.finditer(rb'(?:;\x01.){10,}',r.payload,re.S))[4]
        self.corrupt(r.offset+m.start()+8)
