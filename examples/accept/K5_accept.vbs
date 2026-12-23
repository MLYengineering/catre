Language="VBSCRIPT"
' catre acceptance run for a generated K5 part, schema catre.accept/1, host wsh.
' Written by tools/accept106.py. Read docs/ACCEPT.md before you run it.
'
' In an empty CATIA V5 session this macro
'   1. opens the one generated part that lies alone in its folder,
'   2. reads the tree and measures the solid before and after an update,
'   3. stops unless the radius of the pocket is a driving dimension of 15 mm,
'   4. changes it to 18 mm, updates, saves a copy, reopens the copy and measures,
'   5. writes accept_report.txt line by line, so a crash leaves the last step on record.
' Run it a second time after a restart of CATIA. It then measures the saved copy
' in the fresh session and writes accept_restart.txt.
' It writes only into the folder of the part. It changes no setting, deletes
' nothing and overwrites nothing. It opens only a file that has the byte size
' of a generated test part, and the copy that it saved itself.
' The saved copies contain the folder path. Use a neutral folder.

Dim Fso, ReportPath, Folder, Original, Stage, Reason, DimScale, Finished, VolumeSource

Dim CATIA
Set CATIA = GetObject(, "CATIA.Application")

Function Ask()
    Ask = ""
    If WScript.Arguments.Count >= 1 Then Ask = WScript.Arguments(0)
End Function

Sub Tell(text)
    WScript.Echo text
End Sub

Sub CATMain()
    Dim files, restart, failure, detail
    Stage = "start"
    Reason = ""
    Finished = False
    VolumeSource = ""
    DimScale = 0
    Set Fso = CreateObject("Scripting.FileSystemObject")
    Original = Ask()
    If Original = "" Then
        Tell "No file given. Nothing was done."
        Exit Sub
    End If
    If Not Fso.FileExists(Original) Then
        Tell "The file does not exist. Nothing was done."
        Exit Sub
    End If
    If LCase(Fso.GetExtensionName(Original)) <> "catpart" Then
        Tell "The file is not a CATPart. Nothing was done."
        Exit Sub
    End If
    If LCase(Left(Fso.GetFileName(Original), 7)) = "accept_" Then
        Tell "Name the generated part, not a copy that this macro saved. Nothing was done."
        Exit Sub
    End If
    If Not KnownSize(Fso.GetFile(Original).Size) Then
        Tell "The file has not the size of a generated test part. Nothing was done."
        Exit Sub
    End If
    Folder = Fso.GetParentFolderName(Original)
    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Then
        Tell "The part must lie alone in its folder. Nothing was done."
        Exit Sub
    End If
    If CATIA.Documents.Count <> 0 Then
        Tell "Close all CATIA documents first. Nothing was done."
        Exit Sub
    End If
    files = Fso.GetFolder(Folder).Files.Count
    restart = False
    If files = 1 Then
        ReportPath = Fso.BuildPath(Folder, "accept_report.txt")
    ElseIf files = 4 And FirstRunComplete() Then
        restart = True
        ReportPath = Fso.BuildPath(Folder, "accept_restart.txt")
    Else
        Tell "The part must lie alone in its folder, or beside one complete first run. Nothing was done."
        Exit Sub
    End If
    Note "schema", "catre.accept/1"
    Note "host", "wsh"
    Note "design", "140.0 80.0 16.0 15.0 10.0 18.0"
    Note "phase", Phase(restart)
    On Error Resume Next
    If restart Then
        RunRestart
    Else
        RunFirst
    End If
    failure = Err.Number
    detail = Err.Description
    On Error GoTo 0
    If Finished Then
        Note "result", "complete"
    Else
        If Reason = "" Then Reason = "operation_failed"
        Note "result", "stopped"
        Note "stage", Stage
        Note "reason", Reason
        Note "error_number", Num(failure)
        Note "error_text", Clean(detail)
    End If
    If Not Finished Then
        Tell "Stopped at " & Stage & ". Close any open part without saving. Do not retry. Send the report."
    ElseIf restart Then
        Tell "Done. Send accept_report.txt and accept_restart.txt."
    Else
        Tell "Done. Send accept_report.txt. For the fresh session check restart CATIA and run this macro again."
    End If
End Sub

Function KnownSize(bytes)
    KnownSize = False
    If bytes = 60818 Then KnownSize = True
    If bytes = 63281 Then KnownSize = True
    If bytes = 63418 Then KnownSize = True
    If bytes = 66727 Then KnownSize = True
End Function

Function Phase(restart)
    Phase = "first"
    If restart Then Phase = "restart"
End Function

' A second run needs the files of a complete first run and nothing else.
Function FirstRunComplete()
    Dim stream, text
    FirstRunComplete = False
    If Not Fso.FileExists(Fso.BuildPath(Folder, "accept_edited.CATPart")) Then Exit Function
    If Not Fso.FileExists(Fso.BuildPath(Folder, "accept_reopened.CATPart")) Then Exit Function
    If Not Fso.FileExists(Fso.BuildPath(Folder, "accept_report.txt")) Then Exit Function
    Set stream = Fso.OpenTextFile(Fso.BuildPath(Folder, "accept_report.txt"), 1)
    text = stream.ReadAll
    stream.Close
    If InStr(text, "result=complete") > 0 Then FirstRunComplete = True
