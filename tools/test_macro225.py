"""H-225 session macro, a draft. No CATIA session ran. The engine tests need cscript or Wine."""
from importlib.util import find_spec
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase, main
import zipfile

from tools import macro225, session225
from tools.macro225 import HOSTS, REPORT, TEXT, check, edit_of, emit, judge, listed_cases, parse_report, rules, saved, target, words
from tools.test_accept106 import EXTRA
from tools.test_harvest130 import BUILT_IN
from tools.test_ladder121 import MORE
from tools.test_session2 import NEW as EARLIER
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine, procedures
from tools.twin96 import Refused

# Members that no earlier macro used, and the pycatia 0.11.1 wrapper that should document each. All are new in CATIA.
NEW = {'Windows': 'in_interfaces/application.py', 'Saved': 'in_interfaces/document.py', 'FindObjectByName': 'mec_mod_interfaces/part.py',
       'Offset': 'hybrid_shape_interfaces/hybrid_shape_plane_offset.py', 'Spacing': 'part_interfaces/linear_repartition.py'}
# Words VBScript keeps for itself. None may name a procedure or a variable.
RESERVED = set("""and as boolean byref byte byval call case class const currency debug dim do double each else elseif empty end endif enum eqv event exit false for function get goto if imp implements
    in integer is let like long loop lset me mod new next not nothing null on option optional or paramarray preserve private public raiseevent redim rem resume rset select set shared single static stop
    sub then to true type typeof until variant wend while with xor""".split())
CASES = listed_cases()
BY_KEY = {c.key: c for c in CASES}
SIZES = {c.key: 1000+i for i, c in enumerate(CASES)}


def text(host='catia'):
    return emit(host, SIZES).decode('ascii')


def perfect():
    """The report of a session in which every prediction holds, as a dictionary."""
    obs = {'schema': macro225.SCHEMA, 'host': 'catia', 'first': 'complete', 'result': 'complete'}
    for i, run in enumerate(('first', 'second'), 1):
        obs.update({f's{i}.session': 'begin', f's{i}.catia.version': '5', f's{i}.catia.release': '21', f's{i}.catia.service_pack': '0', f's{i}.run': run})
    for case in CASES:
        k = case.key.lower()
        obs[k+'.begin'] = '1'
        for step in ('open', 'update', 'save', 'reopen')+(('switch',) if case.switched or case.edit and case.edit[1] == 'switched on' else ())+(('edit', 'edit_update') if case.edit else ()):
            obs.update({f'{k}.{step}.mark': 'begin', f'{k}.{step}': 'done', f'{k}.{step}.seconds': '1.5'})
        for state in macro225.STATES:
            want = target(case, state)
            if state == 'edited' and not case.edit:
                continue
            obs[f'{k}.{state}.volume'] = 'unmeasurable' if want is None else repr(want[0])
            if want and want[1]:
                obs[f'{k}.{state}.cog'] = ' '.join(repr(float(c)) for c in want[1])
        obs.update({k+'.verdict': 'held', k+'.end': 'complete', f'f_{k}.begin': '1', f'f_{k}.end': 'complete'})
    return obs


def judged(**changes):
    obs = perfect()
    for key, value in changes.items():
        key = key.replace('__', '.')
        obs.pop(key, None) if value is None else obs.update({key: value})
    return {r['case']: r for r in judge(parse_report(''.join(f'{k}={v}\n' for k, v in obs.items())))['cases']}


