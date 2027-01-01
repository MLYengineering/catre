"""Synthetic and shipped controls for the read-only H-203 comparison."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from catre.synchro import parts
from tools.pending149 import Part
from tools.revisions203 import compare, original, selection, stamps


class Revisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / 'examples/native/K5_13.CATPart'
        cls.a = Part(path.read_bytes())

    def test_self_and_stamp_only(self):
        a = self.a
        _, unchanged = compare(a, a)
        self.assertEqual(unchanged['same_both_exact'], len(a.ids))
        self.assertEqual(unchanged['same_value_moved'], 0)
        i, (k, _, _) = next(iter(stamps(a.spec, a.rows, a.words).items()))
        _, start, _ = parts(a.spec, a.rows[i])
        raw = bytearray(a.raw)
        raw[a.spec_at + start + k] ^= 1
        _, changed = compare(a, Part(bytes(raw)))
        self.assertEqual(changed['same_only_stamp_in_value'], 1)
        self.assertEqual(changed['same_value_changed'], 1)
        self.assertEqual(changed['same_link_changed'], 0)
        self.assertEqual(changed['stamps'] - changed['equal_clock'], 1)

    def test_broken_value_frame(self):
        a = self.a
        _, start, _ = parts(a.spec, a.rows[next(iter(a.ids))])
        raw = bytearray(a.raw)
        raw[a.spec_at + start-4:a.spec_at + start] = bytes(4)
        with self.assertRaises(ValueError):
            compare(a, Part(bytes(raw)))

    def test_missing_revision_is_a_gap(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            corpus, rev = folder/'a.csv', folder/'b.csv'
            digests = [c*64 for c in 'abc']
            corpus.write_text('repo,sha256,split,kind,magic_ok\n' +
                              ''.join(f'r,{h},dev,part,yes\n' for h in digests))
            rev.write_text('repo,path,commit_date,blob_sha256,split\n' +
                           ''.join(f'r,p,2001-01-0{i}T00:00:00Z,{h},dev\n'
                                   for i, h in enumerate(digests, 1)))
            for h in digests[::2]:
                (folder/(h+'.CATPart')).touch()
            tally, pairs, _ = selection(folder, corpus, rev)
            self.assertEqual(tally['eligible_transitions'], 2)
            self.assertFalse(pairs)
            with self.assertRaises(ValueError):
                original(folder, digests[0])
