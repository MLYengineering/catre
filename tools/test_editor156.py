"""H-156: the universal editor. The survey of public parts is recorded. It is repeated in part where the
parts are present: set CATRE_PUBLIC98 to the folder that tools.profile98 fetch filled."""
from collections import Counter
import json
import os
from pathlib import Path
from unittest import SkipTest, TestCase, main
import zipfile

from tools import editor156, pending149, profile98

ROOT = Path(__file__).resolve().parents[1]
PLATE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()


def with_stream(raw, kind, change):
    """A copy of a part with one byte of one stream changed."""
    payload = next(e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == kind)
    at = raw.find(payload)
    out = bytearray(raw)
    change(out, at)
    return bytes(out)


class EditorTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = editor156.parameters(PLATE)
        cls.radius, = [p for p in cls.items if p['role'] == 'Radius']
        cls.made = editor156.edit(PLATE, cls.radius['serial'], 18.0)

    def test_the_parameters_of_the_plate(self):
        able = [(p['role'], p['value'], tuple(p['used_by'])) for p in self.items if p['editable']]
        self.assertEqual(able, [('Length', 16.0, ('Limit', 'Length')), ('Depth', 10.0, ('Limit', 'Length')),
                                ('Radius', 15.0, ('ConstraintDYS', 'values'))])
        short = [p for p in self.items if p['compact']]
        self.assertEqual([p['value'] for p in short], [0, 1, 0, 0, 1, 0])
        self.assertTrue(all(not p['editable'] and 'fixed-width' in p['reason'] for p in short))
        # What depends on the radius: its constraint, the sketch and its solver, the pocket, body and part.
        kinds = dict(self.radius['depends'])
        for kind in ('ConstraintDYS', 'PRTSketch', 'SolveManager', 'Pocket', 'MechanicalPart'):
            self.assertIn(kind, kinds)

    def test_the_edit_is_the_part_catia_took(self):
        from tools import pending131
        self.assertEqual(self.made, pending131.build())

    def test_every_check_passes_and_each_can_fail(self):
        serial = self.radius['serial']
        found = editor156.verify(PLATE, self.made, serial, 18.0)
        self.assertTrue(found['ok'])
        self.assertTrue(all(v is True for v in found['checks'].values()), found['checks'])
        self.assertEqual((found['markers'], found['flags']), (14, 9))
        part = pending149.Part(PLATE)
        spec, product = part.spec_at, part.product_at

        def fails(made, value=18.0):
            got = editor156.verify(PLATE, made, serial, value)
            self.assertFalse(got['ok'])
            return {k for k, v in got['checks'].items() if v is False}

        # One byte more in the specification, at a place the plan does not name.
        extra = bytearray(self.made)
        extra[spec+100] ^= 1
        self.assertIn('every_changed_byte_is_named', fails(bytes(extra)))
        # One byte in the solid.
        self.assertIn('only_specification_and_product_differ',
                      fails(with_stream(self.made, 'CGMGeom', lambda out, at: out.__setitem__(at+50, out[at+50] ^ 1))))
        # Another number than asked for.
        self.assertIn('value_is_the_new_number', fails(self.made, 19.0))
        # The product node left as it was.
        calm = bytearray(self.made)
        calm[product+part.product_flag_at] = PLATE[product+part.product_flag_at]
        self.assertIn('product_node_is_stale_and_nothing_else', fails(bytes(calm)))
        # A marker with another bit changed.
        want = editor156.expected(part, serial)
        odd = bytearray(self.made)
        odd[spec+want['markers'][0]] ^= 0x20
        self.assertIn('every_marker_lost_only_its_synchronized_bit', fails(bytes(odd)))
        # The new identifier written one field too early, where an object with bit 8 in its flag byte keeps
        # another number. The general decoder then still sees the old identifier.
        shifted = bytearray(self.made)
        at = spec+want['identifier'][0]
        shifted[at:at+5] = PLATE[at:at+5]
        self.assertIn('identifier_agrees_with_the_general_decoder', fails(bytes(shifted)))
        # The new identifier is the one of the product node. A counterexample that H-158 found against the
        # first verifier, which compared with the objects of the specification only.
        self.assertEqual(want['identifier'][1]-want['identifier'][0], 5)
        clash = bytearray(self.made)
        at = spec+want['identifier'][0]
        clash[at:at+5] = b'\x80'+part.product_ident.to_bytes(4, 'little')
        self.assertIn('identifier_is_new_in_the_part', fails(bytes(clash)))
        # A flag on the way left clear: the object keeps an input that is no longer synchronized.
        short = bytearray(self.made)
        short[spec+want['flags'][0]] &= ~0x04
        self.assertIn('every_object_with_an_open_input_is_stale', fails(bytes(short)))
        # The part itself is no edit of itself.
        self.assertFalse(editor156.verify(PLATE, PLATE, serial, 18.0)['ok'])

    def test_field_heads_of_an_older_release(self):
        # R19 writes 12 and 52 where R21 writes 14 and 54. With every such head of the plate turned into
        # the older form, the same parameters are found and the edit verifies.
        part = pending149.Part(PLATE)
        raw = bytearray(PLATE)
        for row in part.rows.values():
            at = part.spec_at+row.link+6
            if raw[at] in (0x14, 0x54):
                raw[at] -= 2
        raw = bytes(raw)
        items = editor156.parameters(raw)
        self.assertEqual([p['serial'] for p in items if p['editable']], [p['serial'] for p in self.items if p['editable']])
        found = editor156.try_part(raw)
        self.assertEqual((found['verified'], len(found['edits'])), (3, 3))

    def test_a_part_without_a_readable_product_node_is_listed_and_not_edited(self):
        product = pending149.Part(PLATE).product
        mark = pending149.OBJECTS.search(product).start()
        broken = with_stream(PLATE, 'CATProdCont', lambda out, at: out.__setitem__(at+mark+1, 3))
        items = editor156.parameters(broken)
        self.assertEqual({p['reason'] for p in items if p['set']}, {'product node not read'})
        with self.assertRaises(pending149.Refused):
            editor156.edit(broken, self.radius['serial'], 18.0)

    def test_a_pending_part_is_not_edited_again(self):
        self.assertEqual({p['reason'] for p in editor156.parameters(self.made) if p['set']}, {'part is already pending'})
        self.assertFalse(editor156.try_part(self.made)['edits'])


