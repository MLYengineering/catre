import unittest,sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from catre.indexed import scan,scan_extended
from R21_Test import locate,edit

class Experiments(unittest.TestCase):
    def extended(self,n=50):
        block=b'\x83\x00'+struct.pack('<I',n)+b'A'*50+b'\x0eHole_Diameter'
        return b'V5_CFV2\xfe\x35\x81\xe8\xc0\x07\x37\xe6'+struct.pack('<d',3)+b'\x7c\x02'+struct.pack('<I',6+len(block))+block
    def test_long(self):
        self.assertEqual(scan(self.extended()),[])
        self.assertEqual([(x.name,x.value) for x in scan_extended(self.extended())],[('Hole_Diameter',3)])
    def test_bad_length(self):
        for n in (0,49,51,2**32-1):
            self.assertEqual(scan_extended(self.extended(n)),[])
    def test_diff(self):
        a,b=[b'abc\xe6'+struct.pack('<d',x) for x in (25,27)]
        self.assertEqual(locate(a,b),4)
        self.assertEqual(edit(a,4,27),b)
        self.assertRaises(ValueError,locate,a,a)
        self.assertRaises(ValueError,locate,a+a,b+b)

if __name__=='__main__':unittest.main()
