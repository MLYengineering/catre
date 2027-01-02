"""H-145 session macro. No CATIA session ran. The engine tests need cscript or Wine and SciPy."""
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

from tools import ablate129, bold146, harvest130, session2
from tools.session2 import BOLD, HOSTS, MIXED, PAIRS, REPORT, SHIPPED, STATES, cases, check, emit, judge, parse_report
from tools.test_ablate129 import rung_rows
from tools.test_accept106 import EXTRA
from tools.test_harvest130 import BUILT_IN, IN_REACH
from tools.test_harvest130 import NEW as HARVESTED
from tools.test_ladder121 import MORE
from tools.test_twin96 import BIND, FORBIDDEN, HOST, MEMBERS, MOCK, engine
from tools.twin96 import Refused

# Two members beyond those of the harvest macro.
NEW = {**HARVESTED, 'Activate': 'mec_mod_interfaces/part.py', 'ValueAsString': 'knowledge_interfaces/parameter.py',
       'ExportData': 'in_interfaces/document.py'}
# Members of the two objects that read and write a file as bytes. They are not CATIA's.
STREAM = {'Charset', 'LoadFromFile', 'ReadText', 'WriteText', 'SaveToFile', 'Read', 'Write'}
BLOCK = dict(volume_mm3=179200., centroid_mm=[0., 0., 8.])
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
    dims = None
    if case.kind == 'ablate':
        rung = ablate129.BY_KEY[case.source]
        for key, value in rung_rows(rung)[1:]:
            rows.append(('a_'+key.replace('.reopened.', '.final.'), value))
        return rows
    if case.kind in ('sweep', 'patch', 'mixed') or case.source in SWEPT or case.source in bold146.PATCH \
            or case.source.startswith('m_'):
        return rows+bold_rows(case)+[(f'{k}.end', 'complete')]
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
            dims = {n: pair['access']['to_mm'] for n in which}
            if case.kind == 'native':
                dims['opened'] = dims['updated'] = pair['access']['from_mm']
    for state, saved in STATES[case.kind]:
        rows += state_rows(k, state, volumes[state], centres[state], saved)
        if dims:
            rows.append((f'{k}.{state}.dim', repr(float(dims[state]))))
    return rows+[(f'{k}.end', 'complete')]


SWEPT = {'g_'+name[1]: row for name, row in BOLD['sweep'].items()}


