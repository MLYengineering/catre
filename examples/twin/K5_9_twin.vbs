Language="VBSCRIPT"
' catre native twin of K5.9, schema catre.twin/1, host wsh.
' Written by tools/twin93.py. Read docs/TWIN.md before you run it.
'
' In an empty CATIA V5 session this macro
'   1. builds a 140 x 80 x 16 mm plate with a centred R15 pocket, 10 mm deep,
'   2. saves it, reopens it and saves five more states of the same part,
'   3. writes twin_report.txt with measurements of each state.
' It writes only into the empty folder that you name. It changes no setting,
' deletes nothing, overwrites nothing and opens no document of yours.
' It first builds up to three scratch parts and closes them unsaved.
' The saved parts contain the folder path. Use a neutral folder.

Dim Fso, Report, Folder, Stage, Reason, DimScale, Finished, VolumeSource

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
    VolumeSource = ""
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
    If Fso.GetFolder(Folder).Files.Count <> 0 Then
        Tell "The folder is not empty. Nothing was done."
        Exit Sub
    End If
    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Then
        Tell "The folder is not empty. Nothing was done."
        Exit Sub
    End If
    If CATIA.Documents.Count <> 0 Then
        Tell "Close all CATIA documents first. Nothing was done."
        Exit Sub
    End If
    Set Report = Fso.CreateTextFile(Fso.BuildPath(Folder, "twin_report.txt"), False)
    Note "schema", "catre.twin/1"
    Note "host", "wsh"
    Note "design", "140.0 80.0 16.0 15.0 10.0 18.0"
    On Error Resume Next
    RunAll
    On Error GoTo 0
    If Finished Then
        Note "result", "complete"
    Else
        If Reason = "" Then Reason = "operation_failed"
        Note "result", "stopped"
        Note "stage", Stage
        Note "reason", Reason
    End If
    Report.Close
    If Finished Then
        Tell "Done. Six parts and twin_report.txt are in the folder."
    Else
        Tell "Stopped at " & Stage & ". Close any open part without saving. Do not retry."
    End If
End Sub

Sub RunAll()
    Dim direction
    Stage = "system"
    Note "catia.version", Num(CATIA.SystemConfiguration.Version)
    Note "catia.release", Num(CATIA.SystemConfiguration.Release)
    Note "catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)
    direction = ProbeDirection()
    Note "probe.direction", Num(direction)
    BuildFirst direction
    Trial "resave"
    Trial "pending"
    Reopen
    Trial "updated"
    Trial "pocket_off"
    Trial "all_off"
    Finished = True
End Sub

' The pocket must cut upwards from Z = 0 into the plate. Which orientation
' value does that is observed on scratch parts, so the saved twin is built once.
Function ProbeDirection()
    Dim candidate, doc, removed, key
    ProbeDirection = -2
    For candidate = -1 To 1
        If ProbeDirection = -2 Then
            key = "probe.orientation_" & candidate
            If candidate < 0 Then key = "probe.default"
            Set doc = CATIA.Documents.Add("Part")
            removed = TryBuild(doc, candidate)
            If removed < 0 Then
                If Stage <> "probe.pocket_update" Then Halt "build_failed"
            End If
            Stage = "probe.close"
            doc.Close
            Note key, Num(removed)
            If Abs(removed - 0.03944522025991649) < 0.0001 Then ProbeDirection = candidate
        End If
    Next
    Stage = "probe"
    If ProbeDirection = -2 Then Halt "pocket_direction"
End Function

Function TryBuild(doc, direction)
    On Error Resume Next
    Err.Clear
    TryBuild = -1
    TryBuild = BuildPlate(doc, direction, "probe")
    If Err.Number <> 0 Then TryBuild = -1
    Err.Clear
End Function

