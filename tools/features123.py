"""H-123: generated parts with other features, opened one after another in one macro run.

The first native run decided one design: a plate with one circular pocket.
This module ships eight parts with features that CATIA has not opened: a
rectangular pocket and seven Hole cases. One macro opens each, lists its
shapes, measures the stored solid, updates, measures again and saves a copy.
A part that fails does not end the run.

It builds the parts from the existing generators, writes the macro and judges
a returned report. It never starts CATIA.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import sys
import zipfile

from tools import ladder121
from tools.twin96 import Design, Refused, near, need, number, write_new

SCHEMA = 'catre.features/1'
REPORT = 'features_report.txt'
HOSTS = {'catia': 'K_features.CATScript', 'wsh': 'K_features.vbs'}
ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT/'examples/features'
NATIVE = ROOT/'examples/native'
BUNDLE = 'catre_features.zip'
KIT = (*HOSTS.values(), 'README.txt')
LIMIT = 16*1024*1024
REUSED = ('Known', 'Exists', 'Text', 'Done', 'Sessions', 'Size', 'SolidVolume', 'SpaVolume', 'AnalyzeVolume',
          'Measure', 'Note', 'Num', 'Flag', 'Clean', 'Halt')


def cylinder(diameter, length):
    return math.pi*diameter**2/4*length


@dataclass(frozen=True)
class Rung:
    key: str
    file: str
    bytes: int
    feature: str
    shapes: int
    stock: tuple
    removed: tuple
    source: str | None = None

    @property
    def folder(self):
        return SHIPPED if self.source else NATIVE

    @property
    def volume(self):
        """Predicted volume in mm3: the stock less every removed solid."""
        return math.prod(self.stock)-sum(self.removed)


SMALL, LARGE = (140, 80, 16), (180, 100, 25)
RUNGS = (
    Rung('rect', 'K5_7.CATPart', 66727, 'a rectangular pocket of 60 x 30 x 10 mm with dimensions and a centred '
         'sketch', 2, SMALL, (60*30*10,)),
    Rung('through', 'K14_through.CATPart', 64094, 'a Hole of 14 mm through the plate', 2, SMALL,
         (cylinder(14, 16),), 'k14'),
    Rung('blind', 'K13_blind.CATPart', 64602, 'a blind Hole of 14 mm, 9 mm deep, with a flat bottom', 2, SMALL,
         (cylinder(14, 9),), 'k13'),
    Rung('counterbore', 'K15_counterbore.CATPart', 69605, 'a counterbored Hole: 10 mm, 15 mm deep, head 18 x 5 mm',
         2, LARGE, (cylinder(10, 15), cylinder(18, 5)-cylinder(10, 5)), 'k15'),
    Rung('thread', 'K16_thread.CATPart', 66240, 'a threaded Hole M10: pilot 8.376 mm, 15 mm deep, thread 10 mm',
         2, LARGE, (cylinder(8.376, 15),), 'k16'),
    Rung('two', 'K18_two_holes.CATPart', 77612, 'two Holes of 10 mm, one blind 12 mm and one through', 3, LARGE,
         (cylinder(10, 12), cylinder(10, 25)), 'k18'),
    Rung('mixed', 'K19_pocket_hole.CATPart', 75646, 'a circular Pocket of 30 x 10 mm and a Hole of 10 mm through',
         3, LARGE, (cylinder(30, 10), cylinder(10, 25)), 'k19'),
    Rung('positioned', 'K20_positioned.CATPart', 76607, 'the same with two position constraints on the Hole', 3,
         LARGE, (cylinder(30, 10), cylinder(10, 25)), 'k20'),
)
BY_KEY = {rung.key: rung for rung in RUNGS}


def build(key):
    """Bytes of one rung from its generator. Needs SciPy. The generator's own check must pass."""
    import importlib
    need(key in BY_KEY and BY_KEY[key].source, 'not_built_here')
    module = importlib.import_module('tools.'+BY_KEY[key].source)
    out = module.build('base')
    raw = out[0] if isinstance(out, tuple) else out
    found = module.check(raw)
    analytic = found.get('analytic_mm3')
    need(analytic is None or near(analytic, BY_KEY[key].volume, 1e-6), 'volume_of_the_generator')
    return raw


