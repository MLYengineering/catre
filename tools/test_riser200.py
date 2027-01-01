"""Offline controls for the synchronized rounded Pad and its eight tangent pairs."""
from dataclasses import replace
from importlib.util import find_spec
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, rounded_check, rounded_part, step_import
from catre.check_document import read_regions
from catre.links import vector
from catre.product import Identity
from tools import k24, report97, riser200, tangent185
from tools.test_section_solid181 import block


UID = Identity(1600000000, 7211)
PAIRS = [[22, 21], [22, 23], [24, 23], [24, 53], [54, 53], [54, 55], [56, 55], [56, 21]]


def outline_ranks(raw):
    """Local Jacobian for this verified loop. Only the first rank uses stored relations alone."""
    import numpy as np

    book = rounded_check._Rounded(read_regions(raw))
    sketch = book.extract(15)
    order = report97.compare(book)['geometry']
    curves = {e['ea']: e for e in sketch['lines'] + sketch['circles']}
    # Collapse the eight tied endpoint pairs. Keep 8 joins and 4 centers.
    points = np.array([curves[s]['a'] for s in order] +
                      [curves[s]['xy'] for s in order[1::2]])
    dp = np.eye(points.size).reshape(12, 2, -1)
    rows = []
    for i in range(4):
        center = 8+i
        # Arc i joins the end of side i to the start of side i+1.
        for join, other in ((2*i+1, 2*i), ((2*i+2) % 8, (2*i+3) % 8)):
            r, dr = points[join]-points[center], dp[join]-dp[center]
            v, dv = points[other]-points[join], dp[other]-dp[join]
            # Gradients of |r|²/2 (fixed radius) and r·v (tangency).
            rows.extend([r @ dr, r @ dv + v @ dr])
    # Left, bottom, right and top. Use the separations of the supports,
    # so the overall width and height survive an edit of one corner.
    side_axes = [dp[i+1, axis]-dp[i, axis] for i, axis in ((0, 0), (2, 1), (4, 0), (6, 1))]
    width, height = dp[4, 0]-dp[0, 0], dp[6, 1]-dp[2, 1]
    position = [dp[0, 0], dp[2, 1]]
    aligned = rows + side_axes
    sized = aligned + [width, height]
    duplicate = aligned + [width, width] + position
    return [int(np.linalg.matrix_rank(a, tol=1e-8))
            for a in (rows, aligned, sized, sized + position, duplicate)]


