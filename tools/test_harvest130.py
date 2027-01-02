"""H-130 harvest macro. No CATIA session ran. The engine tests need cscript or Wine."""
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase, main

from tools import harvest130
from tools.harvest130 import BY_KEY, HOSTS, REPORT, SHIPPED, SPECIMENS, STATES, check, emit, judge, parse_report
from tools.test_accept106 import EXTRA
from tools.test_ladder121 import MORE
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine
from tools.twin96 import Refused

# Members that no earlier macro uses, and the pycatia 0.11.1 wrapper that documents each.
NEW = {
    'SecondLimit': 'part_interfaces/prism.py', 'IsSymmetric': 'part_interfaces/prism.py',
    'LimitMode': 'part_interfaces/limit.py',
    'AddNewHoleFromPoint': 'part_interfaces/shape_factory.py', 'AddNewShaft': 'part_interfaces/shape_factory.py',
    'AddNewRectPattern': 'part_interfaces/shape_factory.py', 'AddNewMirror': 'part_interfaces/shape_factory.py',
    'AddNewAdd': 'part_interfaces/shape_factory.py', 'AddNewRemove': 'part_interfaces/shape_factory.py',
    'AddNewSolidEdgeFilletWithConstantRadius': 'part_interfaces/shape_factory.py',
    'AddNewChamfer': 'part_interfaces/shape_factory.py', 'AddNewShell': 'part_interfaces/shape_factory.py',
    'Diameter': 'part_interfaces/hole.py', 'BottomLimit': 'part_interfaces/hole.py',
    'BottomType': 'part_interfaces/hole.py', 'BottomAngle': 'part_interfaces/hole.py',
    'HeadDiameter': 'part_interfaces/hole.py', 'HeadDepth': 'part_interfaces/hole.py',
    'HeadAngle': 'part_interfaces/hole.py', 'ThreadingMode': 'part_interfaces/hole.py',
    'ThreadDiameter': 'part_interfaces/hole.py', 'ThreadDepth': 'part_interfaces/hole.py',
    'ThreadPitch': 'part_interfaces/hole.py', 'Reverse': 'part_interfaces/hole.py',
    'SetOrigin': 'part_interfaces/hole.py', 'FirstAngle': 'part_interfaces/revolution.py',
    'FirstDirectionRepartition': 'part_interfaces/rect_pattern.py',
    'InstancesCount': 'part_interfaces/repartition.py', 'AddObjectToFillet': 'part_interfaces/const_rad_edge_fillet.py',
    'Length1': 'part_interfaces/chamfer.py', 'AddElementToChamfer': 'part_interfaces/chamfer.py',
    'InternalThickness': 'part_interfaces/shell.py', 'CreateDimension': 'knowledge_interfaces/parameters.py',
    'CreateFormula': 'knowledge_interfaces/relations.py', 'Parameters': 'mec_mod_interfaces/part.py',
    'Relations': 'mec_mod_interfaces/part.py', 'Bodies': 'mec_mod_interfaces/part.py',
    'CreateReferenceFromBRepName': 'mec_mod_interfaces/part.py',
    'CreateReferenceFromName': 'mec_mod_interfaces/part.py', 'CenterLine': 'sketcher_interfaces/sketch.py',
    'AddBiEltCst': 'mec_mod_interfaces/constraints.py', 'PlaneYZ': 'mec_mod_interfaces/origin_elements.py',
    'PlaneZX': 'mec_mod_interfaces/origin_elements.py',
}
# Enumeration values the macro writes as numbers: tuple in pycatia, name, value.
ENUMS = (('cat_limit_mode', 'catUpToLastLimit', 2), ('cat_hole_type', 'catSimpleHole', 0),
         ('cat_hole_type', 'catTaperedHole', 1), ('cat_hole_type', 'catCounterboredHole', 2),
         ('cat_hole_type', 'catCountersunkHole', 3), ('cat_hole_type', 'catCounterdrilledHole', 4),
         ('cat_hole_bottom_type', 'catFlatHoleBottom', 0), ('cat_hole_bottom_type', 'catVHoleBottom', 1),
         ('cat_hole_threading_mode', 'catThreadedHoleThreading', 0),
         ('cat_fillet_edge_propagation', 'catTangencyFilletEdgePropagation', 1),
         ('cat_chamfer_propagation', 'catTangencyChamfer', 0), ('cat_chamfer_mode', 'catLengthAngleChamfer', 1),
         ('cat_chamfer_orientation', 'catNoReverseChamfer', 0), ('cat_constraint_type', 'catCstTypeDistance', 1),
         ('cat_constraint_type', 'catCstTypeLength', 5), ('cat_constraint_type', 'catCstTypeHorizontality', 10),
         ('cat_constraint_type', 'catCstTypePerpendicularity', 11),
         ('cat_constraint_type', 'catCstTypeVerticality', 13), ('cat_constraint_type', 'catCstTypeRadius', 14))
