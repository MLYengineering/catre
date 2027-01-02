"""H-225: one macro for the draft of the third native session, from the list in tools/session225.py.

    python3 -m tools.macro225 bundle FOLDER      build the parts, both macros and a text, as one archive in FOLDER
    python3 -m tools.macro225 check FOLDER       read a returned folder: each part, each state, against its target
    python3 -m tools.macro225 check FOLDER --json
    python3 -m tools.macro225 plan               what the macro does with each part, and when it skips one

Parts, order, targets, edits and forms all come from `session225.cases()` and `ORDER`. Nothing of them is typed again here.
`bundle` needs SciPy. It writes outside the repository only, and it never starts CATIA. Nothing here ran in CATIA.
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

from tools import ladder121, session2, session225
from tools.twin96 import Design, Refused, need, number, write_new

SCHEMA = 'catre.session3/1'
REPORT = 'session3_report.txt'
HOSTS = {'catia': 'K_session3.CATScript', 'wsh': 'K_session3.vbs'}
TEXT, BUNDLE = 'README.txt', 'catre_session3_draft.zip'
ROOT = Path(__file__).resolve().parents[1]
LIMIT = 16*1024*1024
VOLUME_TOL, CENTRE_TOL, VALUE_TOL = .1, .001, .001          # mm3, mm, and the unit of the dimension
DISTANCE = 1                                                # catCstTypeDistance
FROM_LADDER = ('Exists', 'Text', 'Done', 'Sessions', 'AnalyzeVolume', 'Note', 'Num', 'Flag', 'Halt')
STATES = ('opened', 'updated', 'edited', 'final', 'fresh')
WHEN = dict(opened='as opened, before any Update', updated='after Update', edited='after the edit and Update',
            final='saved, closed and opened again', fresh='after a restart of CATIA')


# ---------------------------------------------------------------- when to stop, as docs/SESSION-3.md says

@dataclass(frozen=True)
class Rule:
    code: str                   # what the report says for a part that is left out
    when: str                   # none_held: the control did not do all it should. any, all: of the causes failed
    causes: tuple
    skips: tuple
    why: str


def rules():
    order = session225.ORDER
    later = tuple(k for k in order if k[0] in 'CDFHPM' or k in ('R3', 'R4'))
    return (Rule('control_failed', 'none_held', ('A0',), tuple(k for k in order if k != 'A0'), 'A0 is a part CATIA took before, so the setting is another one'),
            Rule('stored_body_failed', 'any', ('A1',), ('R1', 'R2', 'I1', 'I2'), 'the stored body of ours was not taken in a part that is known'),
            # R1 has one record for its wall, as most native parts, and I1 has planes alone. Both can still hold.
            Rule('two_cylinders_failed', 'any', ('A2',), ('R2', 'I2'), 'our stored body with a round wall was not taken in a part that is known'),
            Rule('no_tree_built', 'all', ('B1', 'B2', 'B3'), later, 'none of the three forms of a tree was built'),
            Rule('formula_failed', 'any', ('F1',), ('F2',), 'an open formula says nothing if a settled one fails'))


# ---------------------------------------------------------------- the list as the macro needs it

@dataclass(frozen=True)
class Edit:
    feature: str
    role: str                   # the last part of the name CATIA may list the parameter under
    old: float
    new: float
    reach: tuple = ()           # statements that set Target from a member, tried before the list of parameters
    kind: str = 'member'        # member, parameter, sketch or switch


MEMBERS_OF = {'height': ('FirstLimit.Dimension', r'FirstLimit\Length'), 'Length': ('FirstLimit.Dimension', r'FirstLimit\Length'),
              'diameter': ('Diameter', 'Diameter'), 'radius': ('Radius', 'Radius'), 'Nb1': ('FirstDirectionRepartition.InstancesCount', 'Nb1'),
              'Step1': ('FirstDirectionRepartition.Spacing', 'Step1')}
SHAPE = 'doc.Part.MainBody.Shapes.Item("{}")'


def corner_distance(op, old):
    """Which of the equal distances in the sketch is the one of the right lower corner, counted from 1."""
    points = op['profile']['points']
    corner = f'p{max(range(len(points)), key=lambda i: points[i][0]-points[i][1])}'
    equal = [t for t in op['ties'] if t[0] == 'distance' and t[-1] == old]
    hits = [n for n, t in enumerate(equal, 1) if t[1] == corner]
    need(len(hits) == 1, 'distance_not_unique')
    return hits[0]


def edit_of(case):
    """The edit of a case with its number of before, and how CATIA reaches it. None for a case without one."""
    if not case.edit:
        return None
    feature, member, old, new = case.edit
    need(re.fullmatch(r'\w+', feature), 'feature_name')
    op = next((o for o in case.operations if o['name'] == feature), {})
    if member == 'switched on':
        need(op.get('off'), 'not_switched_off')
        return Edit(feature, 'Activity', 0., 1., kind='switch')
    held = {'Length': lambda: op['to']-op['from'], 'ThickThin1': lambda: op['thin'][0], 'Nb1': lambda: op['count'], 'Step1': lambda: op['step'], 'Offset': lambda: op['offset']}
    if member.startswith('the distance of its right lower corner'):
        old = next(t[-1] for t in op['ties'] if t[0] == 'distance')
        at = corner_distance(op, old)
        return Edit(feature, 'Length', float(old), float(new), (f'Set Target = NthConstraint({SHAPE.format(feature)}.Sketch, {DISTANCE}, {float(old)!r}, {at})',), 'sketch')
    if old is None:
        need(member in held, 'unknown_dimension')
        old = held[member]()
    old, new = float(old), float(new)
    if member == 'value':
        need(any(p['name'] == feature and p['value'] == old for p in case.parameters), 'unknown_parameter')
        return Edit('', feature, old, new, (f'Set Target = doc.Part.Parameters.Item("{feature}")',), 'parameter')
    if member == 'ThickThin1':                  # no member of a Pad is known for it, so the list of parameters decides
        return Edit(feature, member, old, new, kind='parameter')
    if member == 'Offset':
        return Edit(feature, member, old, new, (f'Set Target = doc.Part.FindObjectByName("{feature}").Offset',))
    need(member in MEMBERS_OF, 'unknown_dimension')
    path, role = MEMBERS_OF[member]
    return Edit(feature, role, old, new, (f'Set Target = {SHAPE.format(feature)}.{path}',))


def listed_cases():
    found = {c.key: c for c in session225.cases()}
    need(sorted(found) == sorted(session225.ORDER), 'order_and_list_differ')
    return [found[k] for k in session225.ORDER]


def target(case, state, edited=True):
    """(volume, centroid or None) a state has to show. None where the file holds no solid."""
    if state == 'opened':
        return case.opens or None
    if state == 'updated' or not (case.edit and edited):
        return case.before
    return case.after


def saved(key):
    return f's3_{key.lower()}.CATPart'


# ---------------------------------------------------------------- the macro

def lit(value):
    return repr(round(float(value), 6)+0.)


def aim_lines(case, state, edited=True):
    want = target(case, state, edited)
    if want is None:
        return []
    volume, centre = want
    return [f'Aim {lit(volume)}, {", ".join(map(lit, centre))}' if centre else f'AimVolume {lit(volume)}']


def tables(chosen):
    """The parts of the macro that depend on the list."""
    out = ["' What a state has to show, from tools/session225.py. Volume in mm3, centroid in mm.",
           'Sub Want(id, state)',
           '    Aimed = False',
           '    AimedCentre = False',
           '    Select Case id & "." & state']
    for case in chosen:
        k = case.key.lower()
        for state in ('opened', 'updated')+(('edited',) if case.edit else ()):
            lines = aim_lines(case, state)
            if lines:
                out += [f'        Case "{k}.{state}"']+['            '+line for line in lines]
    out += ['    End Select', 'End Sub', '',
            "' The feature that the file holds switched off and that has to be on before the first Update.",
            'Function SwitchFirst(id)', '    SwitchFirst = ""', '    Select Case id']
    for case in chosen:
        if case.switched:
            need(case.form == 'off' and re.fullmatch(r'\w+', case.switched), 'switched_form')
            out += [f'        Case "{case.key.lower()}"', f'            SwitchFirst = "{case.switched}"']
    out += ['    End Select', 'End Function', '',
            "' The one edit of a part: its feature, the name of its dimension, the number of before and after.",
            "' EditKind is empty for a part without an edit.",
            'Sub Plan(id)', '    EditKind = ""', '    Select Case id']
    edits = [(case.key.lower(), edit_of(case)) for case in chosen if case.edit]
    for k, e in edits:
        out += [f'        Case "{k}"', f'            EditKind = "{e.kind}"', f'            EditFeature = "{e.feature}"', f'            EditRole = "{e.role}"',
                f'            EditFrom = {e.old!r}', f'            EditTo = {e.new!r}']
    out += ['    End Select', 'End Sub', '',
            "' The way to that dimension through the members of its feature. Without one Target stays Nothing.",
            'Sub ByMember(id, doc)', '    Select Case id']
    for k, e in edits:
        if e.reach:
            out += [f'        Case "{k}"']+['            '+line for line in e.reach]
    out += ['    End Select', 'End Sub', '',
            "' Why a part is left out, or nothing. The report of an earlier run counts too.",
            'Function Barred(id)', '    Barred = ""', '    Select Case id']
    for case in chosen:
        k, lines = case.key.lower(), []
        for rule in rules():
            if case.key not in rule.skips:
                continue
            causes = [c.lower() for c in rule.causes]
            test = f'Not Held("{causes[0]}")' if rule.when == 'none_held' else {'any': ' Or ', 'all': ' And '}[rule.when].join(f'Failed("{c}")' for c in causes)
            lines.append(f'            If Barred = "" And ({test}) Then Barred = "{rule.code}"')
        if lines:
            out += [f'        Case "{k}"']+lines
    return out+['    End Select', 'End Function', '']


def body_lines():
    return r'''
' A part that did everything it should.
Function Held(id)
    Held = Done(id & ".verdict=held")
End Function

' A part that was begun and did not. An edit that could not be made is no failure of the part.
Function Failed(id)
    Failed = False
    If Done(id & ".begin=") Then
        If Not Held(id) And Not Done(id & ".verdict=no_edit") Then Failed = True
    End If
End Function

Sub Aim(volume, x, y, z)
    Aimed = True
    AimedCentre = True
    WantVolume = volume
    WantX = x
    WantY = y
    WantZ = z
End Sub

Sub AimVolume(volume)
    Aimed = True
    AimedCentre = False
    WantVolume = volume
End Sub

' One part of the first run. An error inside ends this part and not the run.
Sub Run(id, file, bytes)
    Dim failure, detail, path, why
    If Blocked Then Exit Sub
    If Done(id & ".begin=") Then
        If Not Done(id & ".end=") Then Note id & ".end", "crashed"
        Exit Sub
    End If
    If Done(id & ".skip=") Then Exit Sub
    why = Barred(id)
    path = Fso.BuildPath(Folder, file)
    If why = "" And Not Fso.FileExists(path) Then why = "no_input"
    If why = "" Then
        If Fso.GetFile(path).Size <> bytes Then why = "input_size"
    End If
    If why <> "" Then
        Note id & ".skip", why
        Exit Sub
    End If
    Fresh
    Note id & ".begin", "1"
    On Error Resume Next
    FirstBody id, path
    failure = Err.Number
    detail = Err.Description
    On Error GoTo 0
    If failure <> 0 Then
        Bad = True
        If Reason = "" Then Reason = "operation_failed"
        Note id & ".stage", Stage
        Note id & ".reason", Reason
        Note id & ".error_number", Num(failure)
        Note id & ".error_text", Clean(detail)
        Park id
    End If
    If Bad Then
        Note id & ".verdict", "failed"
    ElseIf NoSwitch Then
        Note id & ".verdict", "no_switch"
    ElseIf NoEdit Then
        Note id & ".verdict", "no_edit"
    Else
        Note id & ".verdict", "held"
    End If
    If failure = 0 Then
        Note id & ".end", "complete"
    Else
        Note id & ".end", "stopped"
    End If
End Sub

' One save of the first run, after the restart. It is opened, measured and closed.
Sub Again(id, file)
    Dim failure, detail, path, key
    If Blocked Then Exit Sub
    key = "f_" & id
    If Done(key & ".begin=") Then
        If Not Done(key & ".end=") Then Note key & ".end", "crashed"
        Exit Sub
    End If
    If Done(key & ".skip=") Then Exit Sub
    path = Fso.BuildPath(Folder, file)
    If Not Fso.FileExists(path) Then
        Note key & ".skip", "no_save"
        Exit Sub
    End If
    Fresh
    Edited = Done(id & ".edit=done")
    Note key & ".begin", "1"
    On Error Resume Next
    AgainBody id, key, path
    failure = Err.Number
    detail = Err.Description
    On Error GoTo 0
    If failure = 0 Then
        Note key & ".end", "complete"
    Else
        If Reason = "" Then Reason = "operation_failed"
        Note key & ".stage", Stage
        Note key & ".reason", Reason
        Note key & ".error_number", Num(failure)
        Note key & ".error_text", Clean(detail)
        Park key
        Note key & ".end", "stopped"
    End If
End Sub

Sub Fresh()
    Reason = ""
    Stage = "start"
    Bad = False
    NoEdit = False
    NoSwitch = False
    Edited = False
    Sheet = ""
    Set Current = Nothing
    Set Target = Nothing
End Sub

' The steps of one part. What fails is written down, and the part is saved all the same.
Sub FirstBody(id, path)
    Dim doc, name, updated, copy
    Set doc = Opened(id & ".open", path)
    Stage = "look"
    Look id & ".opened", doc, True
    Compare id, "opened", "opened"
    name = SwitchFirst(id)
    If name <> "" Then
        Stage = "switch"
        If Not SwitchOn(id & ".switch", doc, name) Then NoSwitch = True
    End If
    Stage = "update"
    updated = Renewed(id & ".update", doc)
    Look id & ".updated", doc, False
    Compare id, "updated", "updated"
    Plan id
    If EditKind <> "" Then
        Stage = "edit"
        ReadDimension id & ".updated", id, doc
        If updated And Not NoSwitch Then
            MakeEdit id, doc
        Else
            Note id & ".edit", "not_tried"
            NoEdit = True
        End If
        If Edited Then
            Stage = "edit_update"
            updated = Renewed(id & ".edit_update", doc)
            Look id & ".edited", doc, False
            Compare id, "edited", "edited"
            ReadDimension id & ".edited", id, doc
        End If
    End If
    Stage = "save"
    copy = Fso.BuildPath(Folder, "s3_" & id & ".CATPart")
    If Kept(id & ".save", doc, copy) Then
        Stage = "close"
        doc.Close
        Set Current = Nothing
        Stage = "reopen"
        Set doc = Opened(id & ".reopen", copy)
        Look id & ".final", doc, True
        Last id, "final"
        If EditKind <> "" Then ReadDimension id & ".final", id, doc
    End If
    Stage = "close"
    Shut id, doc
End Sub

Sub AgainBody(id, key, path)
    Dim doc
    Set doc = Opened(key & ".open", path)
    Stage = "look"
    Look id & ".fresh", doc, True
    Last id, "fresh"
    Plan id
    If EditKind <> "" Then ReadDimension id & ".fresh", id, doc
    Stage = "close"
    Shut key, doc
End Sub

' A save has to show what the last step before it had to show.
Sub Last(id, state)
    If Edited Then
        Compare id, state, "edited"
    Else
        Compare id, state, "updated"
    End If
End Sub

Sub Shut(key, doc)
    doc.Close
    Set Current = Nothing
    If CATIA.Documents.Count <> 0 Then
        Blocked = True
        Note key & ".left_open", "true"
    End If
End Sub

' After an error nobody expected the open part is saved under its own name and closed,
' so that the next part starts in an empty session.
Sub Park(key)
    Dim path
    On Error Resume Next
    If Not Current Is Nothing Then
        path = Fso.BuildPath(Folder, "s3_" & key & "_stopped.CATPart")
        If Not Fso.FileExists(path) Then Current.SaveAs path
        Current.Close
    End If
    Err.Clear
    Set Current = Nothing
    If CATIA.Documents.Count <> 0 Then
        Blocked = True
        Note key & ".left_open", "true"
    End If
End Sub

' How one step ended, CATIA's own words if it failed, and how long it took. A step that took
' far longer than the others may have waited at a window that the macro cannot see.
Function Ended(label, failure, detail, began)
    Dim spent
    spent = Timer - began
    If spent < 0 Then spent = spent + 86400
    Note label & ".seconds", Num(Round(spent, 1))
    Ended = (failure = 0)
    If Ended Then
        Note label, "done"
    Else
        Bad = True
        Note label & ".error_number", Num(failure)
        Note label & ".error_text", Clean(detail)
        Note label, "failed"
    End If
End Function

Function Opened(label, path)
    Dim doc, failure, detail, began
    Stage = "open"
    Note label & ".mark", "begin"
    began = Timer
    Set doc = Nothing
    On Error Resume Next
    Err.Clear
    Set doc = CATIA.Documents.Open(path)
    failure = Err.Number
    detail = Err.Description
    Err.Clear
    On Error GoTo 0
    Set Current = doc
    If Not Ended(label, failure, detail, began) Then Halt "not_opened"
    If doc Is Nothing Then Halt "not_opened"
    Set Opened = doc
End Function

' Update, with the error caught.
Function Renewed(label, doc)
    Dim failure, detail, began
    Note label & ".mark", "begin"
    began = Timer
    On Error Resume Next
    Err.Clear
    doc.Part.Update
    failure = Err.Number
    detail = Err.Description
    Err.Clear
    On Error GoTo 0
    Renewed = Ended(label, failure, detail, began)
End Function

' A copy under a new name. CATIA can show a warning and still raise no error, so the report says
' what can be read afterwards: the file, its size, and whether CATIA still holds the part for unsaved.
Function Kept(label, doc, path)
    Dim failure, detail, began, value
    Kept = False
    If Fso.FileExists(path) Then
        Bad = True
        Note label, "target_exists"
        Exit Function
    End If
    Note label & ".mark", "begin"
    began = Timer
    On Error Resume Next
    Err.Clear
    doc.SaveAs path
    failure = Err.Number
    detail = Err.Description
    Err.Clear
    value = "unreadable"
    value = Flag(doc.Saved)
    Note label & ".saved_flag", value
    Err.Clear
    On Error GoTo 0
    Ended label, failure, detail, began
    If Fso.FileExists(path) Then
        Note label & ".bytes", Num(Fso.GetFile(path).Size)
        Kept = True
    Else
        Bad = True
        Note label & ".bytes", "no_file"
    End If
End Function

' Switch a feature on by its parameter Activity. If CATIA lists no such parameter, or if it
' changes nothing, Part.Activate is used. The report says which of them did it.
Function SwitchOn(label, doc, name)
    Dim shape, activity, before, after, way, hits, failure, detail
    SwitchOn = False
    Note label & ".mark", "begin"
    Set shape = Nothing
    Set activity = Nothing
    before = "unreadable"
    after = "unreadable"
    way = "none"
    failure = 0
    detail = ""
    On Error Resume Next
    Err.Clear
    Set shape = doc.Part.MainBody.Shapes.Item(name)
    Err.Clear
    If shape Is Nothing Then
        Note label, "not_found"
        Exit Function
    End If
    before = Flag(doc.Part.IsInactive(shape))
    Note label & ".inactive_before", before
    If before = "false" Then
        Note label, "already_on"
        Exit Function
    End If
    Set activity = ActivityOf(doc, name)
    If Not activity Is Nothing Then
        Err.Clear
        activity.Value = True
        If Err.Number = 0 Then way = "parameter"
        If Err.Number <> 0 Then Note label & ".parameter_error", Clean(Err.Description)
    End If
    Err.Clear
    after = Flag(doc.Part.IsInactive(shape))
    If after <> "false" Then
        Err.Clear
        doc.Part.Activate shape
        failure = Err.Number
        detail = Err.Description
        If failure = 0 Then way = "activate"
        Err.Clear
        after = "unreadable"
        after = Flag(doc.Part.IsInactive(shape))
    End If
    Err.Clear
    Note label & ".inactive_after", after
    Note label & ".by", way
    If failure <> 0 Then Note label & ".error_text", Clean(detail)
    If after = "false" Then
        Note label, "done"
        SwitchOn = True
    Else
        Note label, "failed"
    End If
End Function

Function ActivityOf(doc, name)
    Dim items, i, one, title, tail
    Set ActivityOf = Nothing
    tail = LCase("\" & name & "\Activity")
    On Error Resume Next
    Err.Clear
    Set items = doc.Part.Parameters
    For i = 1 To items.Count
        title = ""
        Set one = items.Item(i)
        title = LCase("\" & one.Name)
        If Right(title, Len(tail)) = tail Then
            Set ActivityOf = one
            Exit For
        End If
    Next
    Err.Clear
End Function

' The dimension of the edit. Target stays Nothing if there is not exactly one.
Sub Find(id, doc, wanted)
    Set Target = Nothing
    Way = "none"
    NameHits = 0
    ValueHits = 0
    On Error Resume Next
    Err.Clear
    ByMember id, doc
    If Err.Number <> 0 Then Set Target = Nothing
    Err.Clear
    If Not Target Is Nothing Then
        Way = "direct"
        Exit Sub
    End If
    If EditKind <> "sketch" Then ByName doc, wanted
    Err.Clear
End Sub

' Search the parameters that CATIA lists. First by the feature and the name of the dimension,
' then by the feature and the number. Only a single hit is taken.
Sub ByName(doc, wanted)
    Dim items, i, one, title, value, owner, tail, named, valued, mine, close
    Set named = Nothing
    Set valued = Nothing
    owner = LCase("\" & EditFeature & "\")
    tail = LCase("\" & EditRole)
    On Error Resume Next
    Err.Clear
    Set items = doc.Part.Parameters
    For i = 1 To items.Count
        title = ""
        value = Empty
        Set one = items.Item(i)
        title = LCase("\" & one.Name)
        value = one.Value
        Err.Clear
        mine = (EditFeature = "")
        If InStr(1, title, owner, 0) > 0 Then mine = True
        close = False
        If IsNumeric(value) Then close = (Abs(value - wanted) < 0.001)
        If mine And Right(title, Len(tail)) = tail Then
            NameHits = NameHits + 1
            Set named = one
        End If
        If mine And close And EditFeature <> "" Then
            ValueHits = ValueHits + 1
            Set valued = one
        End If
    Next
    Err.Clear
    If NameHits = 1 Then
        Set Target = named
        Way = "parameter_name"
    ElseIf NameHits = 0 And ValueHits = 1 Then
        Set Target = valued
        Way = "parameter_value"
    End If
End Sub

' The nth constraint of a sketch with this type and this value, in the order of the sketch.
Function NthConstraint(sketch, kind, wanted, nth)
    Dim i, constraint, value, hits
    Set NthConstraint = Nothing
    hits = 0
    For i = 1 To sketch.Constraints.Count
        Set constraint = sketch.Constraints.Item(i)
        If constraint.Type = kind Then
            value = Empty
            On Error Resume Next
            value = constraint.Dimension.Value
            Err.Clear
            On Error GoTo 0
            If Not IsEmpty(value) Then
                If Abs(value - wanted) < 0.001 Then
                    hits = hits + 1
                    If hits = nth Then Set NthConstraint = constraint.Dimension
                End If
            End If
        End If
    Next
    ValueHits = hits
End Function

' The edit of a part. If its dimension is not found, or holds another number than the list says,
' nothing is changed and the report says so.
Sub MakeEdit(id, doc)
    Dim value, failure, detail
    Note id & ".edit.mark", "begin"
    NoEdit = True
    If EditKind = "switch" Then
        If SwitchOn(id & ".switch", doc, EditFeature) Then
            NoEdit = False
            Edited = True
            Note id & ".edit", "done"
        Else
            Note id & ".edit", "not_switched"
        End If
        Exit Sub
    End If
    Find id, doc, EditFrom
    Note id & ".edit.by", Way
    Note id & ".edit.name_hits", Num(NameHits)
    Note id & ".edit.value_hits", Num(ValueHits)
    If Target Is Nothing Then
        Note id & ".edit", "not_found"
        Exit Sub
    End If
    value = Empty
    On Error Resume Next
    Err.Clear
    value = Target.Value
    Err.Clear
    On Error GoTo 0
    If Not IsNumeric(value) Or IsEmpty(value) Then
        Note id & ".edit", "not_readable"
        Exit Sub
    End If
    Note id & ".edit.from", Num(value)
    If Abs(value - EditFrom) > 0.001 Then
        Note id & ".edit", "other_value"
        Exit Sub
    End If
    On Error Resume Next
    Err.Clear
    Target.Value = EditTo
    failure = Err.Number
    detail = Err.Description
    Err.Clear
    On Error GoTo 0
    If failure <> 0 Then
        Note id & ".edit.error_number", Num(failure)
        Note id & ".edit.error_text", Clean(detail)
        Note id & ".edit", "refused"
        Exit Sub
    End If
    NoEdit = False
    Edited = True
    Note id & ".edit", "done"
End Sub

' The dimension as CATIA holds it now. For a sketch, all its distances in their order.
Sub ReadDimension(label, id, doc)
    Dim value, wanted
    If EditKind = "switch" Then Exit Sub
    value = "unreadable"
    wanted = EditFrom
    If Edited Then wanted = EditTo
    On Error Resume Next
    Err.Clear
    If EditKind = "sketch" Then
        value = Listed(doc.Part.MainBody.Shapes.Item(EditFeature).Sketch, 1)
    Else
        Find id, doc, wanted
        If Not Target Is Nothing Then value = Num(Target.Value)
    End If
    Note label & ".dim", value
    Err.Clear
End Sub

' Volume in mm3 and signed centroid in mm of the main body. Space Analysis first. Without it the
' product analysis gives a volume of all bodies and no centroid, and the report says so.
Sub Gauge(label, doc)
    Dim spa, reference, found, cog(2), detail
    SolidVolume = -1
    Centred = False
    found = -1
    On Error Resume Next
    Err.Clear
    Set spa = doc.GetWorkbench("SPAWorkbench")
    Set reference = doc.Part.CreateReferenceFromObject(doc.Part.MainBody)
    found = spa.GetMeasurable(reference).Volume
    If Err.Number <> 0 Then
        detail = Clean(Err.Description)
        Err.Clear
        Note label & ".measure_error", detail
        found = AnalyzeVolume(doc)
        If found >= 0 Then Note label & ".source", "analyze"
    Else
        Note label & ".source", "spa"
        If found < 1 Then found = found * 1000000000
        spa.GetMeasurable(reference).GetCOG cog
        If Err.Number = 0 Then Centred = True
    End If
    Err.Clear
    If found < 0 Then
        Note label & ".volume", "unmeasurable"
        Exit Sub
    End If
    SolidVolume = found
    Note label & ".volume", Num(found)
    If Centred Then
        CentreX = cog(0)
        CentreY = cog(1)
        CentreZ = cog(2)
        Note label & ".cog", Num(CentreX) & " " & Num(CentreY) & " " & Num(CentreZ)
    Else
        Note label & ".cog", "unmeasurable"
    End If
    Err.Clear
End Sub

' Measure first and write it down, then list what CATIA shows of the part.
Sub Look(label, doc, full)
    Dim part, bodies, body, shape, items, sketch, constraint, value, i, j
    Gauge label, doc
    On Error Resume Next
    Err.Clear
    Sheet = ""
    Set part = doc.Part
    value = "unreadable"
    value = Num(CATIA.Documents.Count)
    Jot label & ".documents", value
    value = "unreadable"
    value = Num(CATIA.Windows.Count)
    Jot label & ".windows", value
    value = "unreadable"
    value = Flag(doc.Saved)
    Jot label & ".saved_flag", value
    value = "unreadable"
    value = Clean(part.MainBody.Name)
    Jot label & ".main", value
    value = "unreadable"
    value = Flag(part.IsUpToDate(part.MainBody))
    Jot label & ".up_to_date", value
    Err.Clear
    Set bodies = part.Bodies
    For i = 1 To bodies.Count
        Set body = bodies.Item(i)
        value = "unreadable"
        value = Clean(body.Name)
        Jot label & ".b" & i & ".name", value
        value = "unreadable"
        value = Num(body.Shapes.Count)
        Jot label & ".b" & i & ".shapes", value
        Err.Clear
        For j = 1 To body.Shapes.Count
            Set shape = body.Shapes.Item(j)
            value = "unreadable"
            value = Clean(shape.Name)
            Jot label & ".b" & i & ".s" & j & ".name", value
            value = "unreadable"
            value = Flag(part.IsUpToDate(shape))
            Jot label & ".b" & i & ".s" & j & ".up_to_date", value
            value = "unreadable"
            value = Flag(part.IsInactive(shape))
            Jot label & ".b" & i & ".s" & j & ".inactive", value
            Err.Clear
        Next
    Next
    Err.Clear
    If full Then
        Set items = part.Parameters
        For i = 1 To items.Count
            value = "unreadable"
            value = Clean(items.Item(i).Name)
            Jot label & ".p" & i & ".name", value
            value = "unreadable"
            value = Clean(items.Item(i).ValueAsString())
            Jot label & ".p" & i & ".value", value
            Err.Clear
        Next
        Err.Clear
        Set items = part.Relations
        For i = 1 To items.Count
            value = "unreadable"
            value = Clean(items.Item(i).Name)
            Jot label & ".r" & i & ".name", value
            value = "unreadable"
            value = Clean(items.Item(i).Value)
            Jot label & ".r" & i & ".text", value
            Err.Clear
        Next
        Err.Clear
        For i = 1 To part.MainBody.Sketches.Count
            Set sketch = part.MainBody.Sketches.Item(i)
            value = "unreadable"
            value = Clean(sketch.Name)
            Jot label & ".k" & i & ".name", value
            For j = 1 To sketch.Constraints.Count
                Set constraint = sketch.Constraints.Item(j)
                value = "unreadable"
                value = Num(constraint.Type) & " " & Num(constraint.Mode) & " " & Num(constraint.Status)
                Jot label & ".k" & i & ".c" & j & ".type_mode_status", value
                value = "none"
                value = Num(constraint.Dimension.Value)
                Jot label & ".k" & i & ".c" & j & ".value", value
                Err.Clear
            Next
            Err.Clear
        Next
    End If
    Err.Clear
    Flush
End Sub

' The last measurement against the target of a state. A part without a solid in the file has no
' target before the first Update. A feature that stayed off is reported as that alone.
Sub Compare(id, state, aimedAt)
    Dim answer
    Want id, aimedAt
    If Not Aimed Then
        Note id & "." & state & ".fits", "no_target"
        Exit Sub
    End If
    answer = "yes"
    If SolidVolume < 0 Then
        answer = "not_measured"
    ElseIf Abs(SolidVolume - WantVolume) > @VOLUME@ Then
        answer = "no"
    ElseIf AimedCentre And Centred Then
        If Abs(CentreX - WantX) > @CENTRE@ Then answer = "no"
        If Abs(CentreY - WantY) > @CENTRE@ Then answer = "no"
        If Abs(CentreZ - WantZ) > @CENTRE@ Then answer = "no"
    ElseIf AimedCentre Then
        answer = "volume_only"
    End If
    Note id & "." & state & ".fits", answer
    If (answer = "no" Or answer = "not_measured") And Not NoSwitch Then Bad = True
End Sub

' A list is collected and written at once. A file is opened for every line that Note writes.
Sub Jot(key, value)
    Sheet = Sheet & key & "=" & value & Chr(10)
End Sub

Sub Flush()
    Dim stream, line
    If Sheet = "" Then Exit Sub
    Set stream = Fso.OpenTextFile(ReportPath, 8, True)
    For Each line In Split(Sheet, Chr(10))
        If line <> "" Then stream.WriteLine line
    Next
    stream.Close
    Sheet = ""
End Sub

' Words of CATIA on one line, in plain characters. What looks like a path ends the line there.
Function Clean(words)
    Dim i, code, letter, out, cut, line
    line = CStr(words)
    If Folder <> "" Then line = Replace(line, Folder, "(folder)", 1, -1, 1)
    out = ""
    For i = 1 To Len(line)
        letter = Mid(line, i, 1)
        code = AscW(letter)
        If code = 9 Or code = 10 Or code = 13 Then
            letter = " "
        ElseIf code < 32 Or code > 126 Then
            letter = "?"
        End If
        out = out & letter
    Next
    cut = InStr(1, out, ":\", 0)
    If cut > 1 Then out = Left(out, cut - 2) & "(path)"
    cut = InStr(1, out, "\\", 0)
    If cut > 0 Then out = Left(out, cut - 1) & "(path)"
    Clean = out
End Function
'''.strip('\n').replace('@VOLUME@', repr(VOLUME_TOL)).replace('@CENTRE@', repr(CENTRE_TOL)).split('\n')


SHARED = ('Fso, ReportPath, Folder, Stage, Reason, Current, Blocked, Session',
          'Bad, NoEdit, NoSwitch, Edited, Sheet, Target, Way, NameHits, ValueHits',
          'EditKind, EditFeature, EditRole, EditFrom, EditTo',
          'Aimed, AimedCentre, WantVolume, WantX, WantY, WantZ',
          'SolidVolume, Centred, CentreX, CentreY, CentreZ')


def script_lines(host, sizes):
    """The macro as lines. `sizes` has the bytes of each part: another file under its name is not opened."""
    need(host in HOSTS, 'unknown_host')
    chosen = listed_cases()
    need(set(sizes) == {c.key for c in chosen} and all(isinstance(n, int) and n > 0 for n in sizes.values()), 'sizes')
    ladder = ladder121.procedures(ladder121.script_lines(Design(), 'catia'))
    listing = ladder121.procedures(session2.body_lines())['Listed']
    head = ['Language="VBSCRIPT"',
            f"' catre third native session, DRAFT, schema {SCHEMA}, host {host}.",
            "' Written by tools/macro225.py. Read docs/MACRO-3.md before you run it.",
            "'",
            "' Run it in an empty CATIA V5 session with the unpacked archive as its folder.",
            f"' It opens {len(chosen)} small parts, one after another. For each it",
            "'   1. measures the solid and lists the tree before any Update,",
            "'   2. updates and measures, and where the list says so changes one dimension,",
            "'      updates and measures again,",
            "'   3. saves a copy, closes it, opens the copy and measures it.",
            "' Then it asks you to restart CATIA and to run it again. The second run opens",
            "' the copies, measures and closes them.",
            "' If the first part does not behave as it did in an earlier session, it stops.",
            "' A part that fails does not end the run. If CATIA crashes, start it again and",
            "' run the macro again: it skips the part that crashed.",
            "' It writes only into that folder. It changes no setting, deletes nothing and",
            "' overwrites nothing. The saved parts contain the folder path. Use a neutral",
            "' folder.",
            '',
            *(f'Dim {names}' for names in SHARED),
            '']
    host_part = [line.replace('Folder that holds the ladder parts and nothing else', 'Folder with the unpacked archive')
                 .replace('catre-ladder', 'catre-session3').replace('catre ladder', 'catre session 3') for line in ladder121.host_lines(host)]
    main = ['Sub CATMain()',
            '    Stage = "start"',
            '    Reason = ""',
            '    Blocked = False',
            '    Sheet = ""',
            '    Set Current = Nothing',
            '    Set Target = Nothing',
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
            '        Tell "Close all CATIA documents first, also the empty product that CATIA opens at start. " & "Nothing was done."',
            '        Exit Sub',
            '    End If',
            f'    ReportPath = Fso.BuildPath(Folder, "{REPORT}")',
            '    If Done("result=") Then',
            '        Tell "This folder holds a session that is over. Nothing was done."',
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
            "' The parts in the order of docs/SESSION-3.md.",
            'Sub FirstRun()']
    main += [f'    Run "{c.key.lower()}", "{c.key}.CATPart", {sizes[c.key]}' for c in chosen]
    main += ['    If Blocked Then',
             '        Note "s" & Session & ".result", "blocked"',
             '        Tell "A part could not be closed. Close it without saving, then run the macro again."',
             f'    ElseIf Not Held("{rules()[0].causes[0].lower()}") Then',
             '        Note "first", "stopped"',
             '        Note "result", "stopped"',
             '        Tell "Stopped. The first part is known, and it did not behave as before. " & "The other parts were not opened. Zip the folder and send it."',
             '    Else',
             '        Note "first", "complete"',
             '        Tell "First run done. Close CATIA, start it again with no document open, " & "and run this macro again with the same folder."',
             '    End If',
             'End Sub',
             '',
             "' The saves of the first run, in a session that was started after it.",
             'Sub SecondRun()']
    main += [f'    Again "{c.key.lower()}", "{saved(c.key)}"' for c in chosen]
    main += ['    If Blocked Then',
             '        Note "s" & Session & ".result", "blocked"',
             '        Tell "A part could not be closed. Close it without saving, then run the macro again."',
             '    Else',
             '        Note "result", "complete"',
             '        Tell "Done. Zip the folder and send it."',
             '    End If',
             'End Sub',
             '',
             "' Files in the folder that belong neither to the archive nor to this macro. A list of messages",
             "' and screenshots may lie there.",
             'Function Strangers()',
             '    Dim file, name, known',
             '    Strangers = 0',
             '    For Each file In Fso.GetFolder(Folder).Files',
             '        name = LCase(file.Name)',
             '        known = False',
             f'        If name = "{REPORT}" Or name = "{TEXT.lower()}" Then known = True',
             f'        If name = "{HOSTS["catia"].lower()}" Or name = "{HOSTS["wsh"].lower()}" Then known = True',
             '        If Left(name, 3) = "s3_" Or Left(name, 7) = "message" Or Left(name, 6) = "screen" Then known = True',
             f'        If InStr(1, "|{"|".join(c.key.lower()+".catpart" for c in chosen)}|", "|" & name & "|", 0) > 0 Then known = True',
             '        If Not known Then Strangers = Strangers + 1',
             '    Next',
             'End Function',
             '']
    main += tables(chosen)+body_lines()+['']+listing+['']
    for name in FROM_LADDER:
        main += ladder[name]+['']
    tail = ['CATMain'] if host == 'wsh' else []
    return head+host_part+['']+main[:-1]+([''] if tail else [])+tail


def emit(host, sizes):
    """The macro as bytes. ASCII with CRLF, as CATIA and cscript read it."""
    return ('\r\n'.join(script_lines(host, sizes))+'\r\n').encode('ascii')


# ---------------------------------------------------------------- the archive

def readme(parts):
    lines = ['catre, third native session for CATIA V5. DRAFT, not released.', '',
             'Read docs/MACRO-3.md in https://github.com/MLYengineering/catre before you run anything.', '',
             '1. Unpack this archive into a new empty folder with a neutral name.',
             '2. Start CATIA V5 outside PLM. Close every document, also the empty product',
             '   that CATIA opens at start.',
             f'3. Run {HOSTS["catia"]} (Tools, Macro, Macros) and enter the folder.',
             '4. If CATIA shows a message: note its text and the last line of',
             f'   {REPORT} in a file messages.txt in the folder. Then confirm it.',
             '5. When it says "First run done": close CATIA, start it again, close every',
             '   document and run the macro again with the same folder.',
             '6. When it says "Done" or "Stopped": zip the folder and send it.', '',
             'If CATIA crashes or hangs: end it, start it again and run the macro again with',
             'the same folder. It skips the part that crashed.', '',
             'None of these parts was ever opened in CATIA, except the first. CATIA may warn,',
             'refuse or crash on them. That is part of the test. Have nothing unsaved.', '',
             'The macro changes no setting, deletes nothing and overwrites nothing. The saved',
             'parts contain the folder path.', '', 'SHA-256 of the parts:']
    lines += [f'{sha256(raw).hexdigest()}  {name}' for name, raw in parts.items()]
    return ('\r\n'.join(lines)+'\r\n').encode('ascii')


def sound(key, found):
    """What the offline checks of session225 must not say. Leads of public parts do not stop an archive."""
    need(found.get('reads_back', True) and found.get('opens_as_asked', True) and not found.get('inputs_off_the_rule'), f'{key}_does_not_pass_its_checks')


def kit():
    """Name -> bytes of everything a tester gets."""
    with TemporaryDirectory() as tmp:
        for key, found in session225.build(tmp).items():
            sound(key, found)
        parts = {f'{key}.CATPart': (Path(tmp)/f'{key}.CATPart').read_bytes() for key in session225.ORDER}
    sizes = {name[:-8]: len(raw) for name, raw in parts.items()}
    return {**parts, **{name: emit(host, sizes) for host, name in HOSTS.items()}, TEXT: readme(parts)}


def pack(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr, info.create_system, info.compress_type = 0o644 << 16, 3, zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return out.getvalue()


def bundle(folder):
    folder = Path(folder).resolve()
    need(not folder.is_relative_to(ROOT), 'not_into_the_repository')
    folder.mkdir(parents=True, exist_ok=True)
    need(not (folder/BUNDLE).exists(), 'archive_exists')
    files = kit()
    raw = pack(files)
    write_new(folder/BUNDLE, raw)
    macro = files[HOSTS['catia']]
    return dict(archive=BUNDLE, bytes=len(raw), sha256=sha256(raw).hexdigest(), entries=len(files), parts=len(session225.ORDER), macro_bytes=len(macro),
                macro_lines=macro.count(b'\r\n'), catia_tested=False)


# ---------------------------------------------------------------- a returned folder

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


def known_numbers(case):
    """[(volume, states or None for any, what it says)]: wrong numbers that tell one failure from another."""
    after_edit = ('edited', 'final', 'fresh')
    out = [(volume, None, why) for volume, why in case.wrong.items()]
    for sentence in re.split(r'(?<=\.) (?=[A-Z])', case.note):
        hit = re.match(r'([\d,]+(?:\.\d+)?)[ :]', sentence)
        if hit:
            states = ('updated',) if 'before the edit' in sentence else after_edit if 'after the edit' in sentence else None
            out.append((float(hit.group(1).replace(',', '')), states, sentence))
    if case.edit:
        said = case.note if case.note.startswith('the volume stays') else ''
        out.append((case.before[0], after_edit, said or 'the volume of before: the edit did not reach the solid'))
    return out


def measured(obs, prefix):
    volume = number(obs.get(prefix+'.volume'))
    parts = [number(p) for p in obs.get(prefix+'.cog', '').split()]
    return volume, parts if len(parts) == 3 and None not in parts else None


def weigh(case, obs, state, edited):
    """One state of a part against its target, in words and with a flag: True, False, or None if nothing decides."""
    prefix = f'{case.key.lower()}.{state}'
    volume, centre = measured(obs, prefix)
    want = target(case, state, edited)
    out = dict(volume=volume, centroid=centre, target_volume=want and want[0], target_centroid=list(want[1]) if want and want[1] else None, dimension=obs.get(prefix+'.dim'), says=None)
    if not any(k.startswith(prefix+'.') for k in obs):
        return dict(out, holds=None, text='not reached')
    if want is None:
        if volume is None or abs(volume) <= VOLUME_TOL:
            return dict(out, holds=True, text='no solid, as the file holds none')
        return dict(out, holds=None, text=f'{volume:,.3f} mm3, though the file holds no solid')
    if volume is None:
        return dict(out, holds=False, text=f'no solid measured, {want[0]:,.3f} expected')
    text = f'{volume:,.3f} mm3'
    if abs(volume-want[0]) > VOLUME_TOL:
        says = next((why for v, states, why in known_numbers(case) if abs(v-volume) <= VOLUME_TOL and abs(v-want[0]) > VOLUME_TOL and (states is None or state in states)), None)
        return dict(out, holds=False, says=says, text=f'{text}, {want[0]:,.3f} expected'+(f'. {says}' if says else ''))
    if want[1] is None:
        return dict(out, holds=True, text=f'{text}, right. No target for the centroid'+(f', read {tuple(round(c, 4) for c in centre)}' if centre else ''))
    if centre is None:
        return dict(out, holds=None, text=f'{text}, right. The centroid was not measured')
    if any(abs(a-b) > CENTRE_TOL for a, b in zip(centre, want[1])):
        return dict(out, holds=False, text=f'{text}, right, but the centroid is {tuple(round(c, 4) for c in centre)} and not {tuple(round(c, 4) for c in want[1])}')
    return dict(out, holds=True, text=f'{text}, right, centroid too')


STEPS = (('open', 'open'), ('switch', 'switch on'), ('update', 'Update'), ('edit', 'edit'), ('edit_update', 'Update after the edit'), ('save', 'save'), ('reopen', 'reopen'))
NO_EDIT = dict(not_found='its dimension was not found', other_value='its dimension holds another number than the list', not_readable='its dimension could not be read',
               refused='CATIA did not take the new number', not_tried='not tried, because a step before it failed', not_switched='the feature could not be switched on')


def read_case(case, obs):
    k = case.key.lower()
    edited = obs.get(k+'.edit') == 'done'
    states = {}
    for state in STATES:
        if state != 'edited' or case.edit:
            states[state] = weigh(case, obs, state, edited)
    for state in ('edited',) if 'edited' in states and not edited else ():
        states[state] = dict(states[state], holds=None, text='no edit: '+NO_EDIT.get(obs.get(k+'.edit'), 'not reached'))
    steps = {}
    for key, name in STEPS:
        if f'{k}.{key}' in obs or f'{k}.{key}.mark' in obs:
            steps[name] = dict(said=obs.get(f'{k}.{key}', 'begun and never ended'), by=obs.get(f'{k}.{key}.by'), seconds=number(obs.get(f'{k}.{key}.seconds')),
                               error=obs.get(f'{k}.{key}.error_text') or obs.get(f'{k}.{key}.parameter_error'))
    end = obs.get(k+'.end') or ('skipped' if k+'.skip' in obs else 'crashed' if k+'.begin' in obs else 'not run')
    broken = [name for key, name in STEPS if steps.get(name, {}).get('said') in ('failed', 'target_exists', 'begun and never ended')]
    off = [s for s in STATES if s in states and states[s]['holds'] is False]
    if end in ('skipped', 'not run'):
        result = end
    elif end == 'crashed':
        result = 'crashed'
    elif steps.get('switch on', {}).get('said') not in (None, 'done') and case.switched:
        result = 'not switched on'
    elif end == 'stopped' or broken or off:
        result = 'failed'
    elif case.edit and not edited:
        result = 'edit not made'
    elif obs.get(f'f_{k}.end') != 'complete':
        result = 'held, restart open'
    elif any(s['holds'] is None for s in states.values()):
        result = 'held as far as measured'
    else:
        result = 'held'
    first = f'step: {broken[0]}' if broken else None
    if off and (not broken or STATES.index(off[0]) < {'open': 0, 'switch on': 1, 'Update': 1, 'edit': 2, 'Update after the edit': 2, 'save': 3, 'reopen': 3}[broken[0]]):
        first = f'{WHEN[off[0]]}'
    return dict(case=case.key, form=case.form, decides=case.decides, result=result, end=end, skipped_because=obs.get(k+'.skip'), macro_says=obs.get(k+'.verdict'), first_deviation=first,
                after_restart=obs.get(f'f_{k}.end') or obs.get(f'f_{k}.skip') or 'not run', edit=list(case.edit) or None, edit_said=obs.get(k+'.edit') if case.edit else None,
                steps=steps, states=states, error=obs.get(k+'.error_text'), shapes=shapes(obs, k))


def shapes(obs, k):
    """The features CATIA listed last in the first run, with what it says of each."""
    for state in ('final', 'edited', 'updated', 'opened'):
        out, i = [], 1
        while f'{k}.{state}.b{i}.name' in obs:
            j = 1
            while f'{k}.{state}.b{i}.s{j}.name' in obs:
                p = f'{k}.{state}.b{i}.s{j}'
                out.append(dict(body=obs[f'{k}.{state}.b{i}.name'], name=obs[p+'.name'], up_to_date=obs.get(p+'.up_to_date'), inactive=obs.get(p+'.inactive')))
                j += 1
            i += 1
        if out:
            return dict(state=state, listed=out)
    return None


def slow(rows):
    """Steps that took much longer than the same step of the other parts. A window may have waited there."""
    out = []
    for _, name in STEPS:
        times = sorted((r['steps'][name]['seconds'], r['case']) for r in rows if r['steps'].get(name, {}).get('seconds') is not None)
        if len(times) >= 3:
            middle = times[len(times)//2][0]
            out += [dict(case=k, step=name, seconds=t, usual=middle) for t, k in times if t > max(10., 4*middle)]
    return out


def judge(obs):
    rows = [read_case(case, obs) for case in listed_cases()]
    texts = {r.code: r.why for r in rules()}
    for row in rows:
        row['skipped_why'] = texts.get(row['skipped_because'], row['skipped_because'])
    groups = {}
    for row in rows:
        groups.setdefault(row['result'], []).append(row['case'])
    return dict(schema=SCHEMA, host=obs.get('host'), sessions=[dict(run=obs.get(f's{i}.run'), release=f"V{obs.get(f's{i}.catia.version')}R{obs.get(f's{i}.catia.release')} SP{obs.get(f's{i}.catia.service_pack')}")
                                                               for i in range(1, 1000) if f's{i}.session' in obs],
                first_run=obs.get('first', 'not complete'), result=obs.get('result', 'not complete'), groups=groups, cases=rows, slow_steps=slow(rows))


def files(folder):
    """What the files themselves say. A stand-in saves text, so only containers that differ from their input count."""
    folder, out = Path(folder), {}
    listed = {}
    if (folder/TEXT).is_file():
        listed = {name: digest for digest, name in re.findall(r'^([0-9a-f]{64})  (\S+)\r?$', (folder/TEXT).read_text(encoding='ascii', errors='replace'), re.M)}
    for key in session225.ORDER:
        source, save, row = folder/f'{key}.CATPart', folder/saved(key), {}
        if source.is_file():
            row['input_as_sent'] = sha256(source.read_bytes()).hexdigest() == listed[source.name] if source.name in listed else None
        if save.is_file():
            raw = save.read_bytes()
            row.update(saved_bytes=len(raw), container=raw[:7] == b'V5_CFV2', differs_from_input=not source.is_file() or raw != source.read_bytes())
            if row['container']:
                row['update_error_at'] = update_errors(raw)
        out[key] = row
    return out


def update_errors(raw):
    """Names of the rows in which CATIA left `__UpdateError`, or why they could not be read."""
    from tools import rows172
    try:
        doc, out = rows172.Spec(rows172.specification(raw)), []
        for i in range(len(doc.spans)):
            o = doc.row(i)[0]
            if any(f['name'] == '__UpdateError' for f in o['fields']):
                out.append(next((str(f['value']) for f in o['fields'] if f['name'] == 'MMAlias' and f['value']), o['kind']))
        return out
    except Exception as exc:                # a reader that fails on a native save is a gap of ours and no finding
        return f'not read: {type(exc).__name__}'


def check(folder):
    """Read a folder that the macro filled. No path of the tester is reported."""
    folder = Path(folder)
    need(folder.is_dir() and (folder/REPORT).is_file(), 'not_a_session_folder')
    need(all(p.stat().st_size <= LIMIT for p in folder.iterdir() if p.is_file() and p.suffix.lower() in ('.catpart', '.txt')), 'file_too_large')
    found = judge(parse_report((folder/REPORT).read_text(encoding='ascii', errors='replace')))
    found['files'] = files(folder)
    saves = [f for f in found['files'].values() if 'saved_bytes' in f]
    found['saves_are_catia_containers'] = bool(saves) and all(f['container'] and f['differs_from_input'] for f in saves)
    found['messages_noted_by_hand'] = sorted(p.name for p in folder.iterdir() if p.name.lower().startswith(('message', 'screen')))
    return found


def words(found):
    """The report for a person."""
    lines = [f"Third session. First run: {found['first_run']}. Result: {found['result']}. "+', '.join(f"{s['run']} {s['release']}" for s in found['sessions']),
             'The saves are CATIA containers.' if found.get('saves_are_catia_containers') else 'NO PROOF OF A CATIA RUN: not every save is a container that differs from its input.',
             *(f'{name}: {" ".join(keys)}' for name, keys in found['groups'].items()), '']
    for row in found['cases']:
        lines.append(f"{row['case']}  {row['result']}"+(f" ({row['skipped_why']})" if row['skipped_because'] else '')+f"  | {row['decides']}")
        if row['result'] in ('skipped', 'not run'):
            continue
        if row['first_deviation']:
            lines.append(f"    first deviation: {row['first_deviation']}")
        opened = row['steps'].get('open', {}).get('said')
        lines.append(f"    opened: {'yes' if opened == 'done' else 'no, '+str(opened)}")
        lines += [f'    {WHEN[state]}: {s["text"]}'+(f' [reads {s["dimension"]}]' if s['dimension'] else '') for state, s in row['states'].items()]
        lines += [f"    {name}: {s['said']}"+(f", by {s['by']}" if s['by'] else '')+(f". CATIA says: {s['error']}" if s['error'] else '')
                  for name, s in row['steps'].items() if s['error'] or s['by'] or s['said'] not in ('done',)]
        if row['error'] and not any(s['error'] for s in row['steps'].values()):
            lines.append(f"    error: {row['error']}")
        errors = found.get('files', {}).get(row['case'], {}).get('update_error_at')
        if errors:
            lines.append(f"    __UpdateError in the save: {errors if isinstance(errors, str) else ', '.join(errors)}")
    if found['slow_steps']:
        lines += ['', 'Steps that took unusually long. A message of CATIA may have waited there:']
        lines += [f"    {s['case']} {s['step']}: {s['seconds']:g} s, usual {s['usual']:g} s" for s in found['slow_steps']]
    noted = found.get('messages_noted_by_hand')
    lines += ['', 'A save without an error is no clean save: CATIA can warn and raise nothing. '
              + (f'Read what the tester noted: {", ".join(noted)}.' if noted else 'The tester noted no message. Ask whether there was none.')]
    return '\n'.join(lines)


def plan():
    out = []
    for case in listed_cases():
        edit = edit_of(case)
        out.append(dict(case=case.key, switch_on_first=case.switched or None, edit=edit and dict(feature=edit.feature, role=edit.role, old=edit.old, new=edit.new, by=edit.kind, through=list(edit.reach)),
                        skipped_if=[f'{r.code}: {r.when} of {" ".join(r.causes)}' for r in rules() if case.key in r.skips]))
    return out


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = cli.add_subparsers(dest='command', required=True)
    sub.add_parser('bundle', help='build the archive into a folder outside the repository').add_argument('folder', type=Path)
    c = sub.add_parser('check', help='read a returned folder')
    c.add_argument('folder', type=Path)
    c.add_argument('--json', action='store_true')
    sub.add_parser('plan', help='what the macro does with each part')
    args = cli.parse_args(argv)
    try:
        if args.command == 'bundle':
            print(json.dumps(bundle(args.folder), indent=1))
        elif args.command == 'plan':
            print('\n'.join(json.dumps(row) for row in plan()))
        else:
            found = check(args.folder)
            print(json.dumps(found, indent=1, allow_nan=False) if args.json else words(found))
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read or create the file')
    return 0


if __name__ == '__main__':
    sys.exit(main())
