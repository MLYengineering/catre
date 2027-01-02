"""H-129 ablation parts. No CATIA session ran. The engine tests need cscript or Wine."""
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

from tools import ablate129
from tools.ablate129 import BUNDLE, BY_KEY, EDIT, HOSTS, NATIVE, REPORT, RUNGS, SHIPPED, check, emit, judge, parse_report
from tools.test_accept106 import BUILDERS, EXTRA
from tools.test_ladder121 import MORE
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine
from tools.twin96 import Design, Refused

# One member beyond those of the ladder macro: a feature is switched on again.
NEW = {'Activate': 'mec_mod_interfaces/part.py'}
DESIGN = Design()


def text(host='catia'):
    return emit(host).decode('ascii')


def volume(radius):
    """Volume in m3 for a pocket of this radius, or of the plain block for 0."""
    return (DESIGN.block if radius == 0 else DESIGN.solid(radius)[0])*1e-9


def stored(rung):
    """The solid a part shows before anything rebuilds it. None if it stores none."""
    return rung.solid


def rung_rows(rung, *, eager=True, stop=None):
    """The lines of one part. eager: a plain Update rebuilds everything. Otherwise only a touched feature."""
    k = rung.key
    rows = [(f'{k}.begin', rung.bytes), (f'{k}.mark.open', 'begin'), (f'{k}.open', 'done'),
            (f'{k}.tree.shapes', 2), (f'{k}.tree.sketches', 2)]

    def snapshot(name, solid, pad_off, pocket_off, circle=rung.spec):
        values = dict(constraints=1, constraint_type=14, constraint_mode=0, constraint_status=0,
                      dimension=EDIT if solid == EDIT else rung.target, circle_radius=circle, pad_height=16,
                      pocket_depth=10,
                      sketch_up_to_date='true', pad_up_to_date='true', pocket_up_to_date='true',
                      pad_inactive=str(pad_off).lower(), pocket_inactive=str(pocket_off).lower(),
                      volume='unmeasurable' if solid is None else volume(solid), cog='0 0 8')
        return [(f'{k}.{name}.{key}', v) for key, v in values.items()]

    pad_off, pocket_off = 'Pad' in rung.off, 'Pocket' in rung.off
    # A marked part is rebuilt by a plain Update in both modes. An unmarked one only by an eager CATIA.
    rebuilds = eager or rung.marked
    after = (None if pad_off else 0 if pocket_off else rung.target) if rebuilds else rung.solid
    seen = rung.target if rebuilds else rung.spec
    rows += snapshot('opened', rung.solid, pad_off, pocket_off)
    rows += [(f'{k}.mark.update', 'begin'), (f'{k}.update', 'done')]
    rows += snapshot('updated', after, pad_off, pocket_off, seen)
    # Pad on, pocket off: the plain block, whatever was stored.
    rows += [(f'{k}.mark.off', 'begin'), (f'{k}.off', 'done')]+snapshot('off', 0, False, True, rung.target)
    rows += [(f'{k}.mark.rebuild', 'begin'), (f'{k}.rebuild', 'done')]
    rows += snapshot('rebuilt', rung.target, False, False, rung.target)
    rows += [(f'{k}.mark.edit', 'begin'), (f'{k}.edit', 'done')]+snapshot('edited', EDIT, False, False, EDIT)
    rows += [(f'{k}.mark.save', 'begin'), (f'{k}.save', 'done'), (f'{k}.mark.reopen', 'begin'),
             (f'{k}.reopen', 'done')]+snapshot('reopened', EDIT, False, False, EDIT)+[(f'{k}.end', 'complete')]
    if stop is not None:
        rows = rows[:[key for key, _ in rows].index(f'{k}.{stop}')]
    return rows


def report_text(eager=True, only=None, stop=None):
    rows = [('schema', ablate129.SCHEMA), ('host', 'catia'), ('s1.session', 'begin'),
            ('s1.catia.version', 5), ('s1.catia.release', 21), ('s1.catia.service_pack', 0)]
    for rung in RUNGS:
        if only is None or rung.key in only:
            rows += rung_rows(rung, eager=eager, stop=(stop or {}).get(rung.key))
    rows += [('s1.volume_source', 'spa'), ('result', 'complete')]
    return ''.join(f'{k}={v}\n' for k, v in rows)


