"""H-150. Frozen synthetic controls, malformed records and optional local comparisons."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from zipfile import ZipFile

from catre.spec_stream import ref
from catre.synchro import Field, flag_at
from tools import crosscheck150 as c
from tools.session2 import PAIRS, ROOT, SHIPPED, BUNDLE

LOCAL = os.environ.get('CATRE_SESSION2_150')


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(SHIPPED/BUNDLE) as z:
            cls.inputs = {k: z.read(r['original']['file']) for k, r in PAIRS.items()}
            cls.number = c.Source(z.read('A7_number_only.CATPart'))
            cls.marked = c.Source(z.read('A6_pending.CATPart'))

    def test_public_snapshot(self):
        report = c.report()
        self.assertEqual(report, json.loads((ROOT/'state/h150.json').read_text()))
        self.assertFalse(report['native_edit_verified'])
        self.assertEqual(report['radius_control'], dict(projected_match=True, number_only_match=False))
        self.assertEqual(len(report['generated']), 32)
        self.assertEqual(sum(r['fields'] for r in report['generated'].values()), 338)
        self.assertEqual(sum(r['flags'] for r in report['generated'].values()), 218)

    def test_source_selectors_against_independently_rebuilt_lengths(self):
        for case, raw in self.inputs.items():
            with self.subTest(case=case):
                s = c.Source(raw)
                length = s.generated(PAIRS[case]['access'])
                # H-144 derives this list by differencing the two complete generated parts.
                self.assertEqual(PAIRS[case]['length_records'][str(length)], s.rows[length].role)
                self.assertTrue(c.plan(s, case).fields)
                self.assertEqual(c.observed(s), c.observed(c.Source(raw)))

    def test_same_flags_wrong_counterbore_dimension(self):
        raw = self.inputs['E11']
        s = c.Source(raw)
        diameter, depth = (c.plan(s, key) for key in ('E11', 'E12'))
        self.assertEqual(diameter.headers, depth.headers)
        self.assertEqual(len(diameter.fields), len(depth.fields))
        self.assertEqual({name for _, name in diameter.fields.keys() ^ depth.fields.keys()},
                         {'Diameter', 'Depth'})
        # The wrong request still predicts every stale header. Check complete attribute bodies.
        spec = bytearray(s.data)
        for f in depth.fields.values():
            spec[f.offset] &= ~c.SYNCED
        for i in depth.headers:
            spec[flag_at(s.rows[i])] |= c.STALE
        wrong = c.check_streams(raw, 'E11', bytes(spec))
        self.assertEqual(wrong, dict(body_mismatches=1, header_mismatches=0, product_matches=None, length_mismatches=1))
        self.assertEqual(c.check_streams(raw, 'E12', bytes(spec))['length_mismatches'], 1)
        driver = s.generated(PAIRS['E12']['access'])
        pos = s.node(driver).payload
        spec[pos:pos+8] = pack('<d', PAIRS['E12']['access']['to_mm'])
        product = bytearray(s.product)
        product[s.product_at] |= c.STALE
        right = c.check_streams(raw, 'E12', bytes(spec), bytes(product))
        self.assertEqual(right, dict(body_mismatches=0, header_mismatches=0, product_matches=True, length_mismatches=0))
        self.assertFalse(c.check_streams(raw, 'E12', bytes(spec), s.product)['product_matches'])

    def test_one_driver_vs_setting_every_regenerated_length(self):
        extra = {}
        for case, raw in self.inputs.items():
            access = PAIRS[case]['access']
            s = c.Source(raw)
            driver = s.generated(access)
            expected = c.length_suffixes(s, access)
            candidate = bytearray(s.data)
            pos = s.node(driver).payload
            candidate[pos:pos+8] = pack('<d', access['to_mm'])
            self.assertEqual(c.compare_lengths(expected, bytes(candidate)), 0)
            for serial in PAIRS[case]['length_records']:
                pos = s.node(int(serial)).payload
                candidate[pos:pos+8] = pack('<d', access['to_mm'])
            n = c.compare_lengths(expected, bytes(candidate))
            if n:
                extra[case] = (driver, n)
        self.assertEqual(extra, {**dict.fromkeys(('E06', 'E10', 'E13', 'E17'), (68, 1)),
                                 **dict.fromkeys(('E07', 'E15', 'E19', 'E23'), (29, 2))})

    def test_dictionary_changes_do_not_hide_behind_unchanged_selectors(self):
        raw = self.inputs['E11']
        source = c.Source(raw)
        spec = source.data.replace(b'Diameter', b'DiameteX')
        with self.assertRaisesRegex(ValueError, 'dictionary changed'):
            c.check_streams(raw, 'E11', spec)

    def test_axes_and_rejected_access(self):
        s = c.Source(self.inputs['E27'])
        x, y = (c.plan(s, case) for case in ('E27', 'E28'))
        self.assertEqual((len(x.fields), len(y.fields)), (11, 11))
        self.assertEqual(len(x.headers ^ y.headers), 2)
        self.assertEqual(sorted(n for _, n in x.fields.keys() ^ y.fields.keys()), ['values', 'values'])
        self.assertFalse(any(name == 'Activity' for _, name in x.fields))
        for bad in (dict(feature='missing'), dict(axis='H'), dict(from_mm=1)):
            with self.assertRaises(ValueError):
                s.generated(dict(PAIRS['E27']['access'], **bad))

    def test_independent_xor_and_one_omission_at_a_time(self):
        s = c.Source(self.inputs['E01'])
        plan = c.plan(s, 'E01')
        expected = {(f.offset, c.SYNCED) for f in plan.fields.values()}
        expected.update((flag_at(s.rows[i]), c.STALE) for i in plan.headers)
        # Only for the frozen A7/A6 pair. ID and clock changes have other XORs.
        actual = {(j, x ^ y) for j, (x, y) in enumerate(zip(self.number.data, self.marked.data, strict=True))
                  if x ^ y in (4, 16)}
        self.assertEqual(actual, expected)
        self.assertEqual(len(expected), 23)
        self.assertEqual(plan.project(self.number), c.observed(self.marked))
        for pos, mask in expected:
            with self.subTest(pos=pos):
                spec = bytearray(self.marked.data)
                spec[pos] ^= mask
                b = c.read_bodies(bytes(spec))
                self.assertNotEqual(b, plan.project(self.number)[0])
        self.assertNotEqual(plan.project(self.number)[1], self.number.product[self.number.product_at])

    def test_extra_flag_and_stale_product(self):
        s = c.Source(self.inputs['E01'])
        plan = c.plan(s, 'E01')
        raw = bytearray(self.marked.data)
        extra = next(i for i in s.fields if i not in plan.headers and not s.stale(i))
        raw[flag_at(self.marked.rows[extra])] |= c.STALE
        self.assertNotEqual(c.read_bodies(bytes(raw)), plan.project(self.number)[0])
        s.product = self.marked.product
        with self.assertRaisesRegex(ValueError, 'stale product'):
            plan.project(s)

    def test_empty_fields_and_point_resize(self):
        for name, old, new in [('Activity', 'd1a0 e9d4170437', 'd1a2 e8c41737'),
                               ('Init', '81 e9d4170437', '82 e9c4170437')]:
            data = bytearray.fromhex(old+' fe')
            operand, end = c.compact_at(data, 0)
            f = Field(name, operand, 0xd4, 0x17, True, end+1)
            c.companion(data, end+1, f)
            self.assertEqual(data, bytes.fromhex(new+' fe'))
            with self.assertRaises(ValueError):
                c.companion(data, end+1, f)
        data = bytearray.fromhex('d1a0 e8e407378381 e8e8 fe')
        point = Field('DataBloc', 160, 0xe4, 7, False, 3)
        c.origin(data, 3, point, (20, 10))
        self.assertEqual(data, bytes.fromhex('d1a1 e8e407378381 e6') +
                         pack('<d', 20)+b'\xe6'+pack('<d', 10)+b'\xfe')
        with self.assertRaises(ValueError):
            c.origin(data, 3, point, (20, 10))

    def test_relation_needs_reciprocal_result_and_real_input(self):
        for kind in ('RelationSymetric', 'RelationExpFct'):
            words = ['paramin', 'active', 'expression', 'Components', 'paramout']
            raw = ref(words, 'paramin')+bytes.fromhex('82 81 05 82 8a')+ref(words, 'active')+b'\x84'
            if kind == 'RelationExpFct':
                raw += ref(words, 'expression')+b'\x85'
            raw += ref(words, 'Components')+bytes.fromhex('82 81 84 81')
            raw += ref(words, 'paramout')+bytes.fromhex('82 81 05 86 81')
            s = SimpleNamespace(words=words, node=lambda i: SimpleNamespace(ident=9), stale=lambda i: False,
                                rows={2: SimpleNamespace(kind=kind, data=raw), 3: SimpleNamespace(kind='Boolean'),
                                      4: SimpleNamespace(kind='Formula'), 5: SimpleNamespace(kind='LENGTH')},
                                links={5: {'Valby': 1}},
                                fields={2: [Field('paramin', 9, 0xf4, 11, False, 0),
                                            Field('paramout', 0, 0xe8, 11, False, 1)]})
            with self.assertRaisesRegex(ValueError, 'relation result'):
                c.Source.relation(s, 1, kind)
            s.links[5]['Valby'] = 2
            with self.assertRaisesRegex(ValueError, 'relation input'):
                c.Source.relation(s, 5, kind)
            c.Source.relation(s, 1, kind)
            self.assertTrue(s.fields[2][0].reference)
            self.assertEqual(s.links[2], dict(paramin=[1], paramout=[5]))

    def test_incomplete_folder_never_reports_a_success_or_path(self):
        with TemporaryDirectory() as root, redirect_stdout(StringIO()) as out:
            self.assertEqual(c.main(['--returns', root]), 2)
            self.assertEqual(json.loads(out.getvalue()), {'status': 'incomplete or unsupported input'})


@skipUnless(LOCAL, 'authorized local Session 2 folder')
class Local(TestCase):
    def test_all_pending_and_available_updates(self):
        report = c.report(Path(LOCAL))
        for group, n in [('harvest', 28), ('pairs', 32)]:
            self.assertEqual(len(report[group]), n)
            for key, row in report[group].items():
                with self.subTest(case=key):
                    self.assertTrue(row['pending_match'])
                    self.assertFalse(row['unchanged_match'])
                    self.assertEqual(row['length_mismatches'], 0 if group == 'pairs' else None)
                    self.assertIs(row['markers_reset'], None if key == 'E29' else True)