class NameTests(TestCase):
    """Our names against the lists that CATIA V5R21 wrote in the second native session."""
    @classmethod
    def setUpClass(cls):
        from tools import session2
        cls.report = session2.parse_report((ROOT/'state/native/2026-12-29-r21sp0-session2/session2_report.txt')
                                           .read_text(encoding='ascii', errors='replace'))
        cls.pairs = session2.PAIRS
        cls.archive = zipfile.ZipFile(ROOT/'examples/session2/catre_session2.zip')

    @classmethod
    def tearDownClass(cls):
        cls.archive.close()

    def test_the_plate(self):
        named = {p['name']: p for p in editor156.parameters(PLATE)}
        self.assertEqual(named['Part1\\PartBody\\Pad_Block\\FirstLimit\\Length']['value'], 16.0)
        self.assertEqual(named['Part1\\PartBody\\Pocket_Circle\\FirstLimit\\Depth']['value'], 10.0)
        # In a generated part the sketch hangs under the body. CATIA listed it the same way for E01.
        radius = 'Part1\\PartBody\\Sketch_Circle\\Radius.5\\Radius'
        self.assertIn(radius, editor156.listed_by_catia(self.report, 'n_e01.opened'))
        self.assertEqual(named[radius]['value'], 15.0)
        # By name and by number is the same edit.
        self.assertEqual(editor156.edit(PLATE, radius, 18.0), editor156.edit(PLATE, named[radius]['serial'], 18.0))
        for wrong in ('Part1\\PartBody\\Pad_Block\\FirstLimit', 'Radius'):
            with self.assertRaises(pending149.Refused):
                editor156.edit(PLATE, wrong, 18.0)

    def test_the_originals_as_catia_listed_them(self):
        total, exact, other = Counter(), [], 0
        compact = Counter()
        for name, pair in self.pairs.items():
            wanted = editor156.listed_by_catia(self.report, f'n_{name.lower()}.opened')
            self.assertTrue(wanted, name)
            raw = self.archive.read(pair['original']['file'])
            found = editor156.compare_names(raw, wanted)
            part = editor156.Part(raw)
            names = editor156.names(part)
            counts = Counter(names.values())
            self.assertFalse(any(counts[n] > 1 for n in wanted))
            compact.update(wanted[n] for i, n in names.items() if n in wanted and part.unset(i))
            total['catia'] += found['catia']
            total['same'] += found['same_name']
            total['values'] += found['same_value']
            total['compact'] += found.get('compact_values', 0)
            other += found.get('other_value', 0)
            if found['same_name'] == found['catia']:
                exact.append(name)
        self.assertEqual((total['catia'], total['same'], other), (469, 456, 0))
        self.assertEqual((total['values'], total['compact']), (456, 203))
        self.assertEqual(compact, {0.: 118, 1.: 85})
        # The misses are numbers of sketch constraints in three layouts with several of them.
        self.assertEqual([n for n in self.pairs if n not in exact], ['E19', 'E20', 'E21', 'E22', 'E31', 'E32'])

    def test_the_record(self):
        record = json.loads((ROOT/'state/h161.json').read_text(encoding='ascii'))
        native = record['native_parts']['total']
        self.assertEqual((native['catia'], native['same_name'], native['other_value']), (230, 230, 0))
        self.assertEqual(native['same_value']+native['unset_where_catia_shows_a_default'], 230)
        hidden = {k: v['ours_only'] for k, v in record['native_parts']['cases'].items() if v['ours_only']}
        self.assertEqual(sorted(hidden), ['chamfer', 'hole_through', 'shell'])


