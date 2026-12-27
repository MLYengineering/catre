"""H-129: which streams of a generated part does CATIA trust, and which does it rebuild?

The generated K5.13 with R15 and the same part with R18 differ in three streams
of equal length: specification, solid and display. A native twin stores a
switched-off feature as one attribute of equal length. So parts whose streams
disagree cost a splice. One macro opens each, measures, updates, switches the
pocket off and on again and measures after each step.

The answer decides what a writer has to produce. If CATIA rebuilds the solid
from the specification, a new feature needs no solid, history or display.

This module builds the parts, writes the macro and reads a returned report.
It never starts CATIA.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import zipfile

from tools import ladder121
from tools.accept106 import FLAGS, state
from tools.twin96 import Design, Refused, near, need, write_new

SCHEMA = 'catre.ablate/1'
REPORT = 'ablate_report.txt'
HOSTS = {'catia': 'K_ablate.CATScript', 'wsh': 'K_ablate.vbs'}
ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT/'examples/ablate'
NATIVE = ROOT/'examples/native'
BUNDLE = 'catre_ablate.zip'
KIT = (*HOSTS.values(), 'README.txt')
LIMIT = 16*1024*1024
# Region numbers of the three streams in a generated K5.13.
SPEC, SOLID, DISPLAY = 16, 20, 36
ACTIVE, INACTIVE = bytes.fromhex('d4fce8d4083782'), bytes.fromhex('d4fde8d4083781')
REUSED = ('Known', 'Exists', 'Text', 'Done', 'Sessions', 'Size', 'Has', 'SolidVolume', 'SpaVolume',
          'AnalyzeVolume', 'Snapshot', 'Measure', 'CircleOf', 'CircleRadius', 'Note', 'Num', 'Flag', 'Clean',
          'Halt')
STATES = ('opened', 'updated', 'off', 'rebuilt', 'edited', 'reopened')
# The radius of the last step. No part stores it, so it can only come from the edit.
EDIT = 20


@dataclass(frozen=True)
class Rung:
    key: str
    file: str
    question: str
    spec: int = 15
    solid: int | None = 15
    display: int | None = 15
    bytes: int = 63418
    off: tuple = ()
    dimension: int | None = None
    marked: bool = False

    @property
    def folder(self):
        return NATIVE if self.key == 'control' else SHIPPED

    @property
    def target(self):
        """The radius that the driving dimension asks for. A rebuild should give it."""
        return self.dimension or self.spec


BYTES = 63418
RUNGS = (
    Rung('control', 'K5_13.CATPart', 'the unchanged part of the first run'),
    Rung('display', 'A1_display.CATPart', 'display of R18 over a part of R15: is the display a cache?', display=18),
    Rung('behind', 'A2_solid_behind.CATPart', 'specification of R18 over a solid of R15, with nothing marked as '
         'stale: does CATIA notice, and does a rebuild follow the specification?', spec=18),
    Rung('ahead', 'A3_solid_ahead.CATPart', 'solid and display of R18 under a specification of R15: the reverse',
         solid=18, display=18),
    Rung('pocket_off', 'A4_pocket_off.CATPart', 'pocket switched off in the specification, solid still cut: '
         'is the activity read from the specification?', off=('Pocket',)),
    Rung('all_off', 'A5_all_off.CATPart', 'pad and pocket switched off, solid still stored: can CATIA build '
         'the whole body from the specification?', off=('Pad', 'Pocket')),
    Rung('pending', 'A6_pending.CATPart', 'dimension of R18 over a circle and a solid of R15, marked as the '
         'native twin marks a pending edit (H-131): does a plain Update take the edit?', dimension=18, marked=True),
    Rung('number', 'A7_number_only.CATPart', 'the same with the number alone and no mark: is the mark needed?',
         dimension=18),
    Rung('empty', 'A8_no_solid.CATPart', 'pad and pocket switched off and no solid stored at all (H-132): can '
         'CATIA build the body from the specification alone?', solid=None, display=None, bytes=55330,
         off=('Pad', 'Pocket')),
)
BY_KEY = {rung.key: rung for rung in RUNGS}


def build(key):
    """Bytes of one ablated part. Needs SciPy for the R18 build."""
    from catre.check_document import read_regions
    from tools import k513, saved122
    rung = BY_KEY[key]
    need(key != 'control', 'not_built_here')
    if rung.solid is None:
        from tools import empty132
        out = empty132.build((NATIVE/'K5_13.CATPart').read_bytes())
        need(len(out) == rung.bytes, 'no_solid_size')
        return out
    if rung.dimension:
        from tools import pending131
        out = pending131.build(k513.IDENTITY, marked=rung.marked)
        need(len(out) == BYTES, 'pending_size')
        return out
    small = (NATIVE/'K5_13.CATPart').read_bytes()
    large, _ = k513.build(18, 10)
    need(len(small) == len(large) == BYTES, 'part_size')
    source = {15: read_regions(small), 18: read_regions(large)}
    differing = [i for i in source[15] if source[15][i].payload != source[18][i].payload]
    need(differing == [SPEC, SOLID, DISPLAY], 'three_streams_differ')
    out = small
    for region, radius in ((SPEC, rung.spec), (SOLID, rung.solid), (DISPLAY, rung.display)):
        old, new = source[15][region].payload, source[radius][region].payload
        need(len(old) == len(new) and out.count(old) == 1, 'splice')
        out = out.replace(old, new)
    if rung.off:
        spec = saved122.containers(out)['CATPrtCont']
        found = saved122.layout(spec)
        changed = spec
        for row in found['rows']:
            if row.kind in rung.off:
                low, high = saved122.frame(spec, row)
                need(spec[low:high].count(ACTIVE) == 1, 'one_activity_attribute')
                at = low+spec[low:high].index(ACTIVE)
                changed = changed[:at]+INACTIVE+changed[at+len(INACTIVE):]
        need(len(changed) == len(spec) and out.count(spec) == 1, 'activity_splice')
        out = out.replace(spec, changed)
    need(len(out) == BYTES, 'ablated_size')
    return out


def body():
    """Sub RungBody and the helper only this macro has."""
    return ['Sub RungBody(id, path)',
            '    Dim doc, part, pad, pocket, constraint, scale',
            '    Stage = "open"',
            '    Note id & ".mark.open", "begin"',
            '    Set doc = CATIA.Documents.Open(path)',
            '    Set Current = doc',
            '    Note id & ".open", "done"',
            '    Stage = "tree"',
            '    Set part = doc.Part',
            '    Note id & ".tree.shapes", Size(part, True)',
            '    Note id & ".tree.sketches", Size(part, False)',
            '    If Not Has(part, "Pad_Block") Then Halt "feature_missing"',
            '    If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"',
            '    Set pad = part.MainBody.Shapes.Item("Pad_Block")',
            '    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")',
            '    Snapshot id & ".opened", doc',
            '    Stage = "update"',
            '    Note id & ".mark.update", "begin"',
            '    part.Update',
            '    Note id & ".update", "done"',
            '    Snapshot id & ".updated", doc',
            "    ' Pad on, pocket off. For a part without a body this builds the pad alone.",
            '    Stage = "off"',
            '    Note id & ".mark.off", "begin"',
            '    If part.IsInactive(pad) Then part.Activate pad',
            '    If Not part.IsInactive(pocket) Then part.Inactivate pocket',
            '    part.Update',
            '    Note id & ".off", "done"',
            '    Snapshot id & ".off", doc',
            "    ' Pocket on again. That forces CATIA to rebuild it.",
            '    Stage = "rebuild"',
            '    Note id & ".mark.rebuild", "begin"',
            '    part.Activate pocket',
            '    part.Update',
            '    Note id & ".rebuild", "done"',
            '    Snapshot id & ".rebuilt", doc',
            "    ' A radius that no part stores.",
            '    Stage = "edit"',
            '    Note id & ".mark.edit", "begin"',
            '    Set constraint = pocket.Sketch.Constraints.Item(1)',
            '    scale = 1',
            '    If Abs(constraint.Dimension.Value - 2 * CircleRadius(pocket.Sketch)) < 0.001 Then scale = 2',
            f'    constraint.Dimension.Value = {EDIT}.0 * scale',
            '    part.Update',
            '    Note id & ".edit", "done"',
            '    Snapshot id & ".edited", doc',
            '    Stage = "save"',
            '    Note id & ".mark.save", "begin"',
            '    doc.SaveAs Fso.BuildPath(Folder, "ablate_" & id & ".CATPart")',
            '    Note id & ".save", "done"',
            '    doc.Close',
            '    Set Current = Nothing',
            '    Stage = "reopen"',
            '    Note id & ".mark.reopen", "begin"',
            '    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "ablate_" & id & ".CATPart"))',
            '    Set Current = doc',
            '    Note id & ".reopen", "done"',
            '    Snapshot id & ".reopened", doc',
            '    Stage = "close"',
            '    doc.Close',
            '    Set Current = Nothing',
            'End Sub']


def script_lines(host):
    need(host in HOSTS, 'unknown_host')
    shared = ladder121.procedures(ladder121.script_lines(Design(), 'catia'))
    head = ['Language="VBSCRIPT"',
            f"' catre ablation parts, schema {SCHEMA}, host {host}.",
            "' Written by tools/ablate129.py. Read docs/ABLATE.md before you run it.",
            "'",
            "' In an empty CATIA V5 session this macro opens, one after another, every",
            "' ablation part that lies in the folder you name. The parts are the plate of the",
            "' first run with streams that disagree on purpose. For each part it",
            "'   1. measures the part as stored,",
            "'   2. updates and measures,",
            "'   3. switches the pad on and the pocket off, updates and measures,",
            "'   4. switches the pocket on, updates and measures,",
            f"'   5. sets the pocket radius to {EDIT} mm, updates and measures,",
            "'   6. saves a copy, closes it, opens the copy and measures.",
            "' A part that fails does not end the run.",
            f"' Every step is written to {REPORT} before it starts. If CATIA crashes, start",
            "' CATIA again and run the macro again: it skips the part that crashed.",
            "' It writes only into that folder. It changes no setting, deletes nothing and",
            "' overwrites nothing. It opens only files with the names and byte sizes of the",
            "' ablation parts. The folder may hold the unpacked archive and nothing else.",
            '',
            'Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session',
            '']
    host_part = [line.replace('ladder parts', 'ablation parts').replace('catre-ladder', 'catre-ablate')
                 .replace('catre ladder', 'catre ablation') for line in ladder121.host_lines(host)]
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
             '']
    main += body()+['',
                    "' After a failure the open part is saved under its own name and closed,",
                    "' so that the next part starts in an empty session.",
                    'Sub Park(id)',
                    '    On Error Resume Next',
                    '    If Not Current Is Nothing Then',
                    '        Current.SaveAs Fso.BuildPath(Folder, "ablate_" & id & "_stopped.CATPart")',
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
                    "' Ablation parts in the folder. A part with another byte size counts as a stranger.",
                    'Function Parts()',
                    '    Parts = 0']
    main += [f'    Parts = Parts + Known("{rung.file}", {rung.bytes})' for rung in RUNGS]
    main += ['End Function',
             '',
             "' Files that an earlier run of this macro wrote, and the files of the archive.",
             'Function Written()',
             '    Written = Exists(ReportPath)']
    for rung in RUNGS:
        main.append(f'    Written = Written + Exists(Fso.BuildPath(Folder, "ablate_{rung.key}.CATPart"))')
        main.append(f'    Written = Written + Exists(Fso.BuildPath(Folder, "ablate_{rung.key}_stopped.CATPart"))')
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


def radius_of(volume, design):
    """Which pocket a measured volume shows: 15, 18, 0 for the plain block, or None."""
    if volume is None:
        return None
    for radius in (15, 18, EDIT):
        if near(volume, design.solid(radius)[0], .1):
            return radius
    return 0 if near(volume, design.block, .1) else None


def read_rung(obs, rung, design):
    """What CATIA showed for one part, state by state. An observation, not a verdict."""
    k = rung.key
    states = {name: state(obs, f'{k}.{name}', design) for name in STATES}
    seen = {}
    for name, found in states.items():
        if found is None:
            seen[name] = None
            continue
        seen[name] = dict(
            solid=radius_of(found['volume_mm3'], design), volume_mm3=found['volume_mm3'],
            dimension=found['dimension'], circle_radius=found['circle_radius'],
            **{flag: found[flag] for flag in FLAGS})
    opened, updated, off, rebuilt, edited, reopened = (seen[name] for name in STATES)
    answers = {}
    if opened:
        answers['stored_solid_shown_as_stored'] = opened['solid'] == rung.solid
        answers['dimension_read_from_specification'] = opened['dimension'] in (rung.target, 2*rung.target)
        answers['circle_read_from_specification'] = opened['circle_radius'] == rung.spec
        answers['activity_read_from_specification'] = (
            opened['pocket_inactive'] is ('Pocket' in rung.off) and opened['pad_inactive'] is ('Pad' in rung.off))
        answers['flags_on_open'] = {flag: opened[flag] for flag in FLAGS}
    if opened and updated:
        answers['plain_update_changes_the_solid'] = updated['solid'] != opened['solid']
        answers['solid_after_plain_update'] = updated['solid']
    if off:
        answers['solid_with_pocket_off'] = off['solid']
    if rebuilt:
        answers['rebuild_follows_specification'] = rebuilt['solid'] == rung.target
        answers['solid_after_rebuild'] = rebuilt['solid']
    if edited:
        answers['edit_is_taken'] = edited['solid'] == EDIT
    if edited and reopened:
        answers['edit_survives_save_and_reopen'] = edited['solid'] == EDIT and reopened['solid'] == EDIT
    marks = [key.split('.mark.')[1] for key in obs if key.startswith(k+'.mark.')]
    return dict(rung=k, file=rung.file, question=rung.question, run=True,
                built=dict(dimension=rung.target, circle=rung.spec, solid=rung.solid, display=rung.display,
                           off=list(rung.off), marked_as_pending=rung.marked),
                end=obs.get(k+'.end', 'no_end_line'), stage=obs.get(k+'.stage'), reason=obs.get(k+'.reason'),
                error_number=obs.get(k+'.error_number'), error_text=obs.get(k+'.error_text'),
                last_mark=marks[-1] if marks else None, states=seen, answers=answers)


def conclusions(rungs):
    """The four questions of the ablation, each True, False or None if its part gave no answer."""
    by = {r['rung']: r for r in rungs if r['run']}

    def answer(key, name):
        return by[key]['answers'].get(name) if key in by else None

    def both(*values):
        return None if any(v is None for v in values) else all(values)

    def taken(key):
        """True if a plain Update gave the solid that the changed dimension asks for."""
        solid = answer(key, 'solid_after_plain_update')
        return None if solid is None else solid == BY_KEY[key].target

    return dict(
        display_is_a_cache=both(answer('display', 'stored_solid_shown_as_stored'),
                                answer('display', 'rebuild_follows_specification')),
        stored_solid_is_trusted_on_open=both(answer('behind', 'stored_solid_shown_as_stored'),
                                             answer('ahead', 'stored_solid_shown_as_stored')),
        plain_update_notices_a_stale_solid=both(answer('behind', 'plain_update_changes_the_solid'),
                                                answer('ahead', 'plain_update_changes_the_solid')),
        rebuild_follows_the_specification=both(answer('behind', 'rebuild_follows_specification'),
                                               answer('ahead', 'rebuild_follows_specification')),
        activity_is_read_from_the_specification=both(answer('pocket_off', 'activity_read_from_specification'),
                                                     answer('all_off', 'activity_read_from_specification')),
        body_is_built_from_the_specification=answer('all_off', 'rebuild_follows_specification'),
        body_is_built_without_a_stored_solid=both(answer('empty', 'rebuild_follows_specification'),
                                                  None if 'empty' not in by else
                                                  by['empty']['answers'].get('solid_with_pocket_off') == 0),
        part_without_a_stored_solid_takes_an_edit=answer('empty', 'edit_survives_save_and_reopen'),
        every_completed_part_takes_an_edit=None if not by else all(
            r['answers'].get('edit_survives_save_and_reopen') is True for r in by.values()
            if r['end'] == 'complete'),
        marked_pending_edit_is_taken_by_update=taken('pending'),
        number_alone_is_taken_by_update=taken('number'))


def judge(obs):
    design = Design()
    rungs = []
    for rung in RUNGS:
        if rung.key+'.begin' not in obs:
            rungs.append(dict(rung=rung.key, file=rung.file, question=rung.question, run=False))
        else:
            rungs.append(read_rung(obs, rung, design))
    sessions = sorted({key.split('.')[0] for key in obs if re.fullmatch(r's\d+\.session', key)},
                      key=lambda s: int(s[1:]))
    control = next(r for r in rungs if r['rung'] == 'control')
    return dict(
        schema=SCHEMA, result=obs.get('result', 'no_result_line'), host=obs.get('host'), sessions=len(sessions),
        catia={k: obs.get(f'{sessions[0]}.catia.{k}') if sessions else None
               for k in ('version', 'release', 'service_pack')},
        rungs=rungs, rungs_run=sum(r['run'] for r in rungs),
        completed=[r['rung'] for r in rungs if r['run'] and r['end'] == 'complete'],
        # The control must behave as in the first run, or the other answers mean nothing.
        control_as_in_the_first_run=bool(control['run'] and control['end'] == 'complete'
                                         and [control['states'][n] and control['states'][n]['solid']
                                              for n in STATES] == [15, 15, 0, 15, EDIT, EDIT]),
        conclusions=conclusions(rungs))


def known():
    out = {}
    for path in [SHIPPED/'SHA256SUMS', NATIVE/'SHA256SUMS']+sorted(NATIVE.glob('*.sha256')):
        for line in path.read_text(encoding='ascii').splitlines():
            digest, _, name = line.partition('  ')
            if re.fullmatch(r'[0-9a-f]{64}', digest) and name.endswith('.CATPart'):
                out[name] = digest
    return out


def check(folder):
    """Read a folder that the macro filled. Report no path of the tester."""
    folder = Path(folder)
    need(folder.is_dir() and (folder/REPORT).is_file(), 'not_an_ablation_folder')
    need(all(p.stat().st_size <= LIMIT for p in folder.iterdir() if p.is_file()), 'file_too_large')
    found = judge(parse_report((folder/REPORT).read_text(encoding='ascii', errors='replace')))
    sums, native, saved = known(), True, False
    for entry in found['rungs']:
        rung = BY_KEY[entry['rung']]
        source = folder/rung.file
        entry['original_matches_digest'] = (sha256(source.read_bytes()).hexdigest() == sums.get(rung.file)
                                            if source.is_file() else None)
        for label, name in (('saved', f'ablate_{rung.key}.CATPart'), ('stopped', f'ablate_{rung.key}_stopped.CATPart')):
            path = folder/name
            if path.is_file():
                data = path.read_bytes()
                entry[label] = dict(bytes=len(data), sha256=sha256(data).hexdigest(),
                                    catia_container=data[:7] == b'V5_CFV2')
                saved, native = True, native and entry[label]['catia_container']
    found['saved_by_catia'] = bool(saved and native)
    return found


def readme():
    lines = ['catre ablation parts for CATIA V5',
             '',
             'Read docs/ABLATE.md in https://github.com/MLYengineering/catre before you run anything.',
             '',
             '1. Unpack this archive into a new empty folder with a neutral name.',
             '2. Start CATIA V5 with no document open, outside PLM.',
             '3. Run K_ablate.CATScript (Tools, Macro, Macros) and enter the folder.',
             f'4. Send back {REPORT}.',
             '',
             'If CATIA crashes: start it again and run the macro again with the same folder.',
             'It skips the part that crashed.',
             '',
             'Eight of these nine parts are inconsistent on purpose: their specification,',
             'solid and display disagree or the solid is missing. CATIA may warn, refuse or crash. That is the test.',
             '',
             'SHA-256 of the parts:']
    sums = known()
    lines += [f'{sums[rung.file]}  {rung.file}' for rung in RUNGS]
    return ('\r\n'.join(lines)+'\r\n').encode('ascii')


def bundle():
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
    hosts = {}
    for host, name in HOSTS.items():
        raw = emit(host)
        hosts[host] = dict(file=name, bytes=len(raw), lines=raw.count(b'\r\n'), sha256=sha256(raw).hexdigest())
    sums = known()
    rungs = [dict(rung=r.key, file=r.file, bytes=r.bytes, sha256=sums.get(r.file), question=r.question,
                  dimension=r.target, circle=r.spec, solid=r.solid, display=r.display,
                  switched_off=list(r.off), marked_as_pending=r.marked) for r in RUNGS]
    packed = bundle()
    return dict(schema=SCHEMA, hypothesis='H-129', status='open', catia_tested=False, hosts=hosts, rungs=rungs,
                bundle=dict(file=BUNDLE, bytes=len(packed), sha256=sha256(packed).hexdigest()))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    e = sub.add_parser('emit', help='write the macro to a new file')
    e.add_argument('output', type=Path)
    e.add_argument('--host', choices=sorted(HOSTS), default='catia')
    b = sub.add_parser('build', help='write one ablated part')
    b.add_argument('rung', choices=[r.key for r in RUNGS if r.key != 'control'])
    b.add_argument('output', type=Path)
    z = sub.add_parser('bundle', help='write the archive with parts, macros and a short text')
    z.add_argument('output', type=Path)
    c = sub.add_parser('check', help='read a folder that the macro filled')
    c.add_argument('folder', type=Path)
    sub.add_parser('summary', help='print the measurements kept in state/h129.json')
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