Function BuildPlate(doc, direction, label)
    Dim part, body, sketch, factory, axis, cs, radius, circle, pad, pocket, block, frame(8)
    Dim l1, l2, l3, l4, p1, p2, p3, p4, p5, p6, p7, p8
    Set part = doc.Part
    Set body = part.MainBody
    frame(0) = 0.0
    frame(1) = 0.0
    frame(2) = 0.0
    frame(3) = 1.0
    frame(4) = 0.0
    frame(5) = 0.0
    frame(6) = 0.0
    frame(7) = 1.0
    frame(8) = 0.0

    Stage = label & ".sketch_block"
    Set sketch = body.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Block"
    sketch.SetAbsoluteAxisData frame
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set axis = sketch.AbsoluteAxis
    axis.HorizontalReference.ReportName = 1
    axis.VerticalReference.ReportName = 2
    Set l1 = factory.CreateLine(-70.0, -40.0, 70.0, -40.0)
    l1.ReportName = 3
    Set l2 = factory.CreateLine(70.0, -40.0, 70.0, 40.0)
    l2.ReportName = 4
    Set l3 = factory.CreateLine(70.0, 40.0, -70.0, 40.0)
    l3.ReportName = 5
    Set l4 = factory.CreateLine(-70.0, 40.0, -70.0, -40.0)
    l4.ReportName = 6
    Set p1 = factory.CreatePoint(-70.0, -40.0)
    p1.ReportName = 7
    Set p2 = factory.CreatePoint(70.0, -40.0)
    p2.ReportName = 8
    Set p3 = factory.CreatePoint(70.0, -40.0)
    p3.ReportName = 9
    Set p4 = factory.CreatePoint(70.0, 40.0)
    p4.ReportName = 10
    Set p5 = factory.CreatePoint(70.0, 40.0)
    p5.ReportName = 11
    Set p6 = factory.CreatePoint(-70.0, 40.0)
    p6.ReportName = 12
    Set p7 = factory.CreatePoint(-70.0, 40.0)
    p7.ReportName = 13
    Set p8 = factory.CreatePoint(-70.0, -40.0)
    p8.ReportName = 14
    l1.StartPoint = p1
    l1.EndPoint = p2
    l2.StartPoint = p3
    l2.EndPoint = p4
    l3.StartPoint = p5
    l3.EndPoint = p6
    l4.StartPoint = p7
    l4.EndPoint = p8
    Set cs = sketch.Constraints
    cs.AddBiEltCst 2, part.CreateReferenceFromObject(p1), part.CreateReferenceFromObject(p8)
    cs.AddBiEltCst 2, part.CreateReferenceFromObject(p2), part.CreateReferenceFromObject(p3)
    cs.AddBiEltCst 2, part.CreateReferenceFromObject(p4), part.CreateReferenceFromObject(p5)
    cs.AddBiEltCst 2, part.CreateReferenceFromObject(p6), part.CreateReferenceFromObject(p7)
    sketch.CloseEdition
    part.InWorkObject = body
    part.Update

    Stage = label & ".pad"
    Set pad = part.ShapeFactory.AddNewPad(sketch, 16.0)
    pad.Name = "Pad_Block"
    part.Update
    block = SolidVolume(doc)

    Stage = label & ".sketch_circle"
    Set sketch = body.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Circle"
    sketch.SetAbsoluteAxisData frame
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set axis = sketch.AbsoluteAxis
    axis.HorizontalReference.ReportName = 1
    axis.VerticalReference.ReportName = 2
    Set circle = factory.CreateClosedCircle(0.0, 0.0, 15.0)
    circle.CenterPoint = axis.Origin
    circle.ReportName = 3
    Set radius = sketch.Constraints.AddMonoEltCst(14, part.CreateReferenceFromObject(circle))
    radius.Mode = 0
    sketch.CloseEdition
    part.InWorkObject = body
    part.Update

    Stage = label & ".pocket"
    Set pocket = part.ShapeFactory.AddNewPocket(sketch, 10.0)
    pocket.Name = "Pocket_Circle"
    If direction >= 0 Then pocket.DirectionOrientation = direction
    Stage = label & ".pocket_update"
    part.Update
    BuildPlate = 1 - SolidVolume(doc) / block
