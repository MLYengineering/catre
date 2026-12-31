"""H-180. A fixed blind end as the Pocket floor and Pad exit move."""
from importlib.util import find_spec
from math import pi
from os import environ
from unittest import TestCase, skipUnless

from catre import editor, generator, plate_measure
from catre.check_document import read_regions
from tools import bore56, floor168, k24, lineage70, plate_reference
from tools.reorder159 import bindings
from tools.repeat158 import NEXT, UID


def plate(height=20, pocket=6, first=8, end=16):
    return (generator.pad(180, 110, height).rectangular_pocket(50, 30, pocket)
            .blind_hole(-65, 24, 10, first, number=1).blind_hole(-35, 24, 10, 13, number=2)
            .floor_blind_hole(10, 4, 10, end))


class Limits(TestCase):
    def test_require_material_below_the_pocket_and_behind_the_blind_end(self):
        block = generator.pad(180, 110, 20)
        window = block.rectangular_pocket(50, 30, 6)
        for end in (4, 6, 6.009, 19.991, 20, 24):
            with self.subTest(end=end), self.assertRaises(ValueError):
                window.floor_blind_hole(10, 4, 10, end)
        for invalid in (block, block.pocket(15, 6), window.floor_hole(-10, -4, 8, number=1)):
            with self.assertRaises(ValueError):
                invalid.floor_blind_hole(10, 4, 10, 16)
        for x, y in ((19.998, 4), (20, 4), (21, 4), (10, 10), (40, 4)):
            with self.assertRaises(ValueError):
                window.floor_blind_hole(x, y, 10, 16)
        with self.assertRaises(ValueError):
            window.floor_blind_hole(10, 4, 10, 16, number=1).hole(55, 24, 10)