class EmitTests(TestCase):
    def test_every_part_runs_once_and_in_the_order_of_the_list(self):
        source = text()
        for name, call in (('FirstRun', 'Run'), ('SecondRun', 'Again')):
            body = '\n'.join(procedures(source)[name]['body'])
            self.assertEqual([k.upper() for k in re.findall(rf'    {call} "(\w+)"', body)], session225.ORDER)
        self.assertEqual(re.findall(r'    Run "\w+", "(\w+)\.CATPart", (\d+)', source), [(k, str(SIZES[k])) for k in session225.ORDER])

    def test_every_target_of_the_list_stands_in_the_macro(self):
        body = '\n'.join(procedures(text())['Want']['body'])
        found = {(m[0], m[1]): [float(x) for x in m[3].split(',')] for m in re.findall(r'Case "(\w+)\.(\w+)"\n\s+(Aim|AimVolume) (.+)', body)}
        for case in CASES:
            for state in ('opened', 'updated', 'edited'):
                want = target(case, state) if state != 'edited' or case.edit else None
                got = found.pop((case.key.lower(), state), None)
                self.assertEqual(got is None, want is None, (case.key, state))
                if want:
                    for a, b in zip(got, [want[0], *(want[1] or ())], strict=True):
                        self.assertAlmostEqual(a, b, places=5)
        self.assertEqual(found, {})

    def test_every_edit_is_the_one_of_the_list(self):
        source = procedures(text())
        plan, reach = ('\n'.join(source[n]['body'])+'\n        Case ' for n in ('Plan', 'ByMember'))
        for case in CASES:
            edit, mark = edit_of(case), f'        Case "{case.key.lower()}"\n'
            self.assertEqual(mark in plan, edit is not None, case.key)
            if edit is None:
                continue
            block = plan.split(mark)[1].split('        Case ')[0]
            self.assertIn(f'EditTo = {edit.new!r}', block)
            self.assertIn(f'EditFrom = {edit.old!r}', block)
            self.assertEqual(edit.new, 1. if case.edit[3] is None else float(case.edit[3]))
            self.assertIn(case.edit[0], (edit.feature, edit.role))
            for line in edit.reach:
                self.assertIn(line, reach.split(mark)[1].split('        Case ')[0])
        # The number of before comes from the design where the list does not name it.
        self.assertEqual({k: edit_of(BY_KEY[k]).old for k in 'D1 D2 D3 D4 D5 D7'.split()}, dict(D1=2, D2=30, D3=3, D4=20, D5=34, D7=30))
        # D2 has two distances of 30. The one of the right lower corner is the second.
        self.assertIn(', 1, 30.0, 2)', edit_of(BY_KEY['D2']).reach[0])
        strange = session225.Case('X', 'C', BY_KEY['C4'].operations, (1, (0, 0, 0)), edit=('Bore', 'colour', 1, 2))
        with self.assertRaises(Refused):
            edit_of(strange)

    def test_the_stop_rules_look_back_only(self):
        place = {k: i for i, k in enumerate(session225.ORDER)}
        for rule in rules():
            self.assertLess(max(place[k] for k in rule.causes), min(place[k] for k in rule.skips), rule.code)
        code = {r.code: r for r in rules()}
        self.assertEqual(set(code['control_failed'].skips), set(session225.ORDER)-{'A0'})
        # docs/SESSION-3.md: if all three of B fail, steps 5 to 7 are left out.
        self.assertEqual(set(code['no_tree_built'].skips), set(session225.ORDER[place['B3']+1:]))
        body = '\n'.join(procedures(text())['Barred']['body'])
        self.assertIn('(Failed("b1") And Failed("b2") And Failed("b3"))', body)
        # A wall of two cylinders that is not taken says nothing of planes, nor of a wall of one record.
        self.assertEqual((code['two_cylinders_failed'].causes, code['two_cylinders_failed'].skips), (('A2',), ('R2', 'I2')))
        self.assertIn('(Failed("a1")) Then Barred = "stored_body_failed"', body)

    def test_a_part_is_measured_before_any_update(self):
        body = '\n'.join(procedures(text())['FirstBody']['body'])
        steps = ['Opened(id & ".open"', 'Look id & ".opened"', 'SwitchOn(', 'Renewed(id & ".update"', 'Look id & ".updated"', 'MakeEdit id', 'Renewed(id & ".edit_update"',
                 'Look id & ".edited"', 'Kept(', 'Opened(id & ".reopen"', 'Look id & ".final"']
        self.assertEqual([body.index(s) for s in steps], sorted(body.index(s) for s in steps))
        self.assertNotIn('Update', '\n'.join(procedures(text())['AgainBody']['body']))

    def test_it_deletes_nothing_and_opens_only_inputs_and_its_own_saves(self):
        for host in HOSTS:
            source = text(host)
            for word in FORBIDDEN:
                self.assertNotIn(word, source, word)
            for word in ('FullName', '.Path', 'DisplayFileAlerts', 'CreateTextFile', 'ExportData'):
                self.assertNotIn(word, source, word)
            self.assertEqual((source.count('.Open('), source.count('.SaveAs ')), (1, 2))
            self.assertEqual(source.count('CreateObject('), 1)
            self.assertTrue(all(ord(c) < 127 for c in source))
            self.assertEqual(source.count('\r\n'), source.count('\n'))
            self.assertLess(max(map(len, source.splitlines())), 1000)

    def test_names_and_blocks(self):
        source = text('wsh')
        procs = procedures(source)
        names = re.findall(r'^(?:Sub|Function) (\w+)', source, re.M)
        lower = [n.lower() for n in names]
        self.assertEqual(len(lower), len(set(lower)))
        self.assertEqual(set(lower) & BUILT_IN, set())
        shared = {n.strip().lower() for l in source.splitlines() if l.startswith('Dim ') for n in l[4:].split(',')}
        self.assertEqual(shared & set(lower), set())
        self.assertEqual((shared | set(lower)) & RESERVED, set())
        for name, proc in procs.items():
            local = {p.lower() for p in proc['params']} | {name.lower()}
            for line in proc['body']:
                if line.strip().startswith('Dim '):
                    local |= {re.sub(r'\(\d+\)', '', n).strip().lower() for n in line.strip()[4:].split(',')}
            self.assertEqual(local & RESERVED, set(), name)
            # A local name that equals a procedure hides it. What is assigned has to be declared.
            self.assertEqual((local-{name.lower(), *(['text'] if name == 'Tell' else [])}) & set(lower), set(), name)
            for line in proc['body']:
                hit = re.match(r'\s+(?:If .* Then )?(?:Set |For Each |For )?(\w+)(?: = | In )', line)
                if hit:
                    self.assertIn(hit.group(1).lower(), local | shared, (name, line))
            body = '\n'.join(re.sub(r'"[^"]*"', '""', l) for l in proc['body'])
            for called in set(re.findall(r'(?<![.\w])([A-Z]\w+)\(', body)):
                self.assertIn(called.lower(), set(lower) | BUILT_IN | {'isnumeric', 'isempty', 'ascw', 'createobject', 'ubound', 'msgbox', 'inputbox'}, name)

    def test_only_documented_members(self):
        known = {**MEMBERS, **EARLIER, **NEW}
        for host in HOSTS:
            source = '\n'.join(l for l in text(host).splitlines() if not l.startswith("'"))
            used = set(re.findall(r'(?<=[\w)])\.([A-Z]\w*)', re.sub(r'"[^"]*"', '""', source)))
            self.assertLessEqual(used-HOST-EXTRA-MORE, set(known), host)
        self.assertLessEqual(set(NEW), used)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member in used-HOST-EXTRA-MORE:
            self.assertRegex((base/known[member]).read_text(encoding='utf8'), r'\.'+member+r'\b', member)

    def test_both_hosts_share_everything_but_the_host_section(self):
        catia, wsh = (text(h).splitlines() for h in ('catia', 'wsh'))
        shared = [l for l in catia[catia.index('Sub CATMain()'):] if 'Note "host"' not in l]
        self.assertEqual(shared, [l for l in wsh[wsh.index('Sub CATMain()'):-2] if 'Note "host"' not in l])

    def test_the_archive(self):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed to build the parts')
        with TemporaryDirectory() as tmp:
            said = macro225.bundle(Path(tmp)/'kit')
            self.assertFalse(said['catia_tested'])
            with zipfile.ZipFile(Path(tmp)/'kit'/macro225.BUNDLE) as archive:
                names = archive.namelist()
                self.assertEqual(names, [f'{k}.CATPart' for k in session225.ORDER]+[*HOSTS.values(), TEXT])
                sizes = {k: len(archive.read(f'{k}.CATPart')) for k in session225.ORDER}
                for host, name in HOSTS.items():
                    self.assertEqual(archive.read(name), emit(host, sizes))
                self.assertIn(b'DRAFT', archive.read(TEXT))
                archive.extractall(Path(tmp)/'back')
            self.assertTrue(all(row == dict(input_as_sent=True) for row in macro225.files(Path(tmp)/'back').values()))
            self.assertEqual(macro225.update_errors((Path(tmp)/'back/B1.CATPart').read_bytes()), [])
            with self.assertRaises(Refused):
                macro225.bundle(Path(tmp)/'kit')
        with self.assertRaises(Refused):
            macro225.bundle(macro225.ROOT/'examples')


