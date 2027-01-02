"""H-096 twin macro. No CATIA session ran. The engine tests need cscript or Wine."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.util import find_spec
from io import StringIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase, main

from catre.centering import local_point
from tools import twin96
from tools.catia_k59 import REFERENCE, expected
from tools.diff_k59 import inspect, payload, rows_of
from tools.twin96 import Design, Refused, emit, judge, parse_report, sketch_plan, targets

ROOT = Path(__file__).resolve().parents[1]
MOCK = ROOT/'tools/twin96_mock.vbs'
BIND = 'Set CATIA = GetObject(, "CATIA.Application")'
# Every CATIA member the macro touches, and the pycatia 0.11.1 wrapper that documents it.
MEMBERS = {
    'Documents': 'in_interfaces/application.py', 'SystemConfiguration': 'in_interfaces/application.py',
    'Version': 'in_interfaces/system_configuration.py', 'Release': 'in_interfaces/system_configuration.py',
    'ServicePack': 'in_interfaces/system_configuration.py',
    'Count': 'system_interfaces/collection.py', 'Item': 'system_interfaces/collection.py',
    'Name': 'system_interfaces/any_object.py',
    'Add': 'in_interfaces/documents.py', 'Open': 'in_interfaces/documents.py',
    'Close': 'in_interfaces/document.py', 'SaveAs': 'in_interfaces/document.py',
    'GetWorkbench': 'in_interfaces/document.py',
    'Part': 'mec_mod_interfaces/part_document.py', 'Product': 'mec_mod_interfaces/part_document.py',
    'PartNumber': 'product_structure_interfaces/product.py', 'Analyze': 'product_structure_interfaces/product.py',
    'MainBody': 'mec_mod_interfaces/part.py', 'OriginElements': 'mec_mod_interfaces/part.py',
    'ShapeFactory': 'mec_mod_interfaces/part.py', 'InWorkObject': 'mec_mod_interfaces/part.py',
    'Update': 'mec_mod_interfaces/part.py', 'IsUpToDate': 'mec_mod_interfaces/part.py',
    'IsInactive': 'mec_mod_interfaces/part.py', 'Inactivate': 'mec_mod_interfaces/part.py',
    'CreateReferenceFromObject': 'mec_mod_interfaces/part.py',
    'PlaneXY': 'mec_mod_interfaces/origin_elements.py',
    'Sketches': 'mec_mod_interfaces/body.py', 'Shapes': 'mec_mod_interfaces/body.py',
    'OpenEdition': 'sketcher_interfaces/sketch.py',
    'CloseEdition': 'sketcher_interfaces/sketch.py', 'AbsoluteAxis': 'sketcher_interfaces/sketch.py',
    'Constraints': 'sketcher_interfaces/sketch.py', 'GeometricElements': 'sketcher_interfaces/sketch.py',
    'Origin': 'sketcher_interfaces/axis_2D.py',
    'CreateLine': 'sketcher_interfaces/factory_2D.py', 'CreateClosedCircle': 'sketcher_interfaces/factory_2D.py',
    'CenterPoint': 'sketcher_interfaces/circle_2D.py', 'Radius': 'sketcher_interfaces/circle_2D.py',
    'AddMonoEltCst': 'mec_mod_interfaces/constraints.py',
    'Type': 'mec_mod_interfaces/constraint.py', 'Mode': 'mec_mod_interfaces/constraint.py',
    'Status': 'mec_mod_interfaces/constraint.py', 'Dimension': 'mec_mod_interfaces/constraint.py',
    'Value': 'knowledge_interfaces/real_param.py',
    'AddNewPad': 'part_interfaces/shape_factory.py', 'AddNewPocket': 'part_interfaces/shape_factory.py',
    'FirstLimit': 'part_interfaces/prism.py', 'DirectionOrientation': 'part_interfaces/prism.py',
    'Sketch': 'part_interfaces/sketch_based_shape.py',
    'GetMeasurable': 'space_analyses_interfaces/spa_workbench.py',
    'Volume': 'space_analyses_interfaces/measurable.py', 'GetCOG': 'space_analyses_interfaces/measurable.py',
}
# Members of the script host, the file system object and the error object.
HOST = {'Arguments', 'Echo', 'FolderExists', 'GetFolder', 'Files', 'SubFolders', 'CreateTextFile',
        'BuildPath', 'WriteLine', 'Number', 'Clear', 'Raise'}
FORBIDDEN = ('SettingControllers', 'DisplayFileAlerts', 'DeleteFile', 'DeleteFolder', 'MoveFile',
             'CopyFile', 'WScript.Shell', '.Run', 'Environ', 'UserName', 'ComputerName', 'Execute',
             'http', 'RegWrite', 'Save ', '.Save\r', 'Remove', 'Kill')


def text(host='catia', design=Design()):
    return emit(design, host).decode('ascii')


def procedures(source):
    """Name, parameters and body lines of each Sub and Function."""
    out, current = {}, None
    for line in source.splitlines():
        head = re.match(r'(Sub|Function) (\w+)\((.*)\)$', line)
        if head:
            current = out[head.group(2)] = dict(params=[p.strip() for p in head.group(3).split(',') if p.strip()],
                                                body=[])
        elif line in ('End Sub', 'End Function'):
            current = None
        elif current is not None:
            current['body'].append(line)
    return out


def k59_plan():
    """Sketch_Block of the shipped K5.9 file, read with the comparison reader."""
    raw = REFERENCE.read_bytes()
    spec = payload(raw)
    rows, _ = rows_of(spec)
    graph = inspect(raw)['Pad']
    seen, serial = graph['observed'], {k: v['serial'] for k, v in graph['objects'].items()}
    def at(name):
        return local_point(spec, rows[serial[name]])
    kinds = [name.split('.')[0] for name in seen['members']]
    lines = [tuple(at(p) for p in seen[f'2DLine.{i}']) for i in range(1, 5)]
    points = [at(f'2DPoint.{i}') for i in range(1, 9)]
    owned = [int(p.split('.')[1]) for i in range(1, 5) for p in seen[f'2DLine.{i}']]
    links = [tuple(int(p.split('.')[1]) for p in seen[key]['elements']) for key in seen['solver']]
    return dict(kinds=kinds, lines=lines, points=points, owned=owned, coincident=links,
                types={seen[key]['type'] for key in seen['solver']})


def report_text(design=Design(), scale=1, unit=1e-9, **changes):
    """A report as the macro would write it if every prediction held."""
    rows = [('schema', twin96.SCHEMA), ('host', 'catia'),
            ('design', ' '.join(repr(float(v)) for v in (design.width, design.depth, design.height,
                                                          design.radius, design.cut, design.edit))),
            ('catia.version', 5), ('catia.release', 21), ('catia.service_pack', 0),
            ('probe.default', 0), ('probe.direction', 1), ('first.dimension_scale', scale)]
    for state, want in targets(design).items():
        values = dict(constraints=want['constraints'], constraint_type=14, constraint_mode=0, constraint_status=0,
                      dimension=want['radius']*scale, circle_radius=want['circle_radius'],
                      pad_height=design.height, pocket_depth=design.cut)
        if not want['constraints']:
            values.update(dict.fromkeys(('constraint_type', 'constraint_mode', 'constraint_status', 'dimension'),
                                        'unreadable'))
        values.update({k: str(want[k]).lower() for k in want if k.endswith(('_date', '_inactive'))})
        if want['volume'] is None:
            values['volume'] = 'unmeasurable'
        else:
            values.update(volume=want['volume']*unit, cog=f"0 0 {want['cog_z']!r}")
        rows += [(f'{state}.{k}', v) for k, v in values.items()]
    rows.append(('result', 'complete'))
    data = dict(rows)
    data.update({k.replace('__', '.'): v for k, v in changes.items()})
    return ''.join(f'{k}={v}\n' for k, v in data.items() if v is not None)


class EmitTests(TestCase):
    def test_shipped_macros_reproduce(self):
        sums = dict(reversed(line.split()) for line in
                    (twin96.SHIPPED/'SHA256SUMS').read_text(encoding='ascii').splitlines())
        self.assertEqual(set(sums), set(twin96.HOSTS.values()))
        for host, name in twin96.HOSTS.items():
            raw = emit(host=host)
            self.assertEqual((twin96.SHIPPED/name).read_bytes(), raw)
            self.assertEqual(sums[name], sha256(raw).hexdigest())
            self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))
            self.assertTrue(raw.startswith(b'Language="VBSCRIPT"\r\n'))

    def test_same_sketch_as_k59(self):
        native, plan = k59_plan(), sketch_plan(Design())
        self.assertEqual(native['kinds'], ['SolveManager', 'SketchSupport']+['2DLine']*4+['2DPoint']*8
                         + ['ConstraintDYS']*4)
        self.assertEqual(native['lines'], plan['lines'])
        # What K5.9 stores beside its lines is what H-094 found CATIA to add to bare lines.
        self.assertEqual(native['points'], plan['stored_points'])
        self.assertEqual(native['owned'], list(range(1, 9)))
        self.assertEqual(native['coincident'], plan['stored_coincident'])
        self.assertEqual(native['types'], {34})
        body = procedures(text())['BuildPlate']['body']
        drawn = [tuple(float(v) for v in b.split('CreateLine ')[1].split(',')) for b in body if 'CreateLine' in b]
        self.assertEqual(drawn, [a+b for a, b in plan['lines']])
        # A loop drawn in another order has the same four segments and must not compare equal.
        self.assertNotEqual(drawn, [drawn[0], drawn[2], drawn[1], drawn[3]])
        self.assertEqual(sorted(drawn), sorted([drawn[0], drawn[2], drawn[1], drawn[3]]))
        for explicit in ('CreatePoint', 'StartPoint', 'EndPoint', 'AddBiEltCst', 'ReportName'):
            self.assertNotIn(explicit, text())

    def test_same_calls_as_the_scripted_native_fixture(self):
        """H-093 lists the draw calls of the CAAclean producer behind the pressure fixture."""
        path = ROOT/'state/h093.json'
        if not path.is_file():
            raise SkipTest('the H-093 script plans are not in this checkout')
        plans = json.loads(path.read_text(encoding='utf8'))['plans']
        base, pocket = plans['pressure_pad_pocket_fillet_chamfer.CATPart']['recipes']['repair']
        self.assertEqual([g[0] for g in base['geometry']], ['Line']*4)
        scripted = [tuple(g[1:]) for g in base['geometry']]
        body = procedures(text())['BuildPlate']['body']
        drawn = [tuple(float(v) for v in b.split('CreateLine ')[1].split(',')) for b in body if 'CreateLine' in b]
        # Same corners in the same order and direction. Only the plate is wider.
        self.assertEqual([tuple(v > 0 for v in line) for line in drawn],
                         [tuple(v > 0 for v in line) for line in scripted])
        self.assertEqual({abs(v) for line in scripted for v in line}, {55., 40.})
        self.assertEqual({abs(v) for line in drawn for v in line}, {70., 40.})
        self.assertEqual(pocket['geometry'], [['ClosedCircle', 0., 0., 15.]])
        self.assertIn('factory.CreateClosedCircle(0.0, 0.0, 15.0)', '\n'.join(body))

    def test_circle_and_order_of_operations(self):
        native = inspect(REFERENCE.read_bytes())['Pocket']['observed']
        self.assertEqual(native['2DCircle.1'], {'center': '2DAxis_Origin.1'})
        self.assertEqual((native['ConstraintDYS.1']['type'], native['ConstraintDYS.1']['radius']), (44, 15.))
        source = text()
        body = '\n'.join(procedures(source)['BuildPlate']['body'])
        order = ['sketch.Name = "Sketch_Block"', 'AddNewPad(sketch, 16.0)', 'pad.Name = "Pad_Block"',
                 'sketch.Name = "Sketch_Circle"', 'CreateClosedCircle(0.0, 0.0, 15.0)', 'If bound Then',
                 'circle.CenterPoint = sketch.AbsoluteAxis.Origin', 'AddMonoEltCst(14, ', 'radius.Mode = 0',
                 'End If', 'AddNewPocket(sketch, 10.0)', 'pocket.Name = "Pocket_Circle"',
                 'pocket.DirectionOrientation = direction', 'part.Update\n    BuildPlate = ']
        places = [body.index(item) for item in order]
        self.assertEqual(places, sorted(places))
        # The saved twin is built once. Only scratch parts try other directions.
        self.assertEqual(re.findall(r'BuildPlate\(doc, direction, "(\w+)", (\w+)\)', source),
                         [('probe', 'True'), ('first', 'True'), ('stage_free', 'False')])
        self.assertEqual(source.count('DirectionOrientation'), 1)
        trial = '\n'.join(procedures(source)['Trial']['body'])
        pending = trial[trial.index('Case "pending"'):trial.index('Case "updated"')]
        self.assertNotIn('Update', pending)
        self.assertIn('part.Update', trial[trial.index('Case "updated"'):trial.index('Case "pocket_off"')])
        self.assertLess(trial.index('End Select'), trial.index('Keep label, doc'))
        keep = '\n'.join(procedures(source)['Keep']['body'])
        self.assertLess(keep.index('Snapshot label, doc'), keep.index('doc.SaveAs'))
        # The staged control changes one thing between two saves.
        stages = '\n'.join(procedures(source)['Stages']['body'])
        steps = ['Keep "stage_free", doc', 'AddMonoEltCst(14, ', 'radius.Mode = 0', 'part.Update',
                 'Keep "stage_radius", doc', 'circle.CenterPoint = sketch.AbsoluteAxis.Origin',
                 'Keep "stage_centre", doc', 'doc.Close']
        places = [stages.index(step) for step in steps]
        self.assertEqual(places, sorted(places))
        first, second = stages.split('Keep "stage_radius", doc')
        self.assertNotIn('CenterPoint', first)
        self.assertNotIn('AddMonoEltCst', second)

    def test_writes_only_new_files_in_the_named_folder(self):
        for host in twin96.HOSTS:
            source = text(host)
            for token in FORBIDDEN:
                self.assertNotIn(token, source, token)
            self.assertEqual(source.count('CreateObject('), 1)
            self.assertIn('CreateObject("Scripting.FileSystemObject")', source)
            self.assertEqual(re.findall(r'CreateTextFile\((.*)\)\r', source),
                             ['Fso.BuildPath(Folder, "twin_report.txt"), False'])
            saves = re.findall(r'doc\.SaveAs (.*)\r', source)
            self.assertEqual(saves, ['Fso.BuildPath(Folder, "twin_" & label & ".CATPart")'])
            kept = re.findall(r'    Keep (\S+), doc\r', source)
            self.assertEqual(kept, ['"first"', 'label', '"stage_free"', '"stage_radius"', '"stage_centre"'])
            opens = re.findall(r'Documents\.Open\((.*)\)\r', source)
            self.assertEqual(opens, ['Fso.BuildPath(Folder, "twin_first.CATPart")',
                                     'Fso.BuildPath(Folder, "twin_pending.CATPart")'])
            main_body = '\n'.join(procedures(source)['CATMain']['body'])
            guards = ['Folder = ""', 'Not Fso.FolderExists(Folder)', 'Files.Count <> 0',
                      'SubFolders.Count <> 0', 'CATIA.Documents.Count <> 0', 'CreateTextFile']
            places = [main_body.index(g) for g in guards]
            self.assertEqual(places, sorted(places))
            self.assertEqual(re.findall(r'Trial "(\w+)"', source), list(twin96.TRIALS))

    def test_blocks_and_names(self):
        for host in twin96.HOSTS:
            source = text(host)
            lines = source.splitlines()
            self.assertTrue(all(len(line) <= 110 and line == line.rstrip() and '\t' not in line for line in lines))
            for opener, closer in (('Sub ', 'End Sub'), ('Function ', 'End Function'),
                                   ('Select Case', 'End Select'), ('For ', 'Next')):
                self.assertEqual(sum(l.strip().startswith(opener) for l in lines),
                                 sum(l.strip() == closer for l in lines), opener)
            block_ifs = sum(l.strip().startswith('If ') and l.rstrip().endswith(' Then') for l in lines)
            self.assertEqual(block_ifs, sum(l.strip() == 'End If' for l in lines))
            procs = procedures(source)
            shared = {n.strip() for l in lines if l.startswith('Dim ') for n in l[4:].split(',')}
            self.assertEqual(len(shared & set(procs)), 0)
            builtin = {'Stage', 'Reason', 'Finished', 'Folder', 'DimScale', 'Fso', 'Report', 'VolumeSource', 'CATIA'}
            self.assertLessEqual(builtin-{'CATIA'}, shared)
            self.assertEqual('CATIA' in shared, host == 'wsh')
            for name, proc in procs.items():
                local = set(proc['params']) | {name}
                for line in proc['body']:
                    if line.strip().startswith('Dim '):
                        local |= {re.sub(r'\(\d+\)', '', n).strip() for n in line.strip()[4:].split(',')}
                for line in proc['body']:
                    hit = re.match(r'\s+(?:Set |For |If .* Then )?(\w+)(?:\(\d+\))? = ', line)
                    if hit and '.' not in line.split('=')[0]:
                        self.assertIn(hit.group(1), local | shared, (name, line))
                called = set(re.findall(r'\b([A-Z]\w+)\(', '\n'.join(proc['body'])))
                known = set(procs) | {'Abs', 'Replace', 'CStr', 'InputBox', 'CreateObject', 'GetObject'}
                self.assertLessEqual({c for c in called if not re.search(r'\.'+c+r'\(', '\n'.join(proc['body']))},
                                     known, name)

    def test_only_reviewed_members(self):
        for host in twin96.HOSTS:
            source = '\n'.join(l for l in text(host).splitlines() if not l.startswith("'"))
            source = re.sub(r'"[^"]*"', '""', source)
            used = set(re.findall(r'(?<=[\w)])\.([A-Z]\w*)', source))
            self.assertEqual(used-HOST, set(MEMBERS), host)
        spec = find_spec('pycatia')
        if spec is None:
            raise SkipTest('pycatia 0.11.1 is not installed')
        base = Path(next(iter(spec.submodule_search_locations)))
        for member, module in MEMBERS.items():
            code = (base/module).read_text(encoding='utf8')
            self.assertRegex(code, r'\.'+member+r'\b', (member, module))
        enums = (base/'enumeration/enums.py').read_text(encoding='utf8')
        for name, value in (('catCstTypeRadius', twin96.RADIUS), ('catCstModeDrivingDimension', twin96.DRIVING),
                            ('catCstStatusOK', 0)):
            self.assertRegex(enums, rf'\b{name} = {value}\n')

    def test_targets_and_refusals(self):
        design = Design()
        self.assertEqual([round(design.solid(r)[0], 2) for r in (15, 18)], [172131.42, 169021.24])
        for radius in (15, 18):
            self.assertEqual(design.solid(radius), expected(radius))
        want = targets(design)
        self.assertEqual(set(want), set(twin96.OBSERVED))
        self.assertEqual(want['pending']['volume'], want['first']['volume'])
        self.assertEqual((want['pending']['radius'], want['pending']['circle_radius']), (18, 15))
        self.assertEqual((want['pocket_off']['volume'], want['pocket_off']['cog_z']), (179200, 8))
        self.assertIsNone(want['all_off']['volume'])
        for bad in (dict(cut=16), dict(radius=40), dict(edit=15.2), dict(width=float('nan')), dict(cut=-1)):
            with self.assertRaises(Refused):
                Design(**bad)
        with self.assertRaises(Refused):
            emit(host='powershell')
        other = text(design=Design(radius=12, cut=8, edit=14))
        self.assertIn('CreateClosedCircle(0.0, 0.0, 12.0)', other)
        self.assertIn('AddNewPocket(sketch, 8.0)', other)
        self.assertIn('radius.Dimension.Value = 14.0 * DimScale', other)
        with TemporaryDirectory() as tmp:
            target = Path(tmp)/'twin.CATScript'
            with redirect_stdout(StringIO()) as said, redirect_stderr(StringIO()):
                self.assertEqual(twin96.main(['emit', str(target)]), 0)
                self.assertEqual(target.read_bytes(), emit())
                with self.assertRaises(SystemExit):
                    twin96.main(['emit', str(target)])
            self.assertFalse(json.loads(said.getvalue())['catia_tested'])
            self.assertEqual(target.read_bytes(), emit())


class ReportTests(TestCase):
    def test_recorded_summary(self):
        recorded = json.loads((ROOT/'state/h096.json').read_text(encoding='utf8'))
        self.assertEqual(recorded, json.loads(json.dumps(twin96.summary())))
        self.assertFalse(recorded['catia_tested'])

    def test_predictions_hold(self):
        for kwargs in (dict(), dict(scale=2), dict(unit=1), dict(design=Design(radius=12, cut=8, edit=14))):
            result = judge(parse_report(report_text(**kwargs)))
            self.assertTrue(result['twin_built'], kwargs)
            self.assertEqual((result['disagreements'], result['unreadable'], result['missing_states']),
                             ([], [], []), kwargs)
            self.assertEqual(result['states']['first']['volume_unit'], 'mm3' if kwargs.get('unit') == 1 else 'm3')
            self.assertFalse(result['native_edit_verified'])

    def test_a_disagreement_is_a_finding(self):
        updated = targets(Design())['updated']
        # CATIA rebuilds the pending part on its own. The twin is still valid.
        result = judge(parse_report(report_text(pending__volume=updated['volume']*1e-9,
                                                pending__cog=f"0 0 {updated['cog_z']!r}",
                                                pending__pocket_up_to_date='true')))
        self.assertTrue(result['twin_built'])
        self.assertEqual([(d['state'], d['key']) for d in result['disagreements']],
                         [('pending', 'volume_mm3'), ('pending', 'cog_z_mm'), ('pending', 'pocket_up_to_date')])
        result = judge(parse_report(report_text(resave__circle_radius='unreadable')))
        self.assertEqual(result['unreadable'], ['resave.circle_radius'])
        self.assertEqual([d['key'] for d in result['disagreements']], ['circle_radius'])

    def test_a_wrong_first_build_is_no_twin(self):
        block = Design().block
        wrong = dict(first__cog='0 0 7.5', first__constraint_mode=1, first__volume=block*1e-9,
                     first__constraint_type=1, first__pad_height=20, first__constraints=2,
                     first__volume_='unmeasurable')
        for key, value in wrong.items():
            result = judge(parse_report(report_text(**{key.rstrip('_'): value})))
            self.assertFalse(result['twin_built'], key)
        stopped = ''.join(line+'\n' for line in report_text().splitlines()
                          if line.split('.')[0] in ('schema=catre', 'probe', 'first', 'catia')
                          or line.startswith(('design', 'host')))
        result = judge(parse_report(stopped+'result=stopped\nstage=resave.open\nreason=operation_failed\n'))
        self.assertEqual((result['result'], result['stage'], result['twin_built']), ('stopped', 'resave.open', True))
        self.assertEqual(result['missing_states'], list(twin96.OBSERVED[1:]))

    def test_malformed_reports_are_refused(self):
        good = report_text()
        for bad in (good.replace('catre.twin/1', 'catre.twin/9'), good+'result=complete\n',
                    good+'C:\\Users\\name\n', good.replace('design=', 'design=x '), 'x'*70000,
                    good.replace('first.volume', 'First.Volume')):
            with self.assertRaises(Refused):
                judge(parse_report(bad))

    def test_check_reads_a_folder_without_naming_it(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'private-name'
            folder.mkdir()
            with self.assertRaises(Refused):
                twin96.check(folder)
            (folder/twin96.REPORT).write_text(report_text(), encoding='ascii')
            (folder/'twin_resave.CATPart').write_bytes(b'not a part')
            # Plumbing only. The generated K5.9 stands in for a file that CATIA would save.
            shutil.copyfile(REFERENCE, folder/'twin_first.CATPart')
            result = twin96.check(folder)
            self.assertNotIn('private-name', json.dumps(result))
            self.assertEqual(result['files']['twin_first.CATPart']['sha256'],
                             sha256(REFERENCE.read_bytes()).hexdigest())
            self.assertEqual(set(result['files']), {'twin_first.CATPart', 'twin_resave.CATPart'})
            self.assertEqual(twin96.check(folder), result)
            for name in ('K5_9.CATPart', 'K5_11.CATPart'):
                self.assertEqual(result['sketch_links'][name],
                                 dict(differences={'Pad': {}, 'Pocket': {}}, incomplete=False))
            same = dict(same_ordered_geometry=True, dependency_delta={})
            self.assertEqual(result['dependencies'], {'first': {'Sketch_Block': same, 'Sketch_Circle': same}})
            # K5.7 has shared corners and a rectangular pocket. It must not pass as the twin.
            shutil.copyfile(REFERENCE.with_name('K5_7.CATPart'), folder/'twin_stage_free.CATPart')
            other = twin96.check(folder)['dependencies']
            self.assertEqual(other['first'], result['dependencies']['first'])
            self.assertNotEqual(other['stage_free'], {'Sketch_Block': same, 'Sketch_Circle': same})
            (folder/'twin_first.CATPart').write_bytes(b'key=value\n')
            broken = twin96.check(folder)
            self.assertEqual(set(broken['sketch_links'].values()), {'unsupported_or_unreadable'})
            self.assertEqual(broken['dependencies']['first'], 'unsupported_or_unreadable')


def engine():
    """A VBScript host. cscript on Windows, otherwise Wine if it answers."""
    if sys.platform == 'win32':
        return [shutil.which('cscript') or 'cscript'], lambda p: str(p)
    wine = shutil.which('wine64') or shutil.which('wine') or '/usr/lib/wine/wine64'
    if not Path(wine).exists():
        return None, None
    return [wine, 'cscript.exe'], lambda p: 'Z:'+str(p).replace('/', '\\')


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

    @staticmethod
    def saved(folder, state):
        lines = (folder/f'twin_{state}.CATPart').read_text(encoding='ascii').splitlines()
        return dict(line.split('=') for line in lines)

    def run_macro(self, scenario='', prepare=None, name=None):
        folder = self.work/(name or scenario or 'default')
        folder.mkdir()
        if prepare:
            prepare(folder)
        said = self.execute(self.harness, self.native(folder), *([scenario] if scenario else []))
        return folder, said

    def test_complete_run_matches_every_prediction(self):
        folder, said = self.run_macro(name='secret-folder')
        self.assertIn('Done.', said)
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         sorted([twin96.REPORT]+[f'twin_{s}.CATPart' for s in twin96.STATES]))
        result = twin96.check(folder)
        self.assertEqual((result['result'], result['twin_built'], result['host']), ('complete', True, 'wsh'))
        self.assertEqual((result['disagreements'], result['unreadable'], result['missing_states']), ([], [], []))
        self.assertEqual(result['catia'], dict(version='5', release='21', service_pack='0'))
        self.assertEqual(result['sketch_links'], {'K5_9.CATPart': 'unsupported_or_unreadable',
                                                  'K5_11.CATPart': 'unsupported_or_unreadable'})
        self.assertEqual(result['dependencies'], dict.fromkeys(('first', *twin96.STAGES), 'unsupported_or_unreadable'))
        report = (folder/twin96.REPORT).read_text(encoding='ascii')
        self.assertNotRegex(report.replace('schema=catre.twin/1', ''), r'[\\/:]|secret-folder|tmp')
        # The mock stores specification and solid apart. The pending save disagrees by design.
        saved = self.saved(folder, 'pending')
        self.assertEqual((saved['radius_spec'], saved['solid_radius'], saved['pocket_dirty']),
                         ('Double:18', 'Double:15', 'Boolean:True'))
        # Radius binding and centre link per save. The stages add one at a time.
        bound = {state: (self.saved(folder, state)['circle_constraints'][-1],
                         self.saved(folder, state)['centre_on_origin']) for state in twin96.STATES}
        want = dict.fromkeys(twin96.STATES, ('1', 'Boolean:True'))
        want.update(stage_free=('0', 'Boolean:False'), stage_radius=('1', 'Boolean:False'))
        self.assertEqual(bound, want)
        first = self.saved(folder, 'first')
        self.assertEqual((first['block_points'][-1], first['block_coincidences'][-1], first['part_number']),
                         ('8', '4', 'String:Part1'))

    def test_direction_is_observed_not_assumed(self):
        for scenario, direction, tried in (('regular', '1', 3), ('default_cuts', '-1', 1), ('raise_on_miss', '0', 2)):
            with self.subTest(scenario):
                folder, _ = self.run_macro(scenario)
                result = twin96.check(folder)
                self.assertEqual((result['result'], result['twin_built']), ('complete', True))
                self.assertEqual(result['probe']['direction'], direction)
                self.assertEqual(len(result['probe']), tried+1)
                self.assertEqual(result['disagreements'], [])

    def test_stops_at_the_first_failure(self):
        folder, said = self.run_macro('never_cuts')
        result = twin96.check(folder)
        self.assertEqual((result['result'], result['stage'], result['reason'], result['twin_built']),
                         ('stopped', 'probe', 'pocket_direction', False))
        self.assertEqual([p.name for p in folder.iterdir()], [twin96.REPORT])
        self.assertIn('Stopped at probe', said)
        folder, _ = self.run_macro('fail_update_of_edit')
        result = twin96.check(folder)
        self.assertEqual((result['result'], result['stage'], result['reason'], result['twin_built']),
                         ('stopped', 'updated.edit', 'operation_failed', True))
        self.assertEqual(sorted(result['files']), ['twin_first.CATPart', 'twin_pending.CATPart', 'twin_resave.CATPart'])
        self.assertEqual(result['missing_states'], ['updated', 'pocket_off', 'all_off', *twin96.STAGES])
        folder, _ = self.run_macro('no_part_number')
        self.assertIn('first.part_number_set=false', (folder/twin96.REPORT).read_text())
        self.assertEqual(twin96.check(folder)['result'], 'complete')

    def test_measures_without_space_analysis(self):
        folder, _ = self.run_macro('no_spa')
        result = twin96.check(folder)
        self.assertEqual((result['result'], result['twin_built'], result['volume_source']),
                         ('complete', True, 'analyze'))
        self.assertEqual({s['volume_unit'] for s in result['states'].values()}, {'mm3', None})
        self.assertEqual({d['key'] for d in result['disagreements']}, {'cog_z_mm'})
        self.assertEqual(len(result['disagreements']), 9)
        self.assertEqual(twin96.check(self.run_macro(name='with_spa')[0])['volume_source'], 'spa')

    def test_refuses_before_touching_anything(self):
        folder, said = self.run_macro('busy')
        self.assertEqual((list(folder.iterdir()), 'Close all CATIA documents first' in said), ([], True))
        folder, said = self.run_macro(prepare=lambda f: (f/'mine.txt').write_text('keep'), name='occupied')
        self.assertEqual(([p.name for p in folder.iterdir()], 'not empty' in said), (['mine.txt'], True))
        self.assertEqual((folder/'mine.txt').read_text(), 'keep')
        folder, said = self.run_macro(prepare=lambda f: (f/'sub').mkdir(), name='nested')
        self.assertEqual(([p.name for p in folder.iterdir()], 'not empty' in said), (['sub'], True))
        said = self.execute(self.harness, self.native(self.work/'absent'))
        self.assertIn('does not exist', said)
        self.assertFalse((self.work/'absent').exists())
        self.assertIn('No folder given', self.execute(self.harness))

    def test_the_mock_run_detects_defects(self):
        """Seven broken macros. None may pass as a twin that meets every prediction."""
        edit = '            radius.Dimension.Value = 18.0 * DimScale\r\n'
        centre = '        circle.CenterPoint = sketch.AbsoluteAxis.Origin\r\n'
        staged = '    circle.CenterPoint = sketch.AbsoluteAxis.Origin\r\n'

        def stopped(stage):
            def verdict(folder):
                result = twin96.check(folder)
                self.assertEqual((result['result'], result['stage'], result['twin_built']),
                                 ('stopped', stage, False))
            return verdict

        def stale_edit(folder):
            result = twin96.check(folder)
            self.assertEqual((result['result'], result['twin_built']), ('complete', True))
            self.assertEqual({d['state'] for d in result['disagreements']}, {'updated'})

        def free_centre(state):
            def verdict(folder):
                self.assertEqual(twin96.check(folder)['result'], 'complete')
                self.assertEqual(self.saved(folder, state)['centre_on_origin'], 'Boolean:False')
            return verdict

        cases = dict(
            no_update_after_edit=(lambda m: m.replace(edit+'            part.Update\r\n', edit), stale_edit),
            open_loop=(lambda m: m.replace('CreateLine 70.0, 40.0, -70.0, 40.0', 'CreateLine 70.0, 40.0, -60.0, 40.0'),
                       stopped('probe.pad')),
            misspelt_member=(lambda m: m.replace('sketch.CloseEdition', 'sketch.CloseEditon', 1),
                             stopped('probe.sketch_block')),
            centre_not_attached=(lambda m: m.replace(centre, ''), free_centre('first')),
            stage_without_centre=(lambda m: m.replace('\r\n'+staged, '\r\n'), free_centre('stage_centre')),
            wrong_radius=(lambda m: m.replace('CreateClosedCircle(0.0, 0.0, 15.0)',
                                              'CreateClosedCircle(0.0, 0.0, 14.0)'), stopped('probe')),
            syntax_error=(lambda m: m.replace('    End Select\r\n', '', 1),
                          lambda folder: self.assertEqual(list(folder.iterdir()), [])))
        mock = self.harness.read_bytes().decode('ascii')
        good = text('wsh').replace(BIND, 'Set CATIA = NewMockApplication()')
        for name, (mutate, verdict) in cases.items():
            with self.subTest(name):
                broken = mutate(good)
                self.assertNotEqual(broken, good)
                script = self.work/f'{name}.vbs'
                script.write_bytes(mock.replace(good, broken).encode('ascii'))
                folder = self.work/('folder_'+name)
                folder.mkdir()
                self.execute(script, self.native(folder))
                verdict(folder)

    def test_both_hosts_share_everything_but_the_host_section(self):
        inside, outside = text('catia').splitlines(), text('wsh').splitlines()
        only_inside = [l for l in inside if l not in outside]
        only_outside = [l for l in outside if l not in inside]
        self.assertEqual(only_inside, [
            "' catre native twin of K5.9, schema catre.twin/1, host catia.",
            '    Ask = InputBox("Empty folder for the twin files, for example C:\\catre-twin", "catre twin")',
            '    MsgBox text, 0, "catre twin"', '    Note "host", "catia"'])
        self.assertEqual(only_outside, [
            "' catre native twin of K5.9, schema catre.twin/1, host wsh.", 'Dim CATIA', BIND,
            '    Ask = ""', '    If WScript.Arguments.Count >= 1 Then Ask = WScript.Arguments(0)',
            '    WScript.Echo text', '    Note "host", "wsh"', 'CATMain'])


if __name__ == '__main__':
    main()
