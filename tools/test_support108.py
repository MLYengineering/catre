"""H-108: surface references follow fillets and sketches, not pockets. Read-only."""
import json
import os
from pathlib import Path
from unittest import TestCase, main

from tools import support108
from tools.support108 import anchors, attribute, candidate

ROOT = Path(__file__).resolve().parents[1]
STATE = json.loads((ROOT/'state/h108.json').read_text(encoding='utf8'))


class AttributionTests(TestCase):
    def test_feature_kinds_come_from_the_rows(self):
        part = ['MechanicalPart', 'PRTSketch', '2DLine', 'Pad', 'Solid', 'Limit', 'EdgeFillet', 'Solid', 'BrpRsur']
        parts = [part]*5
        self.assertEqual(anchors(parts), ['EdgeFillet', 'PRTSketch', 'Pad'])
        # Too few rows of a kind decide nothing. A sketch is a feature without a result row.
        self.assertEqual(anchors([part]*2), ['PRTSketch'])
        # A wireframe kind is a feature by its name. A result row is none, whatever follows it.
        self.assertEqual(anchors([['GSMPlane', 'X', 'Y']]*5), ['GSMPlane', 'PRTSketch'])
        self.assertEqual(anchors([['A', 'Solid', 'Solid', 'B']]*5), ['A', 'PRTSketch'])

    def test_references_go_to_the_feature_before_them(self):
        kinds = ['BrpRsur', 'PRTSketch', '2DLine', 'Pad', 'Solid', 'PRTSketch', 'BrpRsur', 'BrpIRedge', 'Pocket',
                 'Solid', 'Limit', 'EdgeFillet', 'Solid', 'BrpRsur']
        segments, loose = attribute(kinds, ['PRTSketch', 'Pad', 'Pocket', 'EdgeFillet'])
        self.assertEqual(segments, [('PRTSketch', 0), ('Pad', 0), ('PRTSketch', 2), ('Pocket', 0), ('EdgeFillet', 1)])
        self.assertEqual(loose, 1)
        # Without the fillet as a feature its reference would fall to the pocket.
        self.assertEqual(attribute(kinds, ['PRTSketch', 'Pad', 'Pocket'])[0][-1], ('Pocket', 1))

    def test_the_generated_plate_has_no_reference(self):
        found = candidate((ROOT/'examples/native/K5_11.CATPart').read_bytes(), STATE['feature_kinds'])
        self.assertEqual(found, STATE['k511'])
        self.assertEqual((found['reference_objects'], found['features_with_references']), (0, 0))
        self.assertEqual(found['features'], dict(Pad=1, Pocket=1, PRTSketch=2))


class RecordTests(TestCase):
    def test_recorded_counts_are_consistent(self):
        counted = STATE['public_r21']
        self.assertEqual(sum(row['parts'] for row in counted['parts_by_pad_pocket_and_reference']), counted['parts'])
        pockets = [row for row in counted['parts_by_pad_pocket_and_reference'] if row['pocket']]
        self.assertTrue(all(row['any_reference'] for row in pockets))
        self.assertEqual(sum(row['parts'] for row in pockets), sum(counted['parts_with_a_pocket'].values()))
        own = counted['features_with_and_without_own_references']
        # The file level rule and the object level count point in opposite directions.
        self.assertGreater(own['Pocket']['without'], 4*own['Pocket']['with_references'])
        self.assertGreater(own['EdgeFillet']['with_references'], 40*own['EdgeFillet']['without'])
        self.assertEqual(len(STATE['feature_kinds']), counted['feature_kinds'])
        self.assertFalse(STATE['catia_tested'])

    def test_population_reproduces(self):
        folder = os.environ.get('CATRE_PUBLIC98')
        if not folder:
            self.skipTest('public population not provisioned')
        counted = support108.survey(folder)
        features = counted.pop('features')
        self.assertEqual((counted, features), (STATE['public_r21'], STATE['feature_kinds']))


if __name__ == '__main__':
    main()