def script_lines(host):
    need(host in HOSTS, 'unknown_host')
    shared = ladder121.procedures(ladder121.script_lines(Design(), 'catia'))
    head = ['Language="VBSCRIPT"',
            f"' catre feature parts, schema {SCHEMA}, host {host}.",
            "' Written by tools/features123.py. Read docs/FEATURES.md before you run it.",
            "'",
            "' In an empty CATIA V5 session this macro opens, one after another, every",
            "' feature part that lies in the folder you name. For each part it",
            "'   1. lists the shapes of the main body and measures the solid as stored,",
            "'   2. updates, lists the shapes and measures again,",
            "'   3. saves a copy and closes it.",
            "' It changes no dimension. A part that fails does not end the run.",
            f"' Every step is written to {REPORT} before it starts. If CATIA crashes, start",
            "' CATIA again and run the macro again: it skips the part that crashed.",
            "' It writes only into that folder. It changes no setting, deletes nothing and",
            "' overwrites nothing. It opens only files with the names and byte sizes of the",
            "' feature parts. The folder may hold the unpacked archive and nothing else.",
            '',
            'Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session',
            '']
    host_part = [line.replace('ladder parts', 'feature parts').replace('catre-ladder', 'catre-features')
                 .replace('catre ladder', 'catre features') for line in ladder121.host_lines(host)]
    main = ['Sub CATMain()',
            '    Stage = "start"',
            '    Reason = ""',
            '    Finished = False',
            '    Blocked = False',
            '    VolumeSource = ""',
            '    Set Current = Nothing',
            '    Set Fso = CreateObject("Scripting.FileSystemObject")',
            '    Folder = Ask()',
            '    If Folder = "" Then',
            '        Tell "No folder given. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Not Fso.FolderExists(Folder) Then',
            '        Tell "The folder does not exist. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Then',
            '        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If CATIA.Documents.Count <> 0 Then',
            '        Tell "Close all CATIA documents first. Nothing was done."',
            '        Exit Sub',
            '    End If',
            f'    ReportPath = Fso.BuildPath(Folder, "{REPORT}")',
            '    If Parts() = 0 Or Fso.GetFolder(Folder).Files.Count <> Parts() + Written() Then',
            '        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Done("result=complete") Then',
            '        Tell "This folder holds a complete run. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Not Fso.FileExists(ReportPath) Then',
            f'        Note "schema", "{SCHEMA}"',
            f'        Note "host", "{host}"',
            '    End If',
            '    Session = Sessions() + 1',
            '    Note "s" & Session & ".session", "begin"',
            '    Note "s" & Session & ".catia.version", Num(CATIA.SystemConfiguration.Version)',
            '    Note "s" & Session & ".catia.release", Num(CATIA.SystemConfiguration.Release)',
            '    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)']
    main += [f'    Rung "{rung.key}", "{rung.file}"' for rung in RUNGS]
    main += ['    Note "s" & Session & ".volume_source", VolumeSource',
             '    If Blocked Then',
             '        Note "s" & Session & ".result", "blocked"',
             '        Tell "A part could not be closed. Close it without saving, then run the macro again."',
             '    Else',
             '        Note "result", "complete"',
             f'        Tell "Done. Send {REPORT}."',
             '    End If',
             'End Sub',
             '',
             "' One part. An error inside ends this part and not the run.",
             'Sub Rung(id, file)',
             '    Dim path, failure, detail',
             '    path = Fso.BuildPath(Folder, file)',
             '    If Not Fso.FileExists(path) Then Exit Sub',
             '    If Blocked Then Exit Sub',
             '    If Done(id & ".begin=") Then',
             '        If Not Done(id & ".end=") Then Note id & ".end", "crashed"',
             '        Exit Sub',
             '    End If',
             '    Reason = ""',
             '    Stage = "start"',
             '    Set Current = Nothing',
             '    Note id & ".begin", Num(Fso.GetFile(path).Size)',
             '    On Error Resume Next',
             '    RungBody id, path',
             '    failure = Err.Number',
             '    detail = Err.Description',
             '    On Error GoTo 0',
             '    If failure = 0 Then',
             '        Note id & ".end", "complete"',
             '    Else',
             '        If Reason = "" Then Reason = "operation_failed"',
             '        Note id & ".stage", Stage',
             '        Note id & ".reason", Reason',
             '        Note id & ".error_number", Num(failure)',
             '        Note id & ".error_text", Clean(detail)',
             '        Park id',
             '        Note id & ".end", "stopped"',
             '    End If',
             'End Sub',
             '',
             'Sub RungBody(id, path)',
             '    Dim doc, part',
             '    Stage = "open"',
             '    Note id & ".mark.open", "begin"',
             '    Set doc = CATIA.Documents.Open(path)',
             '    Set Current = doc',
             '    Note id & ".open", "done"',
             '    Stage = "tree"',
             '    Set part = doc.Part',
             '    Note id & ".tree.shapes", Size(part, True)',
             '    Note id & ".tree.sketches", Size(part, False)',
             '    Shapes id & ".opened", part',
             '    Measure id & ".opened", doc',
             '    Stage = "update"',
             '    Note id & ".mark.update", "begin"',
             '    part.Update',
             '    Note id & ".update", "done"',
             '    Shapes id & ".updated", part',
             '    Measure id & ".updated", doc',
             '    Stage = "save"',
             '    Note id & ".mark.save", "begin"',
             '    doc.SaveAs Fso.BuildPath(Folder, "features_" & id & ".CATPart")',
             '    Note id & ".save", "done"',
             '    Stage = "close"',
             '    doc.Close',
             '    Set Current = Nothing',
             'End Sub',
             '',
             "' Name and state of every shape of the main body, in tree order.",
             'Sub Shapes(label, part)',
             '    Dim i, shape, value',
             '    On Error Resume Next',
             '    Err.Clear',
             '    For i = 1 To part.MainBody.Shapes.Count',
             '        Set shape = part.MainBody.Shapes.Item(i)',
             '        value = "unreadable"',
             '        value = Clean(shape.Name)',
             '        Note label & ".shape" & i & ".name", value',
             '        value = "unreadable"',
             '        value = Flag(part.IsUpToDate(shape))',
             '        Note label & ".shape" & i & ".up_to_date", value',
             '        value = "unreadable"',
             '        value = Flag(part.IsInactive(shape))',
             '        Note label & ".shape" & i & ".inactive", value',
             '        Err.Clear',
             '    Next',
             '    Err.Clear',
             'End Sub',
             '',
             "' After a failure the open part is saved under its own name and closed,",
             "' so that the next part starts in an empty session.",
             'Sub Park(id)',
             '    On Error Resume Next',
             '    If Not Current Is Nothing Then',
             '        Current.SaveAs Fso.BuildPath(Folder, "features_" & id & "_stopped.CATPart")',
             '        Current.Close',
             '    End If',
             '    Err.Clear',
             '    Set Current = Nothing',
             '    If CATIA.Documents.Count <> 0 Then',
             '        Blocked = True',
             '        Note id & ".left_open", "true"',
             '    End If',
             'End Sub',
             '',
             "' Feature parts in the folder. A part with another byte size counts as a stranger.",
             'Function Parts()',
             '    Parts = 0']
    main += [f'    Parts = Parts + Known("{rung.file}", {rung.bytes})' for rung in RUNGS]
    main += ['End Function',
             '',
             "' Files that an earlier run of this macro wrote, and the files of the archive.",
             'Function Written()',
             '    Written = Exists(ReportPath)']
    for rung in RUNGS:
        main.append(f'    Written = Written + Exists(Fso.BuildPath(Folder, "features_{rung.key}.CATPart"))')
        main.append(f'    Written = Written + Exists(Fso.BuildPath(Folder, "features_{rung.key}_stopped.CATPart"))')
    main += [f'    Written = Written + Exists(Fso.BuildPath(Folder, "{name}"))' for name in KIT]
    main += ['End Function', '']
    for name in REUSED:
        main += shared[name]+['']
    tail = ['CATMain'] if host == 'wsh' else []
    return head+host_part+['']+main[:-1]+([''] if tail else [])+tail