class MarksTests(TestCase):
    def test_both_properties_on_the_plate_calm_and_pending(self):
        from tools import marks160
        radius, = [p for p in editor156.parameters(PLATE) if p['role'] == 'Radius']
        made = editor156.edit(PLATE, radius['serial'], 18.0)
        calm, pending = marks160.marks(pending149.Part(PLATE)), marks160.marks(pending149.Part(made))
        self.assertEqual((calm['pending'], calm['root_agrees']), (False, True))
        self.assertEqual((pending['pending'], pending['root_agrees']), (True, True))
        for found in (calm, pending):
            self.assertEqual(found['objects_with_an_open_input'], found['of_them_stale'])
        # The edit adds the objects on the way to those that already had an open input.
        self.assertEqual(pending['objects_with_an_open_input']-calm['objects_with_an_open_input'], 9)

    def test_the_record(self):
        from tools import marks160
        record = json.loads(marks160.RECORD.read_text(encoding='ascii'))
        public, native = record['public']['all'], record['native']['all']
        self.assertEqual((public['parts_with_product_node'], public['root_agrees'], public['pending']), (673, 673, 11))
        self.assertEqual((public['objects_with_an_open_input'], public['of_them_stale']), (10357, 10355))
        self.assertEqual((native['parts_with_product_node'], native['root_agrees']), (682, 682))
        self.assertEqual(native['objects_with_an_open_input'], native['of_them_stale'])
        self.assertEqual(sorted(record['public']['by_release']),
                         ['R19', 'R20', 'R21', 'R23', 'R24', 'R25', 'R26', 'R28', 'R32'])


class RecordTests(TestCase):
    def test_the_milestone(self):
        record = json.loads(editor156.RECORD.read_text(encoding='ascii'))
        survey = record['survey']
        self.assertTrue(record['milestone']['reached'])
        self.assertEqual((survey['distinct_parts'], survey['read'], survey['parts_with_a_verified_edit']), (1246, 903, 372))
        # H-169: 72 edits leave a reference at a changed object and are no longer accepted.
        self.assertEqual((survey['edits_tried'], survey['edits_verified']), (1067, 995))
        self.assertEqual(survey['failed_checks'], {'no_reference_is_left_at_a_changed_object_by_identifier': 72})
        self.assertEqual(survey['refused'], {})
        # Edits that needed a reference resolved by its identifier are counted apart.
        self.assertEqual(survey['of_them_only_with_a_target_found_by_identifier'], 27)
        self.assertEqual(record['correction']['counts_before']['parts'], 353)
        digests = survey['sha256_of_the_originals_with_a_verified_edit']
        self.assertEqual((len(digests), len(set(digests))), (372, 372))
        # Five releases with at least one part, and most parts are not R21.
        by = {k: v.get('verified_parts', 0) for k, v in survey['by_release'].items()}
        self.assertEqual(by, {'R19': 213, 'R20': 65, 'R21': 62, 'R23': 7, 'R24': 20, 'R25': 1, 'R26': 2, 'R28': 1, 'R32': 1})
        self.assertIs(record['catia_tested'], False)


class LocalTests(TestCase):
    def test_native_parts_have_catias_names(self):
        folder = os.environ.get('CATRE_RETURN2')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_RETURN2 is not set')
        from tools import harvest130, session2
        report = session2.parse_report((ROOT/'state/native/2026-12-29-r21sp0-session2/session2_report.txt')
                                       .read_text(encoding='ascii', errors='replace'))
        for specimen in harvest130.SPECIMENS:
            key = 'h_'+specimen.key
            found = editor156.compare_names((Path(folder)/session2.saved(key, 'built')).read_bytes(),
                                            editor156.listed_by_catia(report, key+'.built'))
            self.assertEqual((found['same_name'], found.get('other_value', 0)), (found['catia'], 0), specimen.key)

    def test_a_driven_parameter_is_named_and_not_edited(self):
        folder = os.environ.get('CATRE_RETURN2')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_RETURN2 is not set')
        # Parts that CATIA built in the second native session: a formula and a symmetric Pad.
        for name, driven, free in (('s2_h_formula__built.CATPart', 'driven by a relation: RelationExpFct', 'Height'),
                                   ('s2_h_pad_sym__built.CATPart', 'driven by a relation: RelationSymetric', 'Length')):
            items = editor156.parameters((Path(folder)/name).read_bytes())
            self.assertEqual([p['reason'] for p in items if p['set'] and not p['editable']], [driven], name)
            self.assertEqual([p['role'] for p in items if p['editable']], [free], name)

    def test_a_slice_of_the_public_parts(self):
        folder = os.environ.get('CATRE_PUBLIC98')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_PUBLIC98 is not set')
        found = editor156.survey(folder, 3, 60)
        self.assertGreaterEqual(found['parts_with_a_verified_edit'], 10)
        self.assertEqual(found['failed_checks'], {})
        recorded = set(json.loads(editor156.RECORD.read_text(encoding='ascii'))['survey']
                       ['sha256_of_the_originals_with_a_verified_edit'])
        self.assertLessEqual(set(found['sha256_of_the_originals_with_a_verified_edit']), recorded)


if __name__ == '__main__':
    main()
