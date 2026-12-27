Language="VBSCRIPT"
' catre harvest of native features, schema catre.harvest/1, host wsh.
' Written by tools/harvest130.py. Read docs/HARVEST.md before you run it.
'
' In an empty CATIA V5 session this macro builds, one after another,
' 28 small parts with one feature each. It saves every part four times:
'   built, with one dimension changed and not yet updated, updated, and
'   with the feature switched off.
' It opens no file. A part that fails does not end the run.
' Every step is written to harvest_report.txt before it starts. If CATIA crashes, start
' CATIA again and run the macro again: it skips the part that crashed.
' It writes only into the folder that you name. It changes no setting, deletes
' nothing and overwrites nothing. The saved parts contain the folder path. Use
' a neutral folder.

Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session
Dim Direction, CurrentId, Pad, Pocket, Hole, Extra, Tool, ToolPad, Param, Feature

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
    Direction = -1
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
    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Or Strangers() <> 0 Then
        Tell "The folder must be empty or hold an earlier run of this macro. Nothing was done."
        Exit Sub
    End If
    If CATIA.Documents.Count <> 0 Then
        Tell "Close all CATIA documents first. Nothing was done."
        Exit Sub
    End If
    ReportPath = Fso.BuildPath(Folder, "harvest_report.txt")
    If Done("result=complete") Then
        Tell "This folder holds a complete run. Nothing was done."
        Exit Sub
    End If
    If Not Fso.FileExists(ReportPath) Then
        Note "schema", "catre.harvest/1"
        Note "host", "wsh"
    End If
    Session = Sessions() + 1
    Note "s" & Session & ".session", "begin"
    Note "s" & Session & ".catia.version", Num(CATIA.SystemConfiguration.Version)
    Note "s" & Session & ".catia.release", Num(CATIA.SystemConfiguration.Release)
    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)
    Probe
    Specimen "pad_len"
    Specimen "pad_second"
    Specimen "pad_sym"
    Specimen "twin_pad"
    Specimen "pocket_depth"
    Specimen "pocket_through"
    Specimen "circle_radius"
    Specimen "plate_big"
    Specimen "hole_blind"
    Specimen "hole_depth"
    Specimen "hole_v"
    Specimen "hole_through"
    Specimen "hole_cbore"
    Specimen "hole_csink"
    Specimen "hole_cdrill"
    Specimen "hole_taper"
    Specimen "hole_thread"
    Specimen "hole_moved"
    Specimen "shaft"
    Specimen "pattern_rect"
    Specimen "mirror"
    Specimen "boolean_add"
    Specimen "boolean_remove"
    Specimen "fillet"
    Specimen "chamfer"
    Specimen "shell"
    Specimen "sketch_cst"
    Specimen "formula"
    Note "s" & Session & ".volume_source", VolumeSource
    If Blocked Then
        Note "s" & Session & ".result", "blocked"
        Tell "A part could not be closed. Close it without saving, then run the macro again."
    Else
        Note "result", "complete"
        Tell "Done. Send harvest_report.txt and, if you can, the saved parts."
    End If
End Sub

' Files in the folder that this macro did not write. The two macro files may lie there.
Function Strangers()
    Dim file, name
    Strangers = 0
    For Each file In Fso.GetFolder(Folder).Files
        name = LCase(file.Name)
        If name <> "harvest_report.txt" And name <> "k_harvest.catscript" And name <> "k_harvest.vbs" Then
            If Left(name, 2) <> "h_" Or Right(name, 8) <> ".catpart" Then Strangers = Strangers + 1
        End If
    Next
End Function

' Which orientation of a pocket cuts into the plate of the first run. Once per session.
' Without an answer the default of CATIA is kept and the volumes show the result.
Sub Probe()
    Dim candidate, doc, removed, found
    On Error Resume Next
    found = False
    For candidate = -1 To 1
        If Not found Then
            Err.Clear
            removed = -1
            Set doc = CATIA.Documents.Add("Part")
            removed = BuildPlate(doc, candidate, "probe", True)
            If Err.Number <> 0 Then removed = -1
            Err.Clear
            doc.Close
            Note "s" & Session & ".probe" & (candidate + 1), Num(removed)
            If Abs(removed - 0.03944522025991649) < 0.0001 Then
                Direction = candidate
                found = True
            End If
        End If
    Next
    Err.Clear
    Note "s" & Session & ".direction", Num(Direction)
