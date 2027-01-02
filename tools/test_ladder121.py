"""H-121 ladder macro. No CATIA session ran. The engine tests need cscript or Wine."""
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

from tools import ladder121
from tools.ladder121 import BUNDLE, BY_KEY, HOSTS, REPORT, RUNGS, SHIPPED, check, emit, expected, judge, parse_report
from tools.test_accept106 import BUILDERS, EXTRA
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine
from tools.twin96 import Design, Refused

# One member beyond those of the acceptance macro: the report is read back to resume after a crash.
MORE = {'AtEndOfStream'}


def text(host='catia'):
    return emit(Design(), host).decode('ascii')


def rung_rows(rung, *, stop=None, **changes):
    """The lines of one rung as the macro writes them if every step holds. stop cuts before a key."""
    design, k = Design(), rung.key
    rows = [(f'{k}.begin', rung.bytes), (f'{k}.mark.open', 'begin'), (f'{k}.open', 'done'),
            (f'{k}.tree.shapes', 2 if rung.pocket else 1), (f'{k}.tree.sketches', 2 if rung.pocket else 1),
            (f'{k}.tree.pad', 'true'), (f'{k}.tree.pocket', str(bool(rung.pocket)).lower())]

    def snapshot(name, dimension, radius, stale=False):
        volume, z = expected(rung, radius, design)
        depth = {None: None, 'through': design.height, 'blind': design.cut}[rung.pocket]
        values = dict(constraints=int(rung.radius), constraint_type=14 if rung.radius else None,
                      constraint_mode=0 if rung.radius else None, constraint_status=0 if rung.radius else None,
                      dimension=dimension if rung.radius else None,
                      circle_radius=radius if rung.pocket else None, pad_height=16, pocket_depth=depth,
                      sketch_up_to_date=str(not stale).lower() if rung.pocket else None, pad_up_to_date='true',
                      pocket_up_to_date=str(not stale).lower() if rung.pocket else None, pad_inactive='false',
                      pocket_inactive='false' if rung.pocket else None, volume=volume*1e-9, cog=f'0 0 {z!r}')
        return [(f'{k}.{name}.{key}', v) for key, v in values.items() if v is not None]

    rows += snapshot('opened', 15, 15)
    rows += [(f'{k}.mark.first_update', 'begin'), (f'{k}.first_update', 'done')]+snapshot('updated', 15, 15)
    if rung.radius:
        rows += [(f'{k}.dimension_scale', 1), (f'{k}.mark.edit', 'begin'), (f'{k}.edit', 'done')]
        rows += snapshot('pending', 18, 15, stale=True)
        rows += [(f'{k}.mark.edit_update', 'begin'), (f'{k}.edit_update', 'done')]+snapshot('edited', 18, 18)
    rows += [(f'{k}.mark.save', 'begin'), (f'{k}.save', 'done'), (f'{k}.end', 'complete')]
    if stop is not None:
        rows = rows[:[key for key, _ in rows].index(f'{k}.{stop}')]
    data = dict(rows)
    data.update({f'{k}.'+key.replace('__', '.'): v for key, v in changes.items()})
    return [(key, v) for key, v in data.items() if v is not None]


