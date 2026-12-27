"""Read-only sketch extraction and bounded mutations of local in-memory controls."""
from collections import Counter
import json
from math import tau
import os
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless

from catre.construct import integer
from catre.foundation import compact
from catre.scope import read_graph
from catre.sections import compact_at
from catre.spec_stream import ref
from tools import sketch_links94 as links, solver77
from tools.audit83 import inputs
from tools.revisions85 import PAIRS

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'examples/native'
DEV = os.getenv('CATRE_DEV48')
COHORT = os.getenv('CATRE_DEV83')
HAS_COHORT = COHORT and all((Path(COHORT)/k).is_file()
                            for k in json.loads((ROOT/'state/h083_before.json').read_text())['files'])


def pair_available(name):
    return DEV and all((Path(DEV)/k).is_file() for k in PAIRS[name])


def mutate(raw, lo, hi, old, new):
    """Require a single fixed-width field in the indicated record."""
    region = raw[lo:hi]
    if region.count(old) != 1 or len(old) != len(new) or old == new:
        raise ValueError('ambiguous control')
    i = lo+region.index(old)
    return raw[:i]+new+raw[i+len(old):]


class SyntheticTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (NATIVE/'K5_11.CATPart').read_bytes()
        cls.g = links._doc(cls.raw)

    def geometry_change(self, key, old, new):
        row = self.g.rows[key]
        return mutate(self.raw, self.g.base+row.offset, self.g.base+row.end, old, new)

    def test_examples(self):
        for name in ('K5_9', 'K5_11'):
            report = links.scan((NATIVE/(name+'.CATPart')).read_bytes())
            self.assertEqual(report['unsupported'], [])
            base, cut = report['sketches']
            self.assertEqual((base['ea'], base['alias'], base['closed']), (15, 'Sketch_Block', True))
            self.assertEqual(len(base['points']), 8)
            self.assertEqual(base['coincidences'], [[37, 44], [38, 39], [40, 41], [42, 43]])
            edge = base['lines'][0]
            self.assertEqual((edge['start'], edge['end']), (37, 38))
            self.assertEqual((edge['a'], edge['b']), ([-70, -40], [70, -40]))
            self.assertEqual(edge['coefficients'], [0, -40, 1, 0, -70, 70])
            self.assertEqual(cut['circles'], [dict(ea=59, center=56, xy=[0, 0], radius=15)])
            self.assertEqual(cut['dimensions'], [dict(constraint=77, type=44, targets=[59],
                                                       length=76, kind='radius', mm=15)])

    def test_incidence_is_independent_of_xy(self):
        rectangle = links.extract_one(self.raw, 15)
        self.assertFalse(links._closed(rectangle['lines'], [], []))
        self.assertFalse(links._closed(rectangle['lines'], [], rectangle['coincidences'][:-1]))
        base, cut = links.extract((NATIVE/'K5_7.CATPart').read_bytes())
        for s, dims in ((base, [140, 80]), (cut, [60, 30])):
            self.assertEqual((len(s['points']), s['coincidences'], s['closed']), (4, [], True))
            self.assertEqual([d['mm'] for d in s['dimensions']], dims)
            self.assertTrue(all(d['type'] == 37 for d in s['dimensions']))

    def test_endpoint_and_coefficient_disagreements(self):
        wrong = mutate(self.raw, *self.g.link(21), compact(38), compact(40))
        shifted = self.geometry_change(21, pack('<d', 70.), pack('<d', 71.))
        for bad in (wrong, shifted):
            with self.assertRaisesRegex(ValueError, 'line endpoint disagreement'):
                solver77.trace(bad)
            with self.assertRaisesRegex(ValueError, 'line endpoint disagreement'):
                links.extract_one(bad, 15)
            audit = links.scan(bad)
            self.assertEqual([s['ea'] for s in audit['sketches']], [53])
            self.assertEqual(audit['unsupported'], [dict(ea=15, reason='line endpoint disagreement')])

    def test_fixed_endpoint_descriptor(self):
        old = ref(self.g.w, 'EndPoint')+bytes.fromhex('d545e8c01737')
        wrong = self.geometry_change(21, old, ref(self.g.w, 'EndPoint')+bytes.fromhex('d543e8c01737'))
        with self.assertRaisesRegex(ValueError, 'EndPoint value'):
            links.extract_one(wrong, 15)

    def test_circle_extent_and_foreign_origin(self):
        arc = self.geometry_change(59, pack('<d', tau), pack('<d', tau/2))
        with self.assertRaisesRegex(ValueError, 'full circle extent'):
            links.extract_one(arc, 53)
        # Both axis origins are (0,0). Only one belongs to this sketch.
        foreign = mutate(self.raw, *self.g.link(59), compact(56), compact(18))
        with self.assertRaisesRegex(ValueError, 'circle center ownership'):
            links.extract_one(foreign, 53)

    def test_edited_circle_descriptor_is_local_to_a_bound_circle(self):
        # Switch only the descriptor on an R15 control. It does not encode R18.
        original = ref(self.g.w, 'DataBloc') + bytes.fromhex('d53d')
        edited = original[:-1] + b'\x3e'
        trial = self.geometry_change(59, original, edited)
        cut = links.extract_one(trial, 53)
        self.assertEqual(cut, links.extract_one(self.raw, 53))
        self.assertTrue(links.wire_support(trial, cut)['matched'])
        row = self.g.rows[59]
        stale = mutate(trial, self.g.base+row.offset, self.g.base+row.end,
                       pack('<d', 15.), pack('<d', 18.))
        with self.assertRaisesRegex(ValueError, 'radius length'):
            links.extract_one(stale, 53)
        with self.assertRaisesRegex(ValueError, 'geometry block'):
            links.extract_one(self.geometry_change(59, original, original[:-1]+b'\x3f'), 53)
        with self.assertRaisesRegex(ValueError, 'geometry block'):
            links.extract_one(self.geometry_change(21, original, edited), 15)
        free = (ROOT/'examples/ladder/L3_blind.CATPart').read_bytes()
        book = links._doc(free)
        circle, = [r for r in book.rows.values() if r.kind == '2DCircle']
        marker = ref(book.w, 'DataBloc') + bytes.fromhex('d53d')
        bad = mutate(free, book.base+circle.offset, book.base+circle.end, marker, marker[:-1]+b'\x3e')
        with self.assertRaisesRegex(ValueError, 'geometry block'):
            links.extract_one(bad, book.owners[circle.serial])

    def test_partial_geometry_prefix_inside_radius(self):
        source = pack('<d', 15.)
        prefix = ref(self.g.w, 'DataBloc') + b'\xd5'
        target = prefix + source[len(prefix):]
        trial = self.geometry_change(59, source, target)
        row = self.g.rows[76]
        trial = mutate(trial, self.g.base+row.offset, self.g.base+row.end, source, target)
        sketch = links.extract_one(trial, 53)
        self.assertEqual(pack('<d', sketch['circles'][0]['radius']), target)

    def test_radius_and_dimension_targets(self):
        bad = self.geometry_change(59, pack('<d', 15.), pack('<d', 18.))
        with self.assertRaisesRegex(ValueError, 'radius length'):
            links.extract_one(bad, 53)
        original = integer(self.g.nodes[76].ident)
        other = integer(self.g.nodes[59].ident)
        bad = mutate(self.raw, *self.g.link(77), original, other)
        with self.assertRaisesRegex(ValueError, 'length references'):
            links.extract_one(bad, 53)

    def test_unavailable_document_and_wrong_serial(self):
        self.assertIsNone(links.scan(self.raw[:30])['unsupported'][0]['ea'])
        with self.assertRaisesRegex(ValueError, 'unknown sketch'):
            links.extract_one(self.raw, 21)

    def test_k20_local_position(self):
        from tools import k20
        base, circle, point, section = links.extract(k20.build('base'))
        self.assertEqual([s['closed'] for s in (base, circle, point, section)],
                         [True, True, False, False])
        self.assertEqual(point['points'], [dict(ea=88, xy=[-55, -25])])
        self.assertEqual([(d['targets'], d['mm']) for d in point['dimensions']],
                         [([87, 88], 55), ([86, 88], 25)])
        self.assertEqual(section['constraints'], [])