# Names that VBScript already uses. A procedure with such a name would hide the built-in.
BUILT_IN = {'second', 'minute', 'hour', 'day', 'month', 'year', 'now', 'date', 'time', 'timer', 'left', 'right',
            'mid', 'len', 'round', 'int', 'abs', 'fix', 'join', 'split', 'filter', 'replace', 'string', 'space',
            'array', 'trim', 'hex', 'oct', 'chr', 'asc', 'log', 'exp', 'sin', 'cos', 'tan', 'sqr', 'rnd', 'sgn',
            'eval', 'execute', 'escape', 'cdbl', 'cint', 'clng', 'cstr', 'cbool', 'lcase', 'ucase', 'instr'}
# What the stand-in can build: Pad and Pocket of the plate. Everything else has to stop in isolation.
IN_REACH = ['pad_len', 'twin_pad', 'pocket_depth', 'circle_radius', 'plate_big']


def text(host='catia'):
    return emit(host).decode('ascii')


def rows_of(spec, *, stop=None, built=None, updated=None):
    k = spec.key
    rows = [(f'{k}.begin', 1), (f'{k}.mark.make', 'begin'), (f'{k}.make', 'done')]

    def keep(name, volume):
        return [(f'{k}.{name}.shapes', 2), (f'{k}.{name}.volume', 'unmeasurable' if volume is None else volume*1e-9),
                (f'{k}.{name}.cog', '0 0 0'), (f'{k}.{name}.saved', 'done')]

    before = built if built is not None else (spec.built or 1000.0)
    after = updated if updated is not None else (spec.updated or 900.0)
    rows += keep('built', before)+[(f'{k}.mark.edit', 'begin'), (f'{k}.edit', 'done')]+keep('pending', before)
    rows += [(f'{k}.mark.update', 'begin'), (f'{k}.update', 'done')]+keep('updated', after)
    rows += [(f'{k}.mark.off', 'begin'), (f'{k}.off', 'done')]+keep('off', None)+[(f'{k}.end', 'complete')]
    if stop is not None:
        rows = rows[:[key for key, _ in rows].index(f'{k}.{stop}')]
        rows += [(f'{k}.stage', stop.split('.')[0]), (f'{k}.reason', 'operation_failed'),
                 (f'{k}.error_number', 438), (f'{k}.error_text', 'no such member'), (f'{k}.end', 'stopped')]
    return rows


def report_text(only=None, **per):
    rows = [('schema', harvest130.SCHEMA), ('host', 'catia'), ('s1.session', 'begin'), ('s1.catia.version', 5),
            ('s1.catia.release', 21), ('s1.catia.service_pack', 0), ('s1.probe0', 0), ('s1.direction', 0)]
    for spec in SPECIMENS:
        if only is None or spec.key in only:
            rows += rows_of(spec, **per.get(spec.key, {}))
    rows += [('s1.volume_source', 'spa'), ('result', 'complete')]
    return ''.join(f'{k}={v}\n' for k, v in rows)


