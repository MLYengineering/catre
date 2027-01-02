"""The designs for a native session: written, read back, and their volumes by hand."""
from importlib.util import find_spec
import json
from math import pi
from pathlib import Path
import tempfile
import unittest

from catre import studio
from tools import built226, combine196, constraints191, designs225


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Designs(unittest.TestCase):
    def test_each_is_written_and_reads_back_as_it_was_meant(self):
        with tempfile.TemporaryDirectory() as folder:
            listed = designs225.build(folder)
            self.assertEqual([one['part'] for one in listed], list(designs225.DESIGNS))
            self.assertEqual(json.loads(Path(folder, 'designs225.json').read_text(encoding='ascii')), listed)
            for name in designs225.DESIGNS:
                with self.subTest(name):
                    raw = Path(folder, f'{name}.CATPart').read_bytes()
                    back, notes = studio.read(raw)
                    self.assertEqual((notes, studio.agrees(studio.checked(designs225.plan(name)), back)), ([], []))
                    self.assertEqual((combine196.check(combine196.Tree.read(raw)), built226.check(raw)['between_the_streams']), ([], {}))

    def test_a_picture_goes_into_the_file_and_changes_nothing_else(self):
        from catre import preview
        from catre.check_document import read_regions
        block = dict(schema=studio.SCHEMA, name='Block', operations=[designs225.pad('Pad.1', designs225.rect(-30, -20, 60, 40), 10)])
        for plan, route in ((designs225.plan('D4_last'), 'specification'), (block, None)):
            raw, report = studio.write(plan, route)
            made, told = studio.pictured(raw, report, bytes((190, 190, 228))*(preview.WIDTH*preview.HEIGHT))
            old, new = ([(r.name, r.payload) for r in read_regions(x).values() if r.kind == 2] for x in (raw, made))
            added, = [r for r in new if r not in old]
            self.assertEqual((added[0], added[1][:6], len(new), told['picture'], told['bytes']), ('CATPreview', b'\0\0\0\0\xff\xd8', len(old)+1, True, len(made)))
            self.assertEqual([r for r in new if r != added], old)
            self.assertEqual(studio.read(made), studio.read(raw))
            # No picture, half a one, or a file that has one: it stays as it is.
            self.assertEqual([studio.pictured(x, report, p)[0] == x for x, p in ((raw, b''), (raw, bytes(300)), (made, bytes(3*preview.WIDTH*preview.HEIGHT)))], [True]*3)

    def test_what_a_pattern_repeats_is_written_and_read(self):
        # DesignIntent 0: the piece the cut took. 1: the whole tool at each place (H-196).
        from tools import native212
        block, cut = designs225.pad('A', designs225.rect(-30, -20, 60, 40), 20), dict(designs225.pad('C', dict(circle=[-15, -5, 3]), 30, 5), kind='pocket')
        for row in (dict(kind='rectpattern', name='R', axis='X', sense=1, count=2, step=30), dict(kind='circpattern', name='R', axis='Z', count=2)):
            plans = [dict(schema=studio.SCHEMA, name='T', operations=[block, cut, dict(row, **more)]) for more in ({}, dict(anew=True))]
            read = []
            for value, plan in enumerate(plans):
                raw = studio.write(plan, 'specification')[0]
                rows = native212.Rows(raw)
                self.assertEqual(rows.field(rows.find('R'), 'DesignIntent')['value'], value)
                back, notes = studio.read(raw)
                self.assertEqual((notes, studio.agrees(studio.checked(plan), back), back['operations'][2].get('anew')), ([], [], True if value else None))
                read.append(back)
            self.assertEqual(studio.agrees(read[0], read[1]), ['R: anew'])

    def test_an_even_chamfer_says_its_side_where_it_is_told(self):
        # 45 degrees at the end of a length, or two equal lengths: between faces that stand square both are one, here they are not.
        from tools import native212
        from tools.test_native212 import side
        wedge, edge = designs225.pad('A', dict(points=[[0, 0], [40, 0], [10, 30]], edges=[['line']]*3), 20), [side('A', [0, 0], [40, 0]), side('A', [10, 30], [0, 0])]
        for more, mode, face in (({}, 1, 0), (dict(first=[0]), 1, 0), (dict(first=[1]), 1, 1), (dict(length2=3, first=[1]), 0, 1)):
            plan = dict(schema=studio.SCHEMA, name='T', operations=[wedge, dict(kind='chamfer', name='C', length=3, edges=[edge], **more)])
            raw = studio.write(plan, 'specification')[0]
            rows = native212.Rows(raw)
            ribbon = next(s for s, o in rows.rows.items() if o['kind'] == 'ChamferRibbon')
            self.assertEqual([rows.field(ribbon, k)['value'] for k in ('Mode', 'ReferenceFace')], [mode, face])
            back, notes = studio.read(raw)
            self.assertEqual((notes, back['operations'][1]['first'], back['operations'][1].get('length2')), ([], more.get('first', [0]), more.get('length2')))

    def test_the_sketch_is_fixed_and_says_nothing_twice(self):
        raw = studio.write(designs225.plan('D2_held'), 'specification')[0]
        part = constraints191.Part(constraints191.specification(raw))
        sketch, = part.sketches
        unknowns, equations, rank = constraints191.freedom(part, sketch)
        # That reader counts the distance and the direction at each tangent corner. The two are one there.
        self.assertEqual((unknowns-rank, equations-rank), (0, 2))

    def test_what_the_edits_give_by_hand(self):
        after = {name: d[4] for name, d in designs225.DESIGNS.items()}
        self.assertAlmostEqual(after['D2_held'], 10*(70*40-100+25*pi))
        self.assertAlmostEqual(after['D5_plane'], 20*3600+pi*100*(40-20))
        self.assertEqual((after['D1_thin'], after['D4_last'], after['D6_off']), (5*6400+25*(40*30-34*24), 30*3500, 71000))


if __name__ == '__main__':
    unittest.main()