def emit(host='catia'):
    """The macro as bytes. ASCII with CRLF, as CATIA and cscript read it."""
    return ('\r\n'.join(script_lines(host))+'\r\n').encode('ascii')


def parse_report(text):
    need(len(text) <= 262144, 'report_too_large')
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition('=')
        need(sep and re.fullmatch(r'[a-z0-9_.]+', key) and key not in out, 'bad_report_line')
        out[key] = value.strip()
    need(out.get('schema') == SCHEMA, 'unknown_schema')
    return out


def solid(obs, prefix):
    """Volume in mm3 of one measured state, or None. The report holds m3 or mm3."""
    value = number(obs.get(prefix+'.volume'))
    if value is None:
        return None
    return value*1e9 if value < 1 else value


def shapes(obs, prefix):
    found = []
    while f'{prefix}.shape{len(found)+1}.name' in obs:
        i = len(found)+1
        found.append(dict(name=obs[f'{prefix}.shape{i}.name'],
                          up_to_date=obs.get(f'{prefix}.shape{i}.up_to_date'),
                          inactive=obs.get(f'{prefix}.shape{i}.inactive')))
    return found


def rung_steps(obs, rung):
    k = rung.key

    def done(step):
        return [] if obs.get(f'{k}.{step}') == 'done' else [f'{k}.{step}: not done']

    def volume(state):
        seen = solid(obs, f'{k}.{state}')
        if seen is None or not near(seen, rung.volume, .1):
            return [f'{k}.{state}.volume_mm3: predicted {rung.volume:.2f}, observed {seen}']
        return []

    count = number(obs.get(k+'.tree.shapes'))
    tree = [] if count == rung.shapes else [f'{k}.tree.shapes: predicted {rung.shapes}, observed {count}']
    state = []
    after = shapes(obs, k+'.updated')
    if len(after) != rung.shapes:
        state.append(f'{k}.updated.shapes: predicted {rung.shapes}, observed {len(after)}')
    for i, shape in enumerate(after, 1):
        if shape['up_to_date'] != 'true' or shape['inactive'] != 'false':
            state.append(f'{k}.updated.shape{i}: up to date {shape["up_to_date"]}, inactive {shape["inactive"]}')
    return [('open', done('open')), ('tree', tree), ('stored_solid', volume('opened')),
            ('update', done('update')+volume('updated')), ('shapes_after_update', state),
            ('save', done('save')+([] if obs.get(k+'.end') == 'complete'
                                   else [f'{k}.end: {obs.get(k+".end", "missing")}']))]


