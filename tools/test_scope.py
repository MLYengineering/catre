import struct
import unittest
from pathlib import Path
from catre.scope import (Block,allocations,named_stream,plane_records,read_graph,
                          read_planes,first_pad)
from catre.document import create
from catre.product import Identity
from catre.check_document import read_regions
from catre.spec_stream import parse

ROOT=Path(__file__).resolve().parents[1]


class ScopeTests(unittest.TestCase):
    def test_planes(self):
        for dims in [(140,80,16),(122.25,8.5,31),(15,15,2)]:
            block=Block(*dims)
            data=plane_records(block)
            self.assertEqual(len(data),358)
            self.assertEqual(read_planes(data),block)
            self.assertEqual(struct.unpack_from('<d',data,78+5+49)[0],block.depth)
            with self.assertRaises(ValueError):
                read_planes(data[:77]+bytes([data[77]^1])+data[78:])

    def test_table_guard(self):
        for raw in (b'',b'\x0d\x00\x01'+bytes(4)+b'\xff'*4):
            with self.assertRaises(ValueError):
                read_graph(raw)

    def test_lookup(self):
        a=Identity(1797282000,0x4432)
        b=create(Block(140,80,16),'Q1.CATPart',a)
        part=read_regions(b)[16]
        p,spans=named_stream(b,a.uid(0x51))
        self.assertEqual(p,part.payload)
        self.assertEqual(spans,[(part.offset,part.offset+len(p))])
        with self.assertRaises(ValueError):
            named_stream(b,a.uid(0x53))
        tail=b.index(('Cont_'+a.label(0x51)+'\0').encode('utf-16le'))+len(a.label(0x51))*2+12
        bad=bytearray(b)
        bad[tail+93]^=1
        with self.assertRaisesRegex(ValueError,'extent'):
            named_stream(bad,a.uid(0x51))

    def test_split_stream(self):
        uid=bytes(range(16))
        name='Cont_'+'_'.join(f'{v:x}' for v in struct.unpack('>4I',uid))
        label=(name+'\0').encode('utf-16le')
        record=bytearray(85)
        record[0:3]=(126).to_bytes(3,'big')
        record[7:17]=struct.pack('>HII',2,2,7)
        record[84]=2
        record+=struct.pack('>10I',68,3,3,0,0,64,4,4,3,0)
        tail=b'CATIA_V5 CB0001\0'+struct.pack('<H',len(label))+label+record
        b=b'V5_CFV2\0'+struct.pack('>II',71,len(tail))+bytes(48)+b'defgabc'+tail
        self.assertEqual(named_stream(b,uid)[0],b'abcdefg')
        with self.assertRaisesRegex(ValueError,'overlap'):
            named_stream(b[:-20]+struct.pack('>I',66)+b[-16:],uid)

    def test_reference_links(self):
        from audit_scope import read_streams,dictionary,probe
        from verify_construct import OTHER, BASE, STALE
        from verify_links import cases
        refs={d:b for d,b in cases() if d in (BASE,STALE,OTHER)}
        if not refs:
            self.skipTest('requires R21 public development fixtures')
        self.assertEqual(len(refs),3)
        for d,b in refs.items():
            report=probe(b)
            self.assertEqual(report['same_dimensions'],d!=STALE)
            self.assertEqual(report['stored_mm'],[120,70,12] if d==OTHER else [180,100,25])
            m=read_streams(b)
            c=m['CGMGeom'][0]
            g=m['CATMFBRP'][0]
            f=dictionary(m['CATPrtCont'][0])
            k,stop=report['planes_range']
            expected=Block(120,70,12) if d==OTHER else Block(180,100,25)
            self.assertEqual(c[k:stop],plane_records(expected))
            scopes,cells,_=read_graph(g)
            self.assertEqual(len(scopes[47].nodes),6)
            self.assertEqual([cells[i].parents for i in scopes[47].nodes],
                             [(),(),(46,),(45,),(44,),(43,)])
            with self.assertRaisesRegex(ValueError,'ancestor'):
                bad=bytearray(g)
                struct.pack_into('<I',bad,cells[50].offset+16,0xffffffff)
                read_graph(bad)
            with self.assertRaisesRegex(ValueError,'cell mismatch'):
                struct.pack_into('<I',bad,cells[50].offset+16,45)
                first_pad(c,bad,f)
            with self.assertRaisesRegex(ValueError,'bounds mismatch'):
                bad=bytearray(c)
                k,stop=report['planes_range']
                bad[k:stop]=plane_records(Block(110,24,8))
                first_pad(bad,g,f)
            with self.assertRaises(ValueError):
                list(allocations(c[:-1]))

    def test_absence_of_cache(self):
        from audit_scope import probe
        data=create(Block(140,80,16),'Q1.CATPart',Identity(1797282000,0x4432))
        r=probe(data)
        self.assertEqual(r['missing'],['CATMFBRP','CGMGeom'])
        self.assertNotIn('same_dimensions',r)
