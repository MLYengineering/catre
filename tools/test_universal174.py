"""H-174. Cross-check the public Python calls, not just generated scalar slots."""
from importlib.util import find_spec
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre import editor, sdk, universal
from tools import graft172, pending149, verify_graph174
from tools.crosscheck165 import Source

ROOT = Path(__file__).resolve().parents[1]
PLATE = (ROOT / universal.TEMPLATES['K5.13']).read_bytes()
HOST = (ROOT / universal.TEMPLATES['K14']).read_bytes()


class Delivery(TestCase):
    def test_driver_cache_needs_all_dimensions_and_a_unique_name(self):
        part = universal.open(PLATE)
        name = 'Part1\\PartBody\\Pocket_Circle\\FirstLimit\\Depth'
        with patch.dict(universal._DRIVERS, {part.family: {'pocket.depth': (name, 1)}}):
            # A partial map used to hide a valid dimension on the next part.
            self.assertEqual({p.key for p in part.parameters if p.key}, set(part._dimensions))
            listed = part._listed(part.raw)
            listed[999] = dict(listed[64])
            with patch.object(editor, 'edit', side_effect=ValueError('no independent binding')):
                self.assertEqual(part._drivers(listed), {})

    @skipUnless(find_spec('catre.generator'), 'requires the M5 positioned-hole generator')
    def test_same_family_changes_layout_then_swaps_two_holes(self):
        from catre import generator
        single = (generator.pad(180, 110, 20).rectangular_pocket(52, 32, 6)
                  .blind_hole(-56, 24, 8, 9, number=1))
        pair = single.blind_hole(-35, 24, 8, 13, number=2)
        one, two = universal.built(single), universal.built(pair)
        self.assertEqual((one.family, two.family), ('M5.8', 'M5.8'))
        with patch.dict(universal._DRIVERS, clear=True):
            self.assertEqual(one['hole.diameter'], 8)
            self.assertEqual({p.key for p in two.parameters if p.key}, set(two._dimensions))
            for key, value in [('hole1.offset_x', 35), ('hole2.offset_x', 56)]:
                with self.assertRaises(ValueError):
                    editor.edit(two.raw, key, value)
                two[key] = value
            raw, report = two.to_bytes()
        self.assertEqual([c['route'] for c in report['changes']], ['regenerate']*2)
        design, _ = generator.inspect(raw)
        self.assertEqual(design.geometry()['hole'], (-35, 24, 8, 9))
        self.assertEqual(design.geometry()['second'], (-56, 24, 8, 13))

    def test_literal_diameter_key_and_parameter_have_different_units(self):
        for family in ('K19', 'K20'):
            with self.subTest(family=family):
                part = universal.open(ROOT / universal.TEMPLATES[family])
                key = 'pocket.diameter'
                radius = part.find(key)
                self.assertEqual((part[key], part[radius.name], part[radius.id]), (30, 15, 15))
                self.assertEqual(radius.plain()['dimension_value'], 30)
                with self.assertRaisesRegex(universal.Refused, 'already'):
                    part.set(key, 30)
                made, report = part.set(key, 20).to_bytes()
                self.assertEqual(editor.inspect(made)['editable_mm'][key], 20)
                c, = report['changes']
                self.assertEqual((c['requested_by'], c['requested_value'], c['new']), (key, 20, 10))
                self.assertEqual(universal.open(made)[radius.id], 10)
                marked, _ = universal.open(part.raw).set(key, 20, route='pending').to_bytes()
                self.assertEqual(pending149.Part(marked).value(radius.serial), 10)

    def test_documented_save_of_new_part(self):
        part = universal.new('K5.13', pocket_radius=12, pocket_depth=8)
        with TemporaryDirectory() as folder:
            out = Path(folder)/'fresh.CATPart'
            report = part.save(out)
            self.assertEqual(report['dimensions_mm'], {'pocket.radius': 12, 'pocket.depth': 8})
            self.assertEqual(out.read_bytes(), part.raw)
            self.assertFalse(report['catia_tested'])
            with self.assertRaises(universal.Refused):
                part.save(out)
            with self.assertRaisesRegex(universal.Refused, 'nothing was changed'):
                universal.open(out).to_bytes()

    def test_final_dimensions_fit_in_either_order(self):
        changes = [('pocket.depth', 17), ('pad.height', 19)]
        for order in (changes, reversed(changes)):
            part = universal.open(ROOT / universal.TEMPLATES['K5.7'])
            for k, v in order:
                part[k] = v
            self.assertEqual(editor.inspect(part.to_bytes()[0])['editable_mm'], dict(changes))

    def test_decoy_tag_inside_length(self):
        raw = PLATE[:10574]+b'\xe6'+PLATE[10575:]
        part = universal.open(raw)
        self.assertEqual(part[29], 16.000000000209184)
        written, report = part.set(29, 20).to_bytes()
        self.assertEqual(unpack_from('<d', written, 10573)[0], 20)
        self.assertEqual(written[10581:10583], b'\x81\x49')
        self.assertTrue(report['checks']['confirmed_byte_for_byte_by_the_second_reader'])

    def test_unsupported_source_and_disagreement_both_block_save(self):
        part = universal.open(PLATE).set(29, 20)
        with TemporaryDirectory() as folder:
            out = Path(folder)/'blocked.CATPart'
            for method, reason in [('__init__', 'unavailable'), ('check', 'rejected')]:
                with patch.object(Source, method, side_effect=ValueError('control')):
                    with self.assertRaisesRegex(universal.Refused, 'second reader '+reason):
                        part.save(out)
                    self.assertFalse(out.exists())

    def test_joint_prediction_is_not_a_count(self):
        edits = {29: 20, 64: 12}
        part = universal.open(PLATE).set(29, 20).set(64, 12, route='pending')
        raw, report = part.to_bytes()
        self.assertTrue(report['checks']['confirmed_byte_for_byte_by_the_second_reader'])
        source = Source(PLATE)
        accepted = source.check_many(raw, edits)
        bad = bytearray(raw)
        bad[source.base+min(accepted.markers)] |= 16
        with self.assertRaisesRegex(ValueError, 'missing change'):
            source.check_many(bad, edits)
        # Reusing a second driver's new ID could pass per-driver freshness in isolation.
        bad = bytearray(raw)
        parsed = pending149.Part(raw)
        a, b = [parsed.spec_at+parsed.header(i).ident_at for i in edits]
        bad[b:b+5] = raw[a:a+5]
        with self.assertRaisesRegex(ValueError, 'identifier reused'):
            source.check_many(bad, edits)

    def test_explicit_follow_is_labeled_and_never_implicit_in_a_batch(self):
        part = universal.open(PLATE).set(29, 20, follow=True)
        _, report = part.to_bytes()
        self.assertTrue(report['changes'][0]['follow'])
        self.assertIsNone(report['checks']['confirmed_byte_for_byte_by_the_second_reader'])
        self.assertTrue(report['checks']['scalar_records_checked_by_the_second_reader'])
        with self.assertRaisesRegex(universal.Refused, 'one propagation mode'):
            part.set(64, 12, route='pending').to_bytes()