End Sub

' One part. An error inside ends this part and not the run.
Sub Specimen(id)
    Dim failure, detail
    If Blocked Then Exit Sub
    If Done(id & ".begin=") Then
        If Not Done(id & ".end=") Then Note id & ".end", "crashed"
        Exit Sub
    End If
    Reason = ""
    Stage = "start"
    CurrentId = id
    Set Current = Nothing
    Set Feature = Nothing
    Note id & ".begin", "1"
    On Error Resume Next
    SpecimenBody id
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

Sub SpecimenBody(id)
    Dim doc
    Stage = "new"
    Set doc = CATIA.Documents.Add("Part")
    Set Current = doc
    Stage = "make"
    Note id & ".mark.make", "begin"
    Make id, doc
    doc.Part.Update
    Note id & ".make", "done"
    Keep id, "built", doc
    Stage = "edit"
    Note id & ".mark.edit", "begin"
    Edit id, doc
    Note id & ".edit", "done"
    ' Saved before any Update: the pending state.
    Keep id, "pending", doc
    Stage = "update"
    Note id & ".mark.update", "begin"
    doc.Part.Update
    Note id & ".update", "done"
    Keep id, "updated", doc
    Stage = "off"
    Note id & ".mark.off", "begin"
    If Feature Is Nothing Then Halt "no_feature"
    doc.Part.Inactivate Feature
    doc.Part.Update
    Note id & ".off", "done"
    Keep id, "off", doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' Measure the part and save it under the name of its state.
Sub Keep(id, label, doc)
    Note id & "." & label & ".shapes", Size(doc.Part, True)
    Measure id & "." & label, doc
    doc.SaveAs Fso.BuildPath(Folder, "h_" & id & "_" & label & ".CATPart")
    Note id & "." & label & ".saved", "done"
End Sub

' After a failure the open part is saved under its own name and closed,
' so that the next part starts in an empty session.
Sub Park(id)
    On Error Resume Next
    If Not Current Is Nothing Then
        Current.SaveAs Fso.BuildPath(Folder, "h_" & id & "_stopped.CATPart")
        Current.Close
    End If
    Err.Clear
    Set Current = Nothing
    If CATIA.Documents.Count <> 0 Then
        Blocked = True
        Note id & ".left_open", "true"
    End If
End Sub

