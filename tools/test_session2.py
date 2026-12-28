"""H-145 session macro. No CATIA session ran. The engine tests need cscript or Wine and SciPy."""
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase, main

from tools import ablate129, harvest130, session2
from tools.session2 import HOSTS, PAIRS, REPORT, SHIPPED, STATES, cases, check, emit, judge, parse_report
from tools.test_ablate129 import rung_rows
from tools.test_accept106 import EXTRA
from tools.test_harvest130 import BUILT_IN, IN_REACH
from tools.test_harvest130 import NEW as HARVESTED
from tools.test_ladder121 import MORE
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine
from tools.twin96 import Refused

# Two members beyond those of the harvest macro.
NEW = {**HARVESTED, 'Activate': 'mec_mod_interfaces/part.py', 'ValueAsString': 'knowledge_interfaces/parameter.py'}
FIRST, SECOND = cases()


def text(host='catia'):
    return emit(host).decode('ascii')


def state_rows(key, state, volume, centre, saved):
    rows = [(f'{key}.{state}.shapes', 2),
            (f'{key}.{state}.volume', 'unmeasurable' if volume is None else volume*1e-9),
            (f'{key}.{state}.cog', ' '.join(repr(float(c)) for c in centre))]
    return rows+([(f'{key}.{state}.saved', 'done')] if saved else [])


def case_rows(case):
    """The lines of one case as the macro writes them if CATIA does what is predicted."""
    k = case.key
    rows = [(f'{k}.begin', 1)]
    if case.kind == 'ablate':
        rung = ablate129.BY_KEY[case.source]
        for key, value in rung_rows(rung)[1:]:
            rows.append(('a_'+key.replace('.reopened.', '.final.'), value))
        return rows
    if case.kind == 'harvest':
        spec = harvest130.BY_KEY[case.source]
        before, after = spec.built or 1000.0, spec.updated or 900.0
        volumes = dict(built=before, pending=before, updated=after, reopened=after, off=None)
        centres = dict.fromkeys(volumes, (0, 0, 0))
    else:
        pair = PAIRS[case.source if case.kind != 'fresh' else case.source[2:].upper()] \
            if not case.source.startswith('a_') else None
        if pair is None:
            volumes, centres = {'fresh': session2.Design().solid(ablate129.EDIT)[0]}, {'fresh': (0, 0, 8)}
        else:
            old, new = pair['original'], pair['edited']
            if case.kind == 'native':
                which = dict(opened=old, updated=old, pending=old, edited=new, final=new)
            else:
                which = dict.fromkeys([n for n, _ in STATES[case.kind]], new)
            volumes = {n: w['volume_mm3'] for n, w in which.items()}
            centres = {n: w['centroid_mm'] for n, w in which.items()}
    for state, saved in STATES[case.kind]:
        rows += state_rows(k, state, volumes[state], centres[state], saved)
    return rows+[(f'{k}.end', 'complete')]


def report_text(first=FIRST, second=SECOND, change=None):
    rows = [('schema', session2.SCHEMA), ('host', 'catia'), ('s1.session', 'begin'), ('s1.catia.version', 5),
            ('s1.catia.release', 21), ('s1.catia.service_pack', 0), ('s1.run', 'first')]
    for case in first:
        rows += case_rows(case)
    rows += [('first', 'complete'), ('s2.session', 'begin'), ('s2.run', 'second')]
    for case in second:
        rows += case_rows(case)
    rows.append(('result', 'complete'))
    data = dict(rows)
    data.update(change or {})
    return ''.join(f'{k}={v}\n' for k, v in data.items() if v is not None)