def judge(obs):
    """One verdict per part. The first step with a finding names the failure."""
    rungs = []
    for rung in RUNGS:
        k = rung.key
        if k+'.begin' not in obs:
            rungs.append(dict(rung=k, file=rung.file, feature=rung.feature, run=False))
            continue
        steps = rung_steps(obs, rung)
        failed = next((name for name, findings in steps if findings), None)
        marks = [key.split('.mark.')[1] for key in obs if key.startswith(k+'.mark.')]
        rungs.append(dict(
            rung=k, file=rung.file, feature=rung.feature, run=True, end=obs.get(k+'.end', 'no_end_line'),
            stage=obs.get(k+'.stage'), reason=obs.get(k+'.reason'), error_number=obs.get(k+'.error_number'),
            error_text=obs.get(k+'.error_text'), last_mark=marks[-1] if marks else None,
            reported_bytes=number(obs.get(k+'.begin')), sketches=obs.get(k+'.tree.sketches'),
            predicted_mm3=round(rung.volume, 2), opened_mm3=solid(obs, k+'.opened'),
            updated_mm3=solid(obs, k+'.updated'), shapes_opened=shapes(obs, k+'.opened'),
            shapes_updated=shapes(obs, k+'.updated'),
            steps=[dict(step=name, passed=not findings, findings=findings) for name, findings in steps],
            first_failed_step=failed, passed=failed is None))
    ran = [r for r in rungs if r['run']]
    sessions = sorted({key.split('.')[0] for key in obs if re.fullmatch(r's\d+\.session', key)},
                      key=lambda s: int(s[1:]))
    return dict(
        schema=SCHEMA, result=obs.get('result', 'no_result_line'), host=obs.get('host'), sessions=len(sessions),
        catia={k: obs.get(f'{sessions[0]}.catia.{k}') if sessions else None
               for k in ('version', 'release', 'service_pack')},
        volume_source=next((obs[f'{s}.volume_source'] for s in sessions if obs.get(f'{s}.volume_source')), None),
        rungs=rungs, rungs_run=len(ran), passed=[r['rung'] for r in ran if r['passed']],
        failed={r['rung']: r['first_failed_step'] for r in ran if not r['passed']})


def known():
    """Digest of every feature part, from the recorded sums."""
    out = {}
    for path in (SHIPPED/'SHA256SUMS', NATIVE/'SHA256SUMS'):
        for line in path.read_text(encoding='ascii').splitlines():
            digest, _, name = line.partition('  ')
            if re.fullmatch(r'[0-9a-f]{64}', digest) and name.endswith('.CATPart'):
                out[name] = digest
    return out


