"""H-260: the stored surface of a surface feature. The surfaces here are bodies made by this project with a face taken away.

    python3 -m unittest tools.test_skin260
"""
from dataclasses import replace
import unittest

from tools import body232, brep206, older233, skin260
from tools.brep206 import BODY, SHELL, Open, refs
from tools.test_free249 import corner


def link(tag, to):
    """A reference from one record to another, as CGMGeom writes it."""
    n, way = (to-tag-1, 2) if to > tag else (tag-to, 0)
    return bytes([4*3 | way])+n.to_bytes(3, 'little')


def opened(made, without=(), mark=skin260.SKIN):
    """The book of a body with its outer shell hung on the group itself, and the tags of group and faces."""
    book, _ = body232.read(body232.write(made))
    records = dict(book.records)
    group, shell = (next(t for t, r in records.items() if r.kind == k) for k in (BODY, SHELL))
    faces, at = refs(records[shell])
    bits = int.from_bytes(records[shell].data[at:at+(len(faces)+11)//8], 'little') >> 4
    kept = [(f, bits >> k & 1) for k, f in enumerate(faces) if k not in without]
    word = mark | sum(b << 4+k for k, (_, b) in enumerate(kept))
    count = older233.count
    records[shell] = replace(records[shell], data=count(len(kept))+b''.join(link(shell, f) for f, _ in kept)+word.to_bytes((len(kept)+11)//8, 'little')+b'\xff\xff')
    records[group] = replace(records[group], data=count(1)+link(group, shell)+records[group].data[refs(records[group])[1]:])
    return replace(book, records=records), group, faces


class Skin(unittest.TestCase):
    def test_a_closed_one(self):
        made = corner()[0]
        whole = body232.read(body232.write(made))[1].integrate()
        book, group, faces = opened(made)
        got = skin260.of(book, group)
        self.assertEqual((got['free'], len(got['shells']), [f['tag'] for f in got['shells'][0]]), (0, 1, faces))
        self.assertAlmostEqual(got['area'], whole['area'], 6)

    def test_an_open_one_says_how_many_edges_are_free(self):
        made = corner()[0]
        rims = [sum(map(len, loops)) for _, loops in made.faces]
        full = skin260.of(*opened(made)[:2])
        for k in range(len(rims)):
            got = skin260.of(*opened(made, (k,))[:2])
            self.assertEqual((got['free'], len(got['shells'][0])), (rims[k], len(rims)-1))
            self.assertLess(got['area'], full['area'])

    def test_a_shell_of_a_volume_is_none(self):
        """The number in front of the sides: 1 a volume, 8 a cavity, 3 an open shell."""
        for mark in (1, 8, 0):
            with self.assertRaisesRegex(Open, 'no open shell'):
                skin260.of(*opened(corner()[0], mark=mark)[:2])
        book, _ = body232.read(body232.write(corner()[0]))
        with self.assertRaisesRegex(Open, 'no surface'):
            skin260.of(book, next(t for t, r in book.records.items() if r.kind == BODY))

    def test_a_face_twice(self):
        book, group, faces = opened(corner()[0])
        shell = next(t for t, r in book.records.items() if r.kind == SHELL)
        r = book.records[shell]
        book.records[shell] = replace(r, data=older233.count(2)+link(shell, faces[0])*2+b'\3\0\xff\xff')
        with self.assertRaisesRegex(Open, 'roster'):
            skin260.of(book, group)


class Older(unittest.TestCase):
    def test_the_number_of_an_open_shell_before_r21(self):
        """`0d` is 4*3+1, in the same place as `05` of a volume. Some write 3 as an i16."""
        flags = b'\1\0\xff\xff'
        for lead, want in ((b'\x05', 1), (b'\x03', 8), (b'\x0d', 3), (b'\3\0', 3), (b'\1\0', 1)):
            self.assertEqual(older233.shell_word(lead+flags, 0, 2)[0] & 15, want)


class Names(unittest.TestCase):
    def test_what_only_stands_around_a_name(self):
        inner = ('E', 90, '0', ('E', 73, '*2'))
        self.assertEqual(skin260.bare(('E', 94, None, ('E', 90, '0', ('E', 75, None, ('E', 73, '*2'))))), inner)
        self.assertEqual(skin260.bare(inner), inner)
        between = ('E', 58, None, ('E', 16, '*4'), ('E', 16, '*6'))      # the new face between two others keeps its maker
        self.assertEqual(skin260.bare(between), between)


if __name__ == '__main__':
    unittest.main()