@skipUnless(find_spec('scipy'), 'display triangulation needs SciPy')
class Tangencies(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = block(radius=2.)
        cls.raw, cls.report = rounded_part.build(cls.plan, identity=UID, tangencies=True)

    def test_signed_locations_and_layout_survive_joint_edit(self):
        self.assertEqual(self.report['profile']['tangent_pairs'], PAIRS)
        changes = {'round1.radius': 2.5, 'bore1.diameter': 3.5}
        edited = editor.edit_many(self.raw, changes)
        after, report = rounded_part.inspect(edited)
        self.assertEqual(report['editable_mm'], {**self.report['editable_mm'], **changes})
        self.assertEqual(report['profile']['tangent_pairs'], PAIRS)
        self.assertEqual([b.center for b in after.bores], [b.center for b in self.plan.bores])
        self.assertTrue(editor.inspect(edited)['tangent_constraint_verified'])
        self.assertFalse(report['native_edit_verified'])
        reversed_part, _ = editor._regenerate(edited, [('round1.radius', 2.), ('bore1.diameter', 3.2)], uid=UID)
        self.assertEqual(self.raw, reversed_part)

    def test_tangencies_leave_eight_local_freedoms(self):
        left = editor.edit(self.raw, 'round1.radius', 2.5)
        both = editor.edit(left, 'bore1.diameter', 3.5)
        right = editor.edit(self.raw, 'round3.radius', 2.5)
        for raw in (self.raw, left, both, right):
            self.assertTrue(editor.inspect(raw)['tangent_constraint_verified'])
            # Only the existing relations are written. The rest are predictions.
            self.assertEqual(outline_ranks(raw), [16, 20, 22, 24, 23])

    def test_duplicate_smooth_pair_is_not_full_coverage(self):
        bad = riser200.duplicate(self.raw)
        hits = tangent185.inspect(tangent185.specification(bad))
        self.assertEqual(len(hits), 8)
        self.assertTrue(all(h['contact'] == 'smooth_join' for h in hits))
        self.assertEqual(len({h['operands'] for h in hits}), 7)
        before, after = read_regions(self.raw), read_regions(bad)
        self.assertEqual([i for i in before if before[i].payload != after[i].payload], [16])
        with self.assertRaisesRegex(ValueError, 'tangent targets'):
            rounded_part.inspect(bad)
        with self.assertRaises(ValueError):
            editor.edit(bad, 'round1.radius', 2.5)

    def test_stale_blocs_and_reversed_order(self):
        with self.assertRaisesRegex(ValueError, 'constraint targets'):
            rounded_part.inspect(riser200.duplicate(self.raw, ('elts',)))
        doc = tangent185.specification(self.raw)
        spec = bytearray(doc.spec)
        for field in ('elts', 'blocs'):
            start, end = doc.links[89]['spans'][field]
            self.assertEqual(spec[start:end], vector(22, 21))
            spec[start:end] = vector(21, 22)
        swapped = k24.assemble(read_regions(self.raw), {16: bytes(spec)})
        # Both orders exist in native files. This writer promises arc first.
        with self.assertRaisesRegex(ValueError, 'arc-first'):
            rounded_part.inspect(swapped)

    def test_summary_is_not_the_roster(self):
        moved = riser200.reorder(self.raw)
        doc = tangent185.specification(moved)
        summary = tangent185.solver_summary(doc, 15)
        self.assertEqual(summary['operand'], summary['maximum_id'])
        self.assertNotEqual(summary['operand'], summary['last_id'])
        self.assertFalse(summary['roster_order'])
        self.assertEqual([list(h['operands']) for h in tangent185.inspect(doc)], PAIRS)
        with self.assertRaisesRegex(ValueError, 'solver membership'):
            rounded_part.inspect(moved)

    def test_asymmetric_radii_and_hole_group_offsets(self):
        corners = tuple(replace(c, radius=r) for c, r in zip(self.plan.section, (2., 2.5, 3., 1.5)))
        for n in range(1, 5):
            with self.subTest(holes=n):
                plan = replace(self.plan, section=corners, bores=self.plan.bores[:n])
                raw, report = rounded_part.build(plan, identity=UID, tangencies=True)
                self.assertEqual(report['profile']['tangent_pairs'], PAIRS)
                self.assertEqual(report['operations'], ['Pad']+['Hole']*n)
                self.assertEqual(rounded_part.inspect(raw)[0].bores, plan.bores)

    def test_legacy_and_import_guard(self):
        raw, _ = rounded_part.build(self.plan, identity=UID)
        self.assertFalse(editor.inspect(editor.edit(raw, 'round1.radius', 2.5))['tangent_constraint_verified'])
        with TemporaryDirectory() as folder:
            dest = Path(folder)/'bad.CATPart'
            with self.assertRaisesRegex(ValueError, 'rounded import'):
                step_import.convert(Path(folder)/'missing.step', dest, tangencies=True)
            self.assertFalse(dest.exists())

    @skipUnless(find_spec('OCP'), 'independent material and STEP checks need Open CASCADE')
    def test_whole_riser(self):
        result = riser200.check(cadmpeg=os.getenv('CATRE_CADMPEG141'), parser=bool(find_spec('catpart')))
        self.assertEqual(result['pairs'], PAIRS)
        self.assertEqual(result['reversed'], 3)
        self.assertEqual(result['step_difference_mm3'], 0.)
        self.assertEqual(len(result['states']), 4)
        for case in result['states'].values():
            self.assertEqual(case['matched_pending_pairs'], 8)
            self.assertEqual(case['material']['symmetric_difference_mm3'], 0.)
