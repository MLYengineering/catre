import unittest,sys,tempfile,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from catre.indexed import scan,patch_copy

class Indexed(unittest.TestCase):
    def setUp(self):
        block=b'\x82\x0eHole_Diameter'
        self.b=b'V5_CFV2\xfe\x34\x81\xe8\xc0\x07\x37\xe6'+struct.pack('<d',3)+b'\x7c\x02'+struct.pack('<I',6+len(block))+block
    def test_synthetic(self):
        self.assertEqual([(x.name,x.value) for x in scan(self.b)],[('Hole_Diameter',3)])
    def test_reject(self):
        for b in (self.b[:-1],self.b[1:],self.b.replace(b'\x82',b'\x83'),self.b.replace(b'\xfe\x34',b'\xfe\x35')):
            self.assertFalse(scan(b))
    def test_patch(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'a';f.write_bytes(self.b)
            i=scan(self.b)[0].offset
            self.assertRaises(FileExistsError,patch_copy,f,f,i,3,4)
            self.assertRaises(ValueError,patch_copy,f,f,i,4,5)
            self.assertRaises(ValueError,patch_copy,f,f,i,3,float('nan'))
            patch_copy(f,Path(d)/'b',i,3,4)
            self.assertEqual(f.read_bytes(),self.b)
            self.assertEqual(scan((Path(d)/'b').read_bytes())[0].value,4)
if __name__=='__main__':unittest.main()