End Function

Sub System()
    Stage = "system"
    Note "catia.version", Num(CATIA.SystemConfiguration.Version)
    Note "catia.release", Num(CATIA.SystemConfiguration.Release)
    Note "catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)
End Sub

Sub RunFirst()
    Dim doc, part, radius, value
    System
    Note "file.bytes", Num(Fso.GetFile(Original).Size)
    Stage = "open"
    Mark "open"
    Set doc = CATIA.Documents.Open(Original)
    Note "open", "done"
    Stage = "tree"
    Mark "tree"
    Set part = doc.Part
    Note "tree.shapes", Size(part, True)
    Note "tree.sketches", Size(part, False)
    Note "tree.pad", Flag(Has(part, "Pad_Block"))
    Note "tree.pocket", Flag(Has(part, "Pocket_Circle"))
    Snapshot "opened", doc
    If Not Has(part, "Pad_Block") Then Halt "feature_missing"
    If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"
    Stage = "first_update"
    Mark "first_update"
    part.Update
    Note "first_update", "done"
    Snapshot "updated", doc
    Note "volume_source", VolumeSource
    Stage = "radius"
    Set radius = RadiusConstraint(doc)
    If radius.Mode <> 0 Then Halt "radius_not_driving"
    value = radius.Dimension.Value
    If Abs(value - 15.0) < 0.001 Then DimScale = 1
    If Abs(value - 30.0) < 0.001 Then DimScale = 2
    If DimScale = 0 Then Halt "dimension_mismatch"
    Note "dimension_scale", Num(DimScale)
    Stage = "edit"
    Mark "edit"
    radius.Dimension.Value = 18.0 * DimScale
    Note "edit", "done"
    Snapshot "pending", doc
    Stage = "edit_update"
    Mark "edit_update"
    part.Update
    Note "edit_update", "done"
    Snapshot "edited", doc
    Stage = "save"
    Mark "save"
    doc.SaveAs Fso.BuildPath(Folder, "accept_edited.CATPart")
    Note "save", "done"
    Stage = "close"
    doc.Close
    Stage = "reopen"
    Mark "reopen"
    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "accept_edited.CATPart"))
    Note "reopen", "done"
    Snapshot "reopened", doc
    Stage = "reopen_update"
    Mark "reopen_update"
    doc.Part.Update
    Note "reopen_update", "done"
    Snapshot "reopened_updated", doc
    ' Saved once more, so that closing never asks a question.
    Stage = "resave"
    Mark "resave"
    doc.SaveAs Fso.BuildPath(Folder, "accept_reopened.CATPart")
    Note "resave", "done"
    Stage = "reopen_close"
    doc.Close
    Finished = True
End Sub

' After a restart of CATIA. The saved copy is opened in the fresh session.
Sub RunRestart()
    Dim doc
    System
    Stage = "fresh_open"
    Mark "fresh_open"
    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "accept_edited.CATPart"))
    Note "fresh_open", "done"
    Snapshot "fresh", doc
    Stage = "fresh_update"
    Mark "fresh_update"
    doc.Part.Update
    Note "fresh_update", "done"
    Snapshot "fresh_updated", doc
    Note "volume_source", VolumeSource
    Stage = "fresh_save"
    Mark "fresh_save"
    doc.SaveAs Fso.BuildPath(Folder, "accept_fresh.CATPart")
    Note "fresh_save", "done"
    Stage = "fresh_close"
    doc.Close
    Finished = True
End Sub

Function Has(part, name)
    Dim found
    On Error Resume Next
    Err.Clear
    Has = False
    Set found = part.MainBody.Shapes.Item(name)
    If Err.Number = 0 Then Has = True
    Err.Clear
End Function

Function Size(part, shapes)
    On Error Resume Next
    Err.Clear
    Size = "unreadable"
    If shapes Then
        Size = Num(part.MainBody.Shapes.Count)
    Else
        Size = Num(part.MainBody.Sketches.Count)
    End If
    Err.Clear
End Function

Function RadiusConstraint(doc)
    Dim cs
    Set cs = doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch.Constraints
    If cs.Count <> 1 Then Halt "radius_missing_or_ambiguous"
    If cs.Item(1).Type <> 14 Then Halt "radius_missing_or_ambiguous"
    Set RadiusConstraint = cs.Item(1)
End Function

' Volume of the main body. Space Analysis first. Without it the product
' analysis is used for every reading, so ratios stay within one source.
Function SolidVolume(doc)
    Dim found
    found = -1
    If VolumeSource <> "analyze" Then
        found = SpaVolume(doc)
        If found >= 0 Then VolumeSource = "spa"
    End If
    If VolumeSource <> "spa" Then
        found = AnalyzeVolume(doc)
        If found >= 0 Then VolumeSource = "analyze"
    End If
    If found < 0 Then Err.Raise 51
    SolidVolume = found
