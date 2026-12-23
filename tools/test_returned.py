"""Returned-folder controls use synthetic bytes and text only. No CATIA session."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from catre.check_document import read_regions
from tools import accept106 as a, diff_k59, identity117, returned, twin96 as t
from tools.test_accept106 import report_text as acceptance
from tools.test_twin96 import report_text as twin

PLATE = (a.NATIVE/returned.REFERENCE).read_bytes()


class FolderTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def put(self, name, data):
        (self.folder/name).write_bytes(data if isinstance(data, bytes) else data.encode())

    def test_partial_reports_survive_independently(self):
        self.put(a.REPORT, acceptance(stop='edit_update', error_text='Prüfung', reason='private'))
        self.put(a.RESTART, 'bad')
        self.put(t.REPORT, twin(resave__circle_radius=20))
        found = returned.check(self.folder)
        self.assertFalse(found['native_edit_verified'])
        self.assertEqual(found['offline'], {})
        reports = found['reports']
        self.assertEqual(reports['restart']['status'], 'invalid')
        self.assertEqual(reports['first']['first_failed_step'], 'edit_update')
        self.assertEqual(reports['first']['last_mark'], 'edit_update')
        self.assertEqual(reports['first']['status'], 'incomplete')
        self.assertEqual(reports['twin']['disagreements'], t.check(self.folder)['disagreements'])
        self.assertNotEqual(reports['twin']['disagreements'], [])

    def test_passing_reports_cannot_turn_a_renamed_plate_into_a_save(self):
        self.put(a.REPORT, acceptance(file__bytes=len(PLATE)))
        self.put(a.RESTART, acceptance('restart'))
        self.put(returned.REFERENCE, PLATE)
        self.put(a.EDITED, PLATE)
        result = returned.check(self.folder)
        self.assertTrue(result['reports']['first']['passed'])
        self.assertEqual(result['reports']['restart']['measured'], a.check(self.folder)['fresh_session']['measured'])
        self.assertEqual(result['originals'], [dict(example=returned.REFERENCE, name_matches=True,
                                                    reported_size_matches=True)])
        self.assertFalse(result['native_edit_verified'])
        self.assertIn(a.FRESH, result['missing_files'])
        edited = result['offline'][a.EDITED]
        self.assertEqual(edited['status'], 'unchanged_example')
        self.assertFalse(edited['checks']['sketch']['matches_target'])
        self.assertFalse(edited['checks']['contours']['result_matches_target'])
        self.assertTrue(edited['checks']['contours']['spec_equals_result'])

    def test_unknown_donor_of_correct_size_and_incomplete_measurement(self):
        self.put(a.REPORT, acceptance(file__bytes=len(PLATE), edited__cog='unmeasurable'))
        self.put(returned.REFERENCE, b'x'*len(PLATE))
        found = returned.check(self.folder)
        self.assertIsNone(found['originals'][0]['example'])
        self.assertIsNone(found['reports']['first']['measured']['edited'])
        self.assertEqual(found['reports']['restart']['status'], 'missing')

    def test_wrong_phase_design_and_missing_scale(self):
        self.put(a.REPORT, acceptance('restart'))
        self.put(a.RESTART, acceptance('restart', design='140 80'))
        self.put(t.REPORT, twin(first__dimension_scale=None))
        reports = returned.check(self.folder)['reports']
        self.assertEqual(reports['first']['status'], 'wrong_phase')
        self.assertEqual(reports['restart']['status'], 'wrong_design')
        self.assertFalse(reports['twin']['dimension_scale_known'])

    def test_read_only_cli_separate_runs_and_no_private_strings(self):
        other = self.folder/'private'
        other.mkdir()
        (other/a.RESTART).write_text(acceptance('restart'))
        self.put(a.REPORT, acceptance(tree__pad='private', error_text='private', host='private',
                                      mark__private='private', stage='private'))
        self.put('private.CATPart', PLATE)
        before = (self.folder/a.REPORT).read_bytes()
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(returned.main([str(self.folder), str(other)]), 0)
        first, second = json.loads(out.getvalue())
        self.assertEqual(first['reports']['first']['first_failed_step'], 'tree')
        self.assertEqual(second['reports']['first']['status'], 'missing')
        self.assertEqual(first['originals'], [])
        self.assertNotIn('private', out.getvalue())
        self.assertNotIn(str(self.folder), out.getvalue())
        self.assertEqual(before, (self.folder/a.REPORT).read_bytes())

    def test_missing_refused_and_malformed_are_distinct(self):
        self.assertEqual(returned.check(self.folder)['status'], 'empty')
        self.put(a.EDITED, b'V5_CFV2')
        self.put(t.REPORT, b'x'*65537)
        (self.folder/a.REPORT).symlink_to(self.folder/t.REPORT)
        with (self.folder/a.FRESH).open('wb') as stream:
            stream.truncate(a.LIMIT+1)
        self.put('twin_first.CATPart', b'V5_CFV2\x00badCB__END\0')
        found = returned.check(self.folder)
        self.assertEqual(found['reports']['twin']['status'], 'refused')
        self.assertEqual(found['reports']['first']['status'], 'refused')
        self.assertEqual(found['offline'][a.EDITED]['status'], 'invalid_container')
        self.assertEqual(found['offline'][a.FRESH]['status'], 'refused')
        bad = found['offline']['twin_first.CATPart']
        self.assertEqual(bad['checks']['sketch'], 'unsupported')
        self.assertEqual(bad['k24'], 'unsupported')


class ReaderTests(TestCase):
    def test_all_shipped_circle_controls(self):
        for number in (13, 12, 11, 9):
            with self.subTest(candidate=number):
                raw = (a.NATIVE/f'K5_{number}.CATPart').read_bytes()
                c = returned.inspect_part(raw, PLATE, 'first')
                for name in ('sketch', 'links_vs_K5_13', 'walls', 'planes', 'supports'):
                    self.assertTrue(c[name]['matches_target'], name)
                for role in ('block', 'circle'):
                    self.assertEqual(c['sketch_vs_K5_13'][role], dict(same_ordered_geometry=True, changed_dependencies=[]))
                self.assertEqual(c['links_vs_K5_13']['changed_fields'], dict(Pad=[], Pocket=[]))
                self.assertFalse(c['links_vs_K5_13']['incomplete'])
                self.assertEqual(c['profiles']['wire_edges'], [4, 2])
                self.assertEqual(c['five_ids_agree'], dict(Pad=True, Pocket=True))
                self.assertEqual(c['field_keys'], dict(matches=17, measured=17))
                self.assertEqual(c['contours'], dict(spec_equals_result=True, result_matches_target=True))
                self.assertEqual((c['id_conflicts_withheld'], c['edge_orders_rejected'],
                                  c['walls']['swaps_detected']), (60, 46, 1))

    def test_one_inconsistent_id_does_not_hide_the_other_operation(self):
        pad, pocket = identity117.inspect(PLATE)
        raw = identity117._replace(PLATE, pad, ('member', 'roster'), pocket['ids']['header'])
        c = returned.inspect_part(raw, PLATE, 'first')
        self.assertEqual(c['five_ids_agree'], dict(Pad=False, Pocket=True))
        self.assertEqual(c['supports'], 'unsupported')
        self.assertTrue(c['planes']['matches_target'])

    def test_dimension_ahead_of_geometry_is_expected_only_before_update(self):
        spec = read_regions(PLATE)[16]
        start, stop = diff_k59.inspect(PLATE)['Pocket']['objects']['ConstraintDYS.1']['value_span']
        self.assertEqual(spec.payload[start:stop], b'\xe6'+pack('<d', 15))
        pending = PLATE[:spec.offset+start+1]+pack('<d', 18)+PLATE[spec.offset+stop:]
        before = returned.inspect_part(pending, PLATE, 'pending')
        after = returned.inspect_part(pending, PLATE, 'updated')
        self.assertTrue(before['links_vs_K5_13']['matches_target'])
        self.assertFalse(after['links_vs_K5_13']['matches_target'])
        self.assertEqual(after['links_vs_K5_13']['circle_mm'], 15)
        self.assertEqual(after['links_vs_K5_13']['dimension_mm'], 18)
        self.assertFalse(after['walls']['matches_target'])

    def test_unbound_and_inactive_expectations_are_separate(self):
        c = returned.inspect_part(PLATE, PLATE, 'stage_radius')
        self.assertFalse(c['sketch']['matches_target'])
        self.assertEqual(returned.inspect_part(PLATE, PLATE, 'pocket_off')['solid'], 'skipped_expected_inactive')
        self.assertNotIn('k24', returned.saved(PLATE, PLATE, 'first', a.known()))

    def test_k24_only_inspects_the_first_save(self):
        # A consistent identifier rename makes this a distinct synthetic file.
        pad, _ = identity117.inspect(PLATE)
        raw = identity117._replace(PLATE, pad, identity117.ALL, 70000)
        with patch.object(returned.k24, 'edit') as edit:
            first = returned.saved(raw, PLATE, 'first', a.known())
            other = returned.saved(raw, PLATE, 'resave', a.known())
            edit.assert_not_called()
        self.assertEqual(first['status'], 'unverified')
        self.assertEqual(first['k24'], dict(pad_mm=16, plan_supported=True))
        self.assertNotIn('k24', other)


class GeneratedTests(TestCase):
    def test_fresh_r18_build_changes_the_circle_only(self):
        from tools import k513
        edited, _ = k513.build(radius=18)
        c = returned.inspect_part(edited, PLATE, 'updated')
        for name in ('sketch', 'links_vs_K5_13', 'walls', 'planes', 'supports'):
            self.assertTrue(c[name]['matches_target'], name)
        self.assertTrue(c['contours']['result_matches_target'])
        self.assertTrue(c['sketch_vs_K5_13']['block']['same_ordered_geometry'])
        self.assertFalse(c['sketch_vs_K5_13']['circle']['same_ordered_geometry'])
        self.assertEqual(c['sketch_vs_K5_13']['circle']['changed_dependencies'], ['dimensions'])