' Build the part of one specimen. Feature becomes what is switched off at the end.
Sub Make(id, doc)
    Select Case id
        Case "pad_len"
            Set Pad = Base(doc)
            Set Feature = Pad
        Case "pad_second"
            Set Pad = Base(doc)
            Pad.SecondLimit.Dimension.Value = 5.0
            Set Feature = Pad
        Case "pad_sym"
            Set Pad = Base(doc)
            Pad.IsSymmetric = True
            Set Feature = Pad
        Case "twin_pad"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "pocket_depth"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "pocket_through"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "circle_radius"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "plate_big"
            Set Pocket = Plate(doc, 100.0, 60.0, 30.0, 25.0, 12.0)
            Set Feature = Pocket
        Case "hole_blind"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Feature = Hole
        Case "hole_depth"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Feature = Hole
        Case "hole_v"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.BottomType = 1
            Hole.BottomAngle.Value = 120.0
            Set Feature = Hole
        Case "hole_through"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.BottomLimit.LimitMode = 2
            Set Feature = Hole
        Case "hole_cbore"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 2
            Hole.HeadDiameter.Value = 18.0
            Hole.HeadDepth.Value = 5.0
            Set Feature = Hole
        Case "hole_csink"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 3
            Hole.HeadAngle.Value = 90.0
            Hole.HeadDepth.Value = 3.0
            Set Feature = Hole
        Case "hole_cdrill"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 4
            Hole.HeadDiameter.Value = 18.0
            Hole.HeadDepth.Value = 5.0
            Hole.HeadAngle.Value = 120.0
            Set Feature = Hole
        Case "hole_taper"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 1
            Set Feature = Hole
        Case "hole_thread"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Diameter.Value = 8.376
            Hole.ThreadingMode = 0
            Hole.ThreadDiameter.Value = 10.0
            Hole.ThreadPitch.Value = 1.5
            Hole.ThreadDepth.Value = 8.0
            Set Feature = Hole
        Case "hole_moved"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Feature = Hole
        Case "shaft"
            Set Extra = Ring(doc)
            Set Feature = Extra
        Case "pattern_rect"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Extra = doc.Part.ShapeFactory.AddNewRectPattern(Hole, 3, 2, 15.0, 10.0, 1, 1, doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneYZ), doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneZX), True, True, 0.0)
            Extra.Name = "Pattern_Test"
            Set Feature = Extra
        Case "mirror"
            Set Pad = Slab(doc, 10.0, -30.0, 60.0, 30.0, 20.0, "Block")
            Set Extra = doc.Part.ShapeFactory.AddNewMirror(doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneYZ))
            Extra.Name = "Mirror_Test"
            Set Feature = Extra
        Case "boolean_add"
            Set Pad = Base(doc)
            Set Tool = SecondBody(doc, 30.0)
            Set Extra = doc.Part.ShapeFactory.AddNewAdd(Tool)
            Set Feature = Extra
        Case "boolean_remove"
            Set Pad = Base(doc)
            Set Tool = SecondBody(doc, 10.0)
            Set Extra = doc.Part.ShapeFactory.AddNewRemove(Tool)
            Set Feature = Extra
        Case "fillet"
            Set Pad = Base(doc)
            Set Extra = doc.Part.ShapeFactory.AddNewSolidEdgeFilletWithConstantRadius(doc.Part.CreateReferenceFromName(""), 1, 3.0)
            Extra.AddObjectToFillet doc.Part.CreateReferenceFromBRepName("RSur:(Face:(Brp:(Pad_Block;2);None:();Cf11:());WithTemporaryBody;WithoutBuildError;WithSelectingFeatureSupport;MFBRepVersion_CXR15)", Pad)
            Extra.Name = "Fillet_Test"
            Set Feature = Extra
        Case "chamfer"
            Set Pad = Base(doc)
            Set Extra = doc.Part.ShapeFactory.AddNewChamfer(doc.Part.CreateReferenceFromName(""), 0, 1, 0, 2.0, 45.0)
            Extra.AddElementToChamfer doc.Part.CreateReferenceFromBRepName("RSur:(Face:(Brp:(Pad_Block;2);None:();Cf11:());WithTemporaryBody;WithoutBuildError;WithSelectingFeatureSupport;MFBRepVersion_CXR15)", Pad)
            Extra.Name = "Chamfer_Test"
            Set Feature = Extra
        Case "shell"
            Set Pad = Base(doc)
            Set Extra = doc.Part.ShapeFactory.AddNewShell(doc.Part.CreateReferenceFromBRepName("RSur:(Face:(Brp:(Pad_Block;2);None:();Cf11:());WithTemporaryBody;WithoutBuildError;WithSelectingFeatureSupport;MFBRepVersion_CXR15)", Pad), 2.0, 0.0)
            Extra.Name = "Shell_Test"
            Set Feature = Extra
        Case "sketch_cst"
            Set Pad = Constrained(doc)
            Set Feature = Pad
        Case "formula"
            Set Pad = Base(doc)
            Set Param = doc.Part.Parameters.CreateDimension("Height", "LENGTH", 20.0)
            Set Extra = doc.Part.Relations.CreateFormula("Formula_Height", "", Pad.FirstLimit.Dimension, "Height")
            Set Feature = Pad
        Case Else
            Halt "unknown_specimen"
    End Select
End Sub