class EmitTests(TestCase):
    def test_shipped_macros_reproduce(self):
        sums = dict(reversed(line.split('  ')) for line in
                    (SHIPPED/'SHA256SUMS').read_text(encoding='ascii').splitlines())
        self.assertEqual(set(sums), set(HOSTS.values()))
        for host, name in HOSTS.items():
            self.assertEqual((SHIPPED/name).read_bytes(), emit(host), name)
            self.assertEqual(sha256(emit(host)).hexdigest(), sums[name])

    def test_the_record_matches(self):
        stored = json.loads((session2.ROOT/'state/h145.json').read_text(encoding='ascii'))
        fresh = session2.summary()
        self.assertEqual({k: stored[k] for k in fresh}, fresh)
        self.assertIs(stored['catia_tested'], False)

    def test_the_stages_come_in_their_order(self):
        kinds = [c.kind for c in FIRST]
        # The safest first: what CATIA builds itself, then the pairs, then the parts that disagree on purpose.
        order = [k for i, k in enumerate(kinds) if i == 0 or k != kinds[i-1]]
        self.assertEqual(order[0], 'harvest')
        self.assertEqual(order[-1], 'ablate')
        self.assertEqual(order[1:-1], ['native', 'offline']*len(PAIRS))
        self.assertEqual(kinds.index('native'), len(harvest130.SPECIMENS))
        self.assertEqual(kinds.index('ablate'), len(harvest130.SPECIMENS)+2*len(PAIRS))
        self.assertEqual({c.kind for c in SECOND}, {'fresh'})
        self.assertEqual(len(SECOND), 2*len(PAIRS)+len(ablate129.RUNGS))
        source = text()
        first = source[source.index('Sub FirstRun()'):source.index('Sub SecondRun()')]
        second = source[source.index('Sub SecondRun()'):source.index('Function Strangers()')]
        for case in FIRST:
            self.assertEqual(first.count(f'    Run "{case.key}", "{case.kind}", '), 1, case.key)
        for case in SECOND:
            self.assertEqual(second.count(f'    Run "{case.key}", "fresh", "{case.file}", 0'), 1, case.key)
        self.assertNotIn('"fresh"', first)

    def test_every_pair_is_edited_as_its_record_says(self):
        source = text()
        edits = source[source.index('Sub EditPair(id, doc)'):]
        for name, pair in PAIRS.items():
            access = pair['access']
            block = edits[edits.index(f'        Case "n_{name.lower()}"'):]
            block = block[:block.index('        Case ', 10)]
            self.assertIn(f'Shapes.Item("{access["feature"]}")', block, name)
            if access['kind'] == 'feature_length':
                self.assertIn('.'+access['member']+'\r\n', block, name)
                self.assertIn(f'target.Value = {float(access["to_mm"])!r}', block, name)
            else:
                kind = {'sketch_radius': 14, 'axis_distance': 1}[access['kind']]
                self.assertIn(f'.Sketch, {kind}, {float(access["from_mm"])!r}, {float(access["to_mm"])!r}', block, name)
        self.assertEqual(len(PAIRS), 32)
        self.assertEqual({p['access']['kind'] for p in PAIRS.values()},
                         {'feature_length', 'sketch_radius', 'axis_distance'})

    def test_it_deletes_nothing_and_opens_only_inputs_and_its_own_saves(self):
        for host in HOSTS:
            source = text(host)
            for word in FORBIDDEN:
                self.assertNotIn(word, source.replace('AddNewRemove', ''), word)
            # The inputs, the reopened copy and the copy after a restart.
            self.assertEqual(source.count('.Open('), 3)
            self.assertEqual(source.count('.SaveAs '), 3)
            self.assertTrue(all(ord(c) < 127 for c in source))
            self.assertEqual(source.count('\r\n'), source.count('\n'))
            self.assertLess(max(map(len, source.splitlines())), 1000)

    def test_no_procedure_hides_a_built_in(self):
        names = re.findall(r'^(?:Sub|Function) (\w+)', text(), re.M)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual({n.lower() for n in names} & BUILT_IN, set())

    def test_only_documented_members(self):
        for host in HOSTS:
            source = '\n'.join(l for l in text(host).splitlines() if not l.startswith("'"))
            source = re.sub(r'"[^"]*"', '""', source)
            used = set(re.findall(r'(?<=[\w)])\.([A-Z]\w*)', source))
            self.assertLessEqual(used-HOST-EXTRA-MORE, set(MEMBERS) | set(NEW), host)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member in used-HOST-EXTRA-MORE:
            code = (base/{**MEMBERS, **NEW}[member]).read_text(encoding='utf8')
            self.assertRegex(code, r'\.'+member+r'\b', member)

    def test_both_hosts_share_everything_but_the_host_section(self):
        catia, wsh = (text(h).splitlines() for h in ('catia', 'wsh'))
        shared = [l for l in catia[catia.index('Sub CATMain()'):] if 'Note "host"' not in l]
        self.assertEqual(shared, [l for l in wsh[wsh.index('Sub CATMain()'):-2] if 'Note "host"' not in l])


