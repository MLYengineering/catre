Language="VBSCRIPT"
' catre ladder of generated parts, schema catre.ladder/1, host wsh.
' Written by tools/ladder121.py. Read docs/LADDER.md before you run it.
'
' In an empty CATIA V5 session this macro opens, one after another, every
' ladder part that lies in the folder you name. For each part it
'   1. reads the tree and measures the solid as the file stored it,
'   2. updates and measures again,
'   3. where the pocket has a driving radius, changes it from 15 to 18 mm,
'      updates and measures,
'   4. saves a copy and closes it.
' A part that fails does not end the run. The next part is tried.
' Every step is written to ladder_report.txt before it starts. If CATIA crashes, start
' CATIA again and run the macro again: it skips the part that crashed.
' It writes only into that folder. It changes no setting, deletes nothing and
' overwrites nothing. It opens only files with the names and byte sizes of the
' ladder parts. The folder may hold the unpacked archive and nothing else.

Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session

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
    Stage = "start"
    Reason = ""
    Finished = False
    Blocked = False
    VolumeSource = ""
    Set Current = Nothing
    Set Fso = CreateObject("Scripting.FileSystemObject")
    Folder = Ask()
    If Folder = "" Then
        Tell "No folder given. Nothing was done."
        Exit Sub
    End If
    If Not Fso.FolderExists(Folder) Then
        Tell "The folder does not exist. Nothing was done."
        Exit Sub
    End If
    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Then
        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."
        Exit Sub
    End If
    If CATIA.Documents.Count <> 0 Then
        Tell "Close all CATIA documents first. Nothing was done."
        Exit Sub
    End If
    ReportPath = Fso.BuildPath(Folder, "ladder_report.txt")
    If Parts() = 0 Or Fso.GetFolder(Folder).Files.Count <> Parts() + Written() Then
        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."
        Exit Sub
    End If
    If Done("result=complete") Then
        Tell "This folder holds a complete run. Nothing was done."
        Exit Sub
    End If
    If Not Fso.FileExists(ReportPath) Then
        Note "schema", "catre.ladder/1"
        Note "host", "wsh"
        Note "design", "140.0 80.0 16.0 15.0 10.0 18.0"
    End If
    Session = Sessions() + 1
    Note "s" & Session & ".session", "begin"
    Note "s" & Session & ".catia.version", Num(CATIA.SystemConfiguration.Version)
    Note "s" & Session & ".catia.release", Num(CATIA.SystemConfiguration.Release)
    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)
    Rung "l1", "L1_block.CATPart", False, False
    Rung "l2", "L2_through.CATPart", True, False
    Rung "l3", "L3_blind.CATPart", True, False
    Rung "k513", "K5_13.CATPart", True, True
    Rung "k512", "K5_12.CATPart", True, True
    Rung "k511", "K5_11.CATPart", True, True
    Rung "k59", "K5_9.CATPart", True, True
    Note "s" & Session & ".volume_source", VolumeSource
    If Blocked Then
        Note "s" & Session & ".result", "blocked"
        Tell "A part could not be closed. Close it without saving, then run the macro again."
    Else
        Note "result", "complete"
        Tell "Done. Send ladder_report.txt."
    End If
End Sub

' One part. An error inside ends this part and not the run.
Sub Rung(id, file, pocket, radius)
    Dim path, failure, detail
    path = Fso.BuildPath(Folder, file)
    If Not Fso.FileExists(path) Then Exit Sub
    If Blocked Then Exit Sub
    If Done(id & ".begin=") Then
        If Not Done(id & ".end=") Then Note id & ".end", "crashed"
        Exit Sub
    End If
    Reason = ""
    Stage = "start"
    Set Current = Nothing
    Note id & ".begin", Num(Fso.GetFile(path).Size)
    On Error Resume Next
    RungBody id, path, pocket, radius
    failure = Err.Number
    detail = Err.Description
    On Error GoTo 0
    If failure = 0 Then
        Note id & ".end", "complete"
    Else
        If Reason = "" Then Reason = "operation_failed"
        Note id & ".stage", Stage
        Note id & ".reason", Reason
        Note id & ".error_number", Num(failure)
        Note id & ".error_text", Clean(detail)
        Park id
        Note id & ".end", "stopped"
    End If
End Sub

