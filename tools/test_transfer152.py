"""M4 transfer controls. No CATIA instance, no published copies."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from zipfile import ZipFile

from catre.foundation import compact
from catre.spec_stream import ref
from catre.synchro import STALE, flag_at
from tools import session2
from tools import transfer152 as t


def source(key):
    with ZipFile(session2.SHIPPED/session2.BUNDLE) as z:
        return z.read(key+'_original.CATPart'), session2.PAIRS[key]['access']


def toggle(raw, pos, mask=1):
    return raw[:pos]+bytes([raw[pos] ^ mask])+raw[pos+1:]


def radius_control():
    raw = (session2.ROOT/'examples/native/K5_13.CATPart').read_bytes()
    transfer = t.select(raw, session2.PAIRS['E01']['access'])
    constraint, = (i for i, links in transfer.part.state.links.items()
                   if links.get('values') == [transfer.driver])
    flag = transfer.part.spec_at + flag_at(transfer.part.rows[constraint])
    edited = transfer.trial(raw)
    return raw, transfer, edited, toggle(edited, flag, STALE)


class Controls(TestCase):
    def test_population(self):
        actual = t.synthetic()
        self.assertEqual(actual, json.loads((session2.ROOT/'state/h152.json').read_text()))
        self.assertEqual(len(actual['cases']), 21)
        misses = [key for key, row in actual['cases'].items() if not row['occurrence_matches']]
        self.assertEqual(misses, ['E01', 'E18', 'E20', 'E22', 'E24', 'E26', 'E31'])

    def test_identity_and_copy_faults(self):
        raw, access = source('E18')
        self.assertEqual(len(set(raw)), 256)
        p = t.select(raw, dict(access, to_mm=access['from_mm']))
        self.assertEqual(p.trial(raw), raw)
        with self.assertRaises(ValueError):
            p.trial(raw, pending=True)
        for data in (raw[:-1], raw+b'\0', toggle(raw, raw.index(b'\x80')), toggle(raw, -8)):
            with self.assertRaisesRegex(ValueError, 'source changed'):
                p.trial(data)
            with self.assertRaises(ValueError):
                p.verify(data)

    def test_equal_diameter_wrong_hole(self):
        raw, access = source('E18')
        through = t.select(raw, access)
        blind = t.select(raw, dict(access, feature='Bore_Blind'))
        self.assertEqual((blind.driver, through.driver), (72, 109))
        self.assertEqual(through.offset, 19658)
        wrong = raw.replace(pack('<d', 10), pack('<d', 14), 1)
        self.assertEqual(blind.trial(raw), wrong)
        with self.assertRaisesRegex(ValueError, 'unexpected byte'):
            through.verify(wrong)
        with self.assertRaises(ValueError):
            through.verify(blind.trial(raw, pending=True), pending=True)

    def test_ambiguous_feature_and_disagreeing_operand(self):
        raw, access = source('E18')
        a = t.select(raw, access).part
        blind = a.rows[64]
        tag = ref(a.words, 'Bore_Blind')
        pos = a.spec_at+a.spec.index(tag, blind.offset, blind.end)
        duplicate = raw[:pos]+ref(a.words, 'Bore_Through')+raw[pos+len(tag):]
        with self.assertRaises(ValueError):
            t.select(duplicate, access)
        values = [next(f for f in a.state.fields[i] if f.name == 'Diameter') for i in (64, 101)]
        old, new = (a.spec_at+f.offset-5 for f in values)
        conflicting = raw[:new]+raw[old:old+4]+raw[new+4:]
        with self.assertRaisesRegex(ValueError, 'link identifier'):
            t.select(conflicting, access)

    def test_missing_driver_in_owner_roster(self):
        for case, owner in (('E01', 77), ('E02', 62), ('E03', 27), ('E18', 101)):
            raw, access = source(case)
            plan = t.select(raw, access)
            row = plan.part.rows[owner]
            start = plan.part.spec_at + row.link_end - 1 - len(row.data)
            tag = compact(plan.driver)
            pos = start+row.data.index(tag)
            bad = raw[:pos]+compact(plan.driver+1)+raw[pos+len(tag):]
            with self.subTest(case=case), self.assertRaisesRegex(ValueError, 'owner roster'):
                t.select(bad, access)

    def test_swapped_equal_radius_profiles(self):
        raw, access = source('E31')
        t0 = t.select(raw, access)
        self.assertEqual(t0.driver, 118)
        a = t0.part
        left, right = 110, 137
        changed = bytearray(raw)
        for i, j in ((left, right), (right, left)):
            row = a.rows[i]
            offset = a.spec_at + row.link_end - 1 - len(row.data)
            changed[offset:offset+len(row.data)] = a.rows[j].data
            f, g = (next(x for x in a.state.fields[k] if x.name == 'ProfileList') for k in (i, j))
            pos = a.spec_at+f.offset-6
            changed[pos:pos+5] = a.spec[g.offset-6:g.offset-1]
        with self.assertRaisesRegex(ValueError, 'history sketch input'):
            t.select(bytes(changed), access)

    def test_number_only_and_pending_are_distinct(self):
        raw, p, value, extra = radius_control()
        self.assertEqual([i for i, (a, b) in enumerate(zip(raw, value)) if a != b], [15753])
        self.assertEqual([i for i, (a, b) in enumerate(zip(value, extra)) if a != b], [15771])
        pending = p.trial(raw, pending=True)
        with self.assertRaises(ValueError):
            p.verify(pending)
        # A nearby stale bit, a changed display byte or a different clock all fail.
        clock = p.part.spec_at+p.part.header(p.driver).clock_at+1
        for data in (extra, value, toggle(pending, clock), toggle(pending, p.offset),
                     toggle(pending, t.read_regions(raw)[36].offset), toggle(pending, -8)):
            with self.assertRaises(ValueError):
                p.verify(data, pending=True)
        with self.assertRaises(ValueError):
            p.verify(extra)

    def test_refusals(self):
        raw, access = source('E01')
        for change in (dict(from_mm=18), dict(to_mm=float('nan')), dict(to_mm=-1),
                       dict(feature='unknown'), dict(kind='axis_distance')):
            with self.assertRaises(ValueError):
                t.select(raw, dict(access, **change))
        with self.assertRaisesRegex(ValueError, 'pending source'):
            t.select(t.select(raw, access).trial(raw, pending=True), access)
        with self.assertRaisesRegex(ValueError, 'single base Pad'):
            t.select(*source('E29'))

    def test_comparison_does_not_consult_target_for_selection(self):
        raw, access = source('E03')
        with self.assertRaises(ValueError):
            t.compare_save(raw, dict(access, feature='unknown'), lambda: self.fail('read target'))
        plan = t.select(raw, access)
        marked = plan.trial(raw, pending=True)
        self.assertEqual(t.compare_save(raw, access, lambda: marked), 'matches_except_identifier_and_second')
        self.assertEqual(t.compare_save(raw, access, lambda: plan.trial(raw)), 'product_not_pending')
        extra = toggle(marked, plan.part.spec_at+flag_at(plan.part.rows[25]), STALE)
        self.assertEqual(t.compare_save(raw, access, lambda: extra), 'other_bytes_differ')
        with self.assertRaisesRegex(ValueError, 'wrong saved target'):
            t.compare_save(raw, access, lambda: raw)


@skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
class Reader(TestCase):
    def test_chunk_is_not_a_byte_allowlist(self):
        from catpart.diff.version_diff import diff_versions
        raw, _, value, extra = radius_control()
        left, right = [diff_versions(raw, data).to_dict() for data in (value, extra)]
        self.assertNotEqual(left.pop('inputs'), right.pop('inputs'))
        self.assertEqual(left, right)
        region, = left['unexplained_bytes']['regions']
        self.assertEqual((region['offset_a'], region['length']), (15744, 64))
        self.assertFalse(left['parameters']['changed'])

    def test_roundtrip_and_static_mesh(self):
        from catpart.geometry.export import export_mesh_with_faces
        from catpart.rewrite import rewrite_file
        with TemporaryDirectory() as folder:
            for key in ('E01', 'E02', 'E03', 'E18'):
                raw, access = source(key)
                plan = t.select(raw, access)
                for data in (raw, plan.trial(raw), plan.trial(raw, pending=True)):
                    path, output = (Path(folder)/n for n in ('before.CATPart', 'after.CATPart'))
                    path.write_bytes(data)
                    rewrite_file(path, output)
                    self.assertEqual(output.read_bytes(), data)
                    self.assertEqual(export_mesh_with_faces(data)[1:3], export_mesh_with_faces(raw)[1:3])


@skipUnless(os.getenv('CATRE_RETURN2'), 'optional authorized Session 2 return')
class Local(TestCase):
    def test_binary_round_trip(self):
        result = t.returns(Path(os.environ['CATRE_RETURN2']))
        self.assertEqual(result['transport_verified'], 6)
        self.assertEqual(result['pending_checked'], 5)

    def test_pending_targets(self):
        results = t.harvest(Path(os.environ['CATRE_RETURN2']))
        self.assertEqual(set(results), set(t.HARVEST))
        self.assertEqual(results['twin_pad'], 'matches_except_identifier_and_second')