class DevelopmentTests(TestCase):
    @skipUnless(pair_available('version'), 'native version pair required')
    def test_compact_terminals_and_solver_controls(self):
        first, second = [(Path(DEV)/k).read_bytes() for k in PAIRS['version']]
        report = links.scan(first)
        self.assertEqual(report['unsupported'], [])
        self.assertEqual(report, links.scan(second))
        self.assertEqual([s['ea'] for s in report['sketches']], [15, 53, 76, 98, 122])
        circles = [c for s in report['sketches'] for c in s['circles']]
        self.assertEqual([c['radius'] for c in circles], [12, 10, 22, 8, 8, 8])
        self.assertTrue(all(c['center'] is None for c in circles))
        controls = solver77.sample(first, 'version')['controls']
        self.assertEqual(controls['wrong_axis_id']['reason'], 'solver object ID')
        self.assertEqual(controls['first_instead_of_last']['reason'], 'Constraints value')
        self.assertTrue(all(c['spans'][0][1]-c['spans'][0][0] == 2 for c in controls.values()))

    @skipUnless(pair_available('plate'), 'native plate pair required')
    def test_stale_pair(self):
        a, b = [links.scan((Path(DEV)/k).read_bytes()) for k in PAIRS['plate']]
        self.assertEqual(a, b)
        self.assertEqual(len(a['sketches']), 12)
        self.assertEqual(sum(not s['lines'] and not s['circles'] for s in a['sketches']), 5)

    @skipUnless(HAS_COHORT, 'set CATRE_DEV83 to frozen H-083 inputs')
    def test_contextual_owner_and_face(self):
        raw, = [raw for _, name, raw in inputs(Path(COHORT))
                if name == 'fta_all_semantic_types_scaffold.CATPart']
        g = links._doc(raw)
        sketch = links.extract_one(raw, 56)
        self.assertEqual(sketch['axes'], [59, 60, 61])
        self.assertEqual(g.groups[58], [53, 59, 60, 61])
        # Only the ownership header changes. The roster and object IDs remain intact.
        pos = g.rows[53].link + 8
        _, pos = compact_at(g.data, pos)
        pos += g.base
        bad = mutate(raw, pos, pos+1, compact(58), compact(17))
        with self.assertRaisesRegex(ValueError, 'contextual support owner'):
            links.extract_one(bad, 56)
        # Another face still belongs to the Pad, but does not fit the support shell.
        region = g.regions[23]
        scopes, _, _ = read_graph(region.payload)
        support, = [s for s in scopes.values() if s.feature == 53]
        pad, = [s for s in scopes.values() if s.feature == 25]
        pos = region.offset+support.offset+30
        bad = mutate(raw, pos, pos+4, pack('<I', support.nodes[0]), pack('<I', pad.nodes[1]))
        with self.assertRaisesRegex(ValueError, 'contextual face tag'):
            links.extract_one(bad, 56)
        # A fourth solver axis cannot be substituted for an existing direction.
        bad = mutate(raw, *g.link(57), compact(60)+integer(g.nodes[60].ident),
                     compact(53)+integer(g.nodes[53].ident))
        with self.assertRaisesRegex(ValueError, 'solver membership'):
            links.extract_one(bad, 56)

    @skipUnless(HAS_COHORT, 'set CATRE_DEV83 to frozen H-083 inputs')
    def test_development_selection(self):
        counts = Counter()
        for _, _, raw in inputs(Path(COHORT)):
            report = links.scan(raw)
            counts['supported'] += len(report['sketches'])
            counts.update(i['reason'] for i in report['unsupported'])
            json.dumps(report, allow_nan=False)
        self.assertEqual(counts, {'supported': 112, 'sequence': 3,
                                  'line endpoint links': 2, 'unsupported trimmed circle': 1})