' Change one dimension of the part. No Update follows here.
Sub Edit(id, doc)
    Select Case id
        Case "pad_len"
            Pad.FirstLimit.Dimension.Value = 25.0
        Case "pad_second"
            Pad.SecondLimit.Dimension.Value = 8.0
        Case "pad_sym"
            Pad.FirstLimit.Dimension.Value = 25.0
        Case "twin_pad"
            Pad.FirstLimit.Dimension.Value = 20.0
        Case "pocket_depth"
            Pocket.FirstLimit.Dimension.Value = 12.0
        Case "pocket_through"
            Pocket.FirstLimit.LimitMode = 2
        Case "circle_radius"
            RadiusConstraint(doc).Dimension.Value = RadiusConstraint(doc).Dimension.Value * 1.2
        Case "plate_big"
            Pocket.Sketch.Constraints.Item(1).Dimension.Value = Pocket.Sketch.Constraints.Item(1).Dimension.Value * 1.2
        Case "hole_blind"
            Hole.Diameter.Value = 12.0
        Case "hole_depth"
            Hole.BottomLimit.Dimension.Value = 14.0
        Case "hole_v"
            Hole.Diameter.Value = 12.0
        Case "hole_through"
            Hole.Diameter.Value = 12.0
        Case "hole_cbore"
            Hole.HeadDepth.Value = 7.0
        Case "hole_csink"
            Hole.HeadDepth.Value = 4.0
        Case "hole_cdrill"
            Hole.HeadDepth.Value = 7.0
        Case "hole_taper"
            Hole.Diameter.Value = 12.0
        Case "hole_thread"
            Hole.ThreadDepth.Value = 9.0
        Case "hole_moved"
            Hole.SetOrigin 20.0, 10.0, 0.0
        Case "shaft"
            Extra.FirstAngle.Value = 270.0
        Case "pattern_rect"
            Extra.FirstDirectionRepartition.InstancesCount.Value = 4
        Case "mirror"
            Pad.FirstLimit.Dimension.Value = 25.0
        Case "boolean_add"
            ToolPad.FirstLimit.Dimension.Value = 35.0
        Case "boolean_remove"
            ToolPad.FirstLimit.Dimension.Value = 15.0
        Case "fillet"
            Extra.Radius.Value = 4.0
        Case "chamfer"
            Extra.Length1.Value = 3.0
        Case "shell"
            Extra.InternalThickness.Value = 3.0
        Case "sketch_cst"
            Param.Dimension.Value = 110.0
        Case "formula"
            Param.Value = 25.0
        Case Else
            Halt "unknown_specimen"
    End Select
End Sub

' A rectangle on the plane XY from x1, y1 to x2, y2, padded by height.
Function Slab(doc, x1, y1, x2, y2, height, tag)
    Dim part, sketch, factory, made
    Set part = doc.Part
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_" & tag
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine x1, y1, x2, y1
    factory.CreateLine x2, y1, x2, y2
    factory.CreateLine x2, y2, x1, y2
    factory.CreateLine x1, y2, x1, y1
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewPad(sketch, height)
    made.Name = "Pad_" & tag
    part.Update
    Set Slab = made
End Function

' The block of most specimens: 100 x 60 x 20 mm, centred on the origin.
Function Base(doc)
    Set Base = Slab(doc, -50.0, -30.0, 50.0, 30.0, 20.0, "Block")
End Function

' The design of the first run with other numbers. hx and hy are half the sides.
Function Plate(doc, hx, hy, height, radius, depth)
    Dim part, sketch, factory, circle, constraint, made
    Set part = doc.Part
    Set Pad = Slab(doc, -hx, -hy, hx, hy, height, "Block")
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Circle"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set circle = factory.CreateClosedCircle(0.0, 0.0, radius)
    circle.CenterPoint = sketch.AbsoluteAxis.Origin
    Set constraint = sketch.Constraints.AddMonoEltCst(14, part.CreateReferenceFromObject(circle))
    constraint.Mode = 0
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewPocket(sketch, depth)
    made.Name = "Pocket_Circle"
    If Direction >= 0 Then made.DirectionOrientation = Direction
    part.Update
    Set Plate = made
End Function

' A blind Hole from the plane XY at x, y. If it removes nothing it is reversed.
Function NewHole(doc, x, y, depth)
    Dim part, before, made
    Set part = doc.Part
    before = SolidVolume(doc)
    Set made = part.ShapeFactory.AddNewHoleFromPoint(x, y, 0.0, _
        part.CreateReferenceFromObject(part.OriginElements.PlaneXY), depth)
    made.Name = "Hole_Test"
    made.Type = 0
    made.BottomType = 0
    made.Diameter.Value = 10.0
    part.Update
    If before - SolidVolume(doc) < before * 0.000001 Then
        made.Reverse
        part.Update
        Note CurrentId & ".hole_reversed", "true"
    End If
    Set NewHole = made
