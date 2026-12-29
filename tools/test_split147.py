"""H-147. Generated controls for the stale-body question. No test writes a part."""
from importlib.util import find_spec
import json
from os import getenv
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.product import Identity
from tools import ablate129, k513, reader141, split147 as split

CASES = split.session2.PAIRS
RUST = getenv('CATRE_CADMPEG141')


@skipUnless(find_spec('scipy'), 'generated display needs SciPy')
class Splits(TestCase):
    def test_frozen_set(self):
        recorded = json.loads((split.pairs144.ROOT/'state/h147.json').read_text(encoding='utf8'))
        measured = find_spec('cadquery') is not None and find_spec('catpart') is not None
        self.assertTrue(recorded['measured'])
        run = split.audit(measured)
        self.assertEqual(run, dict(recorded, measured=measured))
        rows = run['cases']
        fixed = [k for k, r in rows.items() if not r['display_delta_bytes']]
        self.assertEqual((len(rows), len(fixed)), (32, 21))
        self.assertEqual([k for k in fixed if rows[k]['signal'] != 'volume'], ['E14'])
        self.assertEqual({k: r['signal'] for k, r in rows.items() if r['signal'] != 'volume'},
                         dict(E14='none', E27='centroid_x', E28='centroid_y', E32='centroid_x'))
        self.assertEqual([k for k, r in rows.items() if r['through_hole'] == 'agree'],
                         ['E16', 'E17', 'E20', 'E21', 'E24', 'E25'])
        self.assertEqual(sum(r['through_hole'] == 'specification' for r in rows.values()), 10)

    def test_a2_is_already_a_control(self):
        a, b = (split._build(CASES['E01'], role, k513.IDENTITY) for role in ('original', 'edited'))
        self.assertEqual(split._verify(a, b, ablate129.build('behind')), 0)

    def test_only_thread_depth(self):
        a, b = split._inputs(CASES['E14'])
        self.assertEqual([(i, x, y) for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y],
                         [(15783, 0x24, 0x28)])
        self.assertEqual(split._verify(a, b, b), 0)

    def test_equal_width_is_not_identity(self):
        row = CASES['E13']
        a, b = split._inputs(row)
        ref = row['edited']
        wrong = split._build(row, 'edited', Identity(ref['epoch'], ref['nonce'], line_id=ref['line_id']))
        self.assertEqual(len(a), len(b))
        self.assertEqual(len(b), len(wrong))
        with self.assertRaisesRegex(ValueError, 'identity'):
            split._verify(a, wrong, split._splice(a, read_regions(a), read_regions(wrong), (16,)))

        for k in (16, 20, 36):
            graft = split._splice(b, read_regions(b), read_regions(wrong), (k,))
            mixed = split._splice(a, read_regions(a), read_regions(graft), (16,))
            with self.subTest(graft=k), self.assertRaisesRegex(ValueError, 'identity'):
                split._verify(a, graft, mixed)

    def test_matching_geometry_is_not_a_binding(self):
        row = CASES['E19']
        a, b = split._inputs(row)
        ref = row['original']
        wrong = split._build(CASES['E23'], 'edited', Identity(ref['epoch'], ref['nonce'],
                                                             line_id=ref['line_id']))
        x, y = read_regions(b), read_regions(wrong)
        self.assertEqual([i for i in x if x[i].payload != y[i].payload], [16, 39])
        with self.assertRaisesRegex(ValueError, 'stream changes'):
            split._verify(a, wrong, split._splice(a, read_regions(a), x, (16,)))

    def test_only_one_stale_stream(self):
        a, b = split._inputs(CASES['E13'])
        for k in (20, 36):
            with self.subTest(stale=k), self.assertRaisesRegex(ValueError, 'reciprocal'):
                split._verify(a, b, split._splice(b, read_regions(b), read_regions(a), (k,)))

    def test_centroid_moves_need_the_other_direction(self):
        a, b = split._inputs(CASES['E27'])
        with self.assertRaisesRegex(ValueError, 'fixed-width'):
            split._splice(b, read_regions(b), read_regions(a), (20, 36))
        with self.assertRaisesRegex(ValueError, 'reciprocal'):
            split._verify(a, b, b)

    @skipUnless(RUST, 'optional cadmpeg 1fed334')
    def test_thread_readback(self):
        observations = []
        for raw, depth in zip(split._inputs(CASES['E14']), (10, 12), strict=True):
            (design, geometry, model), findings = reader141._read(RUST, raw)
            self.assertEqual(findings, [])
            p, = [v for v in design['parameters'] if v['name'] == 'ThreadingDepth']
            d, = [v for v in design['parameters'] if v['name'] == 'DiameterThread']
            self.assertEqual(p['owner'], d['owner'])
            self.assertEqual(d['value']['value'], 10)
            self.assertEqual(p['value'].pop('value'), depth)
            self.assertEqual(p['definition']['value']['value'].pop('text'), f'{depth}[mm]')
            observations.append((design, geometry, model))
        self.assertEqual(*observations)
