"""Parts with many features: numbers that no longer fit their place, and features that move in blocks."""
from importlib.util import find_spec
import unittest
from unittest import mock

from catre import generator, studio
from tools import built226, combine196, designs225, native212


def many(count, body=False):
    ops = [designs225.pad('Base', designs225.rect(0, 0, 10*count+10, 40), 10)]
    ops += [dict(kind='hole', name=f'H{i}', x=5+10*i, y=5, diameter=3, depth=6) if i % 2 else designs225.pad(f'P{i}', designs225.rect(3+10*i, 13, 4, 4), 14, 10) for i in range(count)]
    if body:
        ops[count//2:count//2] = [dict(kind='body', name='Body.2'), designs225.pad('Apart', designs225.rect(-50, 0, 20, 20), 5)]
        ops.append(dict(kind='add', name='Add.1', body='Body.2'))
    return dict(schema=studio.SCHEMA, name='Large', operations=ops)


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Large(unittest.TestCase):
    def test_numbers_beyond_two_bytes(self):
        # Up to 5119 an identifier takes two bytes, then five. With some 26 features the new ones of the dimensions pass that line.
        plan = many(30)
        raw, report = studio.write(plan, 'specification')
        rows = native212.Rows(raw)
        idents = [o['ident'] for o in rows.rows.values() if o['ident'] not in (0, 0xffffffff)]
        self.assertGreater(max(idents), 5119)
        self.assertEqual(len(set(idents)), len(idents))
        back, notes = studio.read(raw)
        self.assertEqual((notes, studio.agrees(studio.checked(plan), back), len(back['operations'])), ([], [], 31))
        self.assertEqual((combine196.check(combine196.Tree.read(raw)), built226.check(raw)['between_the_streams']), ([], {}))

    def test_blocks_give_the_same_file_as_one_by_one(self):
        plan, made = many(18, True), []
        for size in (1000, 4):
            with mock.patch.object(studio, 'BLOCK', size), mock.patch.object(generator, 'time', lambda: 1798000000), mock.patch.object(generator, 'randbelow', lambda n: 7):
                made.append(studio.write(plan, 'specification')[0])
        self.assertEqual(*made)


if __name__ == '__main__':
    unittest.main()
