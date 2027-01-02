"""H-123 feature parts. No CATIA session ran. The engine tests need cscript or Wine."""
from hashlib import sha256
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase, main
import zipfile

from tools import features123
from tools.features123 import BUNDLE, BY_KEY, HOSTS, REPORT, RUNGS, SHIPPED, check, emit, judge, parse_report
from tools.test_accept106 import BUILDERS, EXTRA
from tools.test_ladder121 import MORE
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine
from tools.twin96 import Refused


def text(host='catia'):
    return emit(host).decode('ascii')


def rung_rows(rung, *, stop=None, **changes):
    """The lines of one part as the macro writes them if every step holds. stop cuts before a key."""
    k = rung.key
    rows = [(f'{k}.begin', rung.bytes), (f'{k}.mark.open', 'begin'), (f'{k}.open', 'done'),
            (f'{k}.tree.shapes', rung.shapes), (f'{k}.tree.sketches', 1)]

    def state(name):
        out = []
        for i in range(1, rung.shapes+1):
            out += [(f'{k}.{name}.shape{i}.name', f'Shape.{i}'), (f'{k}.{name}.shape{i}.up_to_date', 'true'),
                    (f'{k}.{name}.shape{i}.inactive', 'false')]
        return out+[(f'{k}.{name}.volume', rung.volume*1e-9), (f'{k}.{name}.cog', '0 0 0')]

    rows += state('opened')+[(f'{k}.mark.update', 'begin'), (f'{k}.update', 'done')]+state('updated')
    rows += [(f'{k}.mark.save', 'begin'), (f'{k}.save', 'done'), (f'{k}.end', 'complete')]
    if stop is not None:
        rows = rows[:[key for key, _ in rows].index(f'{k}.{stop}')]
    data = dict(rows)
    data.update({f'{k}.'+key.replace('__', '.'): v for key, v in changes.items()})
    return [(key, v) for key, v in data.items() if v is not None]


def report_text(only=None, **per_rung):
    rows = [('schema', features123.SCHEMA), ('host', 'catia'), ('s1.session', 'begin'),
            ('s1.catia.version', 5), ('s1.catia.release', 21), ('s1.catia.service_pack', 0)]
    for rung in RUNGS:
        if only is None or rung.key in only:
            rows += rung_rows(rung, **per_rung.get(rung.key, {}))
    rows += [('s1.volume_source', 'spa'), ('result', 'complete')]
    return ''.join(f'{k}={v}\n' for k, v in rows)


def verdict(**options):
    return judge(parse_report(report_text(**options)))