Sub RungBody(id, path, pocket, radius)
    Dim doc, part, constraint, value, scale
    Stage = "open"
    Note id & ".mark.open", "begin"
    Set doc = CATIA.Documents.Open(path)
    Set Current = doc
    Note id & ".open", "done"
    Stage = "tree"
    Set part = doc.Part
    Note id & ".tree.shapes", Size(part, True)
    Note id & ".tree.sketches", Size(part, False)
    Note id & ".tree.pad", Flag(Has(part, "Pad_Block"))
    Note id & ".tree.pocket", Flag(Has(part, "Pocket_Circle"))
    Snapshot id & ".opened", doc
    If Not Has(part, "Pad_Block") Then Halt "feature_missing"
    If pocket Then
        If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"
    End If
    Stage = "first_update"
    Note id & ".mark.first_update", "begin"
    part.Update
    Note id & ".first_update", "done"
    Snapshot id & ".updated", doc
    If radius Then
        Stage = "radius"
        Set constraint = RadiusConstraint(doc)
        If constraint.Mode <> 0 Then Halt "radius_not_driving"
        value = constraint.Dimension.Value
        scale = 0
        If Abs(value - 15.0) < 0.001 Then scale = 1
        If Abs(value - 30.0) < 0.001 Then scale = 2
        If scale = 0 Then Halt "dimension_mismatch"
        Note id & ".dimension_scale", Num(scale)
        Stage = "edit"
        Note id & ".mark.edit", "begin"
        constraint.Dimension.Value = 18.0 * scale
        Note id & ".edit", "done"
        Snapshot id & ".pending", doc
        Stage = "edit_update"
        Note id & ".mark.edit_update", "begin"
        part.Update
        Note id & ".edit_update", "done"
        Snapshot id & ".edited", doc
    End If
    Stage = "save"
    Note id & ".mark.save", "begin"
    doc.SaveAs Fso.BuildPath(Folder, "ladder_" & id & ".CATPart")
    Note id & ".save", "done"
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' After a failure the open part is saved under its own name and closed,
' so that the next part starts in an empty session.
Sub Park(id)
    On Error Resume Next
    If Not Current Is Nothing Then
        Current.SaveAs Fso.BuildPath(Folder, "ladder_" & id & "_stopped.CATPart")
        Current.Close
    End If
    Err.Clear
    Set Current = Nothing
    If CATIA.Documents.Count <> 0 Then
        Blocked = True
        Note id & ".left_open", "true"
    End If
End Sub

' Ladder parts in the folder. A part with another byte size counts as a stranger.
Function Parts()
    Parts = 0
    Parts = Parts + Known("L1_block.CATPart", 53027)
    Parts = Parts + Known("L2_through.CATPart", 62551)
    Parts = Parts + Known("L3_blind.CATPart", 62600)
    Parts = Parts + Known("K5_13.CATPart", 63418)
    Parts = Parts + Known("K5_12.CATPart", 63281)
    Parts = Parts + Known("K5_11.CATPart", 60818)
    Parts = Parts + Known("K5_9.CATPart", 60818)
End Function

Function Known(file, bytes)
    Dim path
    Known = 0
    path = Fso.BuildPath(Folder, file)
    If Not Fso.FileExists(path) Then Exit Function
    If Fso.GetFile(path).Size = bytes Then Known = 1
End Function

' Files that an earlier run of this macro wrote, and the files of the archive.
Function Written()
    Written = Exists(ReportPath)
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_l1.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_l1_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_l2.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_l2_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_l3.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_l3_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k513.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k513_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k512.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k512_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k511.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k511_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k59.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_k59_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "K5_ladder.CATScript"))
    Written = Written + Exists(Fso.BuildPath(Folder, "K5_ladder.vbs"))
    Written = Written + Exists(Fso.BuildPath(Folder, "README.txt"))
End Function

Function Exists(path)
    Exists = 0
    If Fso.FileExists(path) Then Exists = 1
End Function

Function Text()
    Dim stream
    Text = ""
    If Not Fso.FileExists(ReportPath) Then Exit Function
    Set stream = Fso.OpenTextFile(ReportPath, 1)
    If Not stream.AtEndOfStream Then Text = stream.ReadAll
    stream.Close
End Function

Function Done(mark)
    Done = (InStr(Chr(10) & Text(), Chr(10) & mark) > 0)
End Function

Function Sessions()
    Sessions = UBound(Split(Text(), ".session=begin"))
    If Sessions < 0 Then Sessions = 0
End Function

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
