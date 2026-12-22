"""Emit a CATIA macro that builds the native twin of K5.9 and check what it reports.

This module writes text and reads text. It never contacts CATIA. The macro
has not run on a live installation. See formats/h096.md and docs/TWIN.md.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

SCHEMA = 'catre.twin/1'
REPORT = 'twin_report.txt'
TRIALS = ('resave', 'pending', 'updated', 'pocket_off', 'all_off')
STAGES = ('stage_free', 'stage_radius', 'stage_centre')
STATES = ('first',)+TRIALS+STAGES
OBSERVED = STATES[:3]+('pending_reopened',)+STATES[3:]
HOSTS = {'catia': 'K5_9_twin.CATScript', 'wsh': 'K5_9_twin.vbs'}
SHIPPED = Path(__file__).resolve().parents[1]/'examples/twin'
NATIVE = SHIPPED.parent/'native'
# CATIA automation enumerations, written as numbers so that no type library is needed.
RADIUS, DRIVING = 14, 0
# The corners follow the K5.9 loop. The macro draws four bare lines, as the CAAclean
# producers of H-093 do. H-094 found that CATIA then stores two own points per line
# and one coincidence per join. K5.9 holds exactly that.
CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
COINCIDENT = ((1, 8), (2, 3), (4, 5), (6, 7))
LIMIT = 16*1024*1024


class Refused(ValueError):
    """Fixed diagnostic codes only."""


def need(ok, code):
    if not ok:
        raise Refused(code)


@dataclass(frozen=True)
class Design:
    """The K5.9 family. Lengths in mm."""
    width: float = 140.
    depth: float = 80.
    height: float = 16.
    radius: float = 15.
    cut: float = 10.
    edit: float = 18.

    def __post_init__(self):
        values = (self.width, self.depth, self.height, self.radius, self.cut, self.edit)
        need(all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in values), 'bad_number')
        need(self.cut < self.height, 'pocket_must_stay_blind')
        need(2*max(self.radius, self.edit) < min(self.width, self.depth), 'circle_leaves_plate')
        need(abs(self.edit-self.radius) >= .5, 'edit_too_small')

    @property
    def block(self):
        return self.width*self.depth*self.height

    def removed(self, radius):
        return math.pi*radius**2*self.cut

    def solid(self, radius):
        """Volume and centroid height of the plate with the pocket cut from Z = 0."""
        cut = self.removed(radius)
        volume = self.block-cut
        return volume, (self.block*self.height/2-cut*self.cut/2)/volume


def sketch_plan(design):
    """The four lines the macro draws, and the points and joins CATIA is expected to store."""
    x, y = design.width/2, design.depth/2
    corners = [(sx*x, sy*y) for sx, sy in CORNERS]
    lines = [(corners[i], corners[(i+1) % 4]) for i in range(4)]
    points = [p for line in lines for p in line]
    return dict(lines=lines, stored_points=points, stored_coincident=list(COINCIDENT))


def targets(design):
    """Frozen predictions for each saved state. Observations may disagree."""
    v0, z0 = design.solid(design.radius)
    v1, z1 = design.solid(design.edit)
    fresh = dict(constraints=1, sketch_up_to_date=True, pad_up_to_date=True, pocket_up_to_date=True,
                 pad_inactive=False, pocket_inactive=False)
    base = dict(fresh, radius=design.radius, circle_radius=design.radius, volume=v0, cog_z=z0)
    stale = dict(base, radius=design.edit, sketch_up_to_date=False, pocket_up_to_date=False)
    return dict(
        first=base, resave=base, pending=stale, pending_reopened=stale,
        updated=dict(fresh, radius=design.edit, circle_radius=design.edit, volume=v1, cog_z=z1),
        pocket_off=dict(base, pocket_inactive=True, volume=design.block, cog_z=design.height/2),
        all_off=dict(base, pad_inactive=True, pocket_inactive=True, volume=None, cog_z=None),
        stage_free=dict(base, constraints=0), stage_radius=base, stage_centre=base)


def lit(value):
    """A VBScript numeric literal. The decimal point is fixed in source code."""
    return repr(float(value))


def observations():
    return (('constraints', 'Num(sketch.Constraints.Count)'),
            ('constraint_type', 'Num(radius.Type)'),
            ('constraint_mode', 'Num(radius.Mode)'),
            ('constraint_status', 'Num(radius.Status)'),
            ('dimension', 'Num(radius.Dimension.Value)'),
            ('circle_radius', 'Num(CircleRadius(sketch))'),
            ('pad_height', 'Num(pad.FirstLimit.Dimension.Value)'),
            ('pocket_depth', 'Num(pocket.FirstLimit.Dimension.Value)'),
            ('sketch_up_to_date', 'Flag(part.IsUpToDate(sketch))'),
            ('pad_up_to_date', 'Flag(part.IsUpToDate(pad))'),
            ('pocket_up_to_date', 'Flag(part.IsUpToDate(pocket))'),
            ('pad_inactive', 'Flag(part.IsInactive(pad))'),
            ('pocket_inactive', 'Flag(part.IsInactive(pocket))'))


def host_lines(host):
    if host == 'catia':
        return ['Function Ask()',
                '    Ask = InputBox("Empty folder for the twin files, for example C:\\catre-twin", "catre twin")',
                'End Function',
                '',
                'Sub Tell(text)',
                '    MsgBox text, 0, "catre twin"',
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


def build_lines(design):
    plan = sketch_plan(design)
    out = ["' bound is True for the twin: the centre sits on the sketch origin and a driving",
           "' radius is added. It is False for the free circle of the staged control.",
           'Function BuildPlate(doc, direction, label, bound)',
           '    Dim part, body, sketch, factory, circle, radius, pad, pocket, block',
           '    Set part = doc.Part',
           '    Set body = part.MainBody',
           '',
           '    Stage = label & ".sketch_block"',
           '    Set sketch = body.Sketches.Add(part.OriginElements.PlaneXY)',
           '    sketch.Name = "Sketch_Block"',
           '    part.InWorkObject = sketch',
           '    Set factory = sketch.OpenEdition()']
    for (x1, y1), (x2, y2) in plan['lines']:
        out.append(f'    factory.CreateLine {lit(x1)}, {lit(y1)}, {lit(x2)}, {lit(y2)}')
    out += ['    sketch.CloseEdition',
            '    part.InWorkObject = body',
            '    part.Update',
            '',
            '    Stage = label & ".pad"',
            f'    Set pad = part.ShapeFactory.AddNewPad(sketch, {lit(design.height)})',
            '    pad.Name = "Pad_Block"',
            '    part.Update',
            '    block = SolidVolume(doc)',
            '',
            '    Stage = label & ".sketch_circle"',
            '    Set sketch = body.Sketches.Add(part.OriginElements.PlaneXY)',
            '    sketch.Name = "Sketch_Circle"',
            '    part.InWorkObject = sketch',
            '    Set factory = sketch.OpenEdition()',
            f'    Set circle = factory.CreateClosedCircle({lit(0)}, {lit(0)}, {lit(design.radius)})',
            '    If bound Then',
            '        circle.CenterPoint = sketch.AbsoluteAxis.Origin',
            f'        Set radius = sketch.Constraints.AddMonoEltCst({RADIUS}, part.CreateReferenceFromObject(circle))',
            f'        radius.Mode = {DRIVING}',
            '    End If',
            '    sketch.CloseEdition',
            '    part.InWorkObject = body',
            '    part.Update',
            '',
            '    Stage = label & ".pocket"',
            f'    Set pocket = part.ShapeFactory.AddNewPocket(sketch, {lit(design.cut)})',
            '    pocket.Name = "Pocket_Circle"',
            '    If direction >= 0 Then pocket.DirectionOrientation = direction',
            '    Stage = label & ".pocket_update"',
            '    part.Update',
            '    BuildPlate = 1 - SolidVolume(doc) / block',
            'End Function']
    return out


def script_lines(design, host):
    need(host in HOSTS, 'unknown_host')
    expected = lit(design.removed(design.radius)/design.block)
    numbers = ' '.join(lit(v) for v in (design.width, design.depth, design.height,
                                        design.radius, design.cut, design.edit))
    r, d = lit(design.radius), lit(2*design.radius)
    head = ['Language="VBSCRIPT"',
            f"' catre native twin of K5.9, schema {SCHEMA}, host {host}.",
            "' Written by tools/twin96.py. Read docs/TWIN.md before you run it.",
            "'",
            "' In an empty CATIA V5 session this macro",
            f"'   1. builds a {design.width:g} x {design.depth:g} x {design.height:g} mm plate with a centred "
            f"R{design.radius:g} pocket, {design.cut:g} mm deep,",
            "'   2. saves it, reopens it and saves five more states of the same part,",
            "'   3. builds the plate once more with a free circle and saves three stages,",
            f"'   4. writes {REPORT} with measurements of each state.",
            "' It writes only into the empty folder that you name. It changes no setting,",
            "' deletes nothing, overwrites nothing and opens no document of yours.",
            "' It first builds up to three scratch parts and closes them unsaved.",
            "' The saved parts contain the folder path. Use a neutral folder.",
            '',
            'Dim Fso, Report, Folder, Stage, Reason, DimScale, Finished, VolumeSource',
            '']
    main = ['Sub CATMain()',
            '    Stage = "start"',
            '    Reason = ""',
            '    Finished = False',
            '    VolumeSource = ""',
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
            '    If Fso.GetFolder(Folder).Files.Count <> 0 Then',
            '        Tell "The folder is not empty. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Then',
            '        Tell "The folder is not empty. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If CATIA.Documents.Count <> 0 Then',
            '        Tell "Close all CATIA documents first. Nothing was done."',
            '        Exit Sub',
            '    End If',
            f'    Set Report = Fso.CreateTextFile(Fso.BuildPath(Folder, "{REPORT}"), False)',
            f'    Note "schema", "{SCHEMA}"',
            f'    Note "host", "{host}"',
            f'    Note "design", "{numbers}"',
            '    On Error Resume Next',
            '    RunAll',
            '    On Error GoTo 0',
            '    If Finished Then',
            '        Note "result", "complete"',
            '    Else',
            '        If Reason = "" Then Reason = "operation_failed"',
            '        Note "result", "stopped"',
            '        Note "stage", Stage',
            '        Note "reason", Reason',
            '    End If',
            '    Report.Close',
            '    If Finished Then',
            f'        Tell "Done. Nine parts and {REPORT} are in the folder."',
            '    Else',
            '        Tell "Stopped at " & Stage & ". Close any open part without saving. Do not retry."',
            '    End If',
            'End Sub',
            '',
            'Sub RunAll()',
            '    Dim direction',
            '    Stage = "system"',
            '    Note "catia.version", Num(CATIA.SystemConfiguration.Version)',
            '    Note "catia.release", Num(CATIA.SystemConfiguration.Release)',
            '    Note "catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)',
            '    direction = ProbeDirection()',
            '    Note "probe.direction", Num(direction)',
            '    BuildFirst direction',
            '    Trial "resave"',
            '    Trial "pending"',
            '    Reopen',
            '    Trial "updated"',
            '    Trial "pocket_off"',
            '    Trial "all_off"',
            '    Stages direction',
            '    Finished = True',
            'End Sub',
            '',
            "' The pocket must cut upwards from Z = 0 into the plate. Which orientation",
            "' value does that is observed on scratch parts, so the saved twin is built once.",
            'Function ProbeDirection()',
            '    Dim candidate, doc, removed, key',
            '    ProbeDirection = -2',
            '    For candidate = -1 To 1',
            '        If ProbeDirection = -2 Then',
            '            key = "probe.orientation_" & candidate',
            '            If candidate < 0 Then key = "probe.default"',
            '            Set doc = CATIA.Documents.Add("Part")',
            '            removed = TryBuild(doc, candidate)',
            '            If removed < 0 Then',
            '                If Stage <> "probe.pocket_update" Then Halt "build_failed"',
            '            End If',
            '            Stage = "probe.close"',
            '            doc.Close',
            '            Note key, Num(removed)',
            f'            If Abs(removed - {expected}) < 0.0001 Then ProbeDirection = candidate',
            '        End If',
            '    Next',
            '    Stage = "probe"',
            '    If ProbeDirection = -2 Then Halt "pocket_direction"',
            'End Function',
            '',
            'Function TryBuild(doc, direction)',
            '    On Error Resume Next',
            '    Err.Clear',
            '    TryBuild = -1',
            '    TryBuild = BuildPlate(doc, direction, "probe", True)',
            '    If Err.Number <> 0 Then TryBuild = -1',
            '    Err.Clear',
            'End Function',
            '']
    first = ['',
             'Sub BuildFirst(direction)',
             '    Dim doc, removed, value',
             '    Stage = "first.create"',
             '    Set doc = CATIA.Documents.Add("Part")',
             '    Note "first.part_number_set", Flag(SetPartNumber(doc))',
             '    removed = BuildPlate(doc, direction, "first", True)',
             '    Stage = "first.check"',
             '    Note "first.removed", Num(removed)',
             f'    If Abs(removed - {expected}) >= 0.0001 Then Halt "volume_mismatch"',
             '    value = RadiusConstraint(doc).Dimension.Value',
             '    DimScale = 0',
             f'    If Abs(value - {r}) < 0.001 Then DimScale = 1',
             f'    If Abs(value - {d}) < 0.001 Then DimScale = 2',
             '    If DimScale = 0 Then Halt "dimension_mismatch"',
             '    Note "first.dimension_scale", Num(DimScale)',
             '    Note "volume_source", VolumeSource',
             '    Keep "first", doc',
             '    Stage = "first.close"',
             '    doc.Close',
             'End Sub',
             '',
             'Sub Keep(label, doc)',
             '    Stage = label & ".measure"',
             '    Snapshot label, doc',
             '    Stage = label & ".save"',
             '    doc.SaveAs Fso.BuildPath(Folder, "twin_" & label & ".CATPart")',
             'End Sub',
             '',
             "' Every trial starts from the first save and ends in a file of its own.",
             'Sub Trial(label)',
             '    Dim doc, part, pad, pocket, radius',
             '    Stage = label & ".open"',
             '    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "twin_first.CATPart"))',
             '    Set part = doc.Part',
             '    Set pad = part.MainBody.Shapes.Item("Pad_Block")',
             '    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")',
             '    Set radius = RadiusConstraint(doc)',
             '    Stage = label & ".edit"',
             '    Select Case label',
             '        Case "pending"',
             f'            radius.Dimension.Value = {lit(design.edit)} * DimScale',
             '        Case "updated"',
             f'            radius.Dimension.Value = {lit(design.edit)} * DimScale',
             '            part.Update',
             '        Case "pocket_off"',
             '            part.Inactivate pocket',
             '            part.Update',
             '        Case "all_off"',
             '            part.Inactivate pocket',
             '            part.Inactivate pad',
             '            part.Update',
             '    End Select',
             '    Keep label, doc',
             '    Stage = label & ".close"',
             '    doc.Close',
             'End Sub',
             '',
             "' A second part in three saves. A free circle, then a driving radius, then",
             "' the centre on the sketch origin. Each step is the only change.",
             'Sub Stages(direction)',
             '    Dim doc, part, sketch, circle, radius, removed',
             '    Stage = "stage_free.create"',
             '    Set doc = CATIA.Documents.Add("Part")',
             '    Note "stage_free.part_number_set", Flag(SetPartNumber(doc))',
             '    removed = BuildPlate(doc, direction, "stage_free", False)',
             '    Stage = "stage_free.check"',
             f'    If Abs(removed - {expected}) >= 0.0001 Then Halt "volume_mismatch"',
             '    Keep "stage_free", doc',
             '    Set part = doc.Part',
             '    Set sketch = part.MainBody.Shapes.Item("Pocket_Circle").Sketch',
             '    Stage = "stage_radius.edit"',
             '    Set circle = CircleOf(sketch)',
             '    If circle Is Nothing Then Halt "circle_missing"',
             '    part.InWorkObject = sketch',
             '    sketch.OpenEdition',
             f'    Set radius = sketch.Constraints.AddMonoEltCst({RADIUS}, part.CreateReferenceFromObject(circle))',
             f'    radius.Mode = {DRIVING}',
             '    sketch.CloseEdition',
             '    part.InWorkObject = part.MainBody',
             '    part.Update',
             '    Keep "stage_radius", doc',
             '    Stage = "stage_centre.edit"',
             '    part.InWorkObject = sketch',
             '    sketch.OpenEdition',
             '    circle.CenterPoint = sketch.AbsoluteAxis.Origin',
             '    sketch.CloseEdition',
             '    part.InWorkObject = part.MainBody',
             '    part.Update',
             '    Keep "stage_centre", doc',
             '    Stage = "stage_centre.close"',
             '    doc.Close',
             'End Sub',
             '',
             "' Does opening the pending save trigger an update by itself?",
             'Sub Reopen()',
             '    Dim doc',
             '    Stage = "pending_reopened.open"',
             '    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "twin_pending.CATPart"))',
             '    Stage = "pending_reopened.measure"',
             '    Snapshot "pending_reopened", doc',
             '    Stage = "pending_reopened.close"',
             '    doc.Close',
             'End Sub',
             '',
             'Function RadiusConstraint(doc)',
             '    Dim cs',
             '    Set cs = doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch.Constraints',
             '    If cs.Count <> 1 Then Halt "radius_missing_or_ambiguous"',
             f'    If cs.Item(1).Type <> {RADIUS} Then Halt "radius_missing_or_ambiguous"',
             '    Set RadiusConstraint = cs.Item(1)',
             'End Function',
             '',
             'Function SetPartNumber(doc)',
             '    On Error Resume Next',
             '    Err.Clear',
             '    SetPartNumber = False',
             '    doc.Product.PartNumber = "Part1"',
             '    If Err.Number = 0 Then SetPartNumber = True',
             '    Err.Clear',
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
             "' A reading that fails is written as unreadable. It never stops a save.",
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
        first += ['    value = "unreadable"',
                  f'    value = {expression}',
                  f'    Note label & ".{key}", value']
    first += ['    Measure label, doc',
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
              'Sub Note(key, value)',
              '    Report.WriteLine key & "=" & value',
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
              'Sub Halt(code)',
              '    Reason = code',
              '    Err.Raise 51',
              'End Sub']
    tail = ['', 'CATMain'] if host == 'wsh' else []
    return head+host_lines(host)+['']+main+build_lines(design)+first+tail


def emit(design=Design(), host='catia'):
    """The macro as bytes. ASCII with CRLF, as CATIA and cscript read it."""
    text = '\r\n'.join(script_lines(design, host))+'\r\n'
    return text.encode('ascii')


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
    return out


def number(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def flag(value):
    return {'true': True, 'false': False}.get(value)


def read_design(obs):
    try:
        return Design(*(float(v) for v in obs.get('design', '').split()))
    except (TypeError, ValueError):
        raise Refused('bad_design')


def volume_mm3(raw, design):
    """SPA reports cubic metres. Accept cubic millimetres as well and say which."""
    x = number(raw)
    if x is None or x <= 0:
        return None, None
    return (x*1e9, 'm3') if x < design.block/1000 else (x, 'mm3')


def cog_z_mm(raw, design):
    parts = [number(v) for v in (raw or '').split()]
    if len(parts) != 3 or None in parts:
        return None
    z = parts[2]
    return z*1000 if abs(z) < design.height/100 else z


def near(observed, predicted, tol):
    if observed is None or predicted is None:
        return observed is None and predicted is None
    return abs(observed-predicted) <= tol


def judge(obs):
    """Compare a report with the frozen predictions. A disagreement is a finding."""
    design = read_design(obs)
    want = targets(design)
    scale = number(obs.get('first.dimension_scale'))
    out = dict(schema=SCHEMA, result=obs.get('result', 'incomplete'),
               stage=obs.get('stage'), reason=obs.get('reason'), host=obs.get('host'),
               catia={k: obs.get('catia.'+k) for k in ('version', 'release', 'service_pack')},
               probe={k[6:]: obs[k] for k in sorted(obs) if k.startswith('probe.')},
               volume_source=obs.get('volume_source'),
               states={}, disagreements=[], unreadable=[], native_edit_verified=False)
    flags = ('sketch_up_to_date', 'pad_up_to_date', 'pocket_up_to_date', 'pad_inactive', 'pocket_inactive')
    for state in OBSERVED:
        if state+'.dimension' not in obs:
            continue
        seen = {}
        expect = want[state]
        absent = ('constraint_type', 'constraint_mode', 'constraint_status', 'dimension')
        for key, _ in observations():
            raw = obs.get(f'{state}.{key}')
            seen[key] = flag(raw) if key in flags else number(raw)
            if seen[key] is None and not (key in absent and expect['constraints'] == 0):
                out['unreadable'].append(f'{state}.{key}')
        volume, unit = volume_mm3(obs.get(state+'.volume'), design)
        seen.update(volume_mm3=volume, volume_unit=unit, cog_z_mm=cog_z_mm(obs.get(state+'.cog'), design))
        out['states'][state] = seen
        pairs = [('constraints', expect['constraints'], seen['constraints'], 0),
                 ('circle_radius', expect['circle_radius'], seen['circle_radius'], .001),
                 ('volume_mm3', expect['volume'], volume, .1),
                 ('cog_z_mm', expect['cog_z'], seen['cog_z_mm'], .01)]
        if scale in (1, 2) and expect['constraints']:
            pairs.insert(1, ('dimension', expect['radius']*scale, seen['dimension'], .001))
        for key, predicted, observed, tol in pairs:
            if not near(observed, predicted, tol):
                out['disagreements'].append(dict(state=state, key=key, predicted=predicted, observed=observed))
        for key in flags:
            if seen[key] != expect[key]:
                out['disagreements'].append(dict(state=state, key=key, predicted=expect[key], observed=seen[key]))
    first = out['states'].get('first', {})
    v0, z0 = design.solid(design.radius)
    out['twin_built'] = bool(
        first and first['constraints'] == 1 and first['constraint_type'] == RADIUS
        and first['constraint_mode'] == DRIVING and first['constraint_status'] == 0
        and near(first['volume_mm3'], v0, .1) and first['volume_mm3'] is not None
        and (first['cog_z_mm'] is None or near(first['cog_z_mm'], z0, .01))
        and near(first['pad_height'], design.height, .001) and first['pad_height'] is not None
        and near(first['pocket_depth'], design.cut, .001) and first['pocket_depth'] is not None)
    out['missing_states'] = [s for s in OBSERVED if s not in out['states']]
    return out


def sketch_differences(control):
    """Selected sketch links of the first twin save against both generated files."""
    from tools.diff_k59 import ERRORS, compare
    out = {}
    for name in ('K5_9.CATPart', 'K5_11.CATPart'):
        try:
            report = compare((NATIVE/name).read_bytes(), control)
            out[name] = dict(differences=report['differences'], incomplete=report['incomplete'])
        except (OSError, *ERRORS):
            out[name] = 'unsupported_or_unreadable'
    return out


def dependencies(control):
    """Ordered geometry and solver dependencies of both sketches against K5.11, as in H-095."""
    import struct
    from tools import sketch_links94 as links
    from tools.sketch95 import compare
    try:
        mine = (NATIVE/'K5_11.CATPart').read_bytes()
        ours = {s['alias']: s['ea'] for s in links.scan(mine)['sketches']}
        theirs = {s['alias']: s['ea'] for s in links.scan(control)['sketches']}
        out = {}
        for alias in ('Sketch_Block', 'Sketch_Circle'):
            result = compare(links.extract_one(mine, ours[alias]), links.extract_one(control, theirs[alias]))
            out[alias] = dict(same_ordered_geometry=result['same_ordered_geometry'],
                              dependency_delta=result['dependency_delta'])
        return out
    except (OSError, KeyError, ValueError, IndexError, TypeError, struct.error, OverflowError,
            *links.UNSUPPORTED):
        return 'unsupported_or_unreadable'


def check(folder):
    """Read a returned twin folder. The answer names no path, user or machine."""
    path = folder/REPORT
    need(path.is_file() and path.stat().st_size <= 65536, 'report_missing')
    out = judge(parse_report(path.read_text(encoding='ascii', errors='replace')))
    files = {}
    out['dependencies'] = {}
    for state in STATES:
        part = folder/f'twin_{state}.CATPart'
        if part.is_file() and part.stat().st_size <= LIMIT:
            raw = part.read_bytes()
            files[part.name] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
            if state == 'first':
                out['sketch_links'] = sketch_differences(raw)
            if state == 'first' or state in STAGES:
                out['dependencies'][state] = dependencies(raw)
    out['files'] = files
    return out


def summary():
    """Reproducible facts about the shipped macros and the frozen predictions."""
    design = Design()
    hosts = {}
    for host, name in HOSTS.items():
        raw = emit(design, host)
        hosts[host] = dict(file=name, bytes=len(raw), lines=raw.count(b'\r\n'), sha256=sha256(raw).hexdigest())
    build = build_lines(design)
    return dict(schema=SCHEMA, hypothesis='H-096', status='open', catia_tested=False,
                design=dict(plate_mm=[design.width, design.depth, design.height], radius_mm=design.radius,
                            pocket_depth_mm=design.cut, edited_radius_mm=design.edit),
                hosts=hosts, build_lines=len(build), saved_states=list(STATES), observed_states=list(OBSERVED),
                observations_per_state=len(observations())+2,
                sketch_block=dict(drawn_lines=4, expected_stored_points=8,
                                  expected_stored_coincidences=[list(p) for p in COINCIDENT]),
                predictions={state: {k: (round(v, 6) if isinstance(v, float) else v) for k, v in want.items()}
                             for state, want in targets(design).items()})


def write_new(path, raw):
    with path.open('xb') as f:
        f.write(raw)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    e = sub.add_parser('emit', help='write the macro to a new file')
    e.add_argument('output', type=Path)
    e.add_argument('--host', choices=sorted(HOSTS), default='catia',
                   help='catia runs inside CATIA, wsh runs with cscript against a running CATIA')
    e.add_argument('--circle', type=float, nargs=2, metavar=('RADIUS', 'DEPTH'))
    e.add_argument('--edit', type=float, metavar='RADIUS')
    c = sub.add_parser('check', help='read a folder that the macro filled')
    c.add_argument('folder', type=Path)
    sub.add_parser('summary', help='print the measurements kept in state/h096.json')
    args = cli.parse_args(argv)
    try:
        if args.command == 'emit':
            radius, cut = args.circle or (15., 10.)
            design = Design(radius=radius, cut=cut, edit=args.edit or (18. if radius != 18 else 15.))
            raw = emit(design, args.host)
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