class JudgeTests(TestCase):
    def test_a_session_in_which_everything_holds(self):
        found = judge(parse_report(report_text()))
        self.assertEqual((found['first_run'], found['result'], found['runs']), ('complete', 'complete',
                                                                                ['first', 'second']))
        self.assertEqual(len(found['harvest']['harvested']), len(harvest130.SPECIMENS))
        self.assertEqual(found['harvest']['volume_findings'], [])
        for key in ('catia_makes_the_edit', 'catia_takes_the_edited_part', 'both', 'hold_after_restart'):
            self.assertEqual(found['pairs'][key], list(PAIRS), key)
        self.assertTrue(found['ablation']['control_as_in_the_first_run'])
        self.assertTrue(all(v is True for v in found['ablation']['conclusions'].values()))
        self.assertTrue(all(v is True for v in found['ablation']['holds_after_restart'].values()))

    def test_one_side_of_a_pair_can_fail_alone(self):
        old, new = PAIRS['E27']['original'], PAIRS['E27']['edited']
        self.assertEqual(old['volume_mm3'], new['volume_mm3'])
        # A move at equal volume: only the signed centroid shows that the edit was not taken.
        found = judge(parse_report(report_text(change={
            'n_e27.edited.cog': ' '.join(map(repr, old['centroid_mm'])),
            'n_e27.final.cog': ' '.join(map(repr, old['centroid_mm']))})))
        self.assertEqual([p for p in PAIRS if p not in found['pairs']['catia_makes_the_edit']], ['E27'])
        self.assertEqual(found['pairs']['catia_takes_the_edited_part'], list(PAIRS))
        case = next(c for c in found['pairs']['cases'] if c['pair'] == 'E27')
        self.assertEqual([f.split(':')[0] for f in case['native']['findings']],
                         ['n_e27.edited.centroid_mm', 'n_e27.final.centroid_mm'])
        # The editor's part is read differently by CATIA.
        found = judge(parse_report(report_text(change={'o_e05.updated.volume': 1e-4})))
        self.assertEqual([p for p in PAIRS if p not in found['pairs']['catia_takes_the_edited_part']], ['E05'])
        self.assertEqual(found['pairs']['catia_makes_the_edit'], list(PAIRS))

    def test_a_pending_state_that_was_updated_by_itself_is_a_finding(self):
        new = PAIRS['E03']['edited']
        found = judge(parse_report(report_text(change={'n_e03.pending.volume': new['volume_mm3']*1e-9})))
        case = next(c for c in found['pairs']['cases'] if c['pair'] == 'E03')
        self.assertEqual([f.split(':')[0] for f in case['native']['findings']], ['n_e03.pending.volume_mm3'])

    def test_a_result_that_changes_after_the_restart(self):
        found = judge(parse_report(report_text(change={'f_o_e09.fresh.volume': 1e-4,
                                                       'f_a_empty.fresh.volume': 1e-4})))
        self.assertEqual([p for p in PAIRS if p not in found['pairs']['hold_after_restart']], ['E09'])
        self.assertIs(found['ablation']['holds_after_restart']['empty'], False)
        self.assertIs(found['ablation']['holds_after_restart']['control'], True)

    def test_a_first_run_alone(self):
        found = judge(parse_report(report_text(second=(), change={'s2.session': None, 's2.run': None,
                                                                  'result': None})))
        self.assertEqual((found['first_run'], found['result']), ('complete', 'no_result_line'))
        self.assertEqual(found['pairs']['hold_after_restart'], [])
        self.assertEqual(found['pairs']['both'], list(PAIRS))
        self.assertTrue(all(v is None for v in found['ablation']['holds_after_restart'].values()))

    def test_malformed_reports_are_refused(self):
        good = report_text()
        for bad in (good.replace(session2.SCHEMA, 'catre.ladder/1'), good+'n_e01.begin=1\n', good+'no equals\n'):
            with self.assertRaises(Refused):
                parse_report(bad)