class JudgeTests(TestCase):
    def test_a_session_in_which_everything_holds(self):
        found = judge(parse_report(''.join(f'{k}={v}\n' for k, v in perfect().items())))
        self.assertEqual(found['groups'], dict(held=session225.ORDER))
        self.assertEqual(found['slow_steps'], [])
        said = words(found)
        self.assertIn('NO PROOF OF A CATIA RUN', said)
        self.assertIn('no solid, as the file holds none', said)

    def test_a_known_wrong_number_brings_its_sentence(self):
        for key, state, volume, part in (('F1', 'edited', 72000, 'did not reach the Pad'), ('F2', 'updated', 72000, 'the formula was not run'), ('F3', 'edited', 79207.2, 'read in mm'),
                                         ('R2', 'edited', 43982.2972, 'inner outline is lost'), ('B2', 'updated', 120000, 'Pocket was not built'), ('D1', 'updated', 39400, 'outside the outline'),
                                         ('D2', 'edited', BY_KEY['D2'].before[0], 'the sketch is not solved'), ('D4', 'edited', 106000, 'kept a length of 20'), ('D5', 'edited', 76398.230, 'kept its length'),
                                         ('D6', 'updated', 71000, 'the switch is not read'), ('D7', 'updated', 3497.345, 'the pattern did nothing'), ('A1', 'edited', 179200, 'did not reach the solid')):
            row = judged(**{f'{key.lower()}__{state}__volume': repr(float(volume))})[key]
            self.assertEqual(row['result'], 'failed', key)
            self.assertIn(part, row['states'][state]['says'] or '', key)
            self.assertEqual(row['first_deviation'], macro225.WHEN[state])
        self.assertIsNone(judged(f1__edited__volume='5.0')['F1']['states']['edited']['says'])

    def test_every_number_of_the_table_in_the_draft_is_known(self):
        table = (macro225.ROOT/'docs/SESSION-3.md').read_text(encoding='utf8').split('## Numbers that tell')[1].split('\n## ')[0]
        rows = re.findall(r'^\| ((?:\w\d,? ?)+).*?\| ([\d,.]+) \| ([\d,.]+):', table, re.M)
        self.assertEqual(len(rows), 8)
        for keys, right, wrong in rows:
            for key in re.findall(r'\w\d', keys):
                right_, wrong_ = (float(x.replace(',', '')) for x in (right, wrong))
                self.assertTrue(any(w and abs(w[0]-right_) < .06 for w in (BY_KEY[key].before, BY_KEY[key].after)), key)
                self.assertTrue(any(abs(v-wrong_) < .6 for v, _, _ in macro225.known_numbers(BY_KEY[key])), key)

    def test_a_mirrored_cut_has_the_right_volume_and_fails(self):
        x, y, z = BY_KEY['B1'].before[1]
        row = judged(b1__updated__cog=f'{-x} {y} {z}')['B1']
        self.assertEqual(row['result'], 'failed')
        self.assertIn('right, but the centroid', row['states']['updated']['text'])
        row = judged(b1__updated__cog='unmeasurable')['B1']
        self.assertEqual(row['result'], 'held as far as measured')

    def test_an_edit_that_was_not_found_is_no_failure(self):
        before = BY_KEY['D1'].before[0]
        changes = {f'd1__{s}__volume': repr(before) for s in ('final', 'fresh')}
        row = judged(**changes, d1__edit='not_found', d1__edit_update=None, d1__edit_update__mark=None, d1__edit_update__seconds=None, d1__edited__volume=None, d1__verdict='no_edit')['D1']
        self.assertEqual(row['result'], 'edit not made')
        self.assertIsNone(row['first_deviation'])
        self.assertIn('not found', row['states']['edited']['text'])

    def test_an_error_keeps_the_words_of_catia(self):
        row = judged(c2__update='failed', c2__update__error_text='Round: edge not found', c2__updated__volume='72000.0')['C2']
        self.assertEqual((row['result'], row['first_deviation']), ('failed', 'step: Update'))
        self.assertEqual(row['steps']['Update']['error'], 'Round: edge not found')

    def test_a_slow_save_is_pointed_out(self):
        obs = perfect()
        obs['c3.save.seconds'] = '95.0'
        self.assertEqual(judge(obs)['slow_steps'], [dict(case='C3', step='save', seconds=95., usual=1.5)])

    def test_malformed_reports_are_refused(self):
        good = ''.join(f'{k}={v}\n' for k, v in perfect().items())
        for bad in (good.replace(macro225.SCHEMA, 'catre.session2/1'), good+'a0.begin=1\n', good+'no equals\n'):
            with self.assertRaises(Refused):
                parse_report(bad)


