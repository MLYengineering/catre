Language="VBSCRIPT"
' catre feature parts, schema catre.features/1, host wsh.
' Written by tools/features123.py. Read docs/FEATURES.md before you run it.
'
' In an empty CATIA V5 session this macro opens, one after another, every
' feature part that lies in the folder you name. For each part it
'   1. lists the shapes of the main body and measures the solid as stored,
'   2. updates, lists the shapes and measures again,
'   3. saves a copy and closes it.
' It changes no dimension. A part that fails does not end the run.
' Every step is written to features_report.txt before it starts. If CATIA crashes, start
' CATIA again and run the macro again: it skips the part that crashed.
' It writes only into that folder. It changes no setting, deletes nothing and
' overwrites nothing. It opens only files with the names and byte sizes of the
' feature parts. The folder may hold the unpacked archive and nothing else.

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
    ReportPath = Fso.BuildPath(Folder, "features_report.txt")
    If Parts() = 0 Or Fso.GetFolder(Folder).Files.Count <> Parts() + Written() Then
        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."
        Exit Sub
    End If
    If Done("result=complete") Then
        Tell "This folder holds a complete run. Nothing was done."
        Exit Sub
    End If
    If Not Fso.FileExists(ReportPath) Then
        Note "schema", "catre.features/1"
        Note "host", "wsh"
    End If
    Session = Sessions() + 1
    Note "s" & Session & ".session", "begin"
    Note "s" & Session & ".catia.version", Num(CATIA.SystemConfiguration.Version)
    Note "s" & Session & ".catia.release", Num(CATIA.SystemConfiguration.Release)
    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)
    Rung "rect", "K5_7.CATPart"
    Rung "through", "K14_through.CATPart"
    Rung "blind", "K13_blind.CATPart"
    Rung "counterbore", "K15_counterbore.CATPart"
    Rung "thread", "K16_thread.CATPart"
    Rung "two", "K18_two_holes.CATPart"
    Rung "mixed", "K19_pocket_hole.CATPart"
    Rung "positioned", "K20_positioned.CATPart"
    Note "s" & Session & ".volume_source", VolumeSource
    If Blocked Then
        Note "s" & Session & ".result", "blocked"
        Tell "A part could not be closed. Close it without saving, then run the macro again."
    Else
        Note "result", "complete"
        Tell "Done. Send features_report.txt."
    End If
End Sub

' One part. An error inside ends this part and not the run.
Sub Rung(id, file)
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
    RungBody id, path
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

Sub RungBody(id, path)
    Dim doc, part
    Stage = "open"
    Note id & ".mark.open", "begin"
    Set doc = CATIA.Documents.Open(path)
    Set Current = doc
    Note id & ".open", "done"
    Stage = "tree"
    Set part = doc.Part
    Note id & ".tree.shapes", Size(part, True)
    Note id & ".tree.sketches", Size(part, False)
    Shapes id & ".opened", part
    Measure id & ".opened", doc
    Stage = "update"
    Note id & ".mark.update", "begin"
    part.Update
    Note id & ".update", "done"
    Shapes id & ".updated", part
    Measure id & ".updated", doc
    Stage = "save"
    Note id & ".mark.save", "begin"
    doc.SaveAs Fso.BuildPath(Folder, "features_" & id & ".CATPart")
    Note id & ".save", "done"
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' Name and state of every shape of the main body, in tree order.
Sub Shapes(label, part)
    Dim i, shape, value
    On Error Resume Next
    Err.Clear
    For i = 1 To part.MainBody.Shapes.Count
        Set shape = part.MainBody.Shapes.Item(i)
        value = "unreadable"
        value = Clean(shape.Name)
        Note label & ".shape" & i & ".name", value
        value = "unreadable"
        value = Flag(part.IsUpToDate(shape))
        Note label & ".shape" & i & ".up_to_date", value
        value = "unreadable"
        value = Flag(part.IsInactive(shape))
        Note label & ".shape" & i & ".inactive", value
        Err.Clear
    Next
    Err.Clear
End Sub

' After a failure the open part is saved under its own name and closed,
' so that the next part starts in an empty session.
Sub Park(id)
    On Error Resume Next
    If Not Current Is Nothing Then
        Current.SaveAs Fso.BuildPath(Folder, "features_" & id & "_stopped.CATPart")
        Current.Close
    End If
    Err.Clear
    Set Current = Nothing
    If CATIA.Documents.Count <> 0 Then
        Blocked = True
        Note id & ".left_open", "true"
    End If
End Sub

' Feature parts in the folder. A part with another byte size counts as a stranger.
Function Parts()
    Parts = 0
    Parts = Parts + Known("K5_7.CATPart", 66727)
    Parts = Parts + Known("K14_through.CATPart", 64094)
    Parts = Parts + Known("K13_blind.CATPart", 64602)
    Parts = Parts + Known("K15_counterbore.CATPart", 69605)
    Parts = Parts + Known("K16_thread.CATPart", 66240)
    Parts = Parts + Known("K18_two_holes.CATPart", 77612)
    Parts = Parts + Known("K19_pocket_hole.CATPart", 75646)
    Parts = Parts + Known("K20_positioned.CATPart", 76607)
End Function

' Files that an earlier run of this macro wrote, and the files of the archive.
Function Written()
    Written = Exists(ReportPath)
    Written = Written + Exists(Fso.BuildPath(Folder, "features_rect.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_rect_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_through.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_through_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_blind.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_blind_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_counterbore.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_counterbore_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_thread.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_thread_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_two.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_two_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_mixed.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_mixed_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_positioned.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "features_positioned_stopped.CATPart"))
    Written = Written + Exists(Fso.BuildPath(Folder, "K_features.CATScript"))
    Written = Written + Exists(Fso.BuildPath(Folder, "K_features.vbs"))
    Written = Written + Exists(Fso.BuildPath(Folder, "README.txt"))
End Function

Function Known(file, bytes)
    Dim path
    Known = 0
    path = Fso.BuildPath(Folder, file)
    If Not Fso.FileExists(path) Then Exit Function
    If Fso.GetFile(path).Size = bytes Then Known = 1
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