def tables():
    """What the stand-in has to know about the parts of the archive."""
    out = ''
    for pair in PAIRS.values():
        access, old, new = pair['access'], pair['original'], pair['edited']
        values = [old['volume_mm3']*1e-9, *old['centroid_mm'], new['volume_mm3']*1e-9, *new['centroid_mm']]
        for side, start in (('original', 0), ('edited', 1)):
            out += (f'MockEdits.Add "{pair[side]["file"]}", "{old["shapes"]}|{access["feature"]}|'
                    f'{session2.member_of(pair)}|{float(access["from_mm"])!r}|{float(access["to_mm"])!r}|'
                    + '|'.join(repr(float(v)) for v in values)+f'|{start}"\r\n')
    for r in ablate129.RUNGS:
        if r.key != 'control':
            out += (f'MockAblations.Add "{r.file}", "{r.target} {r.solid or 15} {int("Pad" in r.off)} '
                    f'{int("Pocket" in r.off)} {r.spec} {int(r.marked)} {int(r.solid is None)}"\r\n')
    return out


class EngineTests(TestCase):
    """Runs the wsh macro against tools/twin96_mock.vbs. This is not a CATIA run."""
    @classmethod
    def setUpClass(cls):
        cls.command, native = engine()
        cls.native = staticmethod(native)
        if cls.command is None:
            raise SkipTest('no VBScript engine')
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed to build the pair parts')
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
        from tools import pairs144
        cls.inputs = cls.work/'inputs'
        cls.inputs.mkdir()
        pairs144.prepare(cls.work/'pairs')
        for path in (cls.work/'pairs').rglob('*.CATPart'):
            shutil.copy(path, cls.inputs/path.name)
        for rung in ablate129.RUNGS:
            shutil.copy(rung.folder/rung.file, cls.inputs/rung.file)
        macro = text('wsh')
        assert macro.count(BIND) == 1
        mock = MOCK.read_text(encoding='ascii').replace('\r\n', '\n').replace('\n', '\r\n')
        cls.harness = cls.work/'harness.vbs'
        cls.harness.write_bytes((mock+tables()+macro.replace(BIND, 'Set CATIA = NewMockApplication()'))
                                .encode('ascii'))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def execute(cls, script, *args):
        env = dict(os.environ, WINEDEBUG='-all')
        done = subprocess.run([*cls.command, '//nologo', cls.native(script), *args], capture_output=True,
                              text=True, timeout=600, env=env, cwd=cls.work)
        return done.stdout

    def run_macro(self, name, scenario='', prepare=None, again=False):
        folder = self.work/name
        if not again:
            shutil.copytree(self.inputs, folder)
            if prepare:
                prepare(folder)
        said = self.execute(self.harness, self.native(folder), *([scenario] if scenario else []))
        return folder, said

    def test_two_runs_of_the_whole_session(self):
        folder, said = self.run_macro('whole')
        self.assertIn('First run done.', said)
        first = check(folder)
        self.assertEqual((first['first_run'], first['result']), ('complete', 'no_result_line'))
        self.assertEqual(first['pairs']['both'], list(PAIRS))
        self.assertEqual(first['pairs']['hold_after_restart'], [])
        _, said = self.run_macro('whole', again=True)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['result'], found['runs']), ('complete', ['first', 'second']))
        # Stage 1: what the stand-in can build completes in all five states. The rest stops alone.
        self.assertEqual(found['harvest']['harvested'], IN_REACH)
        self.assertEqual(len(found['harvest']['stopped']), len(harvest130.SPECIMENS)-len(IN_REACH))
        self.assertEqual(found['harvest']['volume_findings'], [])
        # Stage 2: both sides of all 32 pairs, by the member that each record names.
        for key in ('catia_makes_the_edit', 'catia_takes_the_edited_part', 'both', 'hold_after_restart'):
            self.assertEqual(found['pairs'][key], list(PAIRS), key)
        kinds = {c['pair']: c['constraint_type'] for c in found['pairs']['cases'] if c['access'] != 'feature_length'}
        self.assertEqual(set(kinds.values()), {'14', '1'})
        self.assertEqual(found['pairs']['cases'][0]['parameters'], [['Part1\\Pocket_Circle\\Sketch14', '18mm']])
        # Stage 3: the reader of H-129 gets all nine parts and all six states.
        self.assertEqual(found['ablation']['completed'], [r.key for r in ablate129.RUNGS])
        self.assertTrue(all(v is True for v in found['ablation']['conclusions'].values()))
        # Stage 4: every final save reads the same after the restart.
        self.assertTrue(all(v is True for v in found['ablation']['holds_after_restart'].values()))
        files = found['files']
        self.assertEqual((files['inputs_present'], files['inputs'], files['inputs_that_differ_from_their_digest']),
                         (73, 73, []))
        self.assertEqual(files['saved_as_catia_container'], 0)
        self.assertFalse(found['saved_by_catia'])
        before = (folder/REPORT).read_bytes()
        _, said = self.run_macro('whole', again=True)
        self.assertIn('complete session', said)
        self.assertEqual((folder/REPORT).read_bytes(), before)

    def test_failures_cost_one_case_each(self):
        folder, said = self.run_macro('fail', 'rung:E07_:read_only')
        self.assertIn('First run done.', said)
        found = check(folder)
        case = next(c for c in found['pairs']['cases'] if c['pair'] == 'E07')
        self.assertEqual((case['native']['end'], case['native']['stage']), ('stopped', 'edit'))
        self.assertTrue(case['catia_takes_the_edited_part'])
        self.assertEqual([p for p in PAIRS if p not in found['pairs']['both']], ['E07'])
        self.assertTrue((folder/'s2_n_e07__stopped.CATPart').is_file())
        folder, _ = self.run_macro('ignored', 'rung:E20_original:edit_ignored')
        found = check(folder)
        case = next(c for c in found['pairs']['cases'] if c['pair'] == 'E20')
        self.assertFalse(case['catia_makes_the_edit'])
        self.assertEqual(case['native']['end'], 'complete')
        self.assertEqual({f.split('.')[1] for f in case['native']['findings']}, {'edited', 'final'})

    def test_a_crash_is_skipped_and_the_first_run_goes_on(self):
        folder, said = self.run_macro('crash', 'rung:A8_:crash_on_open')
        self.assertNotIn('First run done.', said)
        self.assertEqual(check(folder)['first_run'], 'not_complete')
        _, said = self.run_macro('crash', again=True)
        self.assertIn('First run done.', said)
        found = check(folder)
        self.assertEqual(found['runs'], ['first', 'first'])
        self.assertNotIn('empty', found['ablation']['completed'])
        self.assertIsNone(found['ablation']['conclusions']['body_is_built_without_a_stored_solid'])
        _, said = self.run_macro('crash', again=True)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual(found['runs'], ['first', 'first', 'second'])
        self.assertIsNone(found['ablation']['holds_after_restart']['empty'])

    def test_refuses_before_touching_anything(self):
        def stranger(folder):
            (folder/'notes.txt').write_text('x', encoding='ascii')

        folder, said = self.run_macro('stranger', prepare=stranger)
        self.assertIn('Nothing was done.', said)
        self.assertFalse((folder/REPORT).exists())
        _, said = self.run_macro('busy', 'busy')
        self.assertIn('Nothing was done.', said)
        self.assertIn('empty product', said)


if __name__ == '__main__':
    main()