def check(folder):
    """Read a folder that the macro filled. Report no path of the tester."""
    from catre.check_document import read_regions
    from tools.mixed55 import UNSUPPORTED
    from tools.returned import read
    folder = Path(folder)
    need(not folder.is_symlink() and folder.is_dir(), 'not_a_features_folder')
    report = read(folder/REPORT, 262144)
    need(isinstance(report, bytes), 'invalid_report_file')
    found = judge(parse_report(report.decode('ascii', errors='replace')))
    sums, containers, saved = known(), True, False
    for entry in found['rungs']:
        rung = BY_KEY[entry['rung']]
        source = read(folder/rung.file, LIMIT)
        need(source == 'missing' or isinstance(source, bytes), 'invalid_source_file')
        entry['original_matches_digest'] = (sha256(source).hexdigest() == sums.get(rung.file)
                                            if isinstance(source, bytes) else None)
        for label, name in (('saved', f'features_{rung.key}.CATPart'),
                            ('stopped', f'features_{rung.key}_stopped.CATPart')):
            data = read(folder/name, LIMIT)
            if data == 'missing':
                continue
            need(isinstance(data, bytes), 'invalid_save_file')
            try:
                readable = {16, 20, 23} <= read_regions(data).keys()
            except UNSUPPORTED:
                readable = False
            entry[label] = dict(bytes=len(data), sha256=sha256(data).hexdigest(),
                                catia_container=readable)
            saved, containers = True, containers and readable
    # Even an unchanged generated example has a readable container.
    found['all_saves_readable'] = bool(saved and containers)
    found['saved_by_catia'] = None if found['all_saves_readable'] else False
    return found


def readme():
    lines = ['catre feature parts for CATIA V5',
             '',
             'Read docs/FEATURES.md in https://github.com/MLYengineering/catre before you run anything.',
             '',
             '1. Unpack this archive into a new empty folder with a neutral name.',
             '2. Start CATIA V5 with no document open, outside PLM.',
             '3. Run K_features.CATScript (Tools, Macro, Macros) and enter the folder.',
             f'4. Send back {REPORT}.',
             '',
             'If CATIA crashes: start it again and run the macro again with the same folder.',
             'It skips the part that crashed.',
             '',
             'None of these parts has been opened in CATIA before. They hold features that',
             'the first native run did not cover. The macro has run only against a stand-in.',
             '',
             'SHA-256 of the parts:']
    sums = known()
    lines += [f'{sums[rung.file]}  {rung.file}' for rung in RUNGS]
    return ('\r\n'.join(lines)+'\r\n').encode('ascii')


def bundle():
    """One archive with the eight parts, both macros and a short text. Stored, with fixed dates."""
    files = [(rung.file, (rung.folder/rung.file).read_bytes()) for rung in RUNGS]
    files += [(name, emit(host)) for host, name in HOSTS.items()]
    files.append((KIT[2], readme()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as archive:
        for name, data in files:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.create_system = 3
            archive.writestr(info, data)
    return out.getvalue()


def summary():
    """Reproducible facts about the shipped parts and macros."""
    hosts = {}
    for host, name in HOSTS.items():
        raw = emit(host)
        hosts[host] = dict(file=name, bytes=len(raw), lines=raw.count(b'\r\n'), sha256=sha256(raw).hexdigest())
    sums = known()
    rungs = [dict(rung=r.key, file=r.file, bytes=r.bytes, sha256=sums.get(r.file), feature=r.feature,
                  generator='tools.'+r.source if r.source else 'shipped since H-044', shapes=r.shapes,
                  stock_mm=list(r.stock), predicted_mm3=round(r.volume, 2)) for r in RUNGS]
    packed = bundle()
    return dict(schema=SCHEMA, hypothesis='H-123', status='open', catia_tested=False, hosts=hosts, rungs=rungs,
                bundle=dict(file=BUNDLE, bytes=len(packed), sha256=sha256(packed).hexdigest()))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    e = sub.add_parser('emit', help='write the macro to a new file')
    e.add_argument('output', type=Path)
    e.add_argument('--host', choices=sorted(HOSTS), default='catia')
    b = sub.add_parser('build', help='write one part from its generator')
    b.add_argument('rung', choices=[r.key for r in RUNGS if r.source])
    b.add_argument('output', type=Path)
    z = sub.add_parser('bundle', help='write the archive with parts, macros and a short text')
    z.add_argument('output', type=Path)
    c = sub.add_parser('check', help='read a folder that the macro filled')
    c.add_argument('folder', type=Path)
    sub.add_parser('summary', help='print the measurements kept in state/h123.json')
    args = cli.parse_args(argv)
    try:
        if args.command == 'emit':
            write_new(args.output, emit(args.host))
        elif args.command == 'build':
            write_new(args.output, build(args.rung))
        elif args.command == 'bundle':
            write_new(args.output, bundle())
        elif args.command == 'summary':
            print(json.dumps(summary(), indent=2, allow_nan=False))
        else:
            print(json.dumps(check(args.folder), indent=2, allow_nan=False))
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read or create the file')
    return 0


if __name__ == '__main__':
    sys.exit(main())