End Function

Function SpaVolume(doc)
    Dim spa, reference
    On Error Resume Next
    Err.Clear
    SpaVolume = -1
    Set spa = doc.GetWorkbench("SPAWorkbench")
    Set reference = doc.Part.CreateReferenceFromObject(doc.Part.MainBody)
    SpaVolume = spa.GetMeasurable(reference).Volume
    If Err.Number <> 0 Then SpaVolume = -1
    Err.Clear
End Function

Function AnalyzeVolume(doc)
    On Error Resume Next
    Err.Clear
    AnalyzeVolume = -1
    AnalyzeVolume = doc.Product.Analyze.Volume
    If Err.Number <> 0 Then AnalyzeVolume = -1
    Err.Clear
End Function

' A reading that fails is written as unreadable. It never stops the run.
Sub Snapshot(label, doc)
    Dim part, pad, pocket, sketch, radius, value
    On Error Resume Next
    Err.Clear
    Set part = doc.Part
    Set pad = part.MainBody.Shapes.Item("Pad_Block")
    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")
    Set sketch = pocket.Sketch
    Set radius = sketch.Constraints.Item(1)
    value = "unreadable"
    value = Num(sketch.Constraints.Count)
    Note label & ".constraints", value
    value = "unreadable"
    value = Num(radius.Type)
    Note label & ".constraint_type", value
    value = "unreadable"
    value = Num(radius.Mode)
    Note label & ".constraint_mode", value
    value = "unreadable"
    value = Num(radius.Status)
    Note label & ".constraint_status", value
    value = "unreadable"
    value = Num(radius.Dimension.Value)
    Note label & ".dimension", value
    value = "unreadable"
    value = Num(CircleRadius(sketch))
    Note label & ".circle_radius", value
    value = "unreadable"
    value = Num(pad.FirstLimit.Dimension.Value)
    Note label & ".pad_height", value
    value = "unreadable"
    value = Num(pocket.FirstLimit.Dimension.Value)
    Note label & ".pocket_depth", value
    value = "unreadable"
    value = Flag(part.IsUpToDate(sketch))
    Note label & ".sketch_up_to_date", value
    value = "unreadable"
    value = Flag(part.IsUpToDate(pad))
    Note label & ".pad_up_to_date", value
    value = "unreadable"
    value = Flag(part.IsUpToDate(pocket))
    Note label & ".pocket_up_to_date", value
    value = "unreadable"
    value = Flag(part.IsInactive(pad))
    Note label & ".pad_inactive", value
    value = "unreadable"
    value = Flag(part.IsInactive(pocket))
    Note label & ".pocket_inactive", value
    Measure label, doc
    Err.Clear
End Sub

Sub Measure(label, doc)
    Dim spa, reference, volume, cog(2)
    On Error Resume Next
    Err.Clear
    volume = SolidVolume(doc)
    If Err.Number <> 0 Then
        Note label & ".volume", "unmeasurable"
    Else
        Note label & ".volume", Num(volume)
        Set spa = doc.GetWorkbench("SPAWorkbench")
        Set reference = doc.Part.CreateReferenceFromObject(doc.Part.MainBody)
        spa.GetMeasurable(reference).GetCOG cog
        If Err.Number <> 0 Then
            Note label & ".cog", "unmeasurable"
        Else
            Note label & ".cog", Num(cog(0)) & " " & Num(cog(1)) & " " & Num(cog(2))
        End If
    End If
    Err.Clear
End Sub

' The circle is found by its Radius property. Element names depend on the language.
Function CircleOf(sketch)
    Dim i, found, element
    Set CircleOf = Nothing
    On Error Resume Next
    Err.Clear
    For i = 1 To sketch.GeometricElements.Count
        found = -1
        Set element = sketch.GeometricElements.Item(i)
        found = element.Radius
        If found > 0 Then Set CircleOf = element
    Next
    Err.Clear
End Function

Function CircleRadius(sketch)
    Dim circle
    CircleRadius = -1
    Set circle = CircleOf(sketch)
    If Not circle Is Nothing Then CircleRadius = circle.Radius
End Function

' Each line is written and closed at once. A crash keeps what was written.
Sub Note(key, value)
    Dim stream
    Set stream = Fso.OpenTextFile(ReportPath, 8, True)
    stream.WriteLine key & "=" & value
    stream.Close
End Sub

Sub Mark(label)
    Note "mark." & label, "begin"
End Sub

' CStr follows the regional settings. The report always uses a decimal point.
Function Num(value)
    Num = Replace(CStr(value), ",", ".")
End Function

Function Flag(value)
    If value Then
        Flag = "true"
    Else
        Flag = "false"
    End If
End Function

' A message of CATIA without line breaks and without the folder.
Function Clean(text)
    Clean = Replace(Replace(CStr(text), Chr(13), " "), Chr(10), " ")
    If Folder <> "" Then Clean = Replace(Clean, Folder, "(folder)")
End Function

Sub Halt(code)
    Reason = code
    Err.Raise 51
End Sub

CATMain