End Function

Sub BuildFirst(direction)
    Dim doc, removed, value
    Stage = "first.create"
    Set doc = CATIA.Documents.Add("Part")
    Note "first.part_number_set", Flag(SetPartNumber(doc))
    removed = BuildPlate(doc, direction, "first")
    Stage = "first.check"
    Note "first.removed", Num(removed)
    If Abs(removed - 0.03944522025991649) >= 0.0001 Then Halt "volume_mismatch"
    value = RadiusConstraint(doc).Dimension.Value
    DimScale = 0
    If Abs(value - 15.0) < 0.001 Then DimScale = 1
    If Abs(value - 30.0) < 0.001 Then DimScale = 2
    If DimScale = 0 Then Halt "dimension_mismatch"
    Note "first.dimension_scale", Num(DimScale)
    Note "volume_source", VolumeSource
    Stage = "first.measure"
    Snapshot "first", doc
    Stage = "first.save"
    doc.SaveAs Fso.BuildPath(Folder, "twin_first.CATPart")
    Stage = "first.close"
    doc.Close
End Sub

' Every trial starts from the first save and ends in a file of its own.
Sub Trial(label)
    Dim doc, part, pad, pocket, radius
    Stage = label & ".open"
    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "twin_first.CATPart"))
    Set part = doc.Part
    Set pad = part.MainBody.Shapes.Item("Pad_Block")
    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")
    Set radius = RadiusConstraint(doc)
    Stage = label & ".edit"
    Select Case label
        Case "pending"
            radius.Dimension.Value = 18.0 * DimScale
        Case "updated"
            radius.Dimension.Value = 18.0 * DimScale
            part.Update
        Case "pocket_off"
            part.Inactivate pocket
            part.Update
        Case "all_off"
            part.Inactivate pocket
            part.Inactivate pad
            part.Update
    End Select
    Stage = label & ".measure"
    Snapshot label, doc
    Stage = label & ".save"
    doc.SaveAs Fso.BuildPath(Folder, "twin_" & label & ".CATPart")
    Stage = label & ".close"
    doc.Close
End Sub

' Does opening the pending save trigger an update by itself?
Sub Reopen()
    Dim doc
    Stage = "pending_reopened.open"
    Set doc = CATIA.Documents.Open(Fso.BuildPath(Folder, "twin_pending.CATPart"))
    Stage = "pending_reopened.measure"
    Snapshot "pending_reopened", doc
    Stage = "pending_reopened.close"
    doc.Close
End Sub

Function RadiusConstraint(doc)
    Dim cs
    Set cs = doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch.Constraints
    If cs.Count <> 1 Then Halt "radius_missing_or_ambiguous"
    If cs.Item(1).Type <> 14 Then Halt "radius_missing_or_ambiguous"
    Set RadiusConstraint = cs.Item(1)
End Function

Function SetPartNumber(doc)
    On Error Resume Next
    Err.Clear
    SetPartNumber = False
    doc.Product.PartNumber = "Part1"
    If Err.Number = 0 Then SetPartNumber = True
    Err.Clear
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

' A reading that fails is written as unreadable. It never stops a save.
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
Function CircleRadius(sketch)
    Dim i, found
    On Error Resume Next
    Err.Clear
    CircleRadius = -1
    For i = 1 To sketch.GeometricElements.Count
        found = -1
        found = sketch.GeometricElements.Item(i).Radius
        If found > 0 Then CircleRadius = found
    Next
    Err.Clear
End Function

Sub Note(key, value)
    Report.WriteLine key & "=" & value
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

Sub Halt(code)
    Reason = code
    Err.Raise 51
End Sub

CATMain
