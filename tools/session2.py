"""H-145: one macro for the second native session.

Four stages in one run and a second run after a restart:

  1. Harvest: the 28 native specimens of H-130, each in five states.
  2. Matched edits: for each of the 32 pairs of H-144 CATIA makes the edit on
     the original, and CATIA opens the part the offline editor made.
  3. Ablation: the nine parts of H-129, with a saved copy of every state.
  4. After a restart: every final save of stages 2 and 3 is opened and measured.

Every case is its own error scope. A case that fails or crashes costs that
case. The macro is generated from the tables of H-129, H-130 and H-144, so
that the three cannot drift apart.

This module writes the macro, builds the archive for the tester and reads a
returned folder. It never starts CATIA.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import zipfile

from tools import ablate129, harvest130, ladder121, twin96
from tools.twin96 import Design, Refused, near, need, number, write_new

SCHEMA = 'catre.session2/1'
REPORT = 'session2_report.txt'
HOSTS = {'catia': 'K_session2.CATScript', 'wsh': 'K_session2.vbs'}
KIT = (*HOSTS.values(), 'README.txt')
ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT/'examples/session2'
BUNDLE = 'catre_session2.zip'
PAIRS = json.loads((ROOT/'state/h144.json').read_text(encoding='ascii'))['cases']
LIMIT = 16*1024*1024
# Constraint types of the automation interface: a radius or diameter, and a distance.
KINDS = {'sketch_radius': 14, 'axis_distance': 1}
VOLUME_TOL, CENTRE_TOL, LENGTH_TOL = .1, .001, .001
FROM_LADDER = ('Exists', 'Text', 'Done', 'Sessions', 'Size', 'Has', 'SolidVolume', 'SpaVolume', 'AnalyzeVolume',
               'Snapshot', 'Measure', 'CircleOf', 'CircleRadius', 'Note', 'Num', 'Flag', 'Clean', 'Halt')
FROM_TWIN = ('BuildPlate', 'RadiusConstraint')
# States of each kind of case, in the order in which the macro reaches them. True: a copy is saved.
STATES = {
    'harvest': (('built', True), ('pending', True), ('updated', True), ('reopened', True), ('off', True)),
    'native': (('opened', True), ('updated', False), ('pending', True), ('edited', True), ('final', True)),
    'offline': (('opened', False), ('updated', True), ('final', True)),
    'ablate': (('opened', True), ('updated', True), ('off', True), ('rebuilt', True), ('edited', True),
               ('final', True)),
    'fresh': (('fresh', False),),
}


@dataclass(frozen=True)
class Case:
    key: str
    kind: str
    source: str = ''
    file: str = ''
    bytes: int = 0


def cases():
    """Every case of the first run and of the second, in the order of the macro."""
    first = [Case('h_'+s.key, 'harvest', s.key) for s in harvest130.SPECIMENS]
    for name, pair in PAIRS.items():
        low = name.lower()
        first.append(Case('n_'+low, 'native', name, pair['original']['file'], pair['original']['bytes']))
        first.append(Case('o_'+low, 'offline', name, pair['edited']['file'], pair['edited']['bytes']))
    first += [Case('a_'+r.key, 'ablate', r.key, r.file, r.bytes) for r in ablate129.RUNGS]
    second = [Case('f_'+c.key, 'fresh', c.key, saved(c.key, 'final')) for c in first
              if c.kind in ('native', 'offline', 'ablate')]
    return first, second


def saved(key, state):
    return f's2_{key}__{state}.CATPart'


def edit_lines(pair):
    """The statements that make the edit of one pair in CATIA, from its access record."""
    access = pair['access']
    feature = f'doc.Part.MainBody.Shapes.Item("{access["feature"]}")'
    old, new = float(access['from_mm']), float(access['to_mm'])
    if access['kind'] == 'feature_length':
        need(re.fullmatch(r'[A-Za-z]+(\.Dimension)?', access['member']), 'member_name')
        return [f'Set target = {feature}.{access["member"]}',
                f'If Abs(target.Value - {old!r}) > 0.001 Then Halt "unexpected_value"',
                f'target.Value = {new!r}']
    kind = KINDS.get(access['kind'])
    need(kind is not None, 'unknown_access')
    return [f'SetConstraint id, {feature}.Sketch, {kind}, {old!r}, {new!r}']


def read_lines(pair):
    """The statements that read the dimension of one pair back."""
    access = pair['access']
    first = f'Set shape = doc.Part.MainBody.Shapes.Item("{access["feature"]}")'
    if access['kind'] == 'feature_length':
        return [first, f'value = Num(shape.{access["member"]}.Value)']
    return [first, f'value = Listed(shape.Sketch, {KINDS[access["kind"]]})']


def member_of(pair):
    """The member the stand-in has to offer for a pair."""
    access = pair['access']
    return access['member'] if access['kind'] == 'feature_length' else \
        'Sketch'+str(KINDS[access['kind']])


def body_lines():
    """The procedures of the four kinds of case and what they share."""
    return [
        "' One case. An error inside ends this case and not the run.",
        'Sub Run(id, kind, file, bytes)',
        '    Dim failure, detail, path',
        '    If Blocked Then Exit Sub',
        '    If Done(id & ".begin=") Then',
        '        If Not Done(id & ".end=") Then Note id & ".end", "crashed"',
        '        Exit Sub',
        '    End If',
        '    path = ""',
        '    If file <> "" Then',
        '        path = Fso.BuildPath(Folder, file)',
        '        If Not Fso.FileExists(path) Then',
        '            If Not Done(id & ".skip=") Then Note id & ".skip", "no_input"',
        '            Exit Sub',
        '        End If',
        '    End If',
        '    Reason = ""',
        '    Stage = "start"',
        '    CurrentId = id',
        '    Set Current = Nothing',
        '    Set Feature = Nothing',
        '    Note id & ".begin", "1"',
        '    On Error Resume Next',
        '    Select Case kind',
        '        Case "harvest"',
        '            HarvestBody id',
        '        Case "native"',
        '            NativeBody id, path, bytes',
        '        Case "offline"',
        '            OfflineBody id, path, bytes',
        '        Case "ablate"',
        '            AblateBody id, path, bytes',
        '        Case "fresh"',
        '            FreshBody id, path',
        '    End Select',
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
        "' After a failure the open part is saved under its own name and closed,",
        "' so that the next case starts in an empty session.",
        'Sub Park(id)',
        '    On Error Resume Next',
        '    If Not Current Is Nothing Then',
        '        Current.SaveAs Fso.BuildPath(Folder, "s2_" & id & "__stopped.CATPart")',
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
        "' What CATIA shows of a part: the shapes of the main body, the solid and,",
        "' if full, every parameter and every constraint of the sketches of the body.",
        'Sub Observe(label, doc, full)',
        '    Dim part, i, j, shape, value, items, sketch, constraint',
        '    On Error Resume Next',
        '    Err.Clear',
        '    Set part = doc.Part',
        '    Note label & ".shapes", Size(part, True)',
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
        '    If full Then',
        '        Set items = part.Parameters',
        '        value = "unreadable"',
        '        value = Num(items.Count)',
        '        Note label & ".parameters", value',
        '        For i = 1 To items.Count',
        '            value = "unreadable"',
        '            value = Clean(items.Item(i).Name)',
        '            Note label & ".p" & i & ".name", value',
        '            value = "unreadable"',
        '            value = Clean(items.Item(i).ValueAsString())',
        '            Note label & ".p" & i & ".value", value',
        '            Err.Clear',
        '        Next',
        '        For i = 1 To part.MainBody.Sketches.Count',
        '            Set sketch = part.MainBody.Sketches.Item(i)',
        '            value = "unreadable"',
        '            value = Clean(sketch.Name)',
        '            Note label & ".k" & i & ".name", value',
        '            value = "unreadable"',
        '            value = Num(sketch.Constraints.Count)',
        '            Note label & ".k" & i & ".constraints", value',
        '            For j = 1 To sketch.Constraints.Count',
        '                Set constraint = sketch.Constraints.Item(j)',
        '                value = "unreadable"',
        '                value = Num(constraint.Type)',
        '                Note label & ".k" & i & ".c" & j & ".type", value',
        '                value = "unreadable"',
        '                value = Num(constraint.Mode)',
        '                Note label & ".k" & i & ".c" & j & ".mode", value',
        '                value = "none"',
        '                value = Num(constraint.Dimension.Value)',
        '                Note label & ".k" & i & ".c" & j & ".value", value',
        '                Err.Clear',
        '            Next',
        '            Err.Clear',
        '        Next',
        '    End If',
        '    Measure label, doc',
        '    Err.Clear',
        'End Sub',
        '',
        "' Observe a state and save a copy of it.",
        'Sub Keep(id, state, doc, full)',
        '    Observe id & "." & state, doc, full',
        '    doc.SaveAs Fso.BuildPath(Folder, "s2_" & id & "__" & state & ".CATPart")',
        '    Note id & "." & state & ".saved", "done"',
        'End Sub',
        '',
        "' Open a part of the archive. A part with another byte size is not opened.",
        'Function OpenInput(id, path, bytes)',
        '    Stage = "open"',
        '    If Fso.GetFile(path).Size <> bytes Then Halt "input_size"',
        '    Note id & ".mark.open", "begin"',
        '    Set OpenInput = CATIA.Documents.Open(path)',
        '    Set Current = OpenInput',
        '    Note id & ".open", "done"',
        'End Function',
        '',
        "' Close the part and open the copy that was saved last under this state.",
        'Function Reopen(id, state, doc)',
        '    Stage = "reopen"',
        '    doc.Close',
        '    Set Current = Nothing',
        '    Note id & ".mark.reopen", "begin"',
        '    Set Reopen = CATIA.Documents.Open(Fso.BuildPath(Folder, "s2_" & id & "__" & state & ".CATPart"))',
        '    Set Current = Reopen',
        '    Note id & ".reopen", "done"',
        'End Function',
        '',
        "' Stage 1. Build a part natively and save it built, pending, updated, reopened and switched off.",
        'Sub HarvestBody(id)',
        '    Dim doc, name',
        '    Stage = "new"',
        '    Set doc = CATIA.Documents.Add("Part")',
        '    Set Current = doc',
        '    Stage = "make"',
        '    Note id & ".mark.make", "begin"',
        '    Make Mid(id, 3), doc',
        '    doc.Part.Update',
        '    Note id & ".make", "done"',
        '    Keep id, "built", doc, True',
        '    Stage = "edit"',
        '    Note id & ".mark.edit", "begin"',
        '    Edit Mid(id, 3), doc',
        '    Note id & ".edit", "done"',
        "    ' Saved before any Update: the pending state.",
        '    Keep id, "pending", doc, False',
        '    Stage = "update"',
        '    Note id & ".mark.update", "begin"',
        '    doc.Part.Update',
        '    Note id & ".update", "done"',
        '    Keep id, "updated", doc, False',
        '    If Feature Is Nothing Then Halt "no_feature"',
        '    name = Feature.Name',
        '    Set doc = Reopen(id, "updated", doc)',
        '    Keep id, "reopened", doc, True',
        '    Stage = "off"',
        '    Note id & ".mark.off", "begin"',
        '    doc.Part.Inactivate doc.Part.MainBody.Shapes.Item(name)',
        '    doc.Part.Update',
        '    Note id & ".off", "done"',
        '    Keep id, "off", doc, False',
        '    Stage = "close"',
        '    doc.Close',
        '    Set Current = Nothing',
        'End Sub',
        '',
        "' Stage 2, first half. CATIA makes the edit on the original.",
        'Sub NativeBody(id, path, bytes)',
        '    Dim doc',
        '    Set doc = OpenInput(id, path, bytes)',
        '    Keep id, "opened", doc, True',
        '    Readback id & ".opened", Mid(id, 3), doc',
        '    Stage = "update"',
        '    Note id & ".mark.update", "begin"',
        '    doc.Part.Update',
        '    Note id & ".update", "done"',
        '    Observe id & ".updated", doc, False',
        '    Readback id & ".updated", Mid(id, 3), doc',
        '    Stage = "edit"',
        '    Note id & ".mark.edit", "begin"',
        '    EditPair id, doc',
        '    Note id & ".edit", "done"',
        '    Keep id, "pending", doc, False',
        '    Readback id & ".pending", Mid(id, 3), doc',
        '    Stage = "edit_update"',
        '    Note id & ".mark.edit_update", "begin"',
        '    doc.Part.Update',
        '    Note id & ".edit_update", "done"',
        '    Keep id, "edited", doc, False',
        '    Readback id & ".edited", Mid(id, 3), doc',
        '    Set doc = Reopen(id, "edited", doc)',
        '    Keep id, "final", doc, True',
        '    Readback id & ".final", Mid(id, 3), doc',
        '    Stage = "close"',
        '    doc.Close',
        '    Set Current = Nothing',
        'End Sub',
        '',
        "' Stage 2, second half. CATIA opens the part that the offline editor made.",
        'Sub OfflineBody(id, path, bytes)',
        '    Dim doc',
        '    Set doc = OpenInput(id, path, bytes)',
        '    Observe id & ".opened", doc, True',
        '    Readback id & ".opened", Mid(id, 3), doc',
        '    Stage = "update"',
        '    Note id & ".mark.update", "begin"',
        '    doc.Part.Update',
        '    Note id & ".update", "done"',
        '    Keep id, "updated", doc, False',
        '    Readback id & ".updated", Mid(id, 3), doc',
        '    Set doc = Reopen(id, "updated", doc)',
        '    Keep id, "final", doc, True',
        '    Readback id & ".final", Mid(id, 3), doc',
        '    Stage = "close"',
        '    doc.Close',
        '    Set Current = Nothing',
        'End Sub',
        '',
        "' Stage 3. A copy of the plate whose streams disagree. Six states, each saved.",
        'Sub AblateBody(id, path, bytes)',
        '    Dim doc, part, pad, pocket, constraint, scale',
        '    Set doc = OpenInput(id, path, bytes)',
        '    Stage = "tree"',
        '    Set part = doc.Part',
        '    If Not Has(part, "Pad_Block") Then Halt "feature_missing"',
        '    If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"',
        '    Set pad = part.MainBody.Shapes.Item("Pad_Block")',
        '    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")',
        '    Snapshot id & ".opened", doc',
        '    Store id, "opened", doc',
        '    Stage = "update"',
        '    Note id & ".mark.update", "begin"',
        '    part.Update',
        '    Note id & ".update", "done"',
        '    Snapshot id & ".updated", doc',
        '    Store id, "updated", doc',
        "    ' Pad on, pocket off. For a part without a body this builds the pad alone.",
        '    Stage = "off"',
        '    Note id & ".mark.off", "begin"',
        '    If part.IsInactive(pad) Then part.Activate pad',
        '    If Not part.IsInactive(pocket) Then part.Inactivate pocket',
        '    part.Update',
        '    Note id & ".off", "done"',
        '    Snapshot id & ".off", doc',
        '    Store id, "off", doc',
        "    ' Pocket on again. That forces CATIA to rebuild it.",
        '    Stage = "rebuild"',
        '    Note id & ".mark.rebuild", "begin"',
        '    part.Activate pocket',
        '    part.Update',
        '    Note id & ".rebuild", "done"',
        '    Snapshot id & ".rebuilt", doc',
        '    Store id, "rebuilt", doc',
        "    ' A radius that no part stores.",
        '    Stage = "edit"',
        '    Note id & ".mark.edit", "begin"',
        '    Set constraint = pocket.Sketch.Constraints.Item(1)',
        '    scale = 1',
        '    If Abs(constraint.Dimension.Value - 2 * CircleRadius(pocket.Sketch)) < 0.001 Then scale = 2',
        f'    constraint.Dimension.Value = {ablate129.EDIT}.0 * scale',
        '    part.Update',
        '    Note id & ".edit", "done"',
        '    Snapshot id & ".edited", doc',
        '    Store id, "edited", doc',
        '    Set doc = Reopen(id, "edited", doc)',
        '    Snapshot id & ".final", doc',
        '    Store id, "final", doc',
        '    Stage = "close"',
        '    doc.Close',
        '    Set Current = Nothing',
        'End Sub',
        '',
        'Sub Store(id, state, doc)',
        '    doc.SaveAs Fso.BuildPath(Folder, "s2_" & id & "__" & state & ".CATPart")',
        '    Note id & "." & state & ".saved", "done"',
        'End Sub',
        '',
        "' Stage 4. After a restart: open a final save, look and close it unchanged.",
        'Sub FreshBody(id, path)',
        '    Dim doc',
        '    Stage = "open"',
        '    Note id & ".mark.open", "begin"',
        '    Set doc = CATIA.Documents.Open(path)',
        '    Set Current = doc',
        '    Note id & ".open", "done"',
        '    Observe id & ".fresh", doc, True',
        '    If Left(id, 4) = "f_n_" Or Left(id, 4) = "f_o_" Then Readback id & ".fresh", Mid(id, 5), doc',
        '    Stage = "close"',
        '    doc.Close',
        '    Set Current = Nothing',
        'End Sub',
        '',
        "' Set the constraint of a sketch that has this type and this value. A radius",
        "' may be stored as a diameter. Without a match by type any constraint with",
        "' the value is taken and the report says which type it had. The report also",
        "' says how many constraints matched: with more than one the first is taken.",
        'Sub SetConstraint(id, sketch, kind, old, fresh)',
        '    Dim i, pass, constraint, value, factor, hits, chosen, scale',
        '    For pass = 1 To 2',
        '        hits = 0',
        '        For i = 1 To sketch.Constraints.Count',
        '            Set constraint = sketch.Constraints.Item(i)',
        '            value = Empty',
        '            On Error Resume Next',
        '            value = constraint.Dimension.Value',
        '            Err.Clear',
        '            On Error GoTo 0',
        '            If Not IsEmpty(value) And (pass = 2 Or constraint.Type = kind) Then',
        '                factor = 0',
        '                If Abs(value - old) < 0.001 Then factor = 1',
        '                If factor = 0 And kind = 14 And Abs(value - 2 * old) < 0.001 Then factor = 2',
        '                If factor > 0 Then',
        '                    hits = hits + 1',
        '                    If hits = 1 Then',
        '                        chosen = i',
        '                        scale = factor',
        '                    End If',
        '                End If',
        '            End If',
        '        Next',
        '        If hits > 0 Then',
        '            Set constraint = sketch.Constraints.Item(chosen)',
        '            Note id & ".constraint_index", Num(chosen)',
        '            Note id & ".constraint_type", Num(constraint.Type)',
        '            Note id & ".constraint_factor", Num(scale)',
        '            Note id & ".constraint_candidates", Num(hits)',
        '            constraint.Dimension.Value = fresh * scale',
        '            Exit Sub',
        '        End If',
        '    Next',
        '    Halt "constraint_not_found"',
        'End Sub',
        '',
        "' The values of all constraints of one type in a sketch, in their order.",
        'Function Listed(sketch, kind)',
        '    Dim i, constraint, value',
        '    Listed = ""',
        '    For i = 1 To sketch.Constraints.Count',
        '        Set constraint = sketch.Constraints.Item(i)',
        '        If constraint.Type = kind Then',
        '            value = Empty',
        '            On Error Resume Next',
        '            value = constraint.Dimension.Value',
        '            Err.Clear',
        '            On Error GoTo 0',
        '            If Not IsEmpty(value) Then Listed = Listed & " " & Num(value)',
        '        End If',
        '    Next',
        '    Listed = Trim(Listed)',
        '    If Listed = "" Then Listed = "none"',
        'End Function',
    ]


def script_lines(host):
    need(host in HOSTS, 'unknown_host')
    ladder = ladder121.procedures(ladder121.script_lines(Design(), 'catia'))
    twin = ladder121.procedures(twin96.script_lines(Design(), 'catia'))
    harvest = ladder121.procedures(harvest130.script_lines('catia'))
    first, second = cases()
    head = ['Language="VBSCRIPT"',
            f"' catre second native session, schema {SCHEMA}, host {host}.",
            "' Written by tools/session2.py. Read docs/SESSION-2.md before you run it.",
            "'",
            "' Run it in an empty CATIA V5 session with the unpacked archive as its folder.",
            f"'   1. It builds {len(harvest130.SPECIMENS)} small parts natively and saves each in five states.",
            f"'   2. For {len(PAIRS)} pairs it changes one dimension of a part, and opens the same",
            "'      part as an offline editor changed it.",
            f"'   3. It opens {len(ablate129.RUNGS)} copies of one plate whose data disagree on purpose.",
            "' Then it asks you to restart CATIA and to run it again. The second run opens",
            "' what the first run saved, measures and closes it.",
            "' A part that fails does not end the run. Every step is written to",
            f"' {REPORT} before it starts. If CATIA crashes, start it again and",
            "' run the macro again: it skips the part that crashed.",
            "' It writes only into that folder. It changes no setting, deletes nothing and",
            "' overwrites nothing. The saved parts contain the folder path. Use a neutral",
            "' folder.",
            '',
            'Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session',
            'Dim Direction, CurrentId, Pad, Pocket, Hole, Extra, Tool, ToolPad, Param, Feature',
            '']
    host_part = [line.replace('Folder that holds the ladder parts and nothing else',
                              'Folder with the unpacked archive').replace('catre-ladder', 'catre-session2')
                 .replace('catre ladder', 'catre session 2') for line in ladder121.host_lines(host)]

    def run(case):
        return f'    Run "{case.key}", "{case.kind}", "{case.file}", {case.bytes}'

    main = ['Sub CATMain()',
            '    Stage = "start"',
            '    Reason = ""',
            '    Finished = False',
            '    Blocked = False',
            '    VolumeSource = ""',
            '    Direction = -1',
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
            '    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Or Strangers() <> 0 Then',
            '        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If CATIA.Documents.Count <> 0 Then',
            '        Tell "Close all CATIA documents first, also the empty product that CATIA opens at start. "'
            ' & "Nothing was done."',
            '        Exit Sub',
            '    End If',
            f'    ReportPath = Fso.BuildPath(Folder, "{REPORT}")',
            '    If Done("result=complete") Then',
            '        Tell "This folder holds a complete session. Nothing was done."',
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
            '    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)',
            '    If Not Done("first=complete") Then',
            '        Note "s" & Session & ".run", "first"',
            '        FirstRun',
            '    Else',
            '        Note "s" & Session & ".run", "second"',
            '        SecondRun',
            '    End If',
            'End Sub',
            '',
            "' Stages 1 to 3.",
            'Sub FirstRun()',
            '    Probe']
    main += [run(c) for c in first]
    main += ['    Note "s" & Session & ".volume_source", VolumeSource',
             '    If Blocked Then',
             '        Note "s" & Session & ".result", "blocked"',
             '        Tell "A part could not be closed. Close it without saving, then run the macro again."',
             '    Else',
             '        Note "first", "complete"',
             '        Tell "First run done. Close CATIA, start it again with no document open, "'
             ' & "and run this macro again with the same folder."',
             '    End If',
             'End Sub',
             '',
             "' Stage 4, in a session that was started after the first run.",
             'Sub SecondRun()']
    main += [run(c) for c in second]
    main += ['    Note "s" & Session & ".volume_source", VolumeSource',
             '    If Blocked Then',
             '        Note "s" & Session & ".result", "blocked"',
             '        Tell "A part could not be closed. Close it without saving, then run the macro again."',
             '    Else',
             '        Note "result", "complete"',
             '        Tell "Done. Zip the folder and send it."',
             '    End If',
             'End Sub',
             '',
             "' Files in the folder that belong neither to the archive nor to this macro.",
             'Function Strangers()',
             '    Dim file, name, known',
             '    Strangers = 0',
             '    For Each file In Fso.GetFolder(Folder).Files',
             '        name = LCase(file.Name)',
             '        known = False',
             f'        If name = "{REPORT}" Or name = "readme.txt" Then known = True',
             f'        If name = "{HOSTS["catia"].lower()}" Or name = "{HOSTS["wsh"].lower()}" Then known = True',
             '        If Right(name, 8) = ".catpart" Then',
             '            If Left(name, 3) = "s2_" Or name = "k5_13.catpart" Then known = True',
             '            If Left(name, 1) = "e" And Mid(name, 4, 1) = "_" Then known = True',
             '            If Left(name, 1) = "a" And Mid(name, 3, 1) = "_" Then known = True',
             '        End If',
             '        If Not known Then Strangers = Strangers + 1',
             '    Next',
             'End Function',
             '']
    main += harvest['Probe']+['']
    main += body_lines()+['',
                          "' The edit of one pair, as its record in state/h144.json describes it.",
                          'Sub EditPair(id, doc)',
                          '    Dim target',
                          '    Select Case id']
    for name, pair in PAIRS.items():
        main.append(f'        Case "n_{name.lower()}"')
        main += ['            '+line for line in edit_lines(pair)]
    main += ['        Case Else',
             '            Halt "unknown_pair"',
             '    End Select',
             'End Sub',
             '',
             "' The dimension of a pair as CATIA holds it now, read the way the edit reaches it.",
             "' The solid cannot show every edit: a thread depth changes no mass.",
             'Sub Readback(label, pair, doc)',
             '    Dim shape, value',
             '    On Error Resume Next',
             '    Err.Clear',
             '    value = "unreadable"',
             '    Select Case pair']
    for name, pair in PAIRS.items():
        main += [f'        Case "{name.lower()}"']+['            '+line for line in read_lines(pair)]
    main += ['    End Select',
             '    Note label & ".dim", value',
             '    Err.Clear',
             'End Sub',
             '']
    for name in ('Make', 'Edit', 'Slab', 'Base', 'Plate', 'NewHole', 'Ring', 'SecondBody', 'Constrained'):
        main += harvest[name]+['']
    for name in FROM_TWIN:
        main += twin[name]+['']
    for name in FROM_LADDER:
        main += ladder[name]+['']
    tail = ['CATMain'] if host == 'wsh' else []
    return head+host_part+['']+main[:-1]+([''] if tail else [])+tail


def emit(host='catia'):
    """The macro as bytes. ASCII with CRLF, as CATIA and cscript read it."""
    return ('\r\n'.join(script_lines(host))+'\r\n').encode('ascii')


def parse_report(text):
    need(len(text) <= LIMIT, 'report_too_large')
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
    """Volume in mm3 and signed centroid in mm of one state, each None if it was not measured."""
    value = number(obs.get(prefix+'.volume'))
    if value is not None and value < 1:
        value *= 1e9
    centre = None
    parts = obs.get(prefix+'.cog', '').split()
    if len(parts) == 3 and all(number(p) is not None for p in parts):
        centre = [number(p) for p in parts]
    return value, centre


def listed(obs, prefix):
    """The parameters that CATIA listed in one state, as name and value."""
    out, i = [], 1
    while f'{prefix}.p{i}.name' in obs:
        out.append([obs[f'{prefix}.p{i}.name'], obs.get(f'{prefix}.p{i}.value')])
        i += 1
    return out


def common(obs, case):
    k = case.key
    marks = [key.split('.mark.')[1] for key in obs if key.startswith(k+'.mark.')]
    states = {}
    for name, keeps in STATES[case.kind]:
        if not any(key.startswith(f'{k}.{name}.') for key in obs):
            states[name] = None
            continue
        volume, centre = solid(obs, f'{k}.{name}')
        states[name] = dict(volume_mm3=volume, centroid_mm=centre, shapes=number(obs.get(f'{k}.{name}.shapes')),
                            dimension=lengths(obs.get(f'{k}.{name}.dim')),
                            saved=obs.get(f'{k}.{name}.saved') == 'done' if keeps else None)
    return dict(case=k, kind=case.kind, run=k+'.begin' in obs,
                end=obs.get(k+'.end', 'skipped' if k+'.skip' in obs else 'not_run'),
                stage=obs.get(k+'.stage'), reason=obs.get(k+'.reason'), error_text=obs.get(k+'.error_text'),
                last_mark=marks[-1] if marks else None, states=states)


def lengths(text):
    """The numbers of a dimension line, or None if the macro could not read the dimension."""
    parts = (text or '').split()
    if not parts or any(number(p) is None for p in parts):
        return None
    return [number(p) for p in parts]


def apart(a, b):
    """Whether two predicted solids differ by volume, and whether by signed centroid."""
    return (abs(a['volume_mm3']-b['volume_mm3']) > VOLUME_TOL,
            any(abs(x-y) > CENTRE_TOL for x, y in zip(a['centroid_mm'], b['centroid_mm'])))


def expected_lengths(pair, target, base):
    """What the dimension line should hold while the dimension reads from_mm (target 0) or to_mm (1).

    For a member that is one number. For a sketch it is the list of constraints of that type. With the
    list read from the opened original as base, the edited list is that list with one value replaced.
    Without it only the presence of the value can be checked: None.
    """
    access = pair['access']
    old, new = float(access['from_mm']), float(access['to_mm'])
    if access['kind'] == 'feature_length':
        return [new if target else old]
    if base is None:
        return None
    for factor in (1, 2) if access['kind'] == 'sketch_radius' else (1,):
        hits = [i for i, v in enumerate(base) if abs(v-old*factor) <= LENGTH_TOL]
        if hits:
            out = list(base)
            if target:
                out[hits[0]] = new*factor
            return sorted(out)
    return None


def weigh(state, want, other, pair, target, base, label, findings, gaps):
    """Judge one state of a pair.

    A finding is an observation that disagrees with the prediction. A gap is a prediction that nothing
    observed could have told from its alternative: the same case with the other solid or the other value
    would have read the same. A state with a gap is unverified, not passed.
    """
    if state is None:
        findings.append(f'{label}: not reached')
        return
    by_volume, by_centre = apart(want, other)
    told, before = False, len(findings)
    volume, centre = state['volume_mm3'], state['centroid_mm']
    if volume is None:
        gaps.append(f'{label}.volume_mm3: not measured')
    elif abs(volume-want['volume_mm3']) > VOLUME_TOL:
        findings.append(f'{label}.volume_mm3: predicted {want["volume_mm3"]:.2f}, observed {volume:.2f}')
    else:
        told = by_volume
    if centre is not None:
        if any(abs(a-b) > CENTRE_TOL for a, b in zip(centre, want['centroid_mm'])):
            findings.append(f'{label}.centroid_mm: predicted {want["centroid_mm"]}, observed '
                            f'{[round(c, 4) for c in centre]}')
        elif volume is not None:
            told = told or by_centre
    if (by_volume or by_centre) and not told and volume is not None and len(findings) == before:
        gaps.append(f'{label}.centroid_mm: not measured, and the volume is the same before and after this edit')
    read = state['dimension']
    access = pair['access']
    values = (float(access['from_mm']), float(access['to_mm']))
    if read is None:
        if not (by_volume or by_centre):
            gaps.append(f'{label}.dimension: not read, and the solid does not show this edit')
        return
    wanted = expected_lengths(pair, target, base)
    if wanted is not None:
        if len(read) != len(wanted) or any(abs(a-b) > LENGTH_TOL for a, b in zip(sorted(read), wanted)):
            findings.append(f'{label}.dimension: predicted {wanted}, observed {sorted(read)}')
        return
    factors = (1, 2) if access['kind'] == 'sketch_radius' else (1,)
    if not any(abs(v-values[target]*f) <= LENGTH_TOL for v in read for f in factors):
        findings.append(f'{label}.dimension: {values[target]} not among {sorted(read)}')
    elif not (by_volume or by_centre):
        gaps.append(f'{label}.dimension: no list of the original to compare with')


def verdict(end, findings, gaps):
    """True: complete and every prediction was told from its alternative. None: complete, nothing
    disagrees, something could not be told. False: stopped, or an observation disagrees."""
    if end != 'complete' or findings:
        return False
    return None if gaps else True


def read_pair(obs, name, by_key):
    """One matched pair: the edit CATIA made on the original against the part the editor made."""
    pair, low = PAIRS[name], name.lower()
    old, new = pair['original'], pair['edited']
    native, offline = common(obs, by_key['n_'+low]), common(obs, by_key['o_'+low])
    opened = native['states']['opened']
    base = opened and opened['dimension']
    made, made_gaps, taken, taken_gaps = [], [], [], []
    # Before Update the solid is still that of the original, with the new value in the dimension.
    for state, want, other, target in (('opened', old, new, 0), ('pending', old, new, 1),
                                       ('edited', new, old, 1), ('final', new, old, 1)):
        weigh(native['states'][state], want, other, pair, target, base, f'n_{low}.{state}', made, made_gaps)
    for state in ('opened', 'updated', 'final'):
        weigh(offline['states'][state], new, old, pair, 1, base, f'o_{low}.{state}', taken, taken_gaps)
    after, fresh_findings, fresh_gaps = {}, [], []
    for side in ('n_', 'o_'):
        seen = common(obs, by_key['f_'+side+low])
        findings, gaps = [], []
        if seen['run']:
            weigh(seen['states']['fresh'], new, old, pair, 1, base, f'f_{side}{low}.fresh', findings, gaps)
        after[side] = verdict(seen['end'], findings, gaps) if seen['run'] else None
        fresh_findings += findings
        fresh_gaps += gaps
    candidates = number(obs.get(f'n_{low}.constraint_candidates'))
    return dict(
        pair=name, family=pair['family'], dimension=pair['dimension'], from_mm=pair['from_mm'],
        to_mm=pair['to_mm'], access=pair['access']['kind'],
        told_by=[n for n, yes in zip(('volume', 'centroid'), apart(old, new)) if yes] or ['dimension'],
        constraint_type=obs.get(f'n_{low}.constraint_type'),
        constraint_candidates=None if candidates is None else int(candidates),
        native=dict(end=native['end'], stage=native['stage'], error_text=native['error_text'], findings=made,
                    unverified=made_gaps),
        offline=dict(end=offline['end'], stage=offline['stage'], error_text=offline['error_text'], findings=taken,
                     unverified=taken_gaps),
        catia_makes_the_edit=verdict(native['end'], made, made_gaps),
        catia_takes_the_edited_part=verdict(offline['end'], taken, taken_gaps),
        after_restart=after, fresh_findings=fresh_findings, fresh_unverified=fresh_gaps,
        parameters=listed(obs, f'n_{low}.final'))


def read_harvest(obs, case):
    spec = harvest130.BY_KEY[case.source]
    seen = common(obs, case)
    findings = []
    for state, want in (('built', spec.built), ('pending', spec.built), ('updated', spec.updated),
                        ('reopened', spec.updated)):
        got = seen['states'][state]
        if want is None or got is None:
            continue
        if got['volume_mm3'] is None or not near(got['volume_mm3'], want, .1):
            findings.append(f'{case.key}.{state}.volume_mm3: predicted {want:.2f}, observed {got["volume_mm3"]}')
    return dict(specimen=spec.key, family=spec.family, change=spec.change, end=seen['end'], stage=seen['stage'],
                error_text=seen['error_text'],
                states_saved=[n for n, s in seen['states'].items() if s and s['saved']],
                hole_reversed=obs.get(case.key+'.hole_reversed') == 'true', findings=findings,
                parameters=listed(obs, f'{case.key}.reopened'))


def read_ablation(obs):
    """Hand the ablation cases to the reader of H-129, which knows what each answer means."""
    moved = {'schema': ablate129.SCHEMA}
    for key, value in obs.items():
        if key.startswith('a_'):
            moved[key[2:].replace('.final.', '.reopened.')] = value
        elif re.fullmatch(r's\d+\..*', key) or key in ('host', 'result'):
            moved[key] = value
    return ablate129.judge(moved)


def judge(obs):
    first, second = cases()
    by_key = {c.key: c for c in first+second}
    harvest = [read_harvest(obs, c) for c in first if c.kind == 'harvest']
    pairs = [read_pair(obs, name, by_key) for name in PAIRS]
    ablation = read_ablation(obs)
    fresh_ablation = {}
    for case in second:
        if case.source.startswith('a_'):
            seen = common(obs, case)
            final, was = solid(obs, case.source+'.final')
            now = seen['states']['fresh'] and seen['states']['fresh']['volume_mm3']
            here = seen['states']['fresh'] and seen['states']['fresh']['centroid_mm']
            moved = was is not None and here is not None and any(abs(a-b) > CENTRE_TOL for a, b in zip(was, here))
            fresh_ablation[case.source[2:]] = (None if not seen['run'] else
                                               bool(seen['end'] == 'complete' and final is not None
                                                    and now is not None and near(now, final, VOLUME_TOL)
                                                    and not moved))
    sessions = sorted({key.split('.')[0] for key in obs if re.fullmatch(r's\d+\.session', key)},
                      key=lambda s: int(s[1:]))
    return dict(
        schema=SCHEMA, first_run=obs.get('first', 'not_complete'), result=obs.get('result', 'no_result_line'),
        host=obs.get('host'), sessions=len(sessions),
        runs=[obs.get(f'{s}.run') for s in sessions],
        catia={k: obs.get(f'{sessions[0]}.catia.{k}') if sessions else None
               for k in ('version', 'release', 'service_pack')},
        harvest=dict(specimens=harvest, harvested=[h['specimen'] for h in harvest if len(h['states_saved']) == 5],
                     stopped={h['specimen']: dict(stage=h['stage'], error=h['error_text'])
                              for h in harvest if h['end'] == 'stopped'},
                     volume_findings=[f for h in harvest for f in h['findings']]),
        pairs=dict(cases=pairs,
                   catia_makes_the_edit=[p['pair'] for p in pairs if p['catia_makes_the_edit'] is True],
                   catia_takes_the_edited_part=[p['pair'] for p in pairs
                                                if p['catia_takes_the_edited_part'] is True],
                   both=[p['pair'] for p in pairs if p['catia_makes_the_edit'] is True
                         and p['catia_takes_the_edited_part'] is True],
                   hold_after_restart=[p['pair'] for p in pairs
                                       if all(v is True for v in p['after_restart'].values())],
                   # Complete and without a contradiction, but an observation that would decide is missing.
                   unverified={p['pair']: p['native']['unverified']+p['offline']['unverified']+p['fresh_unverified']
                               for p in pairs
                               if p['native']['unverified'] or p['offline']['unverified'] or p['fresh_unverified']},
                   ambiguous_constraint=[p['pair'] for p in pairs if (p['constraint_candidates'] or 0) > 1]),
        ablation=dict(control_as_in_the_first_run=ablation['control_as_in_the_first_run'],
                      completed=ablation['completed'], conclusions=ablation['conclusions'],
                      rungs=ablation['rungs'], holds_after_restart=fresh_ablation))


def inputs():
    """Name, bytes and digest of every part of the archive that is not built in the session."""
    out = {}
    for pair in PAIRS.values():
        for side in ('original', 'edited'):
            out[pair[side]['file']] = (pair[side]['bytes'], pair[side]['sha256'])
    sums = ablate129.known()
    for rung in ablate129.RUNGS:
        out[rung.file] = (rung.bytes, sums[rung.file])
    return out


def check(folder):
    """Read a folder that the macro filled. Report no path of the tester."""
    folder = Path(folder)
    need(folder.is_dir() and (folder/REPORT).is_file(), 'not_a_session_folder')
    need(all(p.stat().st_size <= LIMIT for p in folder.iterdir() if p.is_file()), 'file_too_large')
    found = judge(parse_report((folder/REPORT).read_text(encoding='ascii', errors='replace')))
    wrong = []
    for name, (size, digest) in inputs().items():
        path = folder/name
        if path.is_file() and sha256(path.read_bytes()).hexdigest() != digest:
            wrong.append(name)
    saves = sorted(folder.glob('s2_*.CATPart'))
    native = [p.name for p in saves if p.read_bytes()[:7] == b'V5_CFV2']
    found['files'] = dict(inputs_present=sum((folder/n).is_file() for n in inputs()), inputs=len(inputs()),
                          inputs_that_differ_from_their_digest=wrong, saved=len(saves),
                          saved_as_catia_container=len(native))
    # A stand-in saves small text files. Only CATIA containers count as a CATIA run.
    found['saved_by_catia'] = bool(saves) and len(native) == len(saves)
    return found


def compare(folder):
    """For each pair: the attributes in which CATIA's edit and the editor's part differ after CATIA saved both."""
    from tools import saved122
    folder = Path(folder)
    out = {}
    for name in PAIRS:
        a, b = folder/saved('n_'+name.lower(), 'final'), folder/saved('o_'+name.lower(), 'final')
        if not (a.is_file() and b.is_file()):
            out[name] = None
            continue
        try:
            found = saved122.compare(a.read_bytes(), b.read_bytes())
        except (saved122.Refused, ValueError) as exc:
            out[name] = dict(refused=str(exc))
            continue
        spec = found['specification']
        out[name] = dict(attributes=spec['attributes'], changed=spec['changed'],
                         streams={k: v['state'] for k, v in found['streams'].items()})
    return dict(schema=SCHEMA, pairs=out)


def readme():
    lines = ['catre, second native session for CATIA V5',
             '',
             'Read docs/SESSION-2.md in https://github.com/MLYengineering/catre before you run anything.',
             '',
             '1. Unpack this archive into a new empty folder with a neutral name.',
             '2. Start CATIA V5 outside PLM. Close every document, also the empty product',
             '   that CATIA opens at start.',
             '3. Run K_session2.CATScript (Tools, Macro, Macros) and enter the folder.',
             '4. When it says "First run done": close CATIA, start it again, close every',
             '   document and run the macro again with the same folder.',
             '5. When it says "Done": zip the folder and send it.',
             '',
             'If CATIA crashes or hangs: end it, start it again and run the macro again with',
             'the same folder. It skips the part that crashed.',
             '',
             'The macro builds small parts, opens the parts of this archive and saves copies',
             'into the folder. Some parts are inconsistent on purpose. CATIA may warn,',
             'refuse or crash on them. That is part of the test. Have nothing unsaved.',
             '',
             'It changes no setting, deletes nothing and overwrites nothing. The saved parts',
             'contain the folder path.',
             '',
             'SHA-256 of the parts:']
    lines += [f'{digest}  {name}' for name, (_, digest) in sorted(inputs().items())]
    return ('\r\n'.join(lines)+'\r\n').encode('ascii')


def bundle():
    """The archive for the tester: 64 pair parts, 9 ablation parts, both macros and a short text.

    The pair parts are built here from the generators. Needs SciPy.
    """
    from tools import pairs144
    files = {}
    with TemporaryDirectory() as tmp:
        pairs144.prepare(Path(tmp)/'pairs')
        for path in sorted((Path(tmp)/'pairs').rglob('*.CATPart')):
            files[path.name] = path.read_bytes()
    for rung in ablate129.RUNGS:
        files[rung.file] = (rung.folder/rung.file).read_bytes()
    for name, (size, digest) in inputs().items():
        need(name in files and len(files[name]) == size and sha256(files[name]).hexdigest() == digest,
             'input_differs_from_its_record')
    need(set(files) == set(inputs()), 'unexpected_input')
    ordered = sorted(files.items())+[(name, emit(host)) for host, name in HOSTS.items()]+[(KIT[2], readme())]
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in ordered:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return out.getvalue()


def summary():
    hosts = {}
    for host, name in HOSTS.items():
        raw = emit(host)
        hosts[host] = dict(file=name, bytes=len(raw), lines=raw.count(b'\r\n'), sha256=sha256(raw).hexdigest())
    first, second = cases()
    count = {kind: sum(c.kind == kind for c in first+second) for kind in STATES}
    saves = sum(sum(keep for _, keep in STATES[c.kind]) for c in first)
    return dict(schema=SCHEMA, hypothesis='H-145', status='open', catia_tested=False, hosts=hosts,
                cases=count, states={k: [n for n, _ in v] for k, v in STATES.items()},
                saved_parts_if_all_complete=saves, inputs=len(inputs()),
                input_bytes=sum(size for size, _ in inputs().values()))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    e = sub.add_parser('emit', help='write the macro to a new file')
    e.add_argument('output', type=Path)
    e.add_argument('--host', choices=sorted(HOSTS), default='catia')
    z = sub.add_parser('bundle', help='build the archive for the tester')
    z.add_argument('output', type=Path)
    c = sub.add_parser('check', help='read a returned folder')
    c.add_argument('folder', type=Path)
    p = sub.add_parser('pairs', help='compare the two final saves of every pair by attribute')
    p.add_argument('folder', type=Path)
    sub.add_parser('summary', help='print the measurements kept in state/h145.json')
    args = cli.parse_args(argv)
    try:
        if args.command == 'emit':
            write_new(args.output, emit(args.host))
        elif args.command == 'bundle':
            write_new(args.output, bundle())
        elif args.command == 'summary':
            print(json.dumps(summary(), indent=2, allow_nan=False))
        elif args.command == 'pairs':
            print(json.dumps(compare(args.folder), indent=2, allow_nan=False))
        else:
            print(json.dumps(check(args.folder), indent=2, allow_nan=False))
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read or create the file')
    return 0


if __name__ == '__main__':
    sys.exit(main())