class EmitTests(TestCase):
    def test_shipped_files_reproduce(self):
        sums = dict(reversed(line.split('  ')) for line in
                    (SHIPPED/'SHA256SUMS').read_text(encoding='ascii').splitlines())
        for host, name in HOSTS.items():
            self.assertEqual((SHIPPED/name).read_bytes(), emit(host), name)
        self.assertEqual((SHIPPED/BUNDLE).read_bytes(), ablate129.bundle())
        for name, digest in sums.items():
            self.assertEqual(sha256((SHIPPED/name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(set(sums), {r.file for r in RUNGS if r.key != 'control'} | set(HOSTS.values()) | {BUNDLE})
        for rung in RUNGS:
            self.assertEqual((rung.folder/rung.file).stat().st_size, rung.bytes, rung.key)

    def test_the_record_matches(self):
        stored = json.loads((ablate129.ROOT/'state/h129.json').read_text(encoding='ascii'))
        fresh = ablate129.summary()
        self.assertEqual({k: stored[k] for k in fresh}, fresh)
        self.assertIs(stored['catia_tested'], False)

    def test_each_part_differs_from_the_control_where_it_says(self):
        from tools import saved122
        control = (NATIVE/'K5_13.CATPart').read_bytes()
        want = {'display': {'CATCGRCont': 241}, 'behind': {'CATPrtCont': 2},
                'ahead': {'CATCGRCont': 241, 'CGMGeom': 211}, 'pocket_off': {'CATPrtCont': 2},
                'all_off': {'CATPrtCont': 4}, 'pending': {'CATPrtCont': 26, 'CATProdCont': 1},
                'number': {'CATPrtCont': 1}}
        for key, expected in want.items():
            found = saved122.streams(control, (SHIPPED/BY_KEY[key].file).read_bytes())
            self.assertEqual({k: v['bytes_changed'] for k, v in found.items() if v['state'] != 'identical'},
                             expected, key)
        # The part without a solid keeps the specification of A5 and shrinks the four streams of the body.
        empty = (SHIPPED/'A8_no_solid.CATPart').read_bytes()
        found = saved122.streams((SHIPPED/'A5_all_off.CATPart').read_bytes(), empty)
        self.assertEqual({k: v['bytes'] for k, v in found.items() if v['state'] != 'identical'},
                         {'CGMGeom': [10430, 5850], 'CATMFBRP': [3240, 2491], 'CATCGRCont': [6424, 3669],
                          'CATSeeBodyCont': [36, 32]})
        # By meaning: the stale specification differs in the circle and one length, the switched-off
        # parts in the activity of their features and in nothing else.
        spec = saved122.compare(control, (SHIPPED/'A2_solid_behind.CATPart').read_bytes())['specification']
        self.assertEqual(spec['changed'], {'2DCircle: DataBloc': 1, 'LENGTH: suffix': 1})
        spec = saved122.compare(control, (SHIPPED/'A5_all_off.CATPart').read_bytes())['specification']
        self.assertEqual(spec['changed'], {'Pad: NewActivity': 1, 'Pocket: NewActivity': 1})
        spec = saved122.compare(control, (SHIPPED/'A4_pocket_off.CATPart').read_bytes())['specification']
        self.assertEqual(spec['changed'], {'Pocket: NewActivity': 1})
        # The number alone is one length. The circle keeps R15, unlike in A2.
        spec = saved122.compare(control, (SHIPPED/'A7_number_only.CATPart').read_bytes())['specification']
        self.assertEqual(spec['changed'], {'LENGTH: suffix': 1})
        spec = saved122.compare(control, (SHIPPED/'A6_pending.CATPart').read_bytes())['specification']
        # One more than the native pending save: the generated part marks ResultOUT of the tool too.
        self.assertEqual(spec['attributes']['value changed'], 14)
        self.assertNotIn('2DCircle: DataBloc', spec['changed'])

    def test_generated_parts_reproduce(self):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed for the R18 build')
        for rung in RUNGS:
            if rung.key != 'control':
                self.assertEqual(ablate129.build(rung.key), (SHIPPED/rung.file).read_bytes(), rung.key)
        with self.assertRaises(Refused):
            ablate129.build('control')

    def test_only_reviewed_members(self):
        for host in HOSTS:
            source = '\n'.join(l for l in text(host).splitlines() if not l.startswith("'"))
            source = re.sub(r'"[^"]*"', '""', source)
            used = set(re.findall(r'(?<=[\w)])\.([A-Z]\w*)', source))
            self.assertLessEqual(used-HOST-EXTRA-MORE, set(MEMBERS) | set(NEW), host)
        self.assertIn('Activate', used)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member in used-HOST-EXTRA-MORE:
            code = (base/{**MEMBERS, **NEW}[member]).read_text(encoding='utf8')
            self.assertRegex(code, r'\.'+member+r'\b', member)

    def test_it_builds_nothing_and_changes_no_value(self):
        for host in HOSTS:
            source = text(host)
            for word in FORBIDDEN:
                self.assertNotIn(word, source, word)
            for word in BUILDERS:
                if word not in ('CreateTextFile', 'Inactivate'):
                    self.assertNotIn(word, source, word)
            # One dimension is set, to a radius that no part stores. The saved copy is opened once more.
            self.assertEqual(source.count('.Value = '), 1)
            self.assertEqual(source.count('.Open('), 2)
            self.assertEqual(source.count('.SaveAs '), 2)
            self.assertTrue(all(ord(c) < 127 for c in source))
            self.assertEqual(source.count('\r\n'), source.count('\n'))

    def test_both_hosts_share_everything_but_the_host_section(self):
        catia, wsh = (text(h).splitlines() for h in ('catia', 'wsh'))
        shared = [l for l in catia[catia.index('Sub CATMain()'):] if 'Note "host"' not in l]
        self.assertEqual(shared, [l for l in wsh[wsh.index('Sub CATMain()'):-2] if 'Note "host"' not in l])


class JudgeTests(TestCase):
    def test_a_catia_that_rebuilds_on_every_update(self):
        found = judge(parse_report(report_text(eager=True)))
        self.assertTrue(found['control_as_in_the_first_run'])
        self.assertEqual(found['conclusions'], {
            'display_is_a_cache': True, 'stored_solid_is_trusted_on_open': True,
            'plain_update_notices_a_stale_solid': True, 'rebuild_follows_the_specification': True,
            'activity_is_read_from_the_specification': True, 'body_is_built_from_the_specification': True,
            'marked_pending_edit_is_taken_by_update': True, 'number_alone_is_taken_by_update': True,
            'body_is_built_without_a_stored_solid': True, 'part_without_a_stored_solid_takes_an_edit': True,
            'every_completed_part_takes_an_edit': True})

    def test_a_catia_that_rebuilds_only_what_was_touched(self):
        found = judge(parse_report(report_text(eager=False)))
        self.assertTrue(found['control_as_in_the_first_run'])
        self.assertIs(found['conclusions']['plain_update_notices_a_stale_solid'], False)
        self.assertIs(found['conclusions']['rebuild_follows_the_specification'], True)
        # The mark decides: the marked edit is taken, the number alone is not.
        self.assertIs(found['conclusions']['marked_pending_edit_is_taken_by_update'], True)
        self.assertIs(found['conclusions']['number_alone_is_taken_by_update'], False)
        behind = next(r for r in found['rungs'] if r['rung'] == 'behind')
        self.assertEqual([behind['states'][n]['solid'] for n in ablate129.STATES], [15, 15, 0, 18, EDIT, EDIT])
        self.assertEqual(behind['answers']['dimension_read_from_specification'], True)

    def test_a_part_that_stops_gives_no_answer(self):
        found = judge(parse_report(report_text(stop={'all_off': 'open', 'behind': 'rebuild'})))
        self.assertIsNone(found['conclusions']['body_is_built_from_the_specification'])
        self.assertIsNone(found['conclusions']['rebuild_follows_the_specification'])
        self.assertIs(found['conclusions']['display_is_a_cache'], True)
        self.assertNotIn('all_off', found['completed'])

    def test_without_the_control_nothing_is_confirmed(self):
        found = judge(parse_report(report_text(only=('display', 'behind'))))
        self.assertFalse(found['control_as_in_the_first_run'])
        self.assertEqual(found['rungs_run'], 2)

    def test_malformed_reports_are_refused(self):
        good = report_text()
        for bad in (good.replace(ablate129.SCHEMA, 'catre.ladder/1'), good+'control.begin=1\n', 'x'*300000):
            with self.assertRaises(Refused):
                parse_report(bad)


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
        table = ''.join(f'MockAblations.Add "{r.file}", "{r.target} {r.solid or 15} {int("Pad" in r.off)} '
                        f'{int("Pocket" in r.off)} {r.spec} {int(r.marked)} {int(r.solid is None)}"\r\n'
                        for r in RUNGS if r.key != 'control')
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

    def run_macro(self, name, scenario='', prepare=None, again=False):
        folder = self.work/name
        if not again:
            folder.mkdir()
            for rung in RUNGS:
                shutil.copy(rung.folder/rung.file, folder/rung.file)
            if prepare:
                prepare(folder)
        said = self.execute(self.harness, self.native(folder), *([scenario] if scenario else []))
        return folder, said

    def solids(self, found):
        return {r['rung']: [r['states'][n] and r['states'][n]['solid'] for n in ablate129.STATES[:4]]
                for r in found['rungs'] if r['run']}

    def test_a_stand_in_that_rebuilds_on_every_update(self):
        folder, said = self.run_macro('eager')
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual(found['completed'], [r.key for r in RUNGS])
        self.assertTrue(found['control_as_in_the_first_run'])
        self.assertEqual(self.solids(found), {
            'control': [15, 15, 0, 15], 'display': [15, 15, 0, 15], 'behind': [15, 18, 0, 18],
            'ahead': [18, 15, 0, 15], 'pocket_off': [15, 0, 0, 15], 'all_off': [15, None, 0, 15],
            'pending': [15, 18, 0, 18], 'number': [15, 18, 0, 18], 'empty': [None, None, 0, 15]})
        # Every part ends with the radius that only the edit can give, also after reopening.
        for rung in found['rungs']:
            self.assertEqual([rung['states'][n]['solid'] for n in ('edited', 'reopened')], [EDIT, EDIT])
        self.assertTrue(all(v is True for v in found['conclusions'].values()))
        self.assertFalse(found['saved_by_catia'])

    def test_a_stand_in_that_rebuilds_only_what_was_touched(self):
        folder, said = self.run_macro('lazy', 'lazy')
        found = check(folder)
        self.assertEqual(found['completed'], [r.key for r in RUNGS])
        self.assertEqual(self.solids(found)['behind'], [15, 15, 0, 18])
        self.assertEqual(self.solids(found)['ahead'], [18, 18, 0, 15])
        self.assertEqual(self.solids(found)['pending'], [15, 18, 0, 18])
        self.assertEqual(self.solids(found)['number'], [15, 15, 0, 18])
        self.assertIs(found['conclusions']['marked_pending_edit_is_taken_by_update'], True)
        self.assertIs(found['conclusions']['number_alone_is_taken_by_update'], False)
        self.assertIs(found['conclusions']['plain_update_notices_a_stale_solid'], False)
        self.assertIs(found['conclusions']['rebuild_follows_the_specification'], True)

    def test_a_failing_part_does_not_end_the_run(self):
        folder, said = self.run_macro('fail', 'rung:A2_:open_fails')
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual(found['completed'], [r.key for r in RUNGS if r.key != 'behind'])
        self.assertIsNone(found['conclusions']['rebuild_follows_the_specification'])

    def test_a_crash_is_skipped_by_the_next_run(self):
        folder, said = self.run_macro('crash', 'rung:A5_:crash_on_open')
        self.assertNotIn('Done.', said)
        _, said = self.run_macro('crash', again=True)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['result'], found['sessions']), ('complete', 2))
        self.assertEqual(next(r for r in found['rungs'] if r['rung'] == 'all_off')['end'], 'crashed')
        self.assertIsNone(found['conclusions']['body_is_built_from_the_specification'])

    def test_refuses_before_touching_anything(self):
        def stranger(folder):
            (folder/'notes.txt').write_text('x', encoding='ascii')

        folder, said = self.run_macro('stranger', prepare=stranger)
        self.assertIn('Nothing was done.', said)
        self.assertFalse((folder/REPORT).exists())
        _, said = self.run_macro('busy', 'busy')
        self.assertIn('Nothing was done.', said)


if __name__ == '__main__':
    main()
