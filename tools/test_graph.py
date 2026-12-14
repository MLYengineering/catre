import sys
import struct
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catre.graph import Node,word,resolve,features
from catre.lab import change

def node(kind,ident,refs=None,role=None,alias='',v=None):
    return Node(0,kind,role or kind,ident,alias,refs or {},v,123 if v else None,None)

class GraphTests(unittest.TestCase):
    def test_dictionary(self):
        names=list(range(320))
        self.assertEqual(word(b'\x34',0,names),(0,1))
        self.assertEqual(word(b'\x32\xd0\0\0\0',0,names),(207,5))
        with self.assertRaises(ValueError): word(b'\x32\0\0\0\0',0,names)
    def test_nonadjacent(self):
        a=node('Hole',1,{'Diameter':3})
        wrong=node('LENGTH',2,role='Diameter',v=18)
        right=node('LENGTH',3,role='Diameter',v=10)
        self.assertEqual(next(resolve([a,wrong,right],999))['dimensions']['diameter']['value'],10)
        for rest in [[wrong],[right,right],[node('LENGTH',3,role='Depth',v=10)]]:
            self.assertEqual(next(resolve([a]+rest,999))['dimensions'],{})
    def test_chain(self):
        ns=[node('Pad',1,{'EndLimit':2}),node('Limit',2,{'Length':3}),node('LENGTH',3,role='Length',v=15)]
        self.assertEqual(next(resolve(ns,999))['dimensions']['length']['value'],15)
    def test_bad_input(self):
        self.assertFalse(features(b'V5_CFV2|\x02\xff\xff\xff\xff'))
        self.assertFalse(features(b''))
        for v in [float('nan'),1,0,-1,float('inf'),True]:
            with self.assertRaises(ValueError): change(b'', 'x','diameter',1,v)
    def test_shared_or_duplicate(self):
        for name in ['x','y']:
            f=[{'name':k,'dimensions':{'diameter':{'value':1,'offset':0}}} for k in ['x',name]]
            with patch('catre.lab.features',return_value=f):
                with self.assertRaises(ValueError): change(struct.pack('<d',1),'x','diameter',1,2)

if __name__=='__main__':unittest.main()
