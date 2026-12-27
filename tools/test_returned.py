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
from catre.foundation import compact
from tools import accept106 as a, diff_k59, identity117, key80, ladder121 as ladder, returned, twin96 as t
from tools.test_accept106 import report_text as acceptance
from tools.test_ladder121 import report_text as climb
from tools.test_solver77 import length_ids
from tools.test_twin96 import report_text as twin

PLATE = (a.NATIVE/returned.REFERENCE).read_bytes()


def shipped(key):
    rung = ladder.BY_KEY[key]
    return (rung.folder/rung.file).read_bytes()


def change_dimension_only(raw, before, after):
    """In-memory counterexample with the sketch and solid left intact."""
    spec = read_regions(raw)[16]
    start, stop = diff_k59.inspect(raw)['Pocket']['objects']['ConstraintDYS.1']['value_span']
    if spec.payload[start:stop] != b'\xe6'+pack('<d', before):
        raise AssertionError('unexpected radius field')
    return raw[:spec.offset+start+1]+pack('<d', after)+raw[spec.offset+stop:]


def change_mode_only(raw, byte, feature='Pocket'):
    """Locate the scalar backwards from the known inner key on a clean control."""
    ea = diff_k59.inspect(raw)[feature]['objects']['ConstraintDYS.1']['serial']
    binding, = [b for b in key80.inspect(raw) if b['ea'] == ea and b['expected'] == 'mode']
    pos = read_regions(raw)[16].offset + binding['span'][0] - len(key80.TRAILER) - 1
    if raw[pos] != 0x82:
        raise AssertionError('expected driving control')
    return raw[:pos] + bytes([byte]) + raw[pos+1:]


def change_solver_id(raw):
    spec = read_regions(raw)[16]
    rows, words = diff_k59.rows_of(spec.payload)
    solver = rows[diff_k59.inspect(raw)['Pocket']['objects']['SolveManager.1']['serial']]
    pairs, tail = diff_k59.indexed(solver.data, words, 'Constraints')
    (_, ident), = pairs
    pos = spec.offset + solver.link_end - 1 - len(tail) - len(compact(ident))
    if raw[pos:pos+len(compact(ident))] != compact(ident):
        raise AssertionError('unexpected solver operand')
    return raw[:pos] + compact(ident+1) + raw[pos+len(compact(ident)):]


class FolderTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def put(self, name, data):
        (self.folder/name).write_bytes(data if isinstance(data, bytes) else data.encode())

    def test_ladder_report_only_keeps_the_first_break_after_resume(self):
        text = climb(only=('l2', 'k513', 'k59'), l2=dict(stop='open'),
                     k59=dict(stop='edit_update', end='stopped', stage='edit_update',
                              reason='private', error_text='private'))
        self.put(ladder.REPORT, text.replace('k513.begin=', 's2.session=begin\nk513.begin='))
        found = returned.check(self.folder)
        self.assertEqual(found['status'], 'review')
        self.assertFalse(found['native_edit_verified'])
        self.assertNotIn('private', json.dumps(found))
        self.assertEqual(found['missing_files'], ['ladder_l2.CATPart', 'ladder_k513.CATPart', 'ladder_k59.CATPart'])
        report = found['reports']['ladder']
        self.assertEqual(report['sessions'], 2)
        self.assertEqual(report['release'], 21)
        self.assertFalse(report['rungs']['l1']['run'])
        self.assertEqual(report['rungs']['l2']['last_mark'], 'open')
        self.assertEqual(report['rungs']['l2']['end'], 'no_end_line')
        self.assertEqual(report['first_break'], ladder.check(self.folder)['first_break'])
        self.assertEqual(report['first_break']['rung'], 'l2')
        self.assertEqual(report['controls'], {'k59': 'edit_update'})

    def test_ladder_dimensions_and_solid_measurements_are_separate(self):
        self.put(ladder.REPORT, climb(only=('k513', 'k512', 'k511'),
                                     k513=dict(dimension_scale=2, updated__dimension=30,
                                               pending__dimension=36, edited__dimension=30),
                                     k512=dict(edited__dimension=None),
                                     k511=dict(begin='private', end='private', stage='private')))
        found = returned.check(self.folder)
        rows = found['reports']['ladder']['rungs']
        self.assertNotIn('private', json.dumps(found))
        self.assertIsNone(rows['k511']['size_matches'])
        self.assertIsNone(rows['k512']['dimension_matches']['edited'])
        self.assertEqual(rows['k513']['measured']['diameter_mm'], 36)
        self.assertEqual(rows['k513']['radius_dimensions_mm'], dict(updated=15, pending=18, edited=15))
        self.assertEqual(rows['k513']['dimension_matches'], dict(updated=True, pending=True, edited=False))
        first = found['reports']['ladder']['first_break']
        self.assertEqual((first['rung'], first['step']), ('k513', 'edit_update'))
        self.assertEqual(found['reports']['ladder']['controls']['k512'], 'edit_update')

    def test_each_radius_reading_can_fail_with_the_expected_solid(self):
        steps = dict(updated='driving_radius', edited='edit_update', reopened='reopen',
                     reopened_updated='reopen_update', fresh='fresh_open', fresh_updated='fresh_update')
        phases = dict(ladder=('updated', 'edited'), first=('updated', 'edited', 'reopened', 'reopened_updated'),
                      restart=('fresh', 'fresh_updated'))

        def inspect(phase, scale, **changes):
            if phase == 'ladder':
                row = dict(dimension_scale=scale, updated__dimension=15*scale,
                           pending__dimension=18*scale, edited__dimension=18*scale)
                row.update(changes)
                text = climb(only=('k513',), k513=row)
                return returned.report(text.encode(), phase)['rungs']['k513']
            return returned.report(acceptance(phase, scale, **changes).encode(), phase)

        for phase, snapshots in phases.items():
            for scale in (1, 2):
                clean = inspect(phase, scale)
                self.assertTrue(clean['passed'])
                for name in snapshots:
                    stale = 18 if name == 'updated' else 15
                    wrong = dict(constraints=2, constraint_type=1, constraint_mode=1, constraint_status=1,
                                 dimension=stale*scale)
                    for key, bad in wrong.items():
                        for value in (bad, 'unreadable'):
                            with self.subTest(phase=phase, scale=scale, snapshot=name, key=key, value=value):
                                row = inspect(phase, scale, **{name+'__'+key: value})
                                self.assertEqual(row['measured'], clean['measured'])
                                self.assertFalse(row['passed'])
                                self.assertEqual(row['first_failed_step'], steps[name])
                                self.assertIs(row['radius_checks'][name][key],
                                              None if value == 'unreadable' else False)

    def test_diameter_tolerance_uses_the_reported_value_before_normalization(self):
        for diameter, expected in ((36.0005, True), (36.0015, False)):
            text = climb(only=('k513',), k513=dict(dimension_scale=2, updated__dimension=30,
                                                  pending__dimension=36, edited__dimension=diameter))
            row = returned.report(text.encode(), 'ladder')['rungs']['k513']
            self.assertEqual(row['radius_dimensions_mm']['edited'], diameter/2)
            self.assertIs(row['dimension_matches']['edited'], expected)
            self.assertIs(row['passed'], expected)

    def test_each_rung_uses_its_own_reference_without_a_report(self):
        for rung in ladder.RUNGS:
            self.put(f'ladder_{rung.key}.CATPart', shipped(rung.key))
        found = returned.check(self.folder)
        self.assertEqual(found['missing_files'], [])
        for rung in ladder.RUNGS:
            with self.subTest(rung=rung.key):
                part = found['offline'][f'ladder_{rung.key}.CATPart']
                self.assertEqual(part['status'], 'unchanged_example')
                self.assertEqual(part['example'], rung.file)
                self.assertEqual(part['reference'], rung.file)
                c = part['checks']
                self.assertTrue(c['pad']['matches_target'])
                self.assertEqual(c['mode_order'], dict(original_matches_roster=rung.key != 'k59',
                                                       saved_matches_roster=rung.key != 'k59'))
                self.assertTrue(c['sketch_vs_original']['block']['same_ordered_geometry'])
                self.assertEqual(c['profiles']['wire_edges'], [4, 2] if rung.pocket else [4])
                if rung.pocket:
                    self.assertTrue(c['planes']['matches_target'])
                    self.assertEqual(c['sketch']['matches_target'], not rung.radius)
                    self.assertEqual(c['contours']['result_matches_target'], not rung.radius)
                else:
                    self.assertIsNone(part['target_mm'])
                    self.assertNotIn('planes', c)
                    self.assertEqual(c['five_ids_agree'], dict(Pad=True))

    def test_pending_header_renewal_needs_old_operands_and_the_full_stale_set(self):
        from catre.synchro import State, flag_at
        from tools.solver77 import Sketches

        raw = change_dimension_only(PLATE, 15, 18)
        spec = read_regions(raw)[16]
        book = Sketches(spec.payload, spec.offset)
        objects = diff_k59.inspect(raw)['Pocket']['objects']
        key = objects['ConstraintDYS.1']['serial']
        length = objects['ConstraintDYS.1.length']['serial']
        state = State(book.data, book.rows, book.w)
        cleared, stale, _ = state.spread(length)
        self.assertIn((key, 'values'), cleared)
        self.assertIn(key, stale)
        compare = returned.pending_length_matches_resave
        header_only = dict(length_ids(raw, key, 70000))[1]
        self.assertIs(compare(PLATE, header_only), False)

        def pending(data):
            trial = bytearray(data)
            for field in cleared.values():
                trial[spec.offset + field.offset] &= ~0x10
            for i in stale:
                trial[spec.offset + flag_at(book.rows[i])] |= 0x04
            return bytes(trial)

        edited = pending(header_only)
        self.put('twin_pending.CATPart', edited)

        def observed():
            row = returned.check(self.folder)['offline']['twin_pending.CATPart']
            return row['checks']['links_vs_K5_13']

        self.assertIsNone(observed()['pending_length_matches_resave'])
        self.put('twin_resave.CATPart', PLATE)
        result = observed()
        self.assertTrue(result['pending_length_matches_resave'])
        self.assertIs(result['length_binding_agrees'], False)
        self.assertIs(result['matches_target'], False)
        self.assertEqual((result['dimension_mm'], result['circle_mm']), (18, 15))
        for mask, trial in length_ids(raw, key, 70000):
            with self.subTest(mask=mask):
                self.assertIs(compare(PLATE, pending(trial)), mask == 1)
        # A partial marker spread or unrelated donor cannot explain the change.
        for point in [f.offset for f in cleared.values()] + [flag_at(book.rows[i]) for i in stale]:
            trial = bytearray(edited)
            trial[spec.offset + point] = header_only[spec.offset + point]
            self.assertIs(compare(PLATE, bytes(trial)), False)
        renamed = dict(length_ids(PLATE, key, 70001))[7]
        self.assertIs(compare(renamed, edited), False)
        self.assertIsNone(compare(b'bad', edited))

        # Neither the renewed ID nor the entire marker set can substitute for
        # a driving R15/R15 to R18/R15 pair on the same solver target.
        self.assertIs(compare(PLATE, change_dimension_only(edited, 18, 15)), False)
        self.assertIs(compare(change_dimension_only(PLATE, 15, 18), edited), False)
        lo, hi = diff_k59.parse_radius(book.data, book.rows, book.w, key)['circle_value_span']
        self.assertEqual(book.data[lo:hi], b'\xe6'+pack('<d', 15.))

        def change_circle(data):
            return data[:spec.offset+lo+1] + pack('<d', 18.) + data[spec.offset+hi:]

        for mutate, expected in ((change_circle, False), (change_solver_id, False),
                                 (lambda data: change_mode_only(data, 0x83), False),
                                 (lambda data: change_mode_only(data, 0x84), None)):
            self.assertIs(compare(PLATE, mutate(edited)), expected)
            self.assertIs(compare(mutate(PLATE), edited), expected)

    def test_nested_sketch_has_four_available_ids_even_when_inactive(self):
        rows = identity117.inspect(PLATE)
        for row in rows:
            row.update(nested_sketch=True, sketch_pick=None)
            del row['ids']['roster']
        with patch.object(identity117, 'inspect', return_value=rows):
            item = returned.inspect_part(PLATE, PLATE, 'all_off')
            self.assertEqual(item['five_ids_agree'], dict(Pad=None, Pocket=None))
            self.assertEqual(item['id_count'], dict(Pad=4, Pocket=4))
            self.assertEqual(item['available_ids_agree'], dict(Pad=True, Pocket=True))
            rows[1]['ids']['mode'] = 70000
            item = returned.inspect_part(PLATE, PLATE, 'all_off')
            self.assertEqual(item['available_ids_agree'], dict(Pad=True, Pocket=False))
            self.assertEqual(item['solid'], 'skipped_expected_inactive')

    def test_swapped_free_circle_saves_fail_at_the_end_of_the_cut(self):
        for key, other in (('l2', 'l3'), ('l3', 'l2')):
            self.put(f'ladder_{key}.CATPart', shipped(other))
        parts = returned.check(self.folder)['offline']
        for key, floor, exit_z in (('l2', [10], []), ('l3', [], [16])):
            c = parts[f'ladder_{key}.CATPart']['checks']
            self.assertTrue(c['sketch_vs_original']['circle']['same_ordered_geometry'])
            self.assertTrue(c['sketch']['matches_target'])
            self.assertEqual(c['planes'], dict(entry_mm=[0], floor_mm=floor, exit_mm=exit_z, matches_target=False))

    def test_same_size_donor_and_stopped_save_do_not_replace_reference_or_edit(self):
        text = climb(only=('k511',), k511=dict(stage='close', end='stopped', left_open='true'))
        self.put(ladder.REPORT, text.replace('result=complete', 's1.result=blocked'))
        self.put('K5_11.CATPart', shipped('k59'))
        self.put('ladder_k511.CATPart', shipped('k511'))
        self.put('ladder_k511_stopped.CATPart', shipped('k511'))
        found = returned.check(self.folder)
        self.assertEqual(found['reports']['ladder']['status'], 'incomplete')
        self.assertTrue(found['reports']['ladder']['rungs']['k511']['left_open'])
        donor, = found['originals']
        self.assertTrue(donor['ladder_size_matches'])
        self.assertFalse(donor['name_matches'])
        normal = found['offline']['ladder_k511.CATPart']
        parked = found['offline']['ladder_k511_stopped.CATPart']
        self.assertTrue(normal['checks']['mode_order']['original_matches_roster'])
        self.assertFalse(normal['checks']['links_vs_original']['matches_target'])
        self.assertTrue(parked['stopped'])
        self.assertIsNone(parked['target_mm'])
        self.assertNotIn('matches_target', json.dumps(parked))
        self.assertEqual(parked['checks']['links_vs_original']['dimension_mm'], 15)
        self.assertFalse(found['native_edit_verified'])

    def test_bad_ladder_input_does_not_hide_other_protocols(self):
        self.put(a.REPORT, acceptance())
        self.put(ladder.REPORT, climb(only=('l1',)).replace('140.0', '141.0'))
        (self.folder/'ladder_l1.CATPart').symlink_to(ladder.SHIPPED/'L1_block.CATPart')
        self.put('ladder_l2_stopped.CATPart', b'bad')
        found = returned.check(self.folder)
        self.assertEqual(found['reports']['ladder']['status'], 'wrong_design')
        self.assertTrue(found['reports']['first']['passed'])
        self.assertEqual(found['offline']['ladder_l1.CATPart']['status'], 'refused')
        self.assertEqual(found['offline']['ladder_l2_stopped.CATPart']['status'], 'invalid_container')
        self.put(ladder.REPORT, b'x'*262145)
        self.assertEqual(returned.check(self.folder)['reports']['ladder']['status'], 'refused')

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
                for name in ('sketch', 'links_vs_K5_13'):
                    self.assertEqual(c[name]['radius_mode_integer'], 1)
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

    def test_reference_radius_is_not_a_driving_match(self):
        for number in (13, 12, 11, 9):
            with self.subTest(candidate=number):
                raw = (a.NATIVE/f'K5_{number}.CATPart').read_bytes()
                changed = change_mode_only(raw, 0x83)
                self.assertEqual(sum(x != y for x, y in zip(raw, changed, strict=True)), 1)
                c = returned.inspect_part(changed, PLATE, 'first')
                for name in ('sketch', 'links_vs_K5_13'):
                    self.assertIs(c[name]['matches_target'], False)
                    self.assertEqual(c[name]['radius_mode_integer'], 2)
                self.assertEqual(c['sketch']['radius_dimensions_mm'], [15])
                self.assertTrue(c['walls']['matches_target'])
                self.assertEqual(c['field_keys'], dict(matches=17, measured=17))

    def test_unknown_mode_and_unrelated_mode_are_distinct(self):
        for byte in (0x81, 0x84):
            c = returned.inspect_part(change_mode_only(PLATE, byte), PLATE, 'first')
            for name in ('sketch', 'links_vs_K5_13'):
                self.assertIsNone(c[name]['radius_mode_integer'])
                self.assertIsNone(c[name]['matches_target'])
            self.assertEqual(c['links_vs_K5_13']['dimension_mm'], 15)
        c = returned.inspect_part(change_mode_only(PLATE, 0x83, 'Pad'), PLATE, 'first')
        for name in ('sketch', 'links_vs_K5_13'):
            self.assertEqual(c[name]['radius_mode_integer'], 1)
            self.assertTrue(c[name]['matches_target'])

    def test_driving_radius_must_belong_to_the_sketch(self):
        # Swap two roster entries without changing the constraint or solver.
        objects = diff_k59.inspect(PLATE)['Pocket']['objects']
        base = read_regions(PLATE)[16].offset
        bad = bytearray(PLATE)
        radius = compact(objects['ConstraintDYS.1']['serial'])
        axis = compact(objects['2DAxis_VDirection.1']['serial'])
        for owner, old, new in (('sketch', radius, axis), ('SketchSupport.1', axis, radius)):
            lo, hi = objects[owner]['link_span']
            self.assertEqual(bad.count(old, base+lo, base+hi), 1)
            pos = bad.index(old, base+lo, base+hi)
            bad[pos:pos+len(old)] = new
        links = returned.links(bytes(bad), PLATE, returned.TARGETS['first'])
        self.assertEqual((links['dimension_mm'], links['circle_mm'], links['radius_mode_integer']), (15, 15, 1))
        self.assertIs(links['matches_target'], False)

    def test_radius_length_binding_before_and_during_update(self):
        for number in (9, 11, 12, 13):
            base = (a.NATIVE/f'K5_{number}.CATPart').read_bytes()
            key = diff_k59.inspect(base)['Pocket']['objects']['ConstraintDYS.1']['serial']
            for stage, raw in (('first', base), ('pending', change_dimension_only(base, 15, 18))):
                for mask, trial in length_ids(raw, key, 70000):
                    with self.subTest(candidate=number, stage=stage, mask=mask):
                        links = returned.links(trial, PLATE, returned.TARGETS[stage])
                        # The original and a consistent rename both bind the same LENGTH.
                        self.assertIs(links['matches_target'], mask in (0, 7))
                        self.assertIs(links['length_binding_agrees'], mask in (0, 7))
                        self.assertTrue(links['solver_id_agrees'])
                        self.assertEqual(links['radius_mode_integer'], 1)
                        self.assertEqual(links['dimension_mm'], 18 if stage == 'pending' else 15)
                        self.assertEqual(links['circle_mm'], 15)

    def test_foreign_length_owner_and_ambiguous_header(self):
        from tools.solver77 import Sketches
        from tools.test_sketch_links94 import mutate
        raw = change_dimension_only(PLATE, 15, 18)
        spec = read_regions(raw)[16]
        book = Sketches(spec.payload, spec.offset)
        objects = diff_k59.inspect(raw)['Pocket']['objects']
        key = objects['ConstraintDYS.1']['serial']
        length = objects['ConstraintDYS.1.length']['serial']
        sketch = objects['sketch']['serial']
        lo, hi = objects['ConstraintDYS.1.length']['link_span']
        self.assertEqual(book.owners[length], key)
        foreign = mutate(raw, spec.offset+lo, spec.offset+hi, compact(key), compact(sketch))
        links = returned.links(foreign, PLATE, returned.TARGETS['pending'])
        self.assertIs(links['length_binding_agrees'], False)
        self.assertIs(links['matches_target'], False)

        # The new ID agrees in all three places, but already names the circle.
        other = book.nodes[objects['2DCircle.1']['serial']].ident
        duplicate = dict(length_ids(raw, key, other))[7]
        links = returned.links(duplicate, PLATE, returned.TARGETS['pending'])
        self.assertIsNone(links['length_binding_agrees'])
        self.assertIsNone(links['matches_target'])
        self.assertEqual((links['dimension_mm'], links['circle_mm'], links['radius_mode_integer']), (18, 15, 1))
        self.assertIs(returned.links(duplicate, PLATE, returned.TARGETS['updated'])['matches_target'], False)

    def test_solver_id_conflict_blocks_pending_match_even_with_correct_serial(self):
        pending = change_dimension_only(PLATE, 15, 18)
        bad = change_solver_id(pending)
        links = returned.links(bad, PLATE, returned.TARGETS['pending'])
        self.assertEqual((links['dimension_mm'], links['circle_mm'], links['radius_mode_integer']), (18, 15, 1))
        self.assertIs(links['solver_id_agrees'], False)
        self.assertIs(links['matches_target'], False)

    def test_one_inconsistent_id_does_not_hide_the_other_operation(self):
        pad, pocket = identity117.inspect(PLATE)
        raw = identity117._replace(PLATE, pad, ('member', 'roster'), pocket['ids']['header'])
        c = returned.inspect_part(raw, PLATE, 'first')
        self.assertEqual(c['five_ids_agree'], dict(Pad=False, Pocket=True))
        self.assertEqual(c['supports'], 'unsupported')
        self.assertTrue(c['planes']['matches_target'])

    def test_dimension_ahead_of_geometry_is_expected_only_before_update(self):
        pending = change_dimension_only(PLATE, 15, 18)
        before = returned.inspect_part(pending, PLATE, 'pending')
        after = returned.inspect_part(pending, PLATE, 'updated')
        self.assertTrue(before['links_vs_K5_13']['matches_target'])
        self.assertFalse(after['links_vs_K5_13']['matches_target'])
        self.assertEqual(after['links_vs_K5_13']['circle_mm'], 15)
        self.assertEqual(after['links_vs_K5_13']['dimension_mm'], 18)
        self.assertFalse(after['walls']['matches_target'])
        ref = returned.inspect_part(change_mode_only(pending, 0x83), PLATE, 'pending')
        links = ref['links_vs_K5_13']
        self.assertEqual((links['dimension_mm'], links['circle_mm'], links['radius_mode_integer']), (18, 15, 2))
        self.assertIs(links['matches_target'], False)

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
    def test_edited_geometry_can_coexist_with_a_stale_dimension(self):
        from tools import k513
        edited, _ = k513.build(radius=18)
        stale = change_dimension_only(edited, 18, 15)
        checks = returned.inspect_part(stale, PLATE, 'updated')
        links = checks['links_vs_K5_13']
        self.assertEqual((links['dimension_mm'], links['circle_mm']), (15, 18))
        self.assertFalse(links['matches_target'])
        self.assertTrue(checks['walls']['matches_target'])
        self.assertTrue(checks['planes']['matches_target'])

    def test_fresh_r18_build_changes_the_circle_only(self):
        from tools import k513
        edited, _ = k513.build(radius=18)
        key = diff_k59.inspect(edited)['Pocket']['objects']['ConstraintDYS.1']['serial']
        for mask, trial in length_ids(edited, key, 70000):
            links = returned.links(trial, PLATE, returned.TARGETS['updated'])
            self.assertIs(links['matches_target'], mask in (0, 7))
        c = returned.inspect_part(edited, PLATE, 'updated')
        for name in ('sketch', 'links_vs_K5_13', 'walls', 'planes', 'supports'):
            self.assertTrue(c[name]['matches_target'], name)
        self.assertTrue(c['contours']['result_matches_target'])
        self.assertTrue(c['sketch_vs_K5_13']['block']['same_ordered_geometry'])
        self.assertFalse(c['sketch_vs_K5_13']['circle']['same_ordered_geometry'])
        self.assertEqual(c['sketch_vs_K5_13']['circle']['changed_dependencies'], ['dimensions'])
        with TemporaryDirectory() as folder:
            (Path(folder)/'ladder_k513.CATPart').write_bytes(edited)
            found = returned.check(folder)
        save = found['offline']['ladder_k513.CATPart']
        self.assertEqual(save['status'], 'unverified')
        self.assertTrue(save['checks']['links_vs_original']['matches_target'])
        self.assertTrue(save['checks']['contours']['result_matches_target'])
        self.assertFalse(found['native_edit_verified'])
        ref = returned.inspect_part(change_mode_only(edited, 0x83), PLATE, 'updated', rung=ladder.BY_KEY['k513'])
        self.assertIs(ref['sketch']['matches_target'], False)
        self.assertIs(ref['links_vs_original']['matches_target'], False)
        self.assertTrue(ref['walls']['matches_target'])
