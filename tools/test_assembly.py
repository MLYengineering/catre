import random
import unittest

from catre.assembly import build, inspect
from catre.construct import Block, u32
from catre.foundation import compact
from catre.graph import tables
from catre.lineage import solid_id
from catre.sections import section, compact_at


class Assembly(unittest.TestCase):
    def setUp(self):
        self.b = build(Block(140,80,16))
        (_,stop,words), = tables(self.b)
        self.words = words
        self.rows,_ = section(self.b,0,stop,words)

    def test_graph(self):
        report = inspect(self.b)
        self.assertEqual((report['frames'],report['relationship_rows']),(52,52))
        # 42 long identifiers and the short one of DefaultValuesBag, unread before H-077.
        self.assertEqual(report['decoded_nodes'],43)
        bag, = [i for i in self.rows if i.kind=='DefaultValuesBag']
        self.assertEqual(solid_id(self.b,bag,self.words),2416)
        self.assertEqual(report['sketch_support'],'xy-plane')
        self.assertEqual(report['body'],'PartBody')
        self.assertEqual(report['unresolved_in_decoded_subset'],[])
        self.assertFalse(report['complete_document'])
        self.assertFalse(self.b.startswith(b'V5_CFV2'))

    def test_dimensions(self):
        gen = random.Random(1601)
        for _ in range(100):
            dims = [gen.randint(3,100000)/100 for _ in range(3)]
            result = inspect(build(Block(*dims)))
            self.assertEqual(list(result['dimensions_mm'].values()),dims)

    def bad_link(self,sn,old,new):
        row = self.rows[sn-1]
        pos = row.link_end-1-len(row.data)+row.data.index(old)
        damaged = self.b[:pos]+new+self.b[pos+len(old):]
        with self.assertRaises(ValueError):
            inspect(damaged)

    def test_wrong_plane_by_serial(self):
        self.bad_link(17,compact(9),compact(11))

    def test_wrong_plane_by_id(self):
        support = self.rows[16]
        pos = self.b.index(b'\x80'+u32(16),support.offset,support.end)+1
        with self.assertRaises(ValueError):
            inspect(self.b[:pos]+u32(18)+self.b[pos+4:])

    def test_wrong_line(self):
        self.bad_link(21,compact(37),compact(39))

    def test_wrong_body(self):
        self.bad_link(3,compact(15),compact(16))

    def test_broken_lengths(self):
        for pos in (2,self.rows[0].link+2, self.rows[10].offset+2):
            with self.assertRaises(ValueError):
                inspect(self.b[:pos]+u32(len(self.b))+self.b[pos+4:])

    def test_compact_boundaries(self):
        for n in (0,79,80,255,256,3840,5119,5120,65535):
            self.assertEqual(compact_at(compact(n),0),(n,len(compact(n))))
