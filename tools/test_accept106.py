"""H-106 acceptance macro. No CATIA session ran. The engine tests need cscript or Wine."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase, main

from tools import accept106
from tools.accept106 import EDITED, FRESH, REOPENED, REPORT, RESTART, check, emit, judge, parse_report
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine, procedures
from tools.twin96 import Design, Refused

ROOT = Path(__file__).resolve().parents[1]
K511 = ROOT/'examples/native/K5_11.CATPart'
# Members of the file system object and the error object beyond those of the twin macro.
EXTRA = {'FileExists', 'GetExtensionName', 'GetFileName', 'GetParentFolderName', 'GetFile', 'Size',
         'OpenTextFile', 'ReadAll', 'Description'}
# The acceptance macro must not build or constrain anything.
BUILDERS = ('Documents.Add', 'AddMonoEltCst', 'AddNewPad', 'AddNewPocket', 'OpenEdition', 'CloseEdition',
            'CreateLine', 'CreateClosedCircle', 'CenterPoint', 'Inactivate', 'InWorkObject', 'PartNumber',
            'CreateTextFile', 'radius.Mode =')


def text(host='catia'):
    return emit(Design(), host).decode('ascii')


def report_text(phase='first', scale=1, unit=1e-9, stop=None, **changes):
    """A report as the macro would write it if every step held. stop cuts it before a key."""
    design = Design()
    v0, z0 = design.solid(design.radius)
    v1, z1 = design.solid(design.edit)
    rows = [('schema', accept106.SCHEMA), ('host', 'catia'), ('design', '140.0 80.0 16.0 15.0 10.0 18.0'),
            ('phase', phase), ('catia.version', 5), ('catia.release', 21), ('catia.service_pack', 0)]

    def snapshot(name, dimension, radius, volume, z, stale=False):
        values = dict(constraints=1, constraint_type=14, constraint_mode=0, constraint_status=0,
                      dimension=dimension*scale, circle_radius=radius, pad_height=16, pocket_depth=10,
                      sketch_up_to_date=str(not stale).lower(), pad_up_to_date='true',
                      pocket_up_to_date=str(not stale).lower(), pad_inactive='false', pocket_inactive='false',
                      volume=volume*unit, cog=f'0 0 {z!r}')
        return [(f'{name}.{k}', v) for k, v in values.items()]

    if phase == 'first':
        rows += [('file.bytes', 60818), ('mark.open', 'begin'), ('open', 'done'), ('mark.tree', 'begin'),
                 ('tree.shapes', 2), ('tree.sketches', 2), ('tree.pad', 'true'), ('tree.pocket', 'true')]
        rows += snapshot('opened', 15, 15, v0, z0)
        rows += [('mark.first_update', 'begin'), ('first_update', 'done')]+snapshot('updated', 15, 15, v0, z0)
        rows += [('volume_source', 'spa'), ('dimension_scale', scale), ('mark.edit', 'begin'), ('edit', 'done')]
        rows += snapshot('pending', 18, 15, v0, z0, stale=True)
        rows += [('mark.edit_update', 'begin'), ('edit_update', 'done')]+snapshot('edited', 18, 18, v1, z1)
        rows += [('mark.save', 'begin'), ('save', 'done'), ('mark.reopen', 'begin'), ('reopen', 'done')]
        rows += snapshot('reopened', 18, 18, v1, z1)
        rows += [('mark.reopen_update', 'begin'), ('reopen_update', 'done')]
        rows += snapshot('reopened_updated', 18, 18, v1, z1)
        rows += [('mark.resave', 'begin'), ('resave', 'done')]
    else:
        rows += [('mark.fresh_open', 'begin'), ('fresh_open', 'done')]+snapshot('fresh', 18, 18, v1, z1)
        rows += [('mark.fresh_update', 'begin'), ('fresh_update', 'done')]
        rows += snapshot('fresh_updated', 18, 18, v1, z1)
        rows += [('volume_source', 'spa'), ('mark.fresh_save', 'begin'), ('fresh_save', 'done')]
    rows.append(('result', 'complete'))
    if stop is not None:
        rows = rows[:[k for k, _ in rows].index(stop)]
    data = dict(rows)
    data.update({k.replace('__', '.'): v for k, v in changes.items()})
    return ''.join(f'{k}={v}\n' for k, v in data.items() if v is not None)


def verdict(**options):
    found = judge(parse_report(report_text(**options)))
    return found['passed'], found['first_failed_step']


class EmitTests(TestCase):
    def test_shipped_macros_reproduce(self):
        sums = dict(reversed(line.split('  ')) for line in
                    (accept106.SHIPPED/'SHA256SUMS').read_text(encoding='ascii').splitlines())
        recorded = json.loads((ROOT/'state/h106.json').read_text(encoding='utf8'))
        self.assertEqual(recorded, json.loads(json.dumps(accept106.summary())))
        for host, name in accept106.HOSTS.items():
            raw = emit(Design(), host)
            self.assertEqual((accept106.SHIPPED/name).read_bytes(), raw)
            self.assertEqual(sums[name], recorded['hosts'][host]['sha256'])
            self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))
        self.assertFalse(recorded['catia_tested'])

    def test_only_reviewed_members(self):
        for host in accept106.HOSTS:
            source = '\n'.join(l for l in text(host).splitlines() if not l.startswith("'"))
            source = re.sub(r'"[^"]*"', '""', source)
            used = set(re.findall(r'(?<=[\w)])\.([A-Z]\w*)', source))
            self.assertLessEqual(used-HOST-EXTRA, set(MEMBERS), host)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member in used-HOST-EXTRA:
            code = (base/MEMBERS[member]).read_text(encoding='utf8')
            self.assertRegex(code, r'\.'+member+r'\b', member)

    def test_it_builds_nothing_and_changes_one_value(self):
        for host in accept106.HOSTS:
            source = text(host)
            for token in FORBIDDEN+BUILDERS:
                self.assertNotIn(token, source, token)
            self.assertEqual(source.count('CreateObject('), 1)
            self.assertEqual(re.findall(r'\.Value = (.*)\r', source), ['18.0 * DimScale'])
            self.assertEqual(re.findall(r'doc\.SaveAs (.*)\r', source),
                             [f'Fso.BuildPath(Folder, "{name}")' for name in (EDITED, REOPENED, FRESH)])
            self.assertEqual(re.findall(r'Documents\.Open\((.*)\)\r', source),
                             ['Original', f'Fso.BuildPath(Folder, "{EDITED}")',
                              f'Fso.BuildPath(Folder, "{EDITED}")'])
            # The report is appended line by line. The only other file access reads the first report.
            self.assertEqual(sorted(re.findall(r'OpenTextFile\((.*)\)\r', source)),
                             [f'Fso.BuildPath(Folder, "{REPORT}"), 1', 'ReportPath, 8, True'])

    def test_order_of_operations(self):
        source = text()
        procs = procedures(source)
        body = '\n'.join(procs['CATMain']['body'])
        guards = ['Original = ""', 'Not Fso.FileExists(Original)', '<> "catpart"', '= "accept_"',
                  'Not KnownSize(', 'SubFolders.Count <> 0', 'CATIA.Documents.Count <> 0', 'Files.Count', 'Note "schema"']
        places = [body.index(g) for g in guards]
        self.assertEqual(places, sorted(places))
        first = '\n'.join(procs['RunFirst']['body'])
        order = ['Mark "open"', 'Documents.Open(Original)', 'Snapshot "opened"', 'Halt "feature_missing"',
                 'Mark "first_update"', 'part.Update', 'Snapshot "updated"', 'Halt "radius_not_driving"',
                 'Halt "dimension_mismatch"', 'Mark "edit"', '.Value = ', 'Snapshot "pending"',
                 'Mark "edit_update"', 'Snapshot "edited"', 'Mark "save"', 'doc.SaveAs', 'doc.Close',
                 'Mark "reopen"', 'Snapshot "reopened"', 'Mark "reopen_update"', 'Snapshot "reopened_updated"',
                 'Mark "resave"', 'Finished = True']
        places = [first.index(step) for step in order]
        self.assertEqual(places, sorted(places))
        # Every action that can fail or crash has its mark on the line before.
        lines = [line.strip() for line in procs['RunFirst']['body']+procs['RunRestart']['body']]
        for i, line in enumerate(lines):
            if re.search(r'Documents\.Open|\.Update$|\.SaveAs |\.Value = ', line):
                self.assertTrue(lines[i-1].startswith('Mark "'), line)
        self.assertEqual(len(re.findall(r'Snapshot "', source)), 8)

    def test_both_hosts_share_everything_but_the_host_section(self):
        a, b = text('catia').split('\r\n'), text('wsh').split('\r\n')
        common = [line for line in a if line in b]
        self.assertGreater(len(common), 395)
        self.assertEqual(b[-2:], ['CATMain', ''])
        self.assertIn(BIND, b)
        self.assertNotIn(BIND, a)


class JudgeTests(TestCase):
    def test_a_complete_report_passes(self):
        for scale in (1, 2):
            for unit in (1e-9, 1):
                found = judge(parse_report(report_text(scale=scale, unit=unit)))
                self.assertTrue(found['passed'], (scale, unit))
                self.assertEqual([s['step'] for s in found['steps']],
                                 ['open', 'tree', 'stored_solid', 'first_update', 'driving_radius', 'edit',
                                  'edit_update', 'save', 'reopen', 'reopen_update', 'resave'])
                self.assertEqual(found['measured']['edited'],
                                 dict(diameter_mm=36.0, depth_mm=10.0, roof_mm=6.0, centre_mm=[0.0, 0.0]))
                self.assertEqual(found['measured']['opened'],
                                 dict(diameter_mm=30.0, depth_mm=10.0, roof_mm=6.0, centre_mm=[0.0, 0.0]))
        fresh = judge(parse_report(report_text('restart')))
        self.assertTrue(fresh['passed'])
        self.assertEqual([s['step'] for s in fresh['steps']], ['fresh_open', 'fresh_update', 'fresh_save'])

    def test_the_first_failing_step_is_named(self):
        old = Design().solid(15)[0]*1e-9
        cases = {
            'open': dict(stop='open'),
            'tree': dict(tree__pad='false'),
            'stored_solid': dict(opened__volume=old*1.01),
            'first_update': dict(stop='first_update'),
            'driving_radius': dict(updated__constraint_mode=1),
            'edit': dict(pending__dimension=15),
            'edit_update': dict(edited__volume=old),
            'save': dict(stop='save'),
            'reopen': dict(reopened__circle_radius=15),
            'reopen_update': dict(reopened_updated__volume='unmeasurable'),
            'resave': dict(stop='resave'),
        }
        for step, options in cases.items():
            with self.subTest(step=step):
                self.assertEqual(verdict(**options), (False, step))
        self.assertEqual(verdict(updated__constraints=0), (False, 'driving_radius'))
        self.assertEqual(verdict(dimension_scale=0), (False, 'driving_radius'))
        self.assertEqual(verdict(edited__pocket_depth=12), (False, 'edit_update'))
        self.assertEqual(verdict(edited__pocket_up_to_date='false'), (False, 'edit_update'))
        self.assertEqual(verdict(phase='restart', fresh__volume=old), (False, 'fresh_open'))
        self.assertEqual(verdict(phase='restart', stop='fresh_update'), (False, 'fresh_update'))
        # A pocket that moved is reported apart from its radius, in millimetres or metres.
        z = Design().solid(18)[1]
        moved = judge(parse_report(report_text(edited__cog=f'-0.1204 0 {z!r}')))
        self.assertEqual(moved['first_failed_step'], 'edit_update')
        self.assertEqual([f.split(':')[0] for f in moved['steps'][6]['findings']], ['edited.centre'])
        self.assertEqual(moved['measured']['edited']['centre_mm'], [1.9993, 0.0])
        self.assertEqual(verdict(edited__cog=f'-0.0001204 0 {z/1000!r}', unit=1e-9), (False, 'edit_update'))
        # Flags before the first update are observations. A stale flag there fails nothing.
        self.assertEqual(verdict(opened__pocket_up_to_date='false'), (True, None))
        # A centroid that cannot be measured leaves the volume to decide.
        self.assertEqual(verdict(edited__cog='unmeasurable'), (True, None))

    def test_pending_and_saved_radius_have_different_requirements(self):
        pending = judge(parse_report(report_text(pending__constraint_status='unreadable')))
        self.assertEqual(pending['radius_checks']['pending'], dict(dimension=True))
        self.assertTrue(pending['passed'])
        self.assertEqual(verdict(pending__dimension=None), (False, 'edit'))
        saved = judge(parse_report(report_text(reopened__constraint_mode=1, reopened_updated__constraint_mode=0)))
        self.assertEqual(saved['first_failed_step'], 'reopen')
        self.assertFalse(saved['radius_checks']['reopened']['constraint_mode'])
        self.assertTrue(saved['radius_checks']['reopened_updated']['constraint_mode'])
        self.assertEqual(verdict(phase='restart', fresh_updated__constraint_status=None), (False, 'fresh_update'))

    def test_missing_count_keeps_the_independent_measurement(self):
        found = judge(parse_report(report_text(updated__constraints=None)))
        self.assertEqual(found['first_failed_step'], 'driving_radius')
        self.assertIsNone(found['radius_checks']['updated']['constraints'])
        self.assertEqual(found['measured']['updated']['diameter_mm'], 30)
        self.assertTrue(found['radius_checks']['updated']['dimension'])

    def test_restart_needs_one_consistent_dimension_scale(self):
        for scale in (1, 2):
            self.assertEqual(verdict(phase='restart', scale=scale), (True, None))
            self.assertEqual(verdict(phase='restart', scale=scale, fresh_updated__dimension=18*(3-scale)),
                             (False, 'fresh_update'))

    def test_a_crash_leaves_its_step(self):
        found = judge(parse_report(report_text(stop='open')))
        self.assertEqual((found['result'], found['last_mark'], found['first_failed_step']),
                         ('no_result_line', 'open', 'open'))
        found = judge(parse_report(report_text(stop='edit_update')))
        self.assertEqual((found['last_mark'], found['first_failed_step']), ('edit_update', 'edit_update'))

    def test_malformed_reports_are_refused(self):
        good = report_text()
        for bad in (good.replace('catre.accept/1', 'catre.accept/2'), good+'open=done\n', 'no equals sign\n',
                    good.replace('phase=first', 'phase=third'), good.replace('design=140.0', 'design=x'),
                    good+'x'*70000, good.replace('open=done', 'Open=done')):
            with self.assertRaises(Refused):
                judge(parse_report(bad))

    def test_check_reads_a_folder_without_naming_it(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'secret-place'
            folder.mkdir()
            shutil.copy(K511, folder/'my part.CATPart')
            with self.assertRaises(Refused):
                check(folder)
            (folder/REPORT).write_text(report_text(), encoding='ascii')
            (folder/EDITED).write_bytes(b'V5_CFV2 as CATIA would start it')
            (folder/REOPENED).write_bytes(b'V5_CFV2 as CATIA would start it')
            found = check(folder)
            self.assertEqual((found['candidate'], found['candidate_bytes'], found['reported_bytes']),
                             ('K5_11.CATPart', 60818, 60818))
            self.assertEqual((found['saved_by_catia'], found['native_edit_in_session'],
                              found['native_edit_after_restart']), (True, True, None))
            self.assertNotIn('secret', json.dumps(found))
            self.assertNotIn('my part', json.dumps(found))
            (folder/RESTART).write_text(report_text('restart'), encoding='ascii')
            (folder/FRESH).write_bytes(b'V5_CFV2 as CATIA would start it')
            self.assertTrue(check(folder)['native_edit_after_restart'])
            # A stand-in saves text. That never counts as a CATIA run.
            (folder/FRESH).write_bytes(b'candidate=Boolean:True\n')
            found = check(folder)
            self.assertEqual((found['saved_by_catia'], found['native_edit_in_session'],
                              found['native_edit_after_restart']), (False, False, False))
            (folder/'my part.CATPart').write_bytes(b'V5_CFV2 something else')
            self.assertEqual(check(folder)['candidate'], 'unknown')
            (folder/'second.CATPart').write_bytes(b'x')
            with self.assertRaises(Refused):
                check(folder)

    def test_known_candidates(self):
        names = set(accept106.known().values())
        self.assertEqual(set(accept106.SIZES), names)
        for name in ('K5_7', 'K5_9', 'K5_11'):
            self.assertEqual((ROOT/'examples/native'/(name+'.CATPart')).stat().st_size,
                             accept106.SIZES[name+'.CATPart'])
        for name, note, key in (('K5_12', 'h099', 'k512'), ('K5_13', 'h101', 'k513')):
            recorded = json.loads((ROOT/'state'/(note+'.json')).read_text(encoding='utf8'))
            self.assertEqual(recorded[key]['bytes'], accept106.SIZES[name+'.CATPart'])
        source = text()
        self.assertEqual(sorted(map(int, re.findall(r'If bytes = (\d+) Then', source))),
                         sorted(set(accept106.SIZES.values())))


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
        cls.harness = cls.work/'harness.vbs'
        cls.harness.write_bytes((mock+macro.replace(BIND, 'Set CATIA = NewMockApplication()')).encode('ascii'))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def execute(cls, script, *args):
        env = dict(os.environ, WINEDEBUG='-all')
        done = subprocess.run([*cls.command, '//nologo', cls.native(script), *args], capture_output=True,
                              text=True, timeout=180, env=env, cwd=cls.work)
        return done.stdout or done.stderr          # a script that does not compile says so there

    def run_macro(self, scenario='', name=None, part='K5_11.CATPart', prepare=None, again=False):
        folder = self.work/(name or scenario or 'default')
        if not again:
            folder.mkdir()
            shutil.copy(K511, folder/part)
            if prepare:
                prepare(folder)
        said = self.execute(self.harness, self.native(folder/part), *([scenario] if scenario else []))
        return folder, said

    def test_complete_run_and_restart(self):
        folder, said = self.run_macro(name='secret-folder')
        self.assertIn('Done. Send accept_report.txt.', said)
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         sorted(['K5_11.CATPart', REPORT, EDITED, REOPENED]))
        report = (folder/REPORT).read_text(encoding='ascii')
        self.assertNotIn('secret', report)
        found = check(folder)
        self.assertEqual((found['in_session']['passed'], found['in_session']['host'], found['candidate']),
                         (True, 'wsh', 'K5_11.CATPart'))
        self.assertEqual(found['in_session']['catia'], dict(version='5', release='21', service_pack='0'))
        self.assertEqual(found['in_session']['measured']['reopened_updated'],
                         dict(diameter_mm=36.0, depth_mm=10.0, roof_mm=6.0, centre_mm=[0.0, 0.0]))
        self.assertEqual(found['in_session']['states']['pending']['pocket_up_to_date'], False)
        # The stand-in saves text files, so the run never counts as CATIA.
        self.assertEqual((found['saved_by_catia'], found['native_edit_in_session']), (False, False))
        self.assertIsNone(found['fresh_session'])
        folder, said = self.run_macro(name='secret-folder', again=True)
        self.assertIn(f'Done. Send {REPORT} and {RESTART}.', said)
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         sorted(['K5_11.CATPart', REPORT, EDITED, REOPENED, RESTART, FRESH]))
        self.assertTrue(check(folder)['fresh_session']['passed'])
        # A third run finds a folder it does not know and touches nothing.
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        self.assertIn('Nothing was done.', self.run_macro(name='secret-folder', again=True)[1])
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_each_failure_ends_at_its_step(self):
        cases = {
            'open_fails': ('stopped', 'open', 'operation_failed', 'open'),
            'crash_on_open': ('no_result_line', None, None, 'open'),
            'no_tree': ('stopped', 'tree', 'feature_missing', 'tree'),
            'update_fails': ('stopped', 'first_update', 'operation_failed', 'first_update'),
            'reference_radius': ('stopped', 'radius', 'radius_not_driving', 'driving_radius'),
            'radius_missing': ('stopped', 'radius', 'radius_missing_or_ambiguous', 'driving_radius'),
            'fail_update_of_edit': ('stopped', 'edit_update', 'operation_failed', 'edit_update'),
            'edit_ignored': ('complete', None, None, 'edit_update'),
            'centre_moves': ('complete', None, None, 'edit_update'),
            'reopen_loses_edit': ('complete', None, None, 'reopen'),
            'stale_on_open': ('complete', None, None, None),
            'diameter': ('complete', None, None, None),
            'no_spa': ('complete', None, None, None),
        }
        for scenario, want in cases.items():
            with self.subTest(scenario=scenario):
                folder, said = self.run_macro(scenario)
                found = check(folder)['in_session']
                self.assertEqual((found['result'], found['stage'], found['reason'], found['first_failed_step']), want)
                if found['result'] == 'stopped':
                    self.assertIn(f'Stopped at {want[1]}.', said)
                    self.assertFalse((folder/REOPENED).exists())
        self.assertEqual(check(self.work/'diameter')['in_session']['dimension_scale'], 2)
        moved = check(self.work/'centre_moves')['in_session']
        self.assertEqual(moved['measured']['edited']['centre_mm'], [2.0, 0.0])
        self.assertEqual([f.split(':')[0] for f in moved['steps'][6]['findings']], ['edited.centre'])
        self.assertEqual(check(self.work/'no_spa')['in_session']['volume_source'], 'analyze')
        self.assertEqual(check(self.work/'stale_on_open')['in_session']['states']['opened']['pocket_up_to_date'],
                         False)
        self.assertEqual(check(self.work/'open_fails')['in_session']['error_number'], '1041')
        self.assertEqual(check(self.work/'crash_on_open')['in_session']['last_mark'], 'open')

    def test_refuses_before_touching_anything(self):
        def extra(folder):
            (folder/'notes.txt').write_text('mine', encoding='ascii')

        def nested(folder):
            (folder/'sub').mkdir()

        cases = (('busy', 'K5_11.CATPart', None, 'Close all CATIA documents first.'),
                 ('', 'K5_11.CATPart', extra, 'must lie alone'),
                 ('', 'K5_11.CATPart', nested, 'must lie alone'),
                 ('', 'accept_copy.CATPart', None, 'not a copy that this macro saved'),
                 ('', 'K5_11.txt', None, 'not a CATPart'),
                 ('', 'other.CATPart', lambda folder: (folder/'other.CATPart').write_bytes(b'V5_CFV2 mine'),
                  'not the size of a generated test part'))
        for i, (scenario, part, prepare, message) in enumerate(cases):
            with self.subTest(case=i):
                folder, said = self.run_macro(scenario, name=f'refuse{i}', part=part, prepare=prepare)
                self.assertIn(message, said)
                self.assertIn('Nothing was done.', said)
                self.assertFalse((folder/REPORT).exists())
                self.assertFalse((folder/EDITED).exists())
        said = self.execute(self.harness, self.native(self.work/'refuse0'/'absent.CATPart'))
        self.assertIn('does not exist', said)
        self.assertIn('No file given', self.execute(self.harness))


if __name__ == '__main__':
    main()