@skipUnless(find_spec('scipy'), 'requires the triangulator')
class Rebuild(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = plate().build(identity=UID, verify_structure=True)

    def test_independent_entrance_end_and_back_face(self):
        original = bindings(self.raw, count=3, include_limit=True)
        initial = editor.inspect(self.raw)['editable_mm']
        self.assertEqual(self.report['structure']['rows_checked'], 217)
        self.assertAlmostEqual(self.report['solid']['volume_mm3'], 384565.265693, delta=1e-6)
        if find_spec('OCP'):
            plate_reference.check(self.report, **plate().geometry())
        cases = ((plate(pocket=9), {'pocket.depth': 9}, 380300.885142),
                 (plate(24, 9, 12), {'pad.height': 24, 'pocket.depth': 9, 'hole1.depth': 12}, 459186.725877),
                 (plate(end=18), {'hole3.depth': 18}, 384565.265693-50*pi))
        for design, changes, volume in cases:
            with self.subTest(changes=changes):
                changed, model = editor._regenerate(self.raw, changes.items(), uid=NEXT)
                self.assertEqual((model.family, model.hole_slots), ('M5.9', (1, 2, 3)))
                self.assertEqual(changed, design._render(NEXT))
                self.assertEqual(bindings(changed, count=3, include_limit=True), original)
                undo = [(k, initial[k]) for k in changes]
                self.assertEqual(editor._regenerate(changed, undo, uid=UID)[0], self.raw)
                seen, report = generator.inspect(changed)
                self.assertEqual(seen, design)
                self.assertFalse(report['native_edit_verified'])
                start, end = design.recess.cutter.height, design.holes[-1].depth
                self.assertEqual(report['solid']['rims'][-2:], [[10, 4, 5, start], [10, 4, 5, end]])
                self.assertEqual(report['display']['floor_opening'], [10, 4, 5, start])
                self.assertAlmostEqual(report['solid']['volume_mm3'], volume, delta=1e-6)
                self.assertEqual(report['solid']['topology']['euler'], 2)
                if find_spec('OCP'):
                    plate_reference.check(report, **design.geometry())
                # The full XY section survives. Only the Pocket floor changes in the old shell.
                self.assertEqual(bore56.inspect(changed)['holes'][-1]['reproduced'], 8)
                stages = lineage70.trace(changed, after_pocket=True)['stages']
                last = stages[-1]
                self.assertEqual(last['floor_entry']['end_z'], end)
                self.assertEqual(last['floor_entry']['z'], start)
                self.assertEqual(len(last['replacements']), 1)
                self.assertIn(stages[-2]['replacements'][0]['new'], last['carried'])
                self.assertIn(48, last['carried'])  # Pad exit in this generated layout

    def test_blind_vs_through_and_stale_layers(self):
        through = floor168.plate(floor168.BEFORE).build(identity=UID)[1]
        self.assertAlmostEqual(self.report['solid']['volume_mm3']-through['solid']['volume_mm3'], 100*pi)
        controls = floor168.controls(self.raw, plate().geometry())
        self.assertEqual(controls['parent']['changed_bytes'], 1)
        self.assertEqual(controls['chart']['rejection'], 'display rim outside horizontal plane')
        changed = read_regions(plate(end=18)._render(NEXT))
        for slot, layer in ((20, 'CGM'), (36, 'display')):
            wrong = k24.assemble(changed, {slot: read_regions(self.raw)[slot].payload})
            with self.assertRaisesRegex(ValueError, layer):
                plate_measure.check(wrong, **plate(end=18).geometry())

    def test_edit_cannot_erase_the_wall_or_turn_the_end_into_an_exit(self):
        for name, mm in (('pocket.depth', 16), ('hole3.depth', 6), ('hole3.depth', 20),
                         ('pad.height', 16), ('hole3.offset_x', 20)):
            with self.subTest(name=name, mm=mm), self.assertRaises(ValueError):
                editor.edit(self.raw, name, mm)

    def test_sparse_numbers_and_existing_outer_exit(self):
        pocket = generator.pad(180, 110, 20).rectangular_pocket(50, 30, 6)
        # Include the 0.01 mm minimum wall height and minimum remaining stock.
        for outer, number, end in ((pocket, 1, 6.01), (pocket, 2, 19.99),
                                   (pocket.hole(55, 24, 10, number=1), 3, 16)):
            design = outer.floor_blind_hole(10, 4, 10, end, number=number)
            raw, report = design.build(identity=UID)
            self.assertEqual(generator.inspect(raw)[0].without_hole(number), outer)
            self.assertEqual(report['solid']['topology']['euler'], 0 if outer.groups else 2)
            if find_spec('OCP'):
                plate_reference.check(report, **design.geometry())

    @skipUnless(environ.get('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
    def test_rust_owners_and_floor_controls(self):
        from tools import mounting166, ordered162, reader141

        exe = environ['CATRE_CADMPEG141']
        deeper = editor._change(self.raw, 'pocket.depth', 9, uid=NEXT)[0]
        joint = editor._regenerate(self.raw, mounting166.CHANGES, uid=NEXT)[0]
        for raw, plan in ((self.raw, plate()), (deeper, plate(pocket=9)), (joint, plate(24, 9, 12))):
            dims = plan.geometry()
            cuts = list(enumerate((dims['hole'], dims['second'], dims['third']), 1))
            # Checks each signed center, both offsets, diameter and concrete Depth extent owner.
            design = ordered162.external(exe, raw, cuts, dims['height'])
            mounting166.rectangle(design, dims['pocket'])
            self.assertEqual([len(design[k]) for k in ('features', 'sketches', 'sketch_entities',
                                                       'sketch_constraints', 'parameters', 'names')],
                             [14, 8, 34, 22, 36, 20])
            features = {f['id']: f for f in design['features']}
            body, = [c['value'] for c in design['containers'] if c['kind'] == 'ordered']
            tree = [features[m['value']] for m in body['members']]
            self.assertEqual([f['name'] for f in tree],
                             ['Sketch_Block', 'Pad_Block', 'Sketch_Rect', 'Pocket_Rect',
                              'Position_Bore', 'Bore_Blind', 'Position_Bore_2', 'Bore_Blind_2',
                              'Position_Bore_3', 'Bore_Blind_3'])
            # ThreadingDepth also reads 10 mm. Equal values cannot identify Diameter.
            params = {p['id']: p for p in design['parameters']}
            for hole in tree[5::2]:
                diameter = hole['definition']['operation']['value']['shape']['diameter']
                self.assertEqual(params[diameter['value']]['name'], 'Diameter')

        (original, geometry, model), _ = reader141._read(exe, self.raw)
        for alter in (floor168.wrong_parent, floor168.stale_chart):
            (other, g, m), findings = reader141._read(exe, alter(self.raw))
            self.assertEqual(findings, [])
            self.assertEqual((geometry, model), (g, m))
            self.assertEqual([k for k in original if original[k] != other[k]],
                             ['names'] if alter is floor168.wrong_parent else [])