# What tools/twin96_mock.vbs lacks for this macro: a part without a solid, a feature that is off, more than one body object, a
# plane, a pattern, parameters with values, formulas, windows and the state of the document. Each entry is put in once.
PATCHES = (
    ('    PutS "e_off", False\n    PutS "e_forced", False\n', '    PutS "e_off", False\n    PutS "e_forced", False\n    PutS "e_switch", (parts(16) = "1")\n    If parts(14) = "1" Then PutS "e_solid", -1\n'),
    ('    PutS "e_dirty", False\n    PutS "sketches", 1\nEnd Sub', '    PutS "e_dirty", False\n    PutS "sketches", 1\n    PutS "e_off", (parts(15) = "1")\n    PutS "e_hasoff", (parts(15) = "1")\nEnd Sub'),
    ('            Volume = GetS("e_a0")\n', '            If GetS("e_solid") < 0 Then Err.Raise 1026\n            Volume = GetS("e_a0")\n'),
    ('            For axis = 0 To 2\n', '            If GetS("e_solid") < 0 Then Err.Raise 1026\n            For axis = 0 To 2\n'),
    ("            ' lazy: only a feature", '            If GetS("e_solid") < 0 And (GetS("e_switch") Or Not GetS("e_off")) Then PutS "e_solid", 0\n'
     "            ' lazy: only a feature"),
    ('            PutS "e_off", False\n            PutS "e_forced", True\n', '            SwitchedOn\n'),
    ('Class MockParameters\n    Public Property Get Count\n        Count = 0\n        If GetS("epart") Then Count = 1\n',
     'Sub SwitchedOn()\n    If MockScenario = "stays_off" Then Exit Sub\n    PutS "e_off", False\n    PutS "e_forced", True\n    If GetS("e_switch") Then PutS "e_value", GetS("e_to")\nEnd Sub\n\n'
     'Class MockActivity\n    Public Name\n    Public Property Get Value\n        Value = Not GetS("e_off")\n    End Property\n    Public Property Let Value(v)\n        If v Then SwitchedOn\n'
     '    End Property\n    Public Function ValueAsString()\n        ValueAsString = "false"\n    End Function\nEnd Class\n\n'
     'Class MockParameters\n    Public Property Get Count\n        Count = 0\n        If GetS("epart") Then Count = 1\n        If GetS("e_hasoff") And MockScenario <> "no_activity" Then Count = 2\n'),
    ('        If index <> 1 Or Not GetS("epart") Then Err.Raise 1016\n        Set Item = New MockParameter\n        Item.Name = "Part1\\" & GetS("e_feature") & "\\" & GetS("e_member")\n',
     '        If Not GetS("epart") Or Not IsNumeric(index) Then Err.Raise 1016\n        If index < 1 Or index > Count Then Err.Raise 1016\n        If index = 2 Then\n'
     '            Set Item = New MockActivity\n            Item.Name = "Part1\\PartBody\\" & GetS("e_feature") & "\\Activity"\n            Exit Function\n        End If\n'
     '        Set Item = New MockParameter\n        Item.Name = "Part1\\PartBody\\" & GetS("e_feature") & "\\" & GetS("e_member")\n'
     '        If GetS("e_member") = "value" Then Item.Name = "Part1\\" & GetS("e_feature")\n        If MockScenario = "other_names" Then Item.Name = "Part1\\" & GetS("e_feature") & "\\Strange"\n'
     '        If MockScenario = "no_names" Then Item.Name = "Part1\\Strange"\n'),
    ('Class MockParameter\n    Public Name\n', 'Class MockParameter\n    Public Name\n    Public Property Get Value\n        Value = GetS("e_value")\n    End Property\n'
     '    Public Property Let Value(v)\n        If MockScenario = "read_only" Then Err.Raise 1052\n        PutS "e_value", CDbl(v)\n        PutS "e_dirty", True\n    End Property\n'),
    ('Class MockEFeature\n', 'Class MockRepartition\n    Public Property Get InstancesCount\n        If GetS("e_member") <> "Nb1" Then Err.Raise 438\n        Set InstancesCount = New MockEDim\n    End Property\n'
     '    Public Property Get Spacing\n        If GetS("e_member") <> "Step1" Then Err.Raise 438\n        Set Spacing = New MockEDim\n    End Property\nEnd Class\n\nClass MockEFeature\n'),
    ('    Public Property Get HeadDiameter\n', '    Public Property Get Radius\n        Set Radius = Reach("Radius")\n    End Property\n    Public Property Get Offset\n        Set Offset = Reach("Offset")\n    End Property\n'
     '    Public Property Get FirstDirectionRepartition\n        Set FirstDirectionRepartition = New MockRepartition\n    End Property\n    Public Property Get HeadDiameter\n'),
    ('Class MockECons\n    Public Property Get Count\n        Count = 1\n', 'Class MockECons\n    Public Property Get Count\n        Count = 2\n'),
    ('        If index <> 1 Then Err.Raise 1016\n        Set Item = New MockECon\n', '        If index < 1 Or index > 2 Then Err.Raise 1016\n        Set Item = New MockECon\n'),
    ('Class MockPart\n', 'Class MockBodies\n    Public Only\n    Public Property Get Count\n        Count = 1\n    End Property\n    Public Function Item(index)\n        If index <> 1 Then Err.Raise 1016\n'
     '        Set Item = Only\n    End Function\nEnd Class\n\nClass MockRelation\n    Public Name\n    Public Value\nEnd Class\n\nClass MockRelations\n    Public Property Get Count\n        Count = 0\n'
     '        If GetS("e_feature") = "Width" Then Count = 1\n    End Property\n    Public Function Item(index)\n        Set Item = New MockRelation\n        Item.Name = "Formula.1"\n'
     '        Item.Value = "Part1\\Width /3"\n    End Function\nEnd Class\n\nClass MockPart\n'
     '    Public Property Get Bodies\n        Set Bodies = New MockBodies\n        Set Bodies.Only = MainBody\n    End Property\n    Public Property Get Relations\n        Set Relations = New MockRelations\n'
     '    End Property\n    Public Function FindObjectByName(name)\n        Set FindObjectByName = MainBody.Shapes.Item(name)\n    End Function\n'),
    ('Class MockBody\n', 'Class MockBody\n    Public Name\n'),
    ('    Register body\n', '    Register body\n    body.Name = "Hauptk" & Chr(246) & "rper"\n'),
    ('Class MockDocument\n', 'Class MockWindows\n    Public Count\nEnd Class\n\nClass MockDocument\n    Public Saved\n'),
    ('        Dim f, key\n        Set f = MockFso.CreateTextFile(path, False)\n', '        Dim f, key\n        If MockScenario = "save_fails" Then Err.Raise 1060, "", "Cannot save " & path\n'
     '        Saved = True\n        Set f = MockFso.CreateTextFile(path, False)\n'),
    ('        MockDocs.Count = MockDocs.Count - 1\n', '        If MockScenario <> "stays_open" Then MockDocs.Count = MockDocs.Count - 1\n'),
    ('            If MockScenario = "open_fails" Then Err.Raise 1041\n', '            If MockScenario = "open_fails" Then Err.Raise 1041, "", "Cannot read " & path & " or D:\\private\\name"\n'),
    ('Class MockApplication\n', 'Class MockApplication\n    Public Windows\n'),
    ('    Set app.Documents = MockDocs\n', '    Set app.Documents = MockDocs\n    Set app.Windows = New MockWindows\n    app.Windows.Count = 1\n'),
)