class Transplant(TestCase):
    def test_roster_is_separate_from_row_coverage(self):
        def disagreements(raw):
            return verify_graph174.check(raw, sdk.decode(raw))['owners_disagreed']

        self.assertEqual(disagreements(PLATE), 0)
        for pos, serial in ((17694, 53), (17895, 60)):
            self.assertEqual(PLATE[pos], 0x84)
            bad = PLATE[:pos]+b'\x83'+PLATE[pos+1:]
            self.assertEqual(sdk.decode(bad).node(serial).owner, 2)
            self.assertEqual(disagreements(bad), 1)
            with self.assertRaises(graft172.Refused):
                graft172.transplant(HOST, bad, 'Pocket_Circle')

    def test_pending_copy_is_not_reported_as_regenerated(self):
        part = universal.add(HOST, PLATE, 'Pocket_Circle')
        raw, report = part.to_bytes()
        self.assertIn('pending', report['state'])
        self.assertFalse(report['catia_tested'])
        graph = sdk.decode(raw)
        self.assertEqual((len(graph.nodes), graph.node(95).owner, graph.node(88).owner), (114, 3, 3))
        self.assertIn(95, next(r.targets for r in graph.references if r.source == 3 and r.field == '_FtrList'))
        self.assertEqual(verify_graph174.check(raw, graph)['owners_disagreed'], 0)
