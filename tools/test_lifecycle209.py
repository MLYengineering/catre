from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import lifecycle209 as life
from tools.dev209 import read, selection
from tools.pending149 import Part

RAW = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()


class Lifecycle(unittest.TestCase):
    def test_unchanged(self):
        part = Part(RAW)
        _, counts = life.compare(part, part)
        self.assertGreater(counts['paired_stamps'], 0)
        self.assertEqual(counts['rows'], counts['y_predicts_tail'])
        self.assertEqual(counts['changed_x'], 0)

    def test_changed_clock_alone(self):
        part = Part(RAW)
        i = next(i for i in part.ids if life.stamp(part.spec, part.rows[i], part.words) is not None)
        m = life.scalar165._header(part.spec, part.rows[i])
        raw = bytearray(RAW)
        raw[part.spec_at+m.end('clock')-1] ^= 1
        _, counts = life.compare(part, Part(bytes(raw)))
        self.assertEqual(counts['x_only'], 1)
        self.assertEqual(counts['changed_tail'], 0)
        self.assertEqual(counts['delta_x'], counts['paired_stamps']-1)

    def test_y_is_not_a_required_copy_of_tail(self):
        part = Part(RAW)
        i = next(i for i in part.ids if life.stamp(part.spec, part.rows[i], part.words) is not None)
        m = life.scalar165._header(part.spec, part.rows[i])
        _, end = life.compact_at(part.spec, m.end('clock'))
        raw = bytearray(RAW)
        raw[part.spec_at+end-1] ^= 1
        _, counts = life.compare(part, Part(bytes(raw)))
        self.assertEqual(counts['changed_y_same_tail'], 1)
        self.assertEqual(counts['changed_id'], 0)

    def test_adjacent_and_digest(self):
        with TemporaryDirectory() as d:
            base = Path(d)
            man, rev = base/'m', base/'r'
            hashes = [sha256(bytes([i])).hexdigest() for i in range(3)]
            man.write_text('repo,sha256,split,kind,magic_ok,size_bytes,detected_version,source_url\n'+
                           ''.join(f'r,{h},dev,part,yes,1,R19,url\n' for h in hashes))
            rev.write_text('repo,path,commit_date,blob_sha256,split\n'+
                           ''.join(f'r,p,2001-01-0{i}T00:00:00Z,{h},dev\n'
                                   for i,h in enumerate(hashes, 1)))
            for i in [0,2]:
                (base/(hashes[i]+'.CATPart')).write_bytes(bytes([i]))
            a, = selection(man, base)
            self.assertFalse(list(life.adjacent(man, rev, a)))
            self.assertEqual(len(list(life.adjacent(man, rev, hashes))), 2)
            with self.assertRaises(ValueError):
                selection(man, base, base)
            path = a[hashes[0]]
            self.assertEqual(read(path), bytes([0]))
            path.write_bytes(b'!')
            with self.assertRaises(ValueError):
                read(path)