class EmitTests(TestCase):
    def test_shipped_macros_reproduce(self):
        sums = dict(reversed(line.split('  ')) for line in
                    (SHIPPED/'SHA256SUMS').read_text(encoding='ascii').splitlines())
        self.assertEqual(set(sums), set(HOSTS.values()))
        for host, name in HOSTS.items():
            self.assertEqual((SHIPPED/name).read_bytes(), emit(host), name)
            self.assertEqual(sha256(emit(host)).hexdigest(), sums[name])

    def test_the_record_matches(self):
        stored = json.loads((harvest130.ROOT/'state/h130.json').read_text(encoding='ascii'))
        fresh = harvest130.summary()
        self.assertEqual({k: stored[k] for k in fresh}, fresh)
        self.assertIs(stored['catia_tested'], False)

    def test_every_specimen_is_built_and_edited_once(self):
        source = text()
        self.assertEqual(len({s.key for s in SPECIMENS}), len(SPECIMENS))
        for spec in SPECIMENS:
            self.assertEqual(source.count(f'    Specimen "{spec.key}"'), 1, spec.key)
            self.assertEqual(source.count(f'        Case "{spec.key}"'), 2, spec.key)
            self.assertTrue(any(line.startswith('Set Feature = ') for line in spec.make), spec.key)
            self.assertTrue(re.fullmatch(r'[a-z0-9_]+', spec.key), spec.key)
        # One edit per specimen changes one thing: one assignment or one call.
        self.assertTrue(all(len(s.edit) == 1 for s in SPECIMENS))

    def test_it_opens_nothing_and_deletes_nothing(self):
        for host in HOSTS:
            source = text(host)
            for word in FORBIDDEN:
                # The boolean removal of a body is the one builder with such a word in its name.
                self.assertNotIn(word, source.replace('AddNewRemove', ''), word)
            self.assertEqual(source.count('.Open('), 0)
            self.assertEqual(source.count('.SaveAs '), 2)
            self.assertTrue(all(ord(c) < 127 for c in source))
            self.assertEqual(source.count('\r\n'), source.count('\n'))
            # No line is longer than the script hosts read.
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
        self.assertLessEqual(set(NEW), used)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member in used-HOST-EXTRA-MORE:
            code = (base/{**MEMBERS, **NEW}[member]).read_text(encoding='utf8')
            self.assertRegex(code, r'\.'+member+r'\b', member)

    def test_enumeration_values(self):
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        code = (base/'enumeration/enumeration_types.py').read_text(encoding='utf8')
        for group, name, value in ENUMS:
            block = re.search(group+r' = \((.*?)\n\)', code, re.S).group(1)
            self.assertEqual(re.findall(r'"(\w+)"', block).index(name), value, name)

    def test_both_hosts_share_everything_but_the_host_section(self):
        catia, wsh = (text(h).splitlines() for h in ('catia', 'wsh'))
        shared = [l for l in catia[catia.index('Sub CATMain()'):] if 'Note "host"' not in l]
        self.assertEqual(shared, [l for l in wsh[wsh.index('Sub CATMain()'):-2] if 'Note "host"' not in l])