def report_text(only=None, **per_rung):
    """A whole report. per_rung maps a rung key to the options of rung_rows."""
    rows = [('schema', ladder121.SCHEMA), ('host', 'catia'), ('design', '140.0 80.0 16.0 15.0 10.0 18.0'),
            ('s1.session', 'begin'), ('s1.catia.version', 5), ('s1.catia.release', 21),
            ('s1.catia.service_pack', 0)]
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
            self.assertEqual((SHIPPED/name).read_bytes(), emit(Design(), host), name)
        self.assertEqual((SHIPPED/BUNDLE).read_bytes(), ladder121.bundle())
        for name, digest in sums.items():
            self.assertEqual(sha256((SHIPPED/name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(set(sums), {r.file for r in RUNGS if r.built_here} | set(HOSTS.values()) | {BUNDLE})
        for rung in RUNGS:
            self.assertEqual((rung.folder/rung.file).stat().st_size, rung.bytes, rung.key)
            self.assertEqual(sha256((rung.folder/rung.file).read_bytes()).hexdigest(),
                             ladder121.known()[rung.file], rung.key)

    def test_the_record_matches(self):
        stored = json.loads((ladder121.ROOT/'state/h121.json').read_text(encoding='ascii'))
        fresh = ladder121.summary()
        self.assertEqual({k: stored[k] for k in fresh}, fresh)
        self.assertIs(stored['catia_tested'], False)
        self.assertIs(stored['offline']['stand_in']['counts_as_catia_run'], False)

    def test_generated_rungs_reproduce(self):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed for the display')
        for rung in RUNGS:
            if rung.built_here:
                self.assertEqual(ladder121.build(rung.key), (SHIPPED/rung.file).read_bytes(), rung.key)
        with self.assertRaises(Refused):
            ladder121.build('k513')

    def test_the_bundle_holds_the_parts_and_the_macros(self):
        with zipfile.ZipFile(io.BytesIO(ladder121.bundle())) as archive:
            names = archive.namelist()
            self.assertEqual(names, [r.file for r in RUNGS]+list(HOSTS.values())+['README.txt'])
            for rung in RUNGS:
                self.assertEqual(archive.read(rung.file), (rung.folder/rung.file).read_bytes())
            note = archive.read('README.txt').decode('ascii')
        for rung in RUNGS:
            self.assertIn(f'{ladder121.known()[rung.file]}  {rung.file}', note)

    def test_the_climb_comes_before_the_controls(self):
        flags = [r.control for r in RUNGS]
        self.assertEqual(flags, sorted(flags))
        self.assertEqual([r.key for r in RUNGS if not r.control], ['l1', 'l2', 'l3', 'k513'])
        # Only the last rung of the climb and the controls carry the radius that the macro edits.
        self.assertEqual([r.key for r in RUNGS if r.radius], ['k513', 'k512', 'k511', 'k59'])
        self.assertEqual(len({r.file for r in RUNGS}), len(RUNGS))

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

    def test_it_builds_nothing_and_changes_one_value(self):
        for host in HOSTS:
            source = text(host)
            for word in FORBIDDEN:
                self.assertNotIn(word, source, word)
            for word in BUILDERS:
                if word != 'CreateTextFile':
                    self.assertNotIn(word, source, word)
            self.assertEqual(source.count('.Value = '), 1)
            self.assertEqual(source.count('.Open('), 1)
            self.assertEqual(source.count('.SaveAs '), 2)
            self.assertTrue(all(ord(c) < 127 for c in source))
            self.assertEqual(source.count('\r\n'), source.count('\n'))

    def test_a_failure_cannot_end_the_run(self):
        lines = text().splitlines()
        body = lines[lines.index('Sub Rung(id, file, pocket, radius)'):]
        body = body[:body.index('End Sub')]
        call = body.index('    RungBody id, path, pocket, radius')
        self.assertEqual(body[call-1], '    On Error Resume Next')
        self.assertEqual(body[call+3], '    On Error GoTo 0')
        # The begin line is on disk before the part is opened.
        self.assertLess(body.index('    Note id & ".begin", Num(Fso.GetFile(path).Size)'), call)

    def test_both_hosts_share_everything_but_the_host_section(self):
        catia, wsh = (text(h).splitlines() for h in ('catia', 'wsh'))
        shared = [l for l in catia[catia.index('Sub CATMain()'):] if 'Note "host"' not in l]
        self.assertEqual(shared, [l for l in wsh[wsh.index('Sub CATMain()'):-2] if 'Note "host"' not in l])


class JudgeTests(TestCase):
    def test_a_complete_report_passes(self):
        found = verdict()
        self.assertEqual(found['climb_passed'], ['l1', 'l2', 'l3', 'k513'])
        self.assertEqual(found['highest_rung_passed'], 'k513')
        self.assertIsNone(found['first_break'])
        self.assertEqual(found['controls'], {'k512': 'passed', 'k511': 'passed', 'k59': 'passed'})
        self.assertEqual(found['catia'], {'version': '5', 'release': '21', 'service_pack': '0'})
        self.assertEqual(found['rungs'][1]['measured']['depth_mm'], 16.0)
        self.assertEqual(found['rungs'][3]['measured']['diameter_mm'], 36.0)

    def test_the_first_break_is_the_lowest_rung_that_fails(self):
        cases = {
            ('l1', 'open'): dict(l1=dict(stop='open')),
            ('l1', 'stored_solid'): dict(l1=dict(opened__volume=1e-4)),
            ('l2', 'tree'): dict(l2=dict(tree__pocket='false')),
            ('l2', 'first_update'): dict(l2=dict(updated__pocket_up_to_date='false')),
            ('l3', 'stored_solid'): dict(l3=dict(opened__pocket_depth=16)),
            ('l3', 'first_update'): dict(l3=dict(stop='first_update')),
            ('k513', 'driving_radius'): dict(k513=dict(updated__constraint_mode=1)),
            ('k513', 'edit_update'): dict(k513=dict(edited__circle_radius=15)),
            ('k513', 'save'): dict(k513=dict(stop='save')),
        }
        for (rung, step), options in cases.items():
            found = verdict(**options)
            self.assertEqual((found['first_break']['rung'], found['first_break']['step']), (rung, step))
            self.assertEqual(found['first_break']['adds'], BY_KEY[rung].adds)
        # Rungs above a break are still judged. A break below does not hide a pass above.
        found = verdict(l2=dict(stop='first_update'))
        self.assertEqual(found['climb_passed'], ['l1', 'l3', 'k513'])
        self.assertEqual(found['highest_rung_passed'], 'k513')
        self.assertEqual(found['first_break']['rung'], 'l2')

    def test_controls_do_not_move_the_break(self):
        found = verdict(k511=dict(stop='first_update'), k59=dict(stop='open'))
        self.assertIsNone(found['first_break'])
        self.assertEqual(found['controls'], {'k512': 'passed', 'k511': 'first_update', 'k59': 'open'})

    def test_radius_is_required_only_on_the_four_driven_rungs(self):
        found = verdict(k513=dict(pending__constraint_status=1),
                        k512=dict(edited__constraint_mode=1), k511=dict(updated__dimension=18),
                        k59=dict(edited__dimension='unreadable'))
        self.assertIsNone(found['first_break'])
        self.assertEqual([r['radius_checks'] for r in found['rungs'][:3]], [{}, {}, {}])
        self.assertEqual(found['controls'], dict(k512='edit_update', k511='driving_radius', k59='edit_update'))
        self.assertIsNone(found['rungs'][-1]['radius_checks']['edited']['dimension'])

    def test_a_part_that_is_not_in_the_folder_is_not_judged(self):
        found = verdict(only=('l1', 'k513'))
        self.assertEqual(found['rungs_run'], 2)
        self.assertEqual([r['run'] for r in found['rungs']], [True, False, False, True, False, False, False])
        self.assertEqual(found['climb_passed'], ['l1', 'k513'])

    def test_a_crash_leaves_its_mark(self):
        found = verdict(l3=dict(stop='first_update'))
        rung = found['rungs'][2]
        self.assertEqual((rung['end'], rung['last_mark'], rung['first_failed_step']),
                         ('no_end_line', 'first_update', 'first_update'))

    def test_malformed_reports_are_refused(self):
        good = report_text()
        for bad in (good.replace(ladder121.SCHEMA, 'catre.accept/1'), good+'l1.begin=1\n', good+'no equals\n',
                    good+'Upper=1\n', 'x'*300000):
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
                (folder/f'ladder_{rung.key}.CATPart').write_bytes(b'V5_CFV2\0'+b'\0'*64)
            found = check(folder)
            self.assertTrue(found['saved_by_catia'])
            self.assertTrue(all(r['original_matches_digest'] for r in found['rungs']))
            self.assertNotIn('tester_name', str(found))
            # A stand-in writes text files. They never count as a CATIA run.
            (folder/'ladder_l1.CATPart').write_text('pad_height=Double:16\n', encoding='ascii')
            self.assertFalse(check(folder)['saved_by_catia'])
            (folder/'L1_block.CATPart').write_bytes(b'V5_CFV2\0')
            self.assertIs(check(folder)['rungs'][0]['original_matches_digest'], False)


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
        self.assertEqual(found['result'], 'complete')
        self.assertEqual(found['climb_passed'], ['l1', 'l2', 'l3', 'k513'])
        self.assertIsNone(found['first_break'])
        self.assertEqual(found['controls'], {'k512': 'passed', 'k511': 'passed', 'k59': 'passed'})
        self.assertEqual([r['tree']['shapes'] for r in found['rungs']], ['1', '2', '2', '2', '2', '2', '2'])
        self.assertEqual([r['measured'] and r['measured']['depth_mm'] for r in found['rungs']],
                         [None, 16.0, 10.0, 10.0, 10.0, 10.0, 10.0])
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         sorted([r.file for r in RUNGS]+[f'ladder_{r.key}.CATPart' for r in RUNGS]+[REPORT]))
        # The stand-in is not CATIA and its files never count as a native save.
        self.assertFalse(found['saved_by_catia'])
        # A complete folder is left alone.
        before = (folder/REPORT).read_bytes()
        _, said = self.run_macro('complete', again=True)
        self.assertIn('complete run', said)
        self.assertEqual((folder/REPORT).read_bytes(), before)

    def test_a_failing_part_does_not_end_the_run(self):
        cases = {'rung:L1_:no_tree': ('l1', 'tree'), 'rung:L2_:update_fails': ('l2', 'first_update'),
                 'rung:L3_:open_fails': ('l3', 'open'), 'rung:K5_13:edit_ignored': ('k513', 'edit_update'),
                 'rung:K5_13:reference_radius': ('k513', 'driving_radius')}
        for i, (scenario, (rung, step)) in enumerate(cases.items()):
            folder, said = self.run_macro(f'fail{i}', scenario)
            found = check(folder)
            self.assertEqual(found['result'], 'complete', scenario)
            self.assertEqual((found['first_break']['rung'], found['first_break']['step']), (rung, step), scenario)
            climb = [r.key for r in RUNGS if not r.control and r.key != rung]
            self.assertEqual(found['climb_passed'], climb, scenario)
            self.assertEqual(set(found['controls'].values()), {'passed'}, scenario)

    def test_a_stale_part_that_updates_is_reported_and_passes(self):
        folder, _ = self.run_macro('stale', 'rung:K5_13:stale_on_open', only=('l1', 'k513'))
        found = check(folder)
        self.assertIsNone(found['first_break'])
        flags = found['rungs'][3]['flags_on_open']
        self.assertEqual((flags['sketch_up_to_date'], flags['pocket_up_to_date']), (False, False))

    def test_a_failing_control_is_reported_apart(self):
        folder, _ = self.run_macro('control', 'rung:K5_11:update_fails')
        found = check(folder)
        self.assertIsNone(found['first_break'])
        self.assertEqual(found['controls'], {'k512': 'passed', 'k511': 'first_update', 'k59': 'passed'})
        entry = next(r for r in found['rungs'] if r['rung'] == 'k511')
        self.assertEqual((entry['end'], entry['stage'], entry['reason']), ('stopped', 'first_update',
                                                                         'operation_failed'))
        self.assertTrue((folder/'ladder_k511_stopped.CATPart').is_file())
        self.assertFalse((folder/'ladder_k511.CATPart').exists())

    def test_a_crash_is_skipped_by_the_next_run(self):
        folder, said = self.run_macro('crash', 'rung:L3_:crash_on_open')
        self.assertNotIn('Done.', said)
        first = check(folder)
        self.assertEqual(first['result'], 'no_result_line')
        self.assertEqual(first['rungs'][2]['last_mark'], 'open')
        self.assertEqual(first['rungs_run'], 3)
        _, said = self.run_macro('crash', again=True)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['result'], found['sessions']), ('complete', 2))
        self.assertEqual(found['rungs'][2]['end'], 'crashed')
        self.assertEqual((found['first_break']['rung'], found['first_break']['step']), ('l3', 'open'))
        self.assertEqual(found['climb_passed'], ['l1', 'l2', 'k513'])
        self.assertEqual(set(found['controls'].values()), {'passed'})

    def test_a_subset_runs(self):
        def kit(folder):
            # The unpacked archive may stay as it is.
            for name in ladder121.KIT:
                (folder/name).write_text('x', encoding='ascii')

        folder, said = self.run_macro('subset', only=('l1', 'k513'), prepare=kit)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['rungs_run'], found['climb_passed']), (2, ['l1', 'k513']))

    def test_refuses_before_touching_anything(self):
        def stranger(folder):
            (folder/'notes.txt').write_text('x', encoding='ascii')

        def resized(folder):
            (folder/'K5_13.CATPart').write_bytes(b'V5_CFV2\0')

        def nested(folder):
            (folder/'sub').mkdir()

        for name, prepare in (('stranger', stranger), ('resized', resized), ('nested', nested)):
            folder, said = self.run_macro(name, prepare=prepare)
            self.assertIn('Nothing was done.', said, name)
            self.assertFalse((folder/REPORT).exists(), name)
        folder, said = self.run_macro('empty', only=())
        self.assertIn('Nothing was done.', said)
        self.assertEqual(list(folder.iterdir()), [])
        said = self.execute(self.harness, self.native(self.work/'missing'))
        self.assertIn('Nothing was done.', said)
        _, said = self.run_macro('busy', 'busy')
        self.assertIn('Nothing was done.', said)


if __name__ == '__main__':
    main()