def stand_in():
    code = MOCK.read_text(encoding='ascii').replace('\r\n', '\n')
    for old, new in PATCHES:
        assert code.count(old) == 1, (code.count(old), old)
        code = code.replace(old, new)
    for case in CASES:
        edit = edit_of(case)
        member = ''
        if edit:
            member = {'sketch': 'Sketch1', 'switch': 'Activity'}.get(edit.kind) or ('value' if not edit.feature else edit.role if '\\' not in edit.role else 'FirstLimit.Dimension')
        feature = case.switched or (edit and (edit.feature or edit.role)) or 'Nothing'
        row = [2, feature, member or 'none', edit.old if edit else 1., edit.new if edit else 2.]
        for want in (case.before, case.after or case.before):
            row += [want[0]*1e-9, *(want[1] or (0., 0., 0.))]
        switch = bool(edit and edit.kind == 'switch')
        row += [0, int(not case.opens), int(bool(case.switched) or switch), int(switch)]
        code += f'MockEdits.Add "{case.key}.CATPart", "{"|".join(map(str, row))}"\n'
    return code.replace('\n', '\r\n')


class StandInTests(TestCase):
    def test_every_addition_finds_its_place(self):
        self.assertEqual(stand_in().count('MockEdits.Add "'), len(CASES))