class JudgeTests(TestCase):
    def test_a_complete_harvest(self):
        found = judge(parse_report(report_text()))
        self.assertEqual(found['complete'], [s.key for s in SPECIMENS])
        self.assertEqual((found['stopped'], found['volume_findings']), ({}, []))
        self.assertEqual(found['states_saved'], len(SPECIMENS)*len(STATES))

    def test_a_stopped_specimen_keeps_its_error(self):
        found = judge(parse_report(report_text(fillet=dict(stop='built.shapes'), shell=dict(stop='edit'))))
        self.assertEqual(found['stopped'], {'fillet': {'stage': 'built', 'error': 'no such member'},
                                            'shell': {'stage': 'edit', 'error': 'no such member'}})
        self.assertEqual(len(found['complete']), len(SPECIMENS)-2)
        shell = next(f for f in found['specimens'] if f['specimen'] == 'shell')
        self.assertEqual(shell['states_saved'], ['built'])

    def test_a_volume_that_differs_is_reported_and_stops_nothing(self):
        found = judge(parse_report(report_text(hole_blind=dict(built=harvest130.BLOCK),
                                               pad_len=dict(updated=120000.0))))
        self.assertEqual(len(found['complete']), len(SPECIMENS))
        self.assertEqual([f.split(':')[0] for f in found['volume_findings']],
                         ['pad_len.updated.volume_mm3', 'hole_blind.built.volume_mm3',
                          'hole_blind.pending.volume_mm3'])
        # A specimen without a prediction is never a finding.
        self.assertIsNone(BY_KEY['fillet'].built)

    def test_malformed_reports_are_refused(self):
        good = report_text()
        for bad in (good.replace(harvest130.SCHEMA, 'catre.ladder/1'), good+'pad_len.begin=1\n', 'x'*600000):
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
        cls.harness = cls.work/'harness.vbs'
        cls.harness.write_bytes((mock+macro.replace(BIND, 'Set CATIA = NewMockApplication()')).encode('ascii'))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def execute(cls, script, *args):
        env = dict(os.environ, WINEDEBUG='-all')
        done = subprocess.run([*cls.command, '//nologo', cls.native(script), *args], capture_output=True,
                              text=True, timeout=300, env=env, cwd=cls.work)
        return done.stdout or done.stderr          # a script that does not compile says so there

    def run_macro(self, name, scenario='', prepare=None):
        folder = self.work/name
        folder.mkdir(exist_ok=True)
        if prepare:
            prepare(folder)
        said = self.execute(self.harness, self.native(folder), *([scenario] if scenario else []))
        return folder, said

    def test_what_the_stand_in_can_build_completes_and_the_rest_stops_alone(self):
        folder, said = self.run_macro('run')
        # The whole macro was parsed: a syntax error in any specimen would have stopped the script host.
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['result'], found['specimens_run']), ('complete', len(SPECIMENS)))
        self.assertEqual(found['complete'], IN_REACH)
        self.assertEqual(found['volume_findings'], [])
        self.assertEqual(set(found['stopped']), {s.key for s in SPECIMENS}-set(IN_REACH))
        self.assertLessEqual({v['stage'] for v in found['stopped'].values()}, {'make', 'edit'})
        for key in IN_REACH:
            entry = next(f for f in found['specimens'] if f['specimen'] == key)
            self.assertEqual(entry['states_saved'], list(STATES), key)
            self.assertEqual(set(entry['files']), set(STATES), key)
        # The pending save keeps the solid of before the edit.
        plate = next(f for f in found['specimens'] if f['specimen'] == 'twin_pad')
        self.assertAlmostEqual(plate['states']['pending']['volume_mm3'], plate['states']['built']['volume_mm3'])
        self.assertAlmostEqual(plate['states']['updated']['volume_mm3'], 216931.42, places=2)
        self.assertFalse(found['saved_by_catia'])
        # A complete folder is left alone.
        before = (folder/REPORT).read_bytes()
        _, said = self.run_macro('run')
        self.assertIn('complete run', said)
        self.assertEqual((folder/REPORT).read_bytes(), before)

    def test_a_second_run_skips_what_a_crash_left_open(self):
        def crashed(folder):
            (folder/REPORT).write_text(f'schema={harvest130.SCHEMA}\nhost=wsh\ns1.session=begin\n'
                                       'pad_len.begin=1\npad_len.mark.make=begin\n', encoding='ascii')
            (folder/'h_pad_len_built.CATPart').write_text('x', encoding='ascii')

        folder, said = self.run_macro('resume', prepare=crashed)
        self.assertIn('Done.', said)
        found = check(folder)
        self.assertEqual((found['result'], found['sessions']), ('complete', 2))
        self.assertEqual(next(f for f in found['specimens'] if f['specimen'] == 'pad_len')['end'], 'crashed')
        self.assertEqual(found['complete'], IN_REACH[1:])

    def test_refuses_before_touching_anything(self):
        def stranger(folder):
            (folder/'notes.txt').write_text('x', encoding='ascii')

        folder, said = self.run_macro('stranger', prepare=stranger)
        self.assertIn('Nothing was done.', said)
        self.assertFalse((folder/REPORT).exists())
        _, said = self.run_macro('busy', 'busy')
        self.assertIn('Nothing was done.', said)
        # The two macro files may lie in the folder.
        def kit(folder):
            for name in HOSTS.values():
                (folder/name).write_text('x', encoding='ascii')

        _, said = self.run_macro('kit', prepare=kit)
        self.assertIn('Done.', said)


if __name__ == '__main__':
    main()