class EmitTests(TestCase):
    def test_shipped_files_reproduce(self):
        sums = dict(reversed(line.split('  ')) for line in
                    (SHIPPED/'SHA256SUMS').read_text(encoding='ascii').splitlines())
        for host, name in HOSTS.items():
            self.assertEqual((SHIPPED/name).read_bytes(), emit(host), name)
        self.assertEqual((SHIPPED/BUNDLE).read_bytes(), features123.bundle())
        for name, digest in sums.items():
            self.assertEqual(sha256((SHIPPED/name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(set(sums), {r.file for r in RUNGS if r.source} | set(HOSTS.values()) | {BUNDLE})
        for rung in RUNGS:
            self.assertEqual((rung.folder/rung.file).stat().st_size, rung.bytes, rung.key)
            self.assertEqual(sha256((rung.folder/rung.file).read_bytes()).hexdigest(),
                             features123.known()[rung.file], rung.key)

    def test_the_record_matches(self):
        stored = json.loads((features123.ROOT/'state/h123.json').read_text(encoding='ascii'))
        fresh = features123.summary()
        self.assertEqual({k: stored[k] for k in fresh}, fresh)
        self.assertIs(stored['catia_tested'], False)

    def test_generated_parts_reproduce(self):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed for the display')
        for rung in RUNGS:
            if rung.source:
                self.assertEqual(features123.build(rung.key), (SHIPPED/rung.file).read_bytes(), rung.key)
        with self.assertRaises(Refused):
            features123.build('rect')

    def test_predicted_volumes(self):
        found = {r.key: round(r.volume, 2) for r in RUNGS}
        self.assertEqual(found, {'rect': 161200.0, 'through': 176736.99, 'blind': 177814.56,
                                 'counterbore': 447942.26, 'thread': 449173.48, 'two': 447094.03,
                                 'mixed': 440967.92, 'positioned': 440967.92})
        # No part of the fillet family: K8 and its derivatives stay out.
        self.assertFalse(any('fillet' in r.feature.lower() or 'K8' in r.file for r in RUNGS))

    def test_the_bundle_holds_the_parts_and_the_macros(self):
        with zipfile.ZipFile(io.BytesIO(features123.bundle())) as archive:
            self.assertEqual(archive.namelist(), [r.file for r in RUNGS]+list(HOSTS.values())+['README.txt'])
            for rung in RUNGS:
                self.assertEqual(archive.read(rung.file), (rung.folder/rung.file).read_bytes())
            note = archive.read('README.txt').decode('ascii')
        for rung in RUNGS:
            self.assertIn(f'{features123.known()[rung.file]}  {rung.file}', note)

    def test_only_reviewed_members(self):
        for host in HOSTS:
            source = '\n'.join(l for l in text(host).splitlines() if not l.startswith("'"))
            source = re.sub(r'"[^"]*"', '""', source)
            used = set(re.findall(r'(?<=[\w)])\.([A-Z]\w*)', source))
            self.assertLessEqual(used-HOST-EXTRA-MORE, set(MEMBERS), host)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member in used-HOST-EXTRA-MORE:
            code = (base/MEMBERS[member]).read_text(encoding='utf8')
            self.assertRegex(code, r'\.'+member+r'\b', member)

    def test_it_builds_nothing_and_changes_no_value(self):
        for host in HOSTS:
            source = text(host)
            for word in FORBIDDEN:
                self.assertNotIn(word, source, word)
            for word in BUILDERS:
                if word != 'CreateTextFile':
                    self.assertNotIn(word, source, word)
            self.assertEqual(source.count('.Value = '), 0)
            self.assertEqual(source.count('.Open('), 1)
            self.assertEqual(source.count('.SaveAs '), 2)
            self.assertTrue(all(ord(c) < 127 for c in source))
            self.assertEqual(source.count('\r\n'), source.count('\n'))

    def test_both_hosts_share_everything_but_the_host_section(self):
        catia, wsh = (text(h).splitlines() for h in ('catia', 'wsh'))
        shared = [l for l in catia[catia.index('Sub CATMain()'):] if 'Note "host"' not in l]
        self.assertEqual(shared, [l for l in wsh[wsh.index('Sub CATMain()'):-2] if 'Note "host"' not in l])


class JudgeTests(TestCase):
    def test_a_complete_report_passes(self):
        found = verdict()
        self.assertEqual(found['passed'], [r.key for r in RUNGS])
        self.assertEqual(found['failed'], {})
        self.assertEqual(found['rungs'][3]['predicted_mm3'], 447942.26)
        self.assertEqual(found['rungs'][3]['updated_mm3'], BY_KEY['counterbore'].volume)

    def test_each_failure_is_named(self):
        cases = {
            ('through', 'open'): dict(stop='open'),
            ('blind', 'tree'): dict(tree__shapes=1),
            ('counterbore', 'stored_solid'): dict(opened__volume=BY_KEY['counterbore'].volume*1e-9+1e-6),
            ('thread', 'update'): dict(stop='update'),
            ('two', 'update'): dict(updated__volume=BY_KEY['two'].volume*.99e-9),
            ('mixed', 'shapes_after_update'): dict(updated__shape3__up_to_date='false'),
            ('positioned', 'shapes_after_update'): dict(updated__shape2__inactive='true'),
            ('rect', 'save'): dict(stop='save'),
        }
        for (rung, step), options in cases.items():
            found = verdict(**{rung: options})
            self.assertEqual(found['failed'], {rung: step})
            self.assertEqual(found['passed'], [r.key for r in RUNGS if r.key != rung])

    def test_volumes_in_mm3_are_read_too(self):
        rung = BY_KEY['blind']
        found = verdict(blind=dict(opened__volume=rung.volume, updated__volume=rung.volume))
        self.assertEqual(found['failed'], {})

    def test_malformed_reports_are_refused(self):
        good = report_text()
        for bad in (good.replace(features123.SCHEMA, 'catre.ladder/1'), good+'rect.begin=1\n', good+'no equals\n',
                    'x'*300000):
            with self.assertRaises(Refused):
                parse_report(bad)

    def test_check_reads_a_folder_without_naming_it(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'tester_name'
            folder.mkdir()
            with self.assertRaises(Refused):
                check(folder)
            (folder/REPORT).write_text(report_text(), encoding='ascii')
            for rung in RUNGS:
                shutil.copy(rung.folder/rung.file, folder/rung.file)
                (folder/f'features_{rung.key}.CATPart').write_bytes(b'V5_CFV2\0'+b'\0'*64)
            found = check(folder)
            self.assertFalse(found['all_saves_readable'])
            self.assertFalse(found['saved_by_catia'])
            self.assertTrue(all(r['original_matches_digest'] for r in found['rungs']))
            self.assertNotIn('tester_name', str(found))
            (folder/'features_rect.CATPart').write_text('generic=Boolean:True\n', encoding='ascii')
            self.assertFalse(check(folder)['saved_by_catia'])


class EngineTests(TestCase):
    """Runs the wsh macro against tools/twin96_mock.vbs. This is not a CATIA run."""
    @classmethod
    def setUpClass(cls):
        cls.command, native = engine()
        cls.native = staticmethod(native)
        if cls.command is None:
            raise SkipTest('no VBScript engine')
        cls.tmp = TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        probe = cls.work/'probe.vbs'
        probe.write_bytes(b'WScript.Echo "engine " & (1 + 2)\r\n')
        try:
            answer = cls.execute(probe)
        except (OSError, subprocess.SubprocessError):
            answer = ''
        if 'engine 3' not in answer:
            cls.tmp.cleanup()
            raise SkipTest('the VBScript engine did not answer')
        macro = text('wsh')
        assert macro.count(BIND) == 1
        mock = MOCK.read_text(encoding='ascii').replace('\r\n', '\n').replace('\n', '\r\n')
        # The stand-in learns shapes and solid of each part from the table of this module.
        table = ''.join(f'MockFeatures.Add "{r.file}", "{r.shapes} 1 {r.volume*1e-9!r}"\r\n' for r in RUNGS)
        cls.harness = cls.work/'harness.vbs'
        cls.harness.write_bytes((mock+table+macro.replace(BIND, 'Set CATIA = NewMockApplication()'))
                                .encode('ascii'))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def execute(cls, script, *args):
        env = dict(os.environ, WINEDEBUG='-all')
        done = subprocess.run([*cls.command, '//nologo', cls.native(script), *args], capture_output=True,
                              text=True, timeout=180, env=env, cwd=cls.work)
        return done.stdout or done.stderr          # a script that does not compile says so there

    def run_macro(self, name, scenario='', only=None, prepare=None, again=False):
        folder = self.work/name
        if not again:
            folder.mkdir()
            for rung in RUNGS:
                if only is None or rung.key in only:
                    shutil.copy(rung.folder/rung.file, folder/rung.file)
            if prepare:
                prepare(folder)
        said = self.execute(self.harness, self.native(folder), *([scenario] if scenario else []))
        return folder, said

    def test_complete_run(self):
        folder, said = self.run_macro('complete')
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['result'], found['passed'], found['failed']),
                         ('complete', [r.key for r in RUNGS], {}))
        self.assertEqual([len(r['shapes_updated']) for r in found['rungs']], [r.shapes for r in RUNGS])
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         sorted([r.file for r in RUNGS]+[f'features_{r.key}.CATPart' for r in RUNGS]+[REPORT]))
        self.assertFalse(found['saved_by_catia'])
        before = (folder/REPORT).read_bytes()
        _, said = self.run_macro('complete', again=True)
        self.assertIn('complete run', said)
        self.assertEqual((folder/REPORT).read_bytes(), before)

    def test_a_failing_part_does_not_end_the_run(self):
        cases = {'rung:K14_:open_fails': ('through', 'open'), 'rung:K13_:shape_missing': ('blind', 'tree'),
                 'rung:K15_:update_fails': ('counterbore', 'update'),
                 'rung:K16_:volume_shifts': ('thread', 'update'),
                 'rung:K18_:stays_stale': ('two', 'shapes_after_update')}
        for i, (scenario, (rung, step)) in enumerate(cases.items()):
            folder, said = self.run_macro(f'fail{i}', scenario)
            found = check(folder)
            self.assertEqual(found['result'], 'complete', scenario)
            self.assertEqual(found['failed'], {rung: step}, scenario)
            self.assertEqual(found['passed'], [r.key for r in RUNGS if r.key != rung], scenario)
        entry = next(r for r in check(self.work/'fail2')['rungs'] if r['rung'] == 'counterbore')
        self.assertEqual((entry['end'], entry['stage']), ('stopped', 'update'))
        self.assertTrue((self.work/'fail2'/'features_counterbore_stopped.CATPart').is_file())

    def test_a_crash_is_skipped_by_the_next_run(self):
        folder, said = self.run_macro('crash', 'rung:K16_:crash_on_open')
        self.assertNotIn('Done.', said)
        first = check(folder)
        self.assertEqual((first['result'], first['rungs_run']), ('no_result_line', 5))
        _, said = self.run_macro('crash', again=True)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['result'], found['sessions'], found['failed']), ('complete', 2, {'thread': 'open'}))
        self.assertEqual(next(r for r in found['rungs'] if r['rung'] == 'thread')['end'], 'crashed')

    def test_a_subset_runs_with_the_archive_files_beside_it(self):
        def kit(folder):
            for name in features123.KIT:
                (folder/name).write_text('x', encoding='ascii')

        folder, said = self.run_macro('subset', only=('rect', 'two'), prepare=kit)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['rungs_run'], found['passed']), (2, ['rect', 'two']))

    def test_refuses_before_touching_anything(self):
        def stranger(folder):
            (folder/'notes.txt').write_text('x', encoding='ascii')

        def resized(folder):
            (folder/'K14_through.CATPart').write_bytes(b'V5_CFV2\0')

        for name, prepare in (('stranger', stranger), ('resized', resized)):
            folder, said = self.run_macro(name, prepare=prepare)
            self.assertIn('Nothing was done.', said, name)
            self.assertFalse((folder/REPORT).exists(), name)
        folder, said = self.run_macro('empty', only=())
        self.assertIn('Nothing was done.', said)
        _, said = self.run_macro('busy', 'busy')
        self.assertIn('Nothing was done.', said)


class FeatureReviewTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_all_shipped_solids_and_input_digests(self):
        from tools import feature_review as review, returned
        from tools.mixed55 import Experiment
        from math import dist
        frozen = json.loads((SHIPPED.parents[1]/'state/h126.json').read_text())
        for rung in RUNGS:
            source = rung.folder/rung.file
            shutil.copy(source, self.folder/rung.file)
            shutil.copy(source, self.folder/f'features_{rung.key}.CATPart')
            raw = source.read_bytes()
            stock, cuts = review.geometry(raw, Experiment(raw))
            volume, center = review.moments(stock, cuts)
            self.assertAlmostEqual(volume, rung.volume, places=6, msg=rung.key)
            predicted = frozen['expected'][rung.key]
            self.assertAlmostEqual(volume, predicted['volume_mm3'], places=5, msg=rung.key)
            self.assertLess(dist(center, predicted['center_mm']), 1e-7, rung.key)
            self.assertLess(dist(center, review.expected(rung)), 1e-7, rung.key)
        (self.folder/REPORT).write_text(report_text())
        result = returned.check(self.folder)
        self.assertFalse(result['native_edit_verified'])
        self.assertEqual(len(result['originals']), 8)
        self.assertTrue(all(o['name_matches'] for o in result['originals']))
        self.assertEqual(result['missing_files'], [])
        self.assertTrue(check(self.folder)['all_saves_readable'])
        self.assertIsNone(check(self.folder)['saved_by_catia'])
        for rung in RUNGS:
            item = result['offline'][f'features_{rung.key}.CATPart']
            self.assertEqual(item['status'], 'unchanged_example')
            for label in ('geometry', 'position', 'thread'):
                self.assertTrue(item['checks'][label]['matches'], (rung.key, label))
            if rung.source:
                self.assertTrue(item['checks']['openings'])
        thread = result['offline']['features_thread.CATPart']['checks']['thread']
        self.assertEqual(thread['values'], [[10, 1.5, 8.376, 10, 15]])

    def test_k19_k20_swaps_are_geometric_matches_and_binding_conflicts(self):
        from tools import returned
        for a, b in [('mixed', 'positioned'), ('positioned', 'mixed')]:
            shutil.copy(SHIPPED/BY_KEY[a].file, self.folder/f'features_{b}.CATPart')
        result = returned.check(self.folder)
        self.assertEqual(result['status'], 'review')
        for key in ('mixed', 'positioned'):
            c = result['offline'][f'features_{key}.CATPart']['checks']
            self.assertTrue(c['geometry']['matches'])
            self.assertFalse(c['position']['matches'])
            self.assertEqual(c['position']['values'][0]['axis_distances_mm'],
                             [55, 25] if key == 'mixed' else [])

    def test_displaced_hole_survives_volume_but_disagrees_on_one_axis(self):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed for the two displaced controls')
        from tools import feature_review as review, k20, returned
        from tools.mixed55 import Experiment
        center = review.expected(BY_KEY['positioned'])
        for case, axis in [('move', 'x'), ('move_y', 'y')]:
            raw = k20.build(case)
            stock, cuts = review.geometry(raw, Experiment(raw))
            volume, moved = review.moments(stock, cuts)
            self.assertAlmostEqual(volume, BY_KEY['positioned'].volume)
            opts = dict(opened__cog=' '.join(str(x*.001) for x in center),
                        updated__cog=' '.join(map(str, moved)), updated__volume=volume)
            (self.folder/REPORT).write_text(report_text(only=('positioned',), positioned=opts))
            (self.folder/'features_positioned.CATPart').write_bytes(raw)
            result = returned.check(self.folder)
            r = result['reports']['features']['rungs']['positioned']
            self.assertTrue(r['h123_passed'])
            self.assertEqual(r['opened']['center']['disagree'], [])
            self.assertEqual(r['updated']['center']['disagree'], [axis])
            checks = result['offline']['features_positioned.CATPart']['checks']
            self.assertFalse(checks['geometry']['matches'])
            self.assertFalse(checks['position']['matches'])

    def test_longer_thread_is_a_specification_change_at_equal_solid(self):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed for the thread control')
        from tools import k16, returned
        name = 'features_thread.CATPart'
        (self.folder/name).write_bytes(k16.build('longer_thread'))
        checks = returned.check(self.folder)['offline'][name]['checks']
        self.assertTrue(checks['geometry']['matches'])
        self.assertFalse(checks['thread']['matches'])
        self.assertEqual(checks['thread']['values'], [[10, 1.5, 8.376, 12, 15]])

    def test_interruption_unreadable_measurement_and_private_text(self):
        from tools import returned
        report = report_text(only=('blind',), blind=dict(stop='update', opened__cog='unmeasurable',
                             error_text='private', opened__shape1__name='private'))
        (self.folder/REPORT).write_text(report)
        shutil.copy(SHIPPED/BY_KEY['blind'].file, self.folder/'features_blind_stopped.CATPart')
        result = returned.check(self.folder)
        self.assertNotIn('private', json.dumps(result))
        row = result['reports']['features']['rungs']['blind']
        self.assertEqual(row['first_failed_step'], 'update')
        self.assertIsNone(row['opened']['center'])
        self.assertIsNone(row['updated']['center'])
        self.assertEqual(result['missing_files'], ['features_blind.CATPart'])
        stopped = result['offline']['features_blind_stopped.CATPart']
        self.assertTrue(stopped['stopped'])
        self.assertIsNone(stopped['checks']['geometry']['matches'])

    def test_malformed_report_and_refused_files(self):
        from tools import returned
        (self.folder/REPORT).write_text(report_text()+'rect.begin=1\n')
        (self.folder/'features_rect.CATPart').write_bytes(b'V5_CFV2\x00'+bytes(64))
        (self.folder/'features_thread.CATPart').symlink_to(SHIPPED/BY_KEY['thread'].file)
        found = returned.check(self.folder)
        self.assertEqual(found['reports']['features']['status'], 'invalid')
        self.assertEqual(found['offline']['features_rect.CATPart']['status'], 'invalid_container')
        self.assertEqual(found['offline']['features_thread.CATPart']['status'], 'refused')


if __name__ == '__main__':
    main()