class EngineTests(TestCase):
    """Runs the wsh macro against tools/twin96_mock.vbs with the additions above. This is not a CATIA run."""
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
        # The stand-in looks at the name and the first bytes of a part, so blanks of the right size will do.
        cls.inputs = cls.work/'inputs'
        cls.inputs.mkdir()
        for key, size in SIZES.items():
            (cls.inputs/f'{key}.CATPart').write_bytes(b'V5_CFV2'.ljust(size, b'\0'))
        macro = text('wsh')
        assert macro.count(BIND) == 1
        cls.harness = cls.work/'harness.vbs'
        cls.harness.write_bytes((stand_in()+macro.replace(BIND, 'Set CATIA = NewMockApplication()')).encode('ascii'))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def execute(cls, script, *args):
        env = dict(os.environ, WINEDEBUG='-all')
        done = subprocess.run([*cls.command, '//nologo', cls.native(script), *args], capture_output=True, text=True, timeout=300, env=env, cwd=cls.work)
        return done.stdout or done.stderr          # a script that does not compile says so there

    def run_macro(self, name, scenario='', prepare=None, again=False):
        folder = self.work/name
        if not again:
            shutil.copytree(self.inputs, folder)
            if prepare:
                prepare(folder)
        said = self.execute(self.harness, self.native(folder), *([scenario] if scenario else []))
        return folder, said

    def groups(self, folder):
        found = check(folder)
        self.assertFalse(found['saves_are_catia_containers'])
        return found, found['groups'], {r['case']: r for r in found['cases']}

    def test_two_runs_of_the_whole_session(self):
        folder, said = self.run_macro('whole')
        self.assertIn('First run done.', said)
        found, groups, _ = self.groups(folder)
        self.assertEqual(groups, {'held, restart open': session225.ORDER})
        _, said = self.run_macro('whole', again=True)
        self.assertIn('Done.', said)
        found, groups, rows = self.groups(folder)
        self.assertEqual((found['result'], [s['run'] for s in found['sessions']]), ('complete', ['first', 'second']))
        self.assertEqual(groups, dict(held=session225.ORDER))
        # The macro and the reader judge alike.
        self.assertEqual({r['macro_says'] for r in rows.values()}, {'held'})
        report = (folder/REPORT).read_text(encoding='ascii')
        for line in ('a0.edit.by=direct', 'd1.edit.by=parameter_name', 'f1.edit.by=parameter_name', 'd2.edit.value_hits=2', 'd5.edit.by=direct', 'b3.switch.by=parameter', 'r4.switch=done',
                     'd6.switch.inactive_before=true', 'a0.opened.fits=yes', 'b1.opened.fits=no_target', 'd4.updated.fits=yes', 'f1.fresh.r1.text=Part1\\Width /3', 'a0.fresh.dim=22',
                     'a0.opened.main=Hauptk?rper', 'd2.final.dim=40 40'):
            self.assertIn(line+'\n', report)
        self.assertEqual(len(list(folder.glob('s3_*.CATPart'))), len(CASES))
        before = (folder/REPORT).read_bytes()
        _, said = self.run_macro('whole', again=True)
        self.assertIn('session that is over', said)
        self.assertEqual((folder/REPORT).read_bytes(), before)

    def test_it_stops_if_the_control_fails(self):
        for name, scenario in (('control', 'rung:A0:update_fails'), ('deaf', 'rung:A0:edit_ignored'), ('locked', 'rung:A0:read_only')):
            folder, said = self.run_macro(name, scenario)
            self.assertIn('Stopped.', said)
            found, groups, rows = self.groups(folder)
            self.assertEqual((found['first_run'], found['result']), ('stopped', 'stopped'))
            self.assertEqual(groups['skipped'], session225.ORDER[1:])
            self.assertEqual(rows['B1']['skipped_because'], 'control_failed')
            self.assertEqual([p.name for p in folder.glob('s3_*')], [saved('A0')])
        self.assertEqual(rows['A0']['edit_said'], 'refused')

    def test_a_stored_body_that_is_not_taken(self):
        folder, said = self.run_macro('body', 'rung:A2:open_fails')
        self.assertIn('First run done.', said)
        _, groups, rows = self.groups(folder)
        self.assertEqual((groups['failed'], groups['skipped']), (['A2'], ['R2', 'I2']))
        # The words of CATIA stay, the folder and other paths do not.
        self.assertEqual(rows['A2']['steps']['open']['error'], 'Cannot read (folder)\\A2.CATPart or (path)')
        self.assertNotIn(self.work.name, (folder/REPORT).read_text(encoding='ascii'))

    def test_trees_that_are_not_built_end_the_later_steps(self):
        folder, said = self.run_macro('trees', 'rung:B:update_fails')
        self.assertIn('First run done.', said)
        _, groups, rows = self.groups(folder)
        self.assertEqual(groups['failed'], ['B1', 'B2', 'B3'])
        self.assertEqual(groups['skipped'], session225.ORDER[session225.ORDER.index('B3')+1:])
        # A part whose Update failed is saved all the same.
        self.assertTrue(all((folder/saved(k)).is_file() for k in ('B1', 'B2', 'B3')))
        self.assertEqual(rows['B1']['steps']['save']['said'], 'done')
        # One form that is built is enough to go on.
        _, groups, _ = self.groups(self.run_macro('one', 'rung:B1:update_fails')[0])
        self.assertNotIn('skipped', groups)

    def test_the_open_formula_waits_for_the_settled_one(self):
        folder, _ = self.run_macro('formula', 'rung:F1:edit_ignored')
        _, groups, rows = self.groups(folder)
        self.assertEqual((groups['failed'], groups['skipped']), (['F1'], ['F2']))
        self.assertEqual(rows['F1']['states']['edited']['says'], 'the edit did not reach the Pad')

    def test_an_edit_that_is_not_found(self):
        folder, _ = self.run_macro('names', 'rung:D1:no_names')
        found, groups, rows = self.groups(folder)
        self.assertEqual((groups['edit not made'], 'failed' in groups), (['D1'], False))
        self.assertEqual((rows['D1']['macro_says'], rows['D1']['edit_said']), ('no_edit', 'not_found'))
        self.assertIn('its dimension was not found', words(found))
        # CATIA may list it under another name. Then the feature and the number decide.
        folder, _ = self.run_macro('other', 'rung:D1:other_names')
        self.assertIn('d1.edit.by=parameter_value\n', (folder/REPORT).read_text(encoding='ascii'))

    def test_the_switch(self):
        folder, _ = self.run_macro('plain', 'rung:B3:no_activity')
        self.assertIn('b3.switch.by=activate\n', (folder/REPORT).read_text(encoding='ascii'))
        self.assertEqual(self.groups(folder)[2]['B3']['result'], 'held, restart open')
        folder, _ = self.run_macro('dead', 'rung:B3:stays_off')
        row = self.groups(folder)[2]['B3']
        self.assertEqual((row['result'], row['macro_says']), ('not switched on', 'no_switch'))

    def test_a_save_that_fails_is_written_down(self):
        folder, said = self.run_macro('save', 'rung:C3:save_fails')
        self.assertIn('First run done.', said)
        _, said = self.run_macro('save', again=True)
        self.assertIn('Done.', said)
        _, groups, rows = self.groups(folder)
        self.assertEqual(groups['failed'], ['C3'])
        self.assertEqual((rows['C3']['first_deviation'], rows['C3']['after_restart']), ('step: save', 'no_save'))

    def test_a_crash_costs_one_part(self):
        folder, said = self.run_macro('crash', 'rung:C1:crash_on_open')
        self.assertNotIn('First run done.', said)
        _, said = self.run_macro('crash', again=True)
        self.assertIn('First run done.', said)
        _, groups, rows = self.groups(folder)
        self.assertEqual(groups['crashed'], ['C1'])
        self.assertEqual(rows['C1']['first_deviation'], 'step: open')
        self.assertNotIn('skipped', groups)
        # In the second run too.
        _, said = self.run_macro('crash', 'rung:s3_d4:crash_on_open', again=True)
        self.assertIn('Done.', said)            # the stand-in crashes on containers only, and its saves are text
        self.assertEqual(self.groups(folder)[2]['C1']['after_restart'], 'no_save')

    def test_a_part_that_stays_open_ends_the_run(self):
        folder, said = self.run_macro('open', 'rung:C2:stays_open')
        self.assertIn('could not be closed', said)
        self.assertIn('c2.left_open=true\n', (folder/REPORT).read_text(encoding='ascii'))

    def test_without_a_centroid_nothing_is_called_right(self):
        folder, _ = self.run_macro('nocog', 'rung:B1:no_cog')
        row = self.groups(folder)[2]['B1']
        self.assertIn('The centroid was not measured', row['states']['updated']['text'])

    def test_refuses_before_touching_anything(self):
        def stranger(folder):
            (folder/'notes.doc').write_text('x', encoding='ascii')

        folder, said = self.run_macro('stranger', prepare=stranger)
        self.assertIn('Nothing was done.', said)
        self.assertFalse((folder/REPORT).exists())
        self.assertIn('Nothing was done.', self.run_macro('busy', 'busy')[1])

        def other(folder):
            (folder/'A1.CATPart').write_bytes(b'V5_CFV2')
            (folder/'messages.txt').write_text('none', encoding='ascii')
            (folder/saved('C6')).write_bytes(b'mine')

        folder, said = self.run_macro('resized', prepare=other)
        _, _, rows = self.groups(folder)
        self.assertEqual(rows['A1']['skipped_because'], 'input_size')
        # A file that is there is never written over.
        self.assertEqual((folder/saved('C6')).read_bytes(), b'mine')
        self.assertEqual(rows['C6']['steps']['save']['said'], 'target_exists')


if __name__ == '__main__':
    main()