def bold_rows(case):
    """The lines of a case of H-146 if every one of the three hypotheses holds at the plain update."""
    k, source = case.key, case.source if case.kind == 'fresh' else case.key
    rows = []
    if source in SWEPT:
        want = SWEPT[source]
        for state, saved in STATES[case.kind]:
            solid = BLOCK if state == 'off' else want
            rows += state_rows(k, state, solid['volume_mm3'], solid['centroid_mm'], saved)
        return rows
    if source in bold146.PATCH:
        patch = bold146.PATCH[source]
        old, new = (patch.volume(patch.access[v]) for v in ('from_mm', 'to_mm'))
        if case.kind == 'patch':
            rows += [(f'{k}.patch.method', 'adodb'), (f'{k}.patch.form', 'value'), (f'{k}.patch.occurrences', 3),
                     (f'{k}.patch.offsets', '10501 25753 25831'), (f'{k}.patch.replaced', patch.count),
                     (f'{k}.open', 'done'), (f'{k}.touch', 'done'), (f'{k}.force', 'done')]
        for state, saved in STATES[case.kind]:
            before = state == 'built' or (state == 'opened' and patch.count)
            rows += state_rows(k, state, old if before else new, (0, 0, 0), saved)
            rows.append((f'{k}.{state}.dim', repr(float(patch.access['from_mm' if state == 'built' else 'to_mm']))))
        return rows
    pair = PAIRS[source[2:].upper()]
    for state, saved in STATES[case.kind]:
        solid = pair['original' if state == 'opened' else 'edited']
        rows += state_rows(k, state, solid['volume_mm3'], solid['centroid_mm'], saved)
        rows.append((f'{k}.{state}.dim', repr(float(pair['access']['to_mm']))))
    actions = ('open', 'update', 'touch', 'force', 'reopen') if case.kind == 'mixed' else ('open',)
    return rows+[(f'{k}.{action}', 'done') for action in actions]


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
        self.assertEqual(set(sums), set(HOSTS.values()) | {session2.BUNDLE})
        for host, name in HOSTS.items():
            self.assertEqual((SHIPPED/name).read_bytes(), emit(host), name)
            self.assertEqual(sha256(emit(host)).hexdigest(), sums[name])

    def test_the_shipped_archive_is_the_package(self):
        # Needs no builder: every entry is compared with its record or with the generator of the macro.
        raw = (SHIPPED/session2.BUNDLE).read_bytes()
        record = json.loads((session2.ROOT/'state/h145.json').read_text(encoding='ascii'))['archive']
        self.assertEqual((sha256(raw).hexdigest(), len(raw)), (record['sha256'], record['bytes']))
        sums = dict(reversed(line.split('  ')) for line in
                    (SHIPPED/'SHA256SUMS').read_text(encoding='ascii').splitlines())
        self.assertEqual(sums[session2.BUNDLE], record['sha256'])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = archive.namelist()
            wanted = session2.inputs()
            self.assertEqual(sorted(names), sorted([*wanted, *session2.KIT]))
            self.assertEqual(len(names), record['entries'])
            for name, (size, digest) in wanted.items():
                data = archive.read(name)
                self.assertEqual((len(data), sha256(data).hexdigest()), (size, digest), name)
            for host, name in HOSTS.items():
                self.assertEqual(archive.read(name), emit(host), name)
            self.assertEqual(archive.read('README.txt'), session2.readme())
            # Flat, and nothing that a tester would have to trust beyond parts, two macros and a text.
            self.assertTrue(all('/' not in n and '\\' not in n for n in names))
            self.assertEqual({n.rsplit('.', 1)[1] for n in names}, {'CATPart', 'CATScript', 'vbs', 'txt'})

    def test_the_record_matches(self):
        stored = json.loads((session2.ROOT/'state/h145.json').read_text(encoding='ascii'))
        fresh = session2.summary()
        self.assertEqual({k: stored[k] for k in fresh}, fresh)
        self.assertIs(stored['catia_tested'], False)

    def test_the_stages_come_in_their_order(self):
        kinds = [c.kind for c in FIRST]
        # The safest first: what CATIA builds itself, the pairs, consistent plates, files CATIA wrote and
        # the macro changed, and last the parts that disagree on purpose.
        order = [k for i, k in enumerate(kinds) if i == 0 or k != kinds[i-1]]
        self.assertEqual(order, ['harvest']+['native', 'offline']*len(PAIRS)+['sweep', 'patch', 'mixed', 'ablate'])
        self.assertEqual({c.kind for c in SECOND}, {'fresh'})
        self.assertEqual(len(SECOND), 2*len(PAIRS)+len(ablate129.RUNGS)+8+len(bold146.PATCHES)+len(MIXED))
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
            # The inputs, the reopened copy, the copy after a restart and the copy the macro changed.
            self.assertEqual(source.count('.Open('), 4)
            # The only file the macro writes itself is new, and it reads it back.
            self.assertEqual(source.count('WriteBytes target, out'), 1)
            self.assertIn('If Fso.FileExists(path) Then Halt "target_exists"', source)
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
            self.assertLessEqual(used-HOST-EXTRA-MORE-STREAM, set(MEMBERS) | set(NEW), host)
            for member in STREAM:
                for line in source.splitlines():
                    if '.'+member+' ' in line+' ' or '.'+member+'(' in line:
                        self.assertRegex(line, r'^\s+(stream|file)\.|= (stream|file)\.', member)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member in used-HOST-EXTRA-MORE-STREAM:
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

    def test_the_three_hypotheses_when_everything_holds(self):
        bold = judge(parse_report(report_text()))['bold']
        self.assertEqual(bold['conclusions'], dict(stored_solid_is_not_needed=True, plain_update_is_enough=True,
                                                   native_file_takes_a_blind_patch=True,
                                                   generator_is_a_function=True))
        self.assertEqual(bold['stored_solid']['rebuilt_by'], {'update': list(MIXED)})
        self.assertEqual(bold['stored_solid']['stored_solid_shown_on_open'], list(MIXED))
        self.assertIs(bold['blind_patch']['control_opens_unchanged'], True)
        self.assertEqual(len(bold['generator']['holds']), 8)

    def old_solid(self, key, states):
        pair = PAIRS[key[-3:].upper()]['original']
        out = {}
        for state in states:
            out[f'{key}.{state}.volume'] = pair['volume_mm3']*1e-9
            out[f'{key}.{state}.cog'] = ' '.join(map(repr, pair['centroid_mm']))
        return out

    def test_which_step_makes_catia_rebuild(self):
        for states, want in ((('updated',), 'touch'), (('updated', 'touched'), 'off_on'),
                             (('updated', 'touched', 'rebuilt', 'final'), 'never')):
            change = self.old_solid('m_e05', states)
            if want == 'never':
                change.update(self.old_solid('f_m_e05', ('fresh',)))
            bold = judge(parse_report(report_text(change=change)))['bold']
            case = next(c for c in bold['stored_solid']['cases'] if c['pair'] == 'E05')
            self.assertEqual(case['rebuilt_by'], want)
            self.assertEqual(bold['stored_solid']['rebuilt_by'][want], ['E05'])
            self.assertIs(bold['conclusions']['plain_update_is_enough'], False)
            # One feature that CATIA never rebuilds refutes the hypothesis. A later step does not.
            self.assertIs(bold['conclusions']['stored_solid_is_not_needed'], want != 'never')
            self.assertEqual('E05' in bold['stored_solid']['rebuilt_and_kept_after_restart'], want != 'never')

    def test_a_rebuild_that_is_lost_after_the_restart(self):
        bold = judge(parse_report(report_text(change=self.old_solid('f_m_e12', ('fresh',)))))['bold']
        self.assertNotIn('E12', bold['stored_solid']['rebuilt_and_kept_after_restart'])
        self.assertIs(bold['conclusions']['stored_solid_is_not_needed'], False)
        # Not measured after the restart: open, not refuted.
        bold = judge(parse_report(report_text(change={'f_m_e12.fresh.volume': 'unmeasurable'})))['bold']
        self.assertIsNone(bold['conclusions']['stored_solid_is_not_needed'])
        # A move is judged by its centroid alone. Without one the step is not credited.
        self.assertNotIn('E14', MIXED)
        gone = {f'm_e27.{state}.cog': 'unmeasurable' for state, _ in STATES['mixed']}
        bold = judge(parse_report(report_text(change=gone)))['bold']
        self.assertEqual(bold['stored_solid']['rebuilt_by']['not_measured'], ['E27'])
        self.assertIsNone(bold['conclusions']['stored_solid_is_not_needed'])

    def test_the_patch_of_a_native_file(self):
        patch = bold146.PATCH['p_pad']
        old = patch.volume(23.4375)*1e-9
        # CATIA opens the copy and never builds the new length.
        stale = {f'p_pad.{state}.volume': old for state in ('updated', 'touched', 'rebuilt', 'final')}
        bold = judge(parse_report(report_text(change={**stale, 'f_p_pad.fresh.volume': old})))['bold']
        self.assertEqual(bold['blind_patch']['rebuilt_by']['p_pad'], 'never')
        self.assertIs(bold['conclusions']['native_file_takes_a_blind_patch'], False)
        self.assertEqual(bold['blind_patch']['reads_the_new_value'],
                         ['p_pad', 'p_pocket', 'p_radius1', 'p_radius2', 'p_hole'])
        # The number is in the file and CATIA shows the old one: the file holds it a second time.
        bold = judge(parse_report(report_text(change={'p_pad.opened.dim': '23.4375'})))['bold']
        self.assertNotIn('p_pad', bold['blind_patch']['reads_the_new_value'])
        # The bytes were not found: nothing was opened, nothing is concluded from this case.
        gone = {key: None for key in parse_report(report_text()) if key.startswith(('p_hole.', 'f_p_hole.'))}
        gone.update({'p_hole.begin': 1, 'p_hole.patch.occurrences': 0, 'p_hole.stage': 'patch',
                     'p_hole.reason': 'value_not_found', 'p_hole.end': 'stopped'})
        bold = judge(parse_report(report_text(change=gone)))['bold']
        self.assertEqual(bold['blind_patch']['not_patched'], {'p_hole': 'value_not_found'})
        self.assertIs(bold['conclusions']['native_file_takes_a_blind_patch'], True)
        # The control differs: then the routine or CATIA's save is the cause, not the patch.
        bold = judge(parse_report(report_text(change={'p_identity.final.volume': 1e-4})))['bold']
        self.assertIs(bold['blind_patch']['control_opens_unchanged'], False)

    def test_a_plate_that_is_rebuilt_differently(self):
        row = BOLD['sweep']['G3_plate.CATPart']
        self.assertEqual((row['radius_mm'], row['depth_mm']), (39.5, 15.9))
        bold = judge(parse_report(report_text(change={'g_3.rebuilt.volume': row['volume_mm3']*1e-9+1e-9})))['bold']
        self.assertEqual(list(bold['generator']['fails']), ['G3_plate.CATPart'])
        self.assertIs(bold['conclusions']['generator_is_a_function'], False)
        # The stored solid is shown again where the pocket should be off.
        bold = judge(parse_report(report_text(change={'g_3.off.volume': row['volume_mm3']*1e-9})))['bold']
        self.assertEqual(list(bold['generator']['fails']), ['G3_plate.CATPart'])

    def test_step_files_are_compared_without_a_kernel(self):
        def step(radius, faces=7):
            lines = ['ISO-10303-21;', 'DATA;']
            lines += [f"#{i}=ADVANCED_FACE('',(#1),#2,.T.);" for i in range(10, 10+faces)]
            lines += ["#40 = PLANE ( '', #3 ) ;", f"#41=CYLINDRICAL_SURFACE('',#4,{radius});",
                      "#50=CARTESIAN_POINT('',(-70.,-40.,0.));", "#51=CARTESIAN_POINT('',(70.,40.,1.6E1));", 'ENDSEC;']
            return '\n'.join(lines).encode('ascii')

        one = session2.step_signature(step(18.))
        self.assertEqual(one, dict(faces=7, planes=1, radii={'CYLINDRICAL_SURFACE': [18.0]},
                                   box=[[-70.0, -40.0, 0.0], [70.0, 40.0, 16.0]]))
        self.assertIsNone(session2.step_signature(b'ISO-10303-21;\n/* stand-in, no geometry */\n'))
        self.assertIsNone(session2.step_signature(b'V5_CFV2'))
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, raw in (('s2_n_e01__final.stp', step(18.)), ('s2_o_e01__final.stp', step(18.)),
                              ('s2_m_e01__final.stp', step(15.)), ('s2_n_e02__final.stp', step(15.)),
                              ('s2_o_e02__final.stp', step(15., faces=8))):
                (folder/name).write_bytes(raw)
            found = session2.steps(folder)
        self.assertEqual((found['pairs_same_solid'], found['pairs_differ']), (['E01'], ['E02']))
        self.assertEqual((found['mixed_same_as_edited'], found['mixed_differ']), ([], ['E01']))

    def test_the_changed_bytes_are_checked_in_the_files(self):
        patch = bold146.PATCH['p_radius2']
        old, new = (bytes.fromhex(bold146.double_hex(patch.access[k])) for k in ('from_mm', 'to_mm'))
        built = b'head'+old+b'-'+old+b'solid'+old
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/'s2_p_radius2__built.CATPart').write_bytes(built)
            (folder/'s2_p_radius2__patched.CATPart').write_bytes(b'head'+new+b'-'+new+b'solid'+old)
            (folder/'s2_p_radius1__built.CATPart').write_bytes(built)
            (folder/'s2_p_radius1__patched.CATPart').write_bytes(b'head'+new+b'-'+new+b'solid'+old)
            (folder/'s2_p_identity__built.CATPart').write_bytes(built)
            (folder/'s2_p_identity__patched.CATPart').write_bytes(built[:-1])
            found = session2.patched_files(folder)
        self.assertEqual(found['p_radius2'], dict(same_size=True, bytes_changed=2, first=10, as_asked=True))
        # One occurrence was asked for and two were changed.
        self.assertIs(found['p_radius1']['as_asked'], False)
        self.assertEqual(found['p_identity'], dict(same_size=False))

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

    def test_a_stale_solid_after_the_restart_never_passes(self):
        # The counter-check of 29 December 2026: the fresh observations of one side are those of the
        # original. With the centroid three moves at equal volume used to pass without it, and the
        # thread depth, which changes no mass, passed always.
        for side in 'no':
            for mode in ('stale', 'missing', 'unmeasurable'):
                change = {}
                for name, pair in PAIRS.items():
                    prefix, old = f'f_{side}_{name.lower()}.fresh.', pair['original']
                    change[prefix+'volume'] = old['volume_mm3']*1e-9
                    change[prefix+'cog'] = {'stale': ' '.join(map(repr, old['centroid_mm'])), 'missing': None,
                                            'unmeasurable': mode}[mode]
                    change[prefix+'dim'] = repr(float(pair['access']['from_mm']))
                found = judge(parse_report(report_text(change=change)))['pairs']
                self.assertEqual(found['hold_after_restart'], [], (side, mode))
                # A contradiction is a finding. Only a move without a centroid is left undecided.
                self.assertEqual(list(found['unverified']), [] if mode == 'stale' else ['E27', 'E28', 'E32'])
                self.assertEqual(found['both'], list(PAIRS))
                for case in found['cases']:
                    # The old value was read back: a finding for every pair, also without a centroid.
                    self.assertIs(case['after_restart'][side+'_'], False, (case['pair'], mode))
                    self.assertIs(case['after_restart']['on'[side == 'o']+'_'], True)

    def test_without_a_centroid_a_move_is_unverified_and_not_passed(self):
        moves = [n for n, p in PAIRS.items() if p['original']['volume_mm3'] == p['edited']['volume_mm3']
                 and p['original']['centroid_mm'] != p['edited']['centroid_mm']]
        self.assertEqual(moves, ['E27', 'E28', 'E32'])
        change = {key: 'unmeasurable' for case in FIRST+SECOND if case.kind in ('native', 'offline', 'fresh')
                  and not case.source.startswith('a_') for state, _ in STATES[case.kind]
                  for key in [f'{case.key}.{state}.cog']}
        found = judge(parse_report(report_text(change=change)))['pairs']
        rest = [n for n in PAIRS if n not in moves]
        for key in ('catia_makes_the_edit', 'catia_takes_the_edited_part', 'both', 'hold_after_restart'):
            self.assertEqual(found[key], rest, key)
        self.assertEqual(list(found['unverified']), moves)
        for case in found['cases']:
            want = None if case['pair'] in moves else True
            self.assertIs(case['catia_makes_the_edit'], want, case['pair'])
            self.assertEqual(case['native']['findings'], [])
        self.assertIn('n_e27.opened.centroid_mm: not measured', found['unverified']['E27'][0])

    def test_the_thread_depth_needs_its_own_reading(self):
        case = lambda found: next(c for c in found['pairs']['cases'] if c['pair'] == 'E14')
        self.assertEqual(case(judge(parse_report(report_text())))['told_by'], ['dimension'])
        self.assertEqual({c['pair'] for c in judge(parse_report(report_text()))['pairs']['cases']
                          if c['told_by'] == ['dimension']}, {'E14'})
        # Not read: unverified, with the solid in perfect agreement.
        found = judge(parse_report(report_text(change={'f_n_e14.fresh.dim': 'unreadable'})))
        self.assertIsNone(case(found)['after_restart']['n_'])
        self.assertNotIn('E14', found['pairs']['hold_after_restart'])
        self.assertEqual(found['pairs']['unverified'],
                         {'E14': ['f_n_e14.fresh.dimension: not read, and the solid does not show this edit']})
        # Read, and it is the old value.
        found = judge(parse_report(report_text(change={'o_e14.final.dim': '10.0'})))
        self.assertIs(case(found)['catia_takes_the_edited_part'], False)
        self.assertEqual(case(found)['offline']['findings'],
                         ['o_e14.final.dimension: predicted [12.0], observed [10.0]'])
        # A dimension that disagrees is a finding for every pair, also where the solid agrees.
        found = judge(parse_report(report_text(change={'n_e05.final.dim': '14.0'})))
        self.assertNotIn('E05', found['pairs']['catia_makes_the_edit'])

    def test_a_sketch_with_two_equal_distances(self):
        # Two constraints of 35 mm: the macro takes the first and says that there were two. The list of
        # the original with one value replaced is what the later states must show.
        both = {f'{k}.{state}.dim': value for k, states in (
            ('n_e27', (('opened', '55 25'), ('updated', '55 25'), ('pending', '50 25'), ('edited', '50 25'),
                       ('final', '25 50'))),
            ('o_e27', (('opened', '50 25'), ('updated', '50 25'), ('final', '50 25'))),
            ('f_n_e27', (('fresh', '50 25'),)), ('f_o_e27', (('fresh', '50 25'),))) for state, value in states}
        found = judge(parse_report(report_text(change={**both, 'n_e27.constraint_candidates': 2})))
        self.assertIn('E27', found['pairs']['both'])
        self.assertEqual(found['pairs']['ambiguous_constraint'], ['E27'])
        # The other distance was driven instead.
        found = judge(parse_report(report_text(change={**both, 'o_e27.final.dim': '55 20'})))
        self.assertNotIn('E27', found['pairs']['catia_takes_the_edited_part'])
        # A radius kept as a diameter.
        found = judge(parse_report(report_text(change={
            f'{k}.{state}.dim': '30' if (k, state) in (('n_e01', 'opened'), ('n_e01', 'updated')) else '36'
            for k, kind in (('n_e01', 'native'), ('o_e01', 'offline'), ('f_n_e01', 'fresh'), ('f_o_e01', 'fresh'))
            for state, _ in STATES[kind]})))
        self.assertIn('E01', found['pairs']['hold_after_restart'])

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
    for name, pair in PAIRS.items():
        access, old, new = pair['access'], pair['original'], pair['edited']
        values = [old['volume_mm3']*1e-9, *old['centroid_mm'], new['volume_mm3']*1e-9, *new['centroid_mm']]
        # 0: the original. 1: the edited part. 2: the new value over the old solid.
        rows = [(old['file'], 0), (new['file'], 1)]+([(MIXED[name][0], 2)] if name in MIXED else [])
        for file, start in rows:
            out += (f'MockEdits.Add "{file}", "{old["shapes"]}|{access["feature"]}|'
                    f'{session2.member_of(pair)}|{float(access["from_mm"])!r}|{float(access["to_mm"])!r}|'
                    + '|'.join(repr(float(v)) for v in values)+f'|{start}"\r\n')
    for r in ablate129.RUNGS:
        if r.key != 'control':
            out += (f'MockAblations.Add "{r.file}", "{r.target} {r.solid or 15} {int("Pad" in r.off)} '
                    f'{int("Pocket" in r.off)} {r.spec} {int(r.marked)} {int(r.solid is None)}"\r\n')
    for name, row in BOLD['sweep'].items():
        radius, depth = repr(row['radius_mm']), repr(row['depth_mm'])
        out += f'MockAblations.Add "{name}", "{radius} {radius} 0 0 {radius} 0 0 {depth}"\r\n'
    lengths = {patch.access[k] for patch in bold146.PATCHES for k in ('from_mm', 'to_mm')}
    for value in sorted(lengths):
        out += f'AddDouble "{value:.10g}", "{bold146.double_hex(value)}"\r\n'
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
        for name, raw in bold146.files().items():
            (cls.inputs/name).write_bytes(raw)
        macro = text('wsh')
        cls.macro = macro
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
        return done.stdout or done.stderr          # a script that does not compile says so there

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
        self.assertEqual(found['pairs']['unverified'], {})
        self.assertEqual(found['pairs']['ambiguous_constraint'], [])
        report = (folder/REPORT).read_text(encoding='ascii')
        for line in ('n_e14.opened.dim=10', 'n_e14.pending.dim=12', 'f_o_e14.fresh.dim=12', 'n_e27.opened.dim=55',
                     'f_n_e27.fresh.dim=50', 'n_e27.constraint_candidates=1'):
            self.assertIn(line+'\n', report)
        self.assertEqual(report.count('.dim='), 32*(5+3+2)+len(MIXED)*6+5*7)
        # Stage 3: the reader of H-129 gets all nine parts and all six states.
        self.assertEqual(found['ablation']['completed'], [r.key for r in ablate129.RUNGS])
        self.assertTrue(all(v is True for v in found['ablation']['conclusions'].values()))
        # Stage 4: every final save reads the same after the restart.
        self.assertTrue(all(v is True for v in found['ablation']['holds_after_restart'].values()))
        files = found['files']
        self.assertEqual((files['inputs_present'], files['inputs'], files['inputs_that_differ_from_their_digest']),
                         (73+len(MIXED)+8, 73+len(MIXED)+8, []))
        # H-146. The stand-in rebuilds at every update, so the three hypotheses hold there at the first step.
        bold = found['bold']
        self.assertEqual(bold['conclusions'], dict(stored_solid_is_not_needed=True, plain_update_is_enough=True,
                                                   native_file_takes_a_blind_patch=True,
                                                   generator_is_a_function=True))
        self.assertEqual(bold['stored_solid']['stored_solid_shown_on_open'], list(MIXED))
        self.assertEqual(bold['stored_solid']['rebuilt_and_kept_after_restart'], list(MIXED))
        patch = bold['blind_patch']
        self.assertIs(patch['control_opens_unchanged'], True)
        # The stand-in has no Hole. That case stops alone where it builds the part.
        self.assertEqual(patch['opened'], ['p_pad', 'p_pocket', 'p_radius1', 'p_radius2'])
        self.assertEqual(patch['reads_the_new_value'], patch['opened'])
        self.assertEqual(patch['rebuilt_and_kept_after_restart'], patch['opened'])
        self.assertEqual(patch['not_patched'], {'p_hole': 'operation_failed'})
        self.assertTrue(all(row['as_asked'] for row in patch['files'].values()))
        self.assertEqual(patch['files']['p_identity']['bytes_changed'], 0)
        self.assertEqual({c['case']: (c['occurrences'], c['replaced']) for c in patch['cases'] if c['opened']},
                         {'p_identity': (2, 0), 'p_pad': (2, 1), 'p_pocket': (2, 1), 'p_radius1': (3, 1),
                          'p_radius2': (3, 2)})
        self.assertEqual(len(bold['generator']['holds']), 8)
        self.assertEqual(len(bold['generator']['hold_after_restart']), 8)
        # A STEP file for the 5 harvested parts, both sides of the pairs, and each plate, patch and mixed part.
        self.assertEqual((bold['step']['exported'], bold['step']['failed'], bold['step']['with_geometry']),
                         (5+64+8+5+len(MIXED), 0, 0))
        self.assertEqual(bold['catdua'], [])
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

    def test_catia_may_need_more_than_an_update(self):
        for scenario, want in (('lazy', 'touch'), ('frozen', 'off_on')):
            folder, said = self.run_macro(scenario, 'rung:M:'+scenario)
            self.assertIn('First run done.', said)
            bold = check(folder)['bold']
            self.assertEqual(bold['stored_solid']['rebuilt_by'], {want: list(MIXED)}, scenario)
            self.assertIs(bold['conclusions']['plain_update_is_enough'], False)
            # Open until the restart has shown that the rebuilt solid stays.
            self.assertIsNone(bold['conclusions']['stored_solid_is_not_needed'])
        folder, _ = self.run_macro('ignored_mixed', 'rung:M05_:edit_ignored')
        bold = check(folder)['bold']
        self.assertEqual(bold['stored_solid']['rebuilt_by']['never'], ['E05'])
        self.assertIs(bold['conclusions']['stored_solid_is_not_needed'], False)
        self.assertEqual(len(check(folder)['pairs']['both']), len(PAIRS))

    def test_a_patched_native_file_that_needs_a_touch(self):
        folder, _ = self.run_macro('lazy_patch', 'rung:s2_p_:lazy')
        patch = check(folder)['bold']['blind_patch']
        # The stand-in takes a limit that is set to its own value for unchanged, and a constraint for changed.
        # So the three steps separate here as they may in CATIA.
        self.assertEqual(patch['rebuilt_by'], {'p_pad': 'off_on', 'p_pocket': 'off_on', 'p_radius1': 'touch',
                                               'p_radius2': 'touch'})
        self.assertEqual(patch['reads_the_new_value'], ['p_pad', 'p_pocket', 'p_radius1', 'p_radius2'])

    def test_without_a_step_licence_nothing_else_changes(self):
        folder, said = self.run_macro('nostep', 'no_step')
        self.assertIn('First run done.', said)
        found = check(folder)
        self.assertEqual((found['bold']['step']['exported'], found['bold']['step']['failed']), (0, 5+64+8+5+len(MIXED)))
        self.assertEqual(found['pairs']['both'], list(PAIRS))
        self.assertEqual(len(found['bold']['generator']['holds']), 8)

    def test_the_patcher_changes_exactly_the_bytes_it_is_asked_to(self):
        # On a real part, with the routine of the macro: the first of the doubles 16.0 becomes 17.0.
        source = self.work/'real.CATPart'
        shutil.copy(session2.ROOT/'examples/native/K5_13.CATPart', source)
        driver = ['Set Fso = CreateObject("Scripting.FileSystemObject")',
                  'ReportPath = Fso.BuildPath(WScript.Arguments(0), "patch_report.txt")',
                  'Patcher = ""', 'Found = ""', 'On Error Resume Next',
                  'PatchFile "t", Fso.BuildPath(WScript.Arguments(0), "real.CATPart"), '
                  'Fso.BuildPath(WScript.Arguments(0), "changed.CATPart"), '
                  f'"{bold146.double_hex(16.0)}", "{bold146.double_hex(17.0)}", 1, "", ""',
                  'If Err.Number = 0 Then WScript.Echo "patched" Else WScript.Echo "stopped: " & Reason']
        macro = self.macro.replace(BIND, 'Set CATIA = Nothing')
        self.assertTrue(macro.endswith('\r\nCATMain\r\n'))
        script = self.work/'patch.vbs'
        script.write_bytes((macro[:-len('CATMain\r\n')]+'\r\n'.join(driver)+'\r\n').encode('ascii'))
        said = self.execute(script, self.native(self.work))
        if 'stopped' in said:
            # Where ADODB is there, its iso-8859-1 gives the bytes 80 to 9F back as other characters. So it was in the
            # second native session, and its macro is closed (docs/NATIVE-RUN-2.md, test 2). What has to hold is that the
            # routine notices, and that no later step takes the copy for a good one.
            self.assertEqual(said.strip(), 'stopped: patcher_not_faithful')
            report = (self.work/'patch_report.txt').read_text(encoding='ascii')
            self.assertIn('t.patch.method=adodb', report)
            self.assertNotIn('t.patch.replaced', report)
            return
        self.assertIn('patched', said)
        before, after = source.read_bytes(), (self.work/'changed.CATPart').read_bytes()
        at = before.find(bytes.fromhex(bold146.double_hex(16.0)))
        self.assertEqual(after, before[:at]+bytes.fromhex(bold146.double_hex(17.0))+before[at+8:])
        self.assertEqual(sum(a != b for a, b in zip(before, after)), 1)
        report = (self.work/'patch_report.txt').read_text(encoding='ascii')
        self.assertIn(f't.patch.bytes={len(before)}', report)
        self.assertIn('t.patch.replaced=1', report)
        self.assertIn(f't.patch.offsets={at} ', report)
        # A second run must not write over the copy.
        self.assertNotIn('patched', self.execute(script, self.native(self.work)))
        self.assertEqual((self.work/'changed.CATPart').read_bytes(), after)

    def test_an_installation_that_measures_no_centre(self):
        folder, said = self.run_macro('nocog', 'no_cog')
        self.assertIn('First run done.', said)
        _, said = self.run_macro('nocog', 'no_cog', again=True)
        self.assertIn('Done.', said)
        found = check(folder)['pairs']
        moves = ['E27', 'E28', 'E32']
        rest = [n for n in PAIRS if n not in moves]
        # The thread depth is told by its own reading, the moves by nothing: unverified, not passed.
        for key in ('catia_makes_the_edit', 'catia_takes_the_edited_part', 'both', 'hold_after_restart'):
            self.assertEqual(found[key], rest, key)
        self.assertEqual(list(found['unverified']), moves)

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
