"""H-165. Check the actual H-156 writer and the independent rejection cases."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from catre.check_document import read_regions
from catre.graph import tables, uint
from tools import audit165, clocks165, crosscheck150, editor156, pending149
from tools.crosscheck165 import Source, main, targets
from tools.k24 import assemble
from tools.session2 import PAIRS, SHIPPED, BUNDLE

PLATE = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()


def described_plate(size=46):
    """Add a synthetic product class descriptor, reserving spec maximum + 2."""
    regions = read_regions(PLATE)
    p = pending149.Part(PLATE)
    product = bytearray(regions[12].payload)
    (_, stop, _), = tables(product)
    objects = product.index(b'|\x04')
    obj = p.product_flag_at-14
    head = obj+7
    end = head+uint(product, head+2)
    product[head+6] = 8
    reserved = max(p.ids.values())+2
    slot = product.index(pack('<BI', 128, p.product_ident), head, end)
    pack_into('<I', product, slot+1, reserved)
    extra = bytes.fromhex('02 82 3a e5 2e000000') + bytes(size)
    product[end-2:end-1] = extra
    delta = len(extra)-1
    for pos in (objects+2, obj+2, head+2):
        pack_into('<I', product, pos, uint(product, pos)+delta)
    # The OSMX prefix gives the dictionary position.
    pack_into('<I', product, len(pending149.k24.HEADER), stop+delta)
    return assemble(regions, {12: bytes(product)}), reserved


class Product(TestCase):
    def test_reserved_product_cannot_be_a_new_parameter(self):
        raw, reserved = described_plate()
        part = pending149.Part(raw)
        self.assertEqual(part.product_ident, reserved)
        driver, = part.find('LENGTH', 'Radius', 15)
        made = editor156.edit(raw, driver, 18)
        self.assertEqual(pending149.Part(made).ids[driver], reserved+1)
        self.assertTrue(editor156.verify(raw, made, driver, 18)['ok'])
        source = Source(raw)
        source.check(made, driver, 18)
        # Recreate the old allocator's choice without changing the markers.
        wrong = bytearray(made)
        pack_into('<I', wrong, part.spec_at+part.header(driver).ident_at+1, reserved)
        self.assertFalse(editor156.verify(raw, bytes(wrong), driver, 18)['ok'])
        with self.assertRaisesRegex(ValueError, 'identifier reused'):
            source.check(bytes(wrong), driver, 18)

    def test_unknown_product_header_prevents_edit_instead_of_guessing(self):
        for size in (45, 47):
            raw, _ = described_plate(size)
            driver, = pending149.Part(raw).find('LENGTH', 'Radius', 15)
            self.assertFalse(any(p['editable'] for p in editor156.parameters(raw)))
            with self.assertRaisesRegex(pending149.Refused, 'product_identifier'):
                editor156.edit(raw, driver, 18)
            with self.assertRaises(ValueError):
                Source(raw)

    def test_five_byte_identifier_cannot_wrap_to_a_sentinel(self):
        part = pending149.Part(PLATE)
        part.product_ident = 0xfffffffe
        with self.assertRaises(pending149.Refused):
            pending149.fresh_identifier(part, 5)


class Controls(TestCase):
    def test_a6_and_a7_do_not_isolate_the_id_or_clock(self):
        with ZipFile(SHIPPED/BUNDLE) as inputs:
            a, b = [crosscheck150.Source(inputs.read(key)) for key in
                    ('A6_pending.CATPart', 'A7_number_only.CATPart')]
        driver, = [i for i, row in a.rows.items() if (row.kind, row.role) == ('LENGTH', 'Radius')]
        first, second = (clocks165.pair(part, driver) for part in (a, b))
        self.assertNotEqual(first[0], second[0])
        self.assertEqual(first[1], second[1]+1)
        self.assertEqual(a.node(driver).value, b.node(driver).value)

    def test_delivery_cli_needs_both_bytes_and_the_original_request(self):
        driver, = pending149.Part(PLATE).find('LENGTH', 'Radius', 15)
        with TemporaryDirectory() as d:
            original, candidate = Path(d)/'before', Path(d)/'after'
            original.write_bytes(PLATE)
            candidate.write_bytes(editor156.edit(PLATE, driver, 18))
            for value, code in [('18', 0), ('17', 1)]:
                out = StringIO()
                with redirect_stdout(out):
                    self.assertEqual(main([str(original), str(candidate), str(driver), value]), code)
                self.assertNotIn(d, out.getvalue())
                result = json.loads(out.getvalue())
                self.assertEqual(result['confirmed'], code == 0)
                self.assertFalse(result['catia_tested'])

    def test_actual_edits_against_all_generated_requests(self):
        with ZipFile(SHIPPED/BUNDLE) as z:
            for case, pair in PAIRS.items():
                with self.subTest(case=case):
                    raw = z.read(pair['original']['file'])
                    old = crosscheck150.Source(raw)
                    driver = old.generated(pair['access'])
                    value = pair['access']['to_mm']
                    made = editor156.edit(raw, driver, value)
                    source = Source(raw)
                    source.check(made, driver, value)
                    spec = made[source.base:source.base+len(source.spec)]
                    product = made[raw.index(old.product):raw.index(old.product)+len(old.product)]
                    report = crosscheck150.check_streams(raw, case, spec, product)
                    self.assertTrue(report.pop('product_matches'))
                    self.assertFalse(any(report.values()), report)

    def test_same_count_wrong_head_dimension_and_misplaced_flag(self):
        with ZipFile(SHIPPED/BUNDLE) as z:
            raw = z.read(PAIRS['E11']['original']['file'])
        a, b = [crosscheck150.Source(raw).generated(PAIRS[k]['access']) for k in ('E11', 'E12')]
        source = Source(raw)
        diameter, depth = source.predict(a), source.predict(b)
        self.assertEqual(diameter.flags, depth.flags)
        self.assertEqual(len(diameter.markers), len(depth.markers))
        self.assertEqual(diameter.markers ^ depth.markers, {10780, 10792})
        value = PAIRS['E11']['access']['to_mm']
        made = editor156.edit(raw, a, value)
        for offsets, bit in ((diameter.markers ^ depth.markers, 16),
                             ((next(iter(diameter.flags)), source.flags[a]), 4)):
            wrong = bytearray(made)
            for pos in offsets:
                wrong[source.base+pos] ^= bit
            with self.assertRaises(ValueError):
                source.check(bytes(wrong), a, value)

    def test_whole_file_without_writer_location_or_plan_helpers(self):
        radius, = pending149.Part(PLATE).find('LENGTH', 'Radius', 15)
        made = editor156.edit(PLATE, radius, 18)
        with patch('tools.pending149.plan', side_effect=AssertionError), \
             patch('catre.synchro.fields', side_effect=AssertionError), \
             patch('catre.synchro.flag_at', side_effect=AssertionError), \
             patch('tools.editor156.verify', side_effect=AssertionError):
            source = Source(PLATE)
            result = source.check(made, radius, 18)
            self.assertEqual((result['flags'], result['markers']), (9, 14))
            for pos, bit in ((source.product, 4), (0, 1), (PLATE.index(read_regions(PLATE)[20].payload), 1)):
                wrong = bytearray(made)
                wrong[pos] ^= bit
                with self.assertRaisesRegex(ValueError, 'unexpected byte'):
                    source.check(bytes(wrong), radius, 18)

    def test_omitting_unrelated_fallback_is_distinct_from_losing_a_subscriber(self):
        source = Source.__new__(Source)
        source.flags = {2: 20, 3: 30}
        source.users = {1: [(2, 11)], 2: [(3, 12)], 9: [(2, 13)]}
        source.outputs = {}
        self.assertEqual(source.predict(1), source.predict(1, omit={13}))
        self.assertNotEqual(source.predict(1), source.predict(1, omit={12}))
        self.assertEqual(source.predict(1, omit={11}).flags, set())
        self.assertIsNone(targets((2, 'missing'), {2: {}}))
        with self.assertRaises(ValueError):
            targets((2, 'x'), {2: {'x': (2, 'x')}})

    def test_subset_gap_or_digest_change_cannot_pass(self):
        digest = sha256(PLATE).hexdigest()
        cohort = dict(sha256_of_the_originals_with_a_verified_edit=[digest],
                      edits_verified=3, parts_with_a_verified_edit=1,
                      by_release={'R21': {'verified_parts': 1}})
        with TemporaryDirectory() as d:
            folder = Path(d)
            source = folder/(digest+'.CATPart')
            self.assertEqual(audit165.survey(folder, cohort)['totals']['missing'], 1)
            source.write_bytes(PLATE[:-1])
            self.assertEqual(audit165.survey(folder, cohort)['totals']['invalid'], 1)
            source.write_bytes(PLATE)
            self.assertTrue(audit165.survey(folder, cohort)['matches_cohort'])
            cohort['edits_verified'] = 4
            self.assertFalse(audit165.survey(folder, cohort)['matches_cohort'])