End Function

' A profile from x 10 to 30 and y 0 to 20, turned about the vertical axis of the sketch.
Function Ring(doc)
    Dim part, sketch, factory, made
    Set part = doc.Part
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Ring"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine 10.0, 0.0, 30.0, 0.0
    factory.CreateLine 30.0, 0.0, 30.0, 20.0
    factory.CreateLine 30.0, 20.0, 10.0, 20.0
    factory.CreateLine 10.0, 20.0, 10.0, 0.0
    sketch.CenterLine = factory.CreateLine(0.0, 0.0, 0.0, 40.0)
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewShaft(sketch)
    made.Name = "Shaft_Test"
    part.Update
    Set Ring = made
End Function

' A second body with a block of 40 x 40 mm of the given height. The main body stays current.
Function SecondBody(doc, height)
    Dim part, sketch, factory, made
    Set part = doc.Part
    Set made = part.Bodies.Add()
    made.Name = "Body_Tool"
    Set sketch = made.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Tool"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine -20.0, -20.0, 20.0, -20.0
    factory.CreateLine 20.0, -20.0, 20.0, 20.0
    factory.CreateLine 20.0, 20.0, -20.0, 20.0
    factory.CreateLine -20.0, 20.0, -20.0, -20.0
    sketch.CloseEdition
    part.InWorkObject = made
    part.Update
    Set ToolPad = part.ShapeFactory.AddNewPad(sketch, height)
    ToolPad.Name = "Pad_Tool"
    part.InWorkObject = part.MainBody
    part.Update
    Set SecondBody = made
End Function

' The block from a sketch with a length, a distance, two directions and a right angle.
' Param becomes the length constraint of the lower side.
Function Constrained(doc)
    Dim part, sketch, factory, a, b, c, d, cs, made
    Set part = doc.Part
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Block"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set a = factory.CreateLine(-50.0, -30.0, 50.0, -30.0)
    Set b = factory.CreateLine(50.0, -30.0, 50.0, 30.0)
    Set c = factory.CreateLine(50.0, 30.0, -50.0, 30.0)
    Set d = factory.CreateLine(-50.0, 30.0, -50.0, -30.0)
    Set cs = sketch.Constraints
    cs.AddMonoEltCst 10, part.CreateReferenceFromObject(a)
    cs.AddMonoEltCst 13, part.CreateReferenceFromObject(b)
    cs.AddBiEltCst 11, part.CreateReferenceFromObject(b), part.CreateReferenceFromObject(c)
    cs.AddBiEltCst 1, part.CreateReferenceFromObject(a), part.CreateReferenceFromObject(c)
    Set Param = cs.AddMonoEltCst(5, part.CreateReferenceFromObject(a))
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewPad(sketch, 20.0)
    made.Name = "Pad_Block"
    part.Update
    Set Constrained = made
End Function

' bound is True for the twin: the centre sits on the sketch origin and a driving
' radius is added. It is False for the free circle of the staged control.
Function BuildPlate(doc, direction, label, bound)
    Dim part, body, sketch, factory, circle, radius, pad, pocket, block
    Set part = doc.Part
    Set body = part.MainBody

    Stage = label & ".sketch_block"
    Set sketch = body.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Block"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine -70.0, -40.0, 70.0, -40.0
    factory.CreateLine 70.0, -40.0, 70.0, 40.0
    factory.CreateLine 70.0, 40.0, -70.0, 40.0
    factory.CreateLine -70.0, 40.0, -70.0, -40.0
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
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set circle = factory.CreateClosedCircle(0.0, 0.0, 15.0)
    If bound Then
        circle.CenterPoint = sketch.AbsoluteAxis.Origin
        Set radius = sketch.Constraints.AddMonoEltCst(14, part.CreateReferenceFromObject(circle))
        radius.Mode = 0
    End If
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

Function RadiusConstraint(doc)
    Dim cs
    Set cs = doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch.Constraints
    If cs.Count <> 1 Then Halt "radius_missing_or_ambiguous"
    If cs.Item(1).Type <> 14 Then Halt "radius_missing_or_ambiguous"
    Set RadiusConstraint = cs.Item(1)
End Function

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
