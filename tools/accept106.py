"""H-106: one macro run in CATIA instead of the manual circle test.

The macro opens one generated K5 part that lies alone in its folder, reads the
tree, checks that the radius is driving, changes R15 to R18, updates, saves a
copy, reopens it and measures after every step. A second run after a restart of
CATIA measures the saved copy in a fresh session. It writes a line to its report
before each step, so a crash leaves the step on record.

This module writes the macro and judges a returned report. It never starts CATIA.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

from tools.twin96 import (DRIVING, RADIUS, Design, Refused, cog_z_mm, flag, lit, near, need, number,
                          observations, volume_mm3, write_new)

SCHEMA = 'catre.accept/1'
REPORT, RESTART = 'accept_report.txt', 'accept_restart.txt'
EDITED, REOPENED, FRESH = 'accept_edited.CATPart', 'accept_reopened.CATPart', 'accept_fresh.CATPart'
HOSTS = {'catia': 'K5_accept.CATScript', 'wsh': 'K5_accept.vbs'}
SHIPPED = Path(__file__).resolve().parents[1]/'examples/accept'
NATIVE = SHIPPED.parent/'native'
FIRST = ('opened', 'updated', 'pending', 'edited', 'reopened', 'reopened_updated')
SECOND = ('fresh', 'fresh_updated')
FLAGS = ('sketch_up_to_date', 'pad_up_to_date', 'pocket_up_to_date', 'pad_inactive', 'pocket_inactive')
LIMIT = 16*1024*1024
# Byte sizes of the generated test parts. The macro opens no file of another size.
SIZES = {'K5_7.CATPart': 66727, 'K5_9.CATPart': 60818, 'K5_11.CATPart': 60818, 'K5_12.CATPart': 63281,
         'K5_13.CATPart': 63418}


def host_lines(host):
    if host == 'catia':
        return ['Function Ask()',
                '    Ask = InputBox("Full path of the generated part. It must lie alone in its folder, "'
                ' & "for example C:\\catre-test\\K5_13.CATPart", "catre acceptance")',
                'End Function',
                '',
                'Sub Tell(text)',
                '    MsgBox text, 0, "catre acceptance"',
                'End Sub']
    return ['Dim CATIA',
            'Set CATIA = GetObject(, "CATIA.Application")',
            '',
            'Function Ask()',
            '    Ask = ""',
            '    If WScript.Arguments.Count >= 1 Then Ask = WScript.Arguments(0)',
            'End Function',
            '',
            'Sub Tell(text)',
            '    WScript.Echo text',
            'End Sub']


def script_lines(design, host):
    need(host in HOSTS, 'unknown_host')
    numbers = ' '.join(lit(v) for v in (design.width, design.depth, design.height,
                                        design.radius, design.cut, design.edit))
    r, d, e = lit(design.radius), lit(2*design.radius), lit(design.edit)
    head = ['Language="VBSCRIPT"',
            f"' catre acceptance run for a generated K5 part, schema {SCHEMA}, host {host}.",
            "' Written by tools/accept106.py. Read docs/ACCEPT.md before you run it.",
            "'",
            "' In an empty CATIA V5 session this macro",
            "'   1. opens the one generated part that lies alone in its folder,",
            "'   2. reads the tree and measures the solid before and after an update,",
            f"'   3. stops unless the radius of the pocket is a driving dimension of {design.radius:g} mm,",
            f"'   4. changes it to {design.edit:g} mm, updates, saves a copy, reopens the copy and measures,",
            f"'   5. writes {REPORT} line by line, so a crash leaves the last step on record.",
            "' Run it a second time after a restart of CATIA. It then measures the saved copy",
            f"' in the fresh session and writes {RESTART}.",
            "' It writes only into the folder of the part. It changes no setting, deletes",
            "' nothing and overwrites nothing. It opens only a file that has the byte size",
            "' of a generated test part, and the copy that it saved itself.",
            "' The saved copies contain the folder path. Use a neutral folder.",
            '',
            'Dim Fso, ReportPath, Folder, Original, Stage, Reason, DimScale, Finished, VolumeSource',
            '']
    main = ['Sub CATMain()',
            '    Dim files, restart, failure, detail',
            '    Stage = "start"',
            '    Reason = ""',
            '    Finished = False',
            '    VolumeSource = ""',
            '    DimScale = 0',
            '    Set Fso = CreateObject("Scripting.FileSystemObject")',
            '    Original = Ask()',
            '    If Original = "" Then',
            '        Tell "No file given. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Not Fso.FileExists(Original) Then',
            '        Tell "The file does not exist. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If LCase(Fso.GetExtensionName(Original)) <> "catpart" Then',
            '        Tell "The file is not a CATPart. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If LCase(Left(Fso.GetFileName(Original), 7)) = "accept_" Then',
            '        Tell "Name the generated part, not a copy that this macro saved. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Not KnownSize(Fso.GetFile(Original).Size) Then',
            '        Tell "The file has not the size of a generated test part. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    Folder = Fso.GetParentFolderName(Original)',
            '    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Then',
            '        Tell "The part must lie alone in its folder. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If CATIA.Documents.Count <> 0 Then',
            '        Tell "Close all CATIA documents first. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    files = Fso.GetFolder(Folder).Files.Count',
            '    restart = False',
            '    If files = 1 Then',
            f'        ReportPath = Fso.BuildPath(Folder, "{REPORT}")',
            '    ElseIf files = 4 And FirstRunComplete() Then',
            '        restart = True',
            f'        ReportPath = Fso.BuildPath(Folder, "{RESTART}")',
            '    Else',
            '        Tell "The part must lie alone in its folder, or beside one complete first run. Nothing was done."',
            '        Exit Sub',
            '    End If',
            f'    Note "schema", "{SCHEMA}"',
            f'    Note "host", "{host}"',
            f'    Note "design", "{numbers}"',
            '    Note "phase", Phase(restart)',
            '    On Error Resume Next',
            '    If restart Then',
            '        RunRestart',
            '    Else',
            '        RunFirst',
            '    End If',
            '    failure = Err.Number',
            '    detail = Err.Description',
            '    On Error GoTo 0',
            '    If Finished Then',
            '        Note "result", "complete"',
            '    Else',
            '        If Reason = "" Then Reason = "operation_failed"',
            '        Note "result", "stopped"',
            '        Note "stage", Stage',
            '        Note "reason", Reason',
            '        Note "error_number", Num(failure)',
            '        Note "error_text", Clean(detail)',
            '    End If',
            '    If Not Finished Then',
            '        Tell "Stopped at " & Stage & ". Close any open part without saving. Do not retry. Send the report."',
            '    ElseIf restart Then',
            f'        Tell "Done. Send {REPORT} and {RESTART}."',
            '    Else',
            f'        Tell "Done. Send {REPORT}. For the fresh session check restart CATIA and run this macro again."',
            '    End If',
            'End Sub',
            '',
            'Function KnownSize(bytes)',
            '    KnownSize = False',
            '    If bytes = 60818 Then KnownSize = True',
            '    If bytes = 63281 Then KnownSize = True',
            '    If bytes = 63418 Then KnownSize = True',
            '    If bytes = 66727 Then KnownSize = True',
            'End Function',
            '',
            'Function Phase(restart)',
            '    Phase = "first"',
            '    If restart Then Phase = "restart"',
            'End Function',
            '',
            "' A second run needs the files of a complete first run and nothing else.",
            'Function FirstRunComplete()',
            '    Dim stream, text',
            '    FirstRunComplete = False',
            f'    If Not Fso.FileExists(Fso.BuildPath(Folder, "{EDITED}")) Then Exit Function',
            f'    If Not Fso.FileExists(Fso.BuildPath(Folder, "{REOPENED}")) Then Exit Function',
            f'    If Not Fso.FileExists(Fso.BuildPath(Folder, "{REPORT}")) Then Exit Function',
            f'    Set stream = Fso.OpenTextFile(Fso.BuildPath(Folder, "{REPORT}"), 1)',
            '    text = stream.ReadAll',
            '    stream.Close',
            '    If InStr(text, "result=complete") > 0 Then FirstRunComplete = True',
            'End Function',
            '',
            'Sub System()',
            '    Stage = "system"',
            '    Note "catia.version", Num(CATIA.SystemConfiguration.Version)',
            '    Note "catia.release", Num(CATIA.SystemConfiguration.Release)',
            '    Note "catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)',
            'End Sub',
            '',
            'Sub RunFirst()',
            '    Dim doc, part, radius, value',
            '    System',
            '    Note "file.bytes", Num(Fso.GetFile(Original).Size)',
            '    Stage = "open"',
            '    Mark "open"',
            '    Set doc = CATIA.Documents.Open(Original)',
            '    Note "open", "done"',
            '    Stage = "tree"',
            '    Mark "tree"',
            '    Set part = doc.Part',
            '    Note "tree.shapes", Size(part, True)',
            '    Note "tree.sketches", Size(part, False)',
            '    Note "tree.pad", Flag(Has(part, "Pad_Block"))',
            '    Note "tree.pocket", Flag(Has(part, "Pocket_Circle"))',
            '    Snapshot "opened", doc',
            '    If Not Has(part, "Pad_Block") Then Halt "feature_missing"',
            '    If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"',
            '    Stage = "first_update"',
            '    Mark "first_update"',
            '    part.Update',
            '    Note "first_update", "done"',
            '    Snapshot "updated", doc',
            '    Note "volume_source", VolumeSource',
            '    Stage = "radius"',
            '    Set radius = RadiusConstraint(doc)',
            f'    If radius.Mode <> {DRIVING} Then Halt "radius_not_driving"',
            '    value = radius.Dimension.Value',
            f'    If Abs(value - {r}) < 0.001 Then DimScale = 1',
            f'    If Abs(value - {d}) < 0.001 Then DimScale = 2',
            '    If DimScale = 0 Then Halt "dimension_mismatch"',
            '    Note "dimension_scale", Num(DimScale)',
            '    Stage = "edit"',
            '    Mark "edit"',
            f'    radius.Dimension.Value = {e} * DimScale',
            '    Note "edit", "done"',
            '    Snapshot "pending", doc',
            '    Stage = "edit_update"',
            '    Mark "edit_update"',
            '    part.Update',
            '    Note "edit_update", "done"',
            '    Snapshot "edited", doc',
            '    Stage = "save"',
            '    Mark "save"',
            f'    doc.SaveAs Fso.BuildPath(Folder, "{EDITED}")',
            '    Note "save", "done"',
            '    Stage = "close"',
            '    doc.Close',
            '    Stage = "reopen"',
            '    Mark "reopen"',
            f'    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "{EDITED}"))',
            '    Note "reopen", "done"',
            '    Snapshot "reopened", doc',
            '    Stage = "reopen_update"',
            '    Mark "reopen_update"',
            '    doc.Part.Update',
            '    Note "reopen_update", "done"',
            '    Snapshot "reopened_updated", doc',
            "    ' Saved once more, so that closing never asks a question.",
            '    Stage = "resave"',
            '    Mark "resave"',
            f'    doc.SaveAs Fso.BuildPath(Folder, "{REOPENED}")',
            '    Note "resave", "done"',
            '    Stage = "reopen_close"',
            '    doc.Close',
            '    Finished = True',
            'End Sub',
            '',
            "' After a restart of CATIA. The saved copy is opened in the fresh session.",
            'Sub RunRestart()',
            '    Dim doc',
            '    System',
            '    Stage = "fresh_open"',
            '    Mark "fresh_open"',
            f'    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "{EDITED}"))',
            '    Note "fresh_open", "done"',
            '    Snapshot "fresh", doc',
            '    Stage = "fresh_update"',
            '    Mark "fresh_update"',
            '    doc.Part.Update',
            '    Note "fresh_update", "done"',
            '    Snapshot "fresh_updated", doc',
            '    Note "volume_source", VolumeSource',
            '    Stage = "fresh_save"',
            '    Mark "fresh_save"',
            f'    doc.SaveAs Fso.BuildPath(Folder, "{FRESH}")',
            '    Note "fresh_save", "done"',
            '    Stage = "fresh_close"',
            '    doc.Close',
            '    Finished = True',
            'End Sub',
            '',
            'Function Has(part, name)',
            '    Dim found',
            '    On Error Resume Next',
            '    Err.Clear',
            '    Has = False',
            '    Set found = part.MainBody.Shapes.Item(name)',
            '    If Err.Number = 0 Then Has = True',
            '    Err.Clear',
            'End Function',
            '',
            'Function Size(part, shapes)',
            '    On Error Resume Next',
            '    Err.Clear',
            '    Size = "unreadable"',
            '    If shapes Then',
            '        Size = Num(part.MainBody.Shapes.Count)',
            '    Else',
            '        Size = Num(part.MainBody.Sketches.Count)',
            '    End If',
            '    Err.Clear',
            'End Function',
            '',
            'Function RadiusConstraint(doc)',
            '    Dim cs',
            '    Set cs = doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch.Constraints',
            '    If cs.Count <> 1 Then Halt "radius_missing_or_ambiguous"',
            f'    If cs.Item(1).Type <> {RADIUS} Then Halt "radius_missing_or_ambiguous"',
            '    Set RadiusConstraint = cs.Item(1)',
            'End Function',
            '',
            "' Volume of the main body. Space Analysis first. Without it the product",
            "' analysis is used for every reading, so ratios stay within one source.",
            'Function SolidVolume(doc)',
            '    Dim found',
            '    found = -1',
            '    If VolumeSource <> "analyze" Then',
            '        found = SpaVolume(doc)',
            '        If found >= 0 Then VolumeSource = "spa"',
            '    End If',
            '    If VolumeSource <> "spa" Then',
            '        found = AnalyzeVolume(doc)',
            '        If found >= 0 Then VolumeSource = "analyze"',
            '    End If',
            '    If found < 0 Then Err.Raise 51',
            '    SolidVolume = found',
            'End Function',
            '',
            'Function SpaVolume(doc)',
            '    Dim spa, reference',
            '    On Error Resume Next',
            '    Err.Clear',
            '    SpaVolume = -1',
            '    Set spa = doc.GetWorkbench("SPAWorkbench")',
            '    Set reference = doc.Part.CreateReferenceFromObject(doc.Part.MainBody)',
            '    SpaVolume = spa.GetMeasurable(reference).Volume',
            '    If Err.Number <> 0 Then SpaVolume = -1',
            '    Err.Clear',
            'End Function',
            '',
            'Function AnalyzeVolume(doc)',
            '    On Error Resume Next',
            '    Err.Clear',
            '    AnalyzeVolume = -1',
            '    AnalyzeVolume = doc.Product.Analyze.Volume',
            '    If Err.Number <> 0 Then AnalyzeVolume = -1',
            '    Err.Clear',
            'End Function',
            '',
            "' A reading that fails is written as unreadable. It never stops the run.",
            'Sub Snapshot(label, doc)',
            '    Dim part, pad, pocket, sketch, radius, value',
            '    On Error Resume Next',
            '    Err.Clear',
            '    Set part = doc.Part',
            '    Set pad = part.MainBody.Shapes.Item("Pad_Block")',
            '    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")',
            '    Set sketch = pocket.Sketch',
            '    Set radius = sketch.Constraints.Item(1)']
    for key, expression in observations():
        main += ['    value = "unreadable"',
                 f'    value = {expression}',
                 f'    Note label & ".{key}", value']
    main += ['    Measure label, doc',
             '    Err.Clear',
             'End Sub',
             '',
             'Sub Measure(label, doc)',
             '    Dim spa, reference, volume, cog(2)',
             '    On Error Resume Next',
             '    Err.Clear',
             '    volume = SolidVolume(doc)',
             '    If Err.Number <> 0 Then',
             '        Note label & ".volume", "unmeasurable"',
             '    Else',
             '        Note label & ".volume", Num(volume)',
             '        Set spa = doc.GetWorkbench("SPAWorkbench")',
             '        Set reference = doc.Part.CreateReferenceFromObject(doc.Part.MainBody)',
             '        spa.GetMeasurable(reference).GetCOG cog',
             '        If Err.Number <> 0 Then',
             '            Note label & ".cog", "unmeasurable"',
             '        Else',
             '            Note label & ".cog", Num(cog(0)) & " " & Num(cog(1)) & " " & Num(cog(2))',
             '        End If',
             '    End If',
             '    Err.Clear',
             'End Sub',
             '',
             "' The circle is found by its Radius property. Element names depend on the language.",
             'Function CircleOf(sketch)',
             '    Dim i, found, element',
             '    Set CircleOf = Nothing',
             '    On Error Resume Next',
             '    Err.Clear',
             '    For i = 1 To sketch.GeometricElements.Count',
             '        found = -1',
             '        Set element = sketch.GeometricElements.Item(i)',
             '        found = element.Radius',
             '        If found > 0 Then Set CircleOf = element',
             '    Next',
             '    Err.Clear',
             'End Function',
             '',
             'Function CircleRadius(sketch)',
             '    Dim circle',
             '    CircleRadius = -1',
             '    Set circle = CircleOf(sketch)',
             '    If Not circle Is Nothing Then CircleRadius = circle.Radius',
             'End Function',
             '',
             "' Each line is written and closed at once. A crash keeps what was written.",
             'Sub Note(key, value)',
             '    Dim stream',
             '    Set stream = Fso.OpenTextFile(ReportPath, 8, True)',
             '    stream.WriteLine key & "=" & value',
             '    stream.Close',
             'End Sub',
             '',
             'Sub Mark(label)',
             '    Note "mark." & label, "begin"',
             'End Sub',
             '',
             "' CStr follows the regional settings. The report always uses a decimal point.",
             'Function Num(value)',
             '    Num = Replace(CStr(value), ",", ".")',
             'End Function',
             '',
             'Function Flag(value)',
             '    If value Then',
             '        Flag = "true"',
             '    Else',
             '        Flag = "false"',
             '    End If',
             'End Function',
             '',
             "' A message of CATIA without line breaks and without the folder.",
             'Function Clean(text)',
             '    Clean = Replace(Replace(CStr(text), Chr(13), " "), Chr(10), " ")',
             '    If Folder <> "" Then Clean = Replace(Clean, Folder, "(folder)")',
             'End Function',
             '',
             'Sub Halt(code)',
             '    Reason = code',
             '    Err.Raise 51',
             'End Sub']
    tail = ['', 'CATMain'] if host == 'wsh' else []
    return head+host_lines(host)+['']+main+tail


def emit(design=Design(), host='catia'):
    """The macro as bytes. ASCII with CRLF, as CATIA and cscript read it."""
    return ('\r\n'.join(script_lines(design, host))+'\r\n').encode('ascii')


def parse_report(text):
    need(len(text) <= 65536, 'report_too_large')
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition('=')
        need(sep and re.fullmatch(r'[a-z0-9_.]+', key) and key not in out, 'bad_report_line')
        out[key] = value.strip()
    need(out.get('schema') == SCHEMA, 'unknown_schema')
    need(out.get('phase') in ('first', 'restart'), 'unknown_phase')
    return out


def read_design(obs):
    try:
        return Design(*(float(v) for v in obs.get('design', '').split()))
    except (TypeError, ValueError):
        raise Refused('bad_design')


def cog_xy_mm(raw, design):
    """Centroid in the plate plane. Metres are told from millimetres by the height, as for Z."""
    parts = [number(v) for v in (raw or '').split()]
    if len(parts) != 3 or None in parts:
        return None
    scale = 1000 if abs(parts[2]) < design.height/100 else 1
    return parts[0]*scale, parts[1]*scale


def state(obs, name, design):
    """Readings of one snapshot, or None when the macro never reached it."""
    # A missing count must not erase a measured solid or move a radius failure to first_update.
    if not any(f'{name}.{key}' in obs for key, _ in observations()) and f'{name}.volume' not in obs:
        return None
    seen = {key: (flag(obs.get(f'{name}.{key}')) if key in FLAGS else number(obs.get(f'{name}.{key}')))
            for key, _ in observations()}
    volume, unit = volume_mm3(obs.get(name+'.volume'), design)
    seen.update(volume_mm3=volume, volume_unit=unit, cog_z_mm=cog_z_mm(obs.get(name+'.cog'), design),
                cog_xy_mm=cog_xy_mm(obs.get(name+'.cog'), design))
    return seen


def pocket(seen, design):
    """Diameter, depth and roof that the measured volume and centroid imply."""
    volume, z = (seen or {}).get('volume_mm3'), (seen or {}).get('cog_z_mm')
    if volume is None or z is None:
        return None
    removed = design.block-volume
    if removed <= 0:
        return None
    depth = 2*(design.block*design.height/2-volume*z)/removed
    if not 0 < depth <= design.height+.01:
        return None
    out = dict(diameter_mm=round(2*math.sqrt(removed/(math.pi*depth)), 4), depth_mm=round(depth, 4),
               roof_mm=round(design.height-depth, 4))
    if seen.get('cog_xy_mm') is not None:
        # The plate is centred, so the centroid in the plane gives the centre of the pocket.
        out['centre_mm'] = [round(-c*volume/removed+0., 4) for c in seen['cog_xy_mm']]
    return out


def solid_findings(seen, radius, design, prefix):
    """Disagreements of a measured solid with a plate whose pocket has this radius."""
    want_volume, want_z = design.solid(radius)
    out = []
    if seen is None:
        return [f'{prefix}: not reached']
    if not near(seen['volume_mm3'], want_volume, .1) or seen['volume_mm3'] is None:
        out.append(f'{prefix}.volume_mm3: predicted {want_volume:.2f}, observed {seen["volume_mm3"]}')
    if seen['cog_z_mm'] is not None and not near(seen['cog_z_mm'], want_z, .01):
        out.append(f'{prefix}.cog_z_mm: predicted {want_z:.4f}, observed {seen["cog_z_mm"]}')
    if seen['cog_xy_mm'] is not None and max(map(abs, seen['cog_xy_mm'])) > .001:
        # Reported apart from the radius. A pocket that moved is another failure than one that kept its size.
        out.append(f'{prefix}.centre: predicted on the origin, observed centroid offset '
                   f'{seen["cog_xy_mm"][0]:.4f} {seen["cog_xy_mm"][1]:.4f} mm')
    if not near(seen['circle_radius'], radius, .001) or seen['circle_radius'] is None:
        out.append(f'{prefix}.circle_radius: predicted {radius:g}, observed {seen["circle_radius"]}')
    for key, want in (('pad_height', design.height), ('pocket_depth', design.cut)):
        if not near(seen[key], want, .001) or seen[key] is None:
            out.append(f'{prefix}.{key}: predicted {want:g}, observed {seen[key]}')
    for key in FLAGS:
        want = not key.endswith('inactive')
        if seen[key] is not want:
            out.append(f'{prefix}.{key}: predicted {want}, observed {seen[key]}')
    return out


def done(obs, key):
    return [] if obs.get(key) == 'done' else [f'{key}: not done']


def radius_checks(states, design, scale, *, restart=False):
    """One driving radius at each settled reading. Pending checks the write alone."""
    # Only the first report records whether Dimension.Value is a radius or diameter.
    scales = (scale,) if scale in (1, 2) else ()
    if restart:
        # The same property is read twice without another edit. Either convention
        # can explain the first reading, but one must explain both in this session.
        scales = (1, 2)
        fresh = states['fresh']
        if fresh is not None:
            possible = tuple(s for s in scales if near(fresh['dimension'], design.edit*s, .001))
            if possible:
                scales = possible
    checks = {}
    for name, seen in states.items():
        if name == 'opened' or seen is None:
            continue
        fields = {}
        if name != 'pending':
            for key, want in (('constraints', 1), ('constraint_type', RADIUS),
                              ('constraint_mode', DRIVING), ('constraint_status', 0)):
                fields[key] = None if seen[key] is None else seen[key] == want
        radius = design.radius if name == 'updated' else design.edit
        value = seen['dimension']
        fields['dimension'] = (None if value is None or not scales else
                               any(near(value, radius*s, .001) for s in scales))
        checks[name] = fields
    return checks


def radius_findings(states, checks, name, prefix=''):
    """The solid check already reports an absent post-edit snapshot."""
    label = prefix+name
    if name not in checks:
        return [f'{label}: not reached'] if name in ('updated', 'pending') else []
    findings = []
    for key, matched in checks[name].items():
        if matched is None:
            findings.append(f'{label}.{key}: insufficient evidence')
        elif not matched:
            findings.append(f'{label}.{key}: unexpected value {states[name][key]}')
    return findings


def first_steps(obs, design, states, checks):
    scale = number(obs.get('dimension_scale'))
    updated = states['updated']
    driving = radius_findings(states, checks, 'updated')
    if updated is not None and scale not in (1, 2):
        driving.append(f'dimension_scale: predicted 1 or 2, observed {scale}')
    edit = done(obs, 'edit')+radius_findings(states, checks, 'pending')
    stored = solid_findings(states['opened'], design.radius, design, 'opened')
    return [
        ('open', done(obs, 'open')),
        ('tree', [f'tree.{k}: predicted true, observed {obs.get("tree."+k)}' for k in ('pad', 'pocket')
                  if obs.get('tree.'+k) != 'true']),
        # Before any update the measured solid is what the file stored. Flags may differ here.
        ('stored_solid', [f for f in stored if 'up_to_date' not in f]),
        ('first_update', done(obs, 'first_update')+solid_findings(updated, design.radius, design, 'updated')),
        ('driving_radius', driving),
        ('edit', edit),
        ('edit_update', done(obs, 'edit_update')+solid_findings(states['edited'], design.edit, design, 'edited')
         + radius_findings(states, checks, 'edited')),
        ('save', done(obs, 'save')),
        ('reopen', done(obs, 'reopen')+solid_findings(states['reopened'], design.edit, design, 'reopened')
         + radius_findings(states, checks, 'reopened')),
        ('reopen_update', done(obs, 'reopen_update')
         + solid_findings(states['reopened_updated'], design.edit, design, 'reopened_updated')
         + radius_findings(states, checks, 'reopened_updated')),
        ('resave', done(obs, 'resave')+([] if obs.get('result') == 'complete' else ['result: not complete'])),
    ]


def restart_steps(obs, design, states, checks):
    return [
        ('fresh_open', done(obs, 'fresh_open')+solid_findings(states['fresh'], design.edit, design, 'fresh')
         + radius_findings(states, checks, 'fresh')),
        ('fresh_update', done(obs, 'fresh_update')
         + solid_findings(states['fresh_updated'], design.edit, design, 'fresh_updated')
         + radius_findings(states, checks, 'fresh_updated')),
        ('fresh_save', done(obs, 'fresh_save')+([] if obs.get('result') == 'complete' else ['result: not complete'])),
    ]


def judge(obs):
    """Walk the steps of the protocol in order. The first step with a finding is the result."""
    design = read_design(obs)
    phase = obs['phase']
    names = FIRST if phase == 'first' else SECOND
    states = {name: state(obs, name, design) for name in names}
    checks = radius_checks(states, design, number(obs.get('dimension_scale')), restart=phase == 'restart')
    steps = (first_steps if phase == 'first' else restart_steps)(obs, design, states, checks)
    marks = [key[5:] for key in obs if key.startswith('mark.')]
    failed = next((name for name, findings in steps if findings), None)
    return dict(
        schema=SCHEMA, phase=phase, result=obs.get('result', 'no_result_line'),
        stage=obs.get('stage'), reason=obs.get('reason'),
        error_number=obs.get('error_number'), error_text=obs.get('error_text'),
        last_mark=marks[-1] if marks else None,
        host=obs.get('host'), catia={k: obs.get('catia.'+k) for k in ('version', 'release', 'service_pack')},
        volume_source=obs.get('volume_source'), dimension_scale=number(obs.get('dimension_scale')),
        file_bytes=number(obs.get('file.bytes')),
        tree={k: obs.get('tree.'+k) for k in ('shapes', 'sketches', 'pad', 'pocket')} if phase == 'first' else None,
        steps=[dict(step=name, passed=not findings, findings=findings) for name, findings in steps],
        first_failed_step=failed, passed=failed is None,
        measured={name: pocket(seen, design) for name, seen in states.items() if seen},
        states=states, radius_checks=checks)


def known():
    """Digests of the generated files that this repository names."""
    out = {}
    for path in sorted(NATIVE.glob('*.sha256'))+[NATIVE/'SHA256SUMS']:
        for line in path.read_text(encoding='ascii').splitlines():
            digest, _, name = line.partition('  ')
            if re.fullmatch(r'[0-9a-f]{64}', digest) and name.endswith('.CATPart'):
                out[digest] = name
    return out


def check(folder):
    """Read a folder that the macro filled. Report no path and no file name of the tester."""
    folder = Path(folder)
    need(folder.is_dir(), 'not_a_folder')
    files = sorted(p for p in folder.iterdir() if p.is_file())
    need(all(p.stat().st_size <= LIMIT for p in files), 'file_too_large')
    originals = [p for p in files if p.suffix.lower() == '.catpart' and not p.name.lower().startswith('accept_')]
    need(len(originals) == 1 and (folder/REPORT).is_file(), 'not_an_acceptance_folder')
    raw = originals[0].read_bytes()
    digest = sha256(raw).hexdigest()
    first = judge(parse_report((folder/REPORT).read_text(encoding='ascii', errors='replace')))
    need(first['phase'] == 'first', 'wrong_phase')
    restart = None
    if (folder/RESTART).is_file():
        restart = judge(parse_report((folder/RESTART).read_text(encoding='ascii', errors='replace')))
        need(restart['phase'] == 'restart', 'wrong_phase')
    saved = {}
    for name in (EDITED, REOPENED, FRESH):
        path = folder/name
        if path.is_file():
            data = path.read_bytes()
            saved[name] = dict(bytes=len(data), sha256=sha256(data).hexdigest(),
                               catia_container=data[:7] == b'V5_CFV2')
    native = bool(saved) and all(item['catia_container'] for item in saved.values())
    return dict(
        schema=SCHEMA, candidate=known().get(digest, 'unknown'), candidate_sha256=digest,
        candidate_bytes=len(raw), reported_bytes=first['file_bytes'],
        saved=saved,
        # A stand-in saves small text files. Only a CATIA container counts as a CATIA run.
        saved_by_catia=native,
        in_session=first, fresh_session=restart,
        native_edit_in_session=bool(native and first['passed']),
        native_edit_after_restart=(bool(native and first['passed'] and restart['passed'])
                                   if restart is not None else None))


def summary():
    """Reproducible facts about the shipped macros."""
    design = Design()
    hosts = {}
    for host, name in HOSTS.items():
        raw = emit(design, host)
        hosts[host] = dict(file=name, bytes=len(raw), lines=raw.count(b'\r\n'), sha256=sha256(raw).hexdigest())
    v0, z0 = design.solid(design.radius)
    v1, z1 = design.solid(design.edit)
    blank = {'schema': SCHEMA, 'phase': 'first', 'design': ' '.join(lit(v) for v in (140, 80, 16, 15, 10, 18))}
    return dict(schema=SCHEMA, hypothesis='H-106', status='open', catia_tested=False, hosts=hosts,
                files=dict(first_run=[REPORT, EDITED, REOPENED], second_run=[RESTART, FRESH]),
                snapshots=dict(first_run=list(FIRST), second_run=list(SECOND)),
                observations_per_snapshot=len(observations())+2,
                steps=dict(first_run=[name for name, _ in first_steps(blank, design, dict.fromkeys(FIRST), {})],
                           second_run=[name for name, _ in restart_steps(blank, design, dict.fromkeys(SECOND), {})]),
                predictions=dict(original=dict(volume_mm3=round(v0, 2), cog_z_mm=round(z0, 4)),
                                 edited=dict(volume_mm3=round(v1, 2), cog_z_mm=round(z1, 4))),
                candidates=sorted(set(known().values())))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    e = sub.add_parser('emit', help='write the macro to a new file')
    e.add_argument('output', type=Path)
    e.add_argument('--host', choices=sorted(HOSTS), default='catia',
                   help='catia runs inside CATIA, wsh runs with cscript against a running CATIA')
    c = sub.add_parser('check', help='read a folder that the macro filled')
    c.add_argument('folder', type=Path)
    sub.add_parser('summary', help='print the measurements kept in state/h106.json')
    args = cli.parse_args(argv)
    try:
        if args.command == 'emit':
            raw = emit(Design(), args.host)
            write_new(args.output, raw)
            print(json.dumps(dict(host=args.host, bytes=len(raw), lines=raw.count(b'\r\n'),
                                  sha256=sha256(raw).hexdigest(), catia_tested=False), indent=2))
        elif args.command == 'summary':
            print(json.dumps(summary(), indent=2, allow_nan=False))
        else:
            print(json.dumps(check(args.folder), indent=2, allow_nan=False))
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read or create the file')
    return 0


if __name__ == '__main__':
    sys.exit(main())
