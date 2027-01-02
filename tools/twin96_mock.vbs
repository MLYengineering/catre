' Stand-in for the CATIA object model. It lets a VBScript engine execute the
' macro from tools/twin96.py without CATIA. It proves syntax, control flow and
' report format only. It was written from the same reading of the automation
' interface as the macro, so it cannot prove that CATIA has these members.
'
' One part is open at a time. Its specification and its stored solid are kept
' apart, as in a CATPart: an edit changes the specification, Update rebuilds
' the solid. Saved "parts" are small text files. Four bare lines that close
' are stored with eight points and four coincidences, as H-094 found for CATIA.
'
' The acceptance macro of tools/accept106.py opens a generated part. A file that
' starts like a CATPart is read as the K5 plate: 140 x 80 x 16 mm, a centred R15
' pocket of 10 mm and a driving radius. Scenarios change what CATIA would find.
'
' The ladder macro of tools/ladder121.py opens simpler parts as well. Their file
' names say what they hold: L1_ a plain block, L2_ a through pocket, L3_ a blind
' pocket with a free circle. A scenario of the form rung:PREFIX:NAME applies the
' scenario NAME to the file whose name starts with PREFIX and to no other.

Dim MockState, MockRegistry, MockNext, MockDocs, MockFso, MockScenario
Dim MockLines, MockOrigin
Dim MockPlan
Dim MockFeatures
Set MockFeatures = CreateObject("Scripting.Dictionary")
Dim MockAblations
Set MockAblations = CreateObject("Scripting.Dictionary")
Dim MockEdits
Set MockEdits = CreateObject("Scripting.Dictionary")
' For the patch test of tools/session2.py a saved part also holds some lengths as the
' eight bytes of a double. A test names the lengths: AddDouble "23.4375", "0000000000703740"
Dim MockDoubles
Set MockDoubles = CreateObject("Scripting.Dictionary")
Sub AddDouble(text, digits)
    Dim i, raw
    raw = ""
    For i = 1 To Len(digits) Step 2
        raw = raw & Chr(CLng("&H" & Mid(digits, i, 2)))
    Next
    MockDoubles.Add text, raw
End Sub

' The length that eight bytes stand for. A dictionary cannot be keyed by bytes with zeros.
Function DoubleOf(raw)
    Dim key
    DoubleOf = Empty
    For Each key In MockDoubles.Keys
        If Len(MockDoubles.Item(key)) = Len(raw) And InStr(1, MockDoubles.Item(key), raw, 0) = 1 Then DoubleOf = CDbl(key)
    Next
End Function

Set MockRegistry = CreateObject("Scripting.Dictionary")
Set MockFso = CreateObject("Scripting.FileSystemObject")
MockNext = 0
MockScenario = ""

Sub PutS(key, value)
    If MockState.Exists(key) Then MockState.Remove key
    MockState.Add key, value
End Sub

Function GetS(key)
    GetS = MockState.Item(key)
End Function

Function Register(o)
    MockNext = MockNext + 1
    MockRegistry.Add MockNext, o
    o.Id = MockNext
    Register = MockNext
End Function

' An object assigned without Set arrives as its default value, the handle.
Function HandleOf(v)
    If IsObject(v) Then
        HandleOf = v.Id
    Else
        HandleOf = v
    End If
End Function

Sub ResetPart()
    Set MockState = CreateObject("Scripting.Dictionary")
    Set MockLines = CreateObject("Scripting.Dictionary")
    PutS "sketches", 0
    PutS "generic", False
    PutS "epart", False
    PutS "edit", ""
    PutS "pad_exists", False
    PutS "pocket_exists", False
    PutS "pad_height", 0
    PutS "pocket_depth", 0
    PutS "direction", -1
    PutS "radius_spec", 0
    PutS "radius_geom", 0
    PutS "radius_mode", 1
    PutS "circle_constraints", 0
    PutS "centre_on_origin", False
    PutS "pad_off", False
    PutS "pocket_off", False
    PutS "block_area", 0
    PutS "block_closed", False
    PutS "block_points", 0
    PutS "block_coincidences", 0
    PutS "solid_pad", False
    PutS "solid_area", 0
    PutS "solid_height", 0
    PutS "solid_pocket", False
    PutS "solid_radius", 0
    PutS "solid_depth", 0
    PutS "sketch_dirty", False
    PutS "pad_dirty", False
    PutS "pocket_dirty", False
    PutS "part_number", "PartN"
    PutS "candidate", False
    PutS "centre_x", 0
End Sub

Sub LoadCandidate()
    ResetPart
    PutS "candidate", True
    PutS "sketches", 2
    PutS "pad_exists", True
    PutS "pocket_exists", True
    PutS "pad_height", 16
    PutS "pocket_depth", 10
    PutS "direction", 0
    PutS "radius_spec", 15
    PutS "radius_geom", 15
    PutS "radius_mode", 0
    PutS "circle_constraints", 1
    PutS "centre_on_origin", True
    PutS "block_area", 11200
    PutS "block_closed", True
    PutS "block_points", 8
    PutS "block_coincidences", 4
    PutS "solid_pad", True
    PutS "solid_area", 11200
    PutS "solid_height", 16
    PutS "solid_pocket", True
    PutS "solid_radius", 15
    PutS "solid_depth", 10
    If MockScenario = "no_tree" Then
        PutS "sketches", 0
        PutS "pad_exists", False
        PutS "pocket_exists", False
    End If
    If MockScenario = "stale_on_open" Then
        PutS "sketch_dirty", True
        PutS "pocket_dirty", True
    End If
    If MockScenario = "reference_radius" Then PutS "radius_mode", 1
    If MockScenario = "radius_missing" Then PutS "circle_constraints", 0
End Sub

Sub LoadRung(name)
    LoadCandidate
    PutS "generic", False
    PutS "epart", False
    If MockFeatures.Exists(name) Then
        LoadFeature name
        Exit Sub
    End If
    If MockAblations.Exists(name) Then
        LoadAblation name
        Exit Sub
    End If
    If MockEdits.Exists(name) Then
        LoadEdit name
        Exit Sub
    End If
    If Left(name, 3) = "L1_" Then
        PutS "sketches", 1
        PutS "pocket_exists", False
        PutS "pocket_depth", 0
        PutS "circle_constraints", 0
        PutS "solid_pocket", False
    ElseIf Left(name, 3) = "L2_" Then
        PutS "pocket_depth", 16
        PutS "solid_depth", 16
        PutS "circle_constraints", 0
        PutS "centre_on_origin", False
    ElseIf Left(name, 3) = "L3_" Then
        PutS "circle_constraints", 0
        PutS "centre_on_origin", False
    End If
End Sub

' The feature macro of tools/features123.py opens parts with other features.
' A test names them: MockFeatures.Add FILE, "SHAPES SKETCHES VOLUME_M3". Such a
' part has that many shapes and that solid. Scenarios: update_fails, open_fails,
' crash_on_open, volume_shifts (Update changes the solid), stays_stale (a shape
' is not up to date after Update), shape_missing (one shape fewer).
Sub LoadFeature(name)
    Dim parts
    parts = Split(MockFeatures.Item(name), " ")
    PutS "generic", True
    PutS "generic_shapes", CLng(parts(0))
    PutS "sketches", CLng(parts(1))
    PutS "generic_volume", CDbl(parts(2))
    PutS "generic_dirty", False
    If MockScenario = "shape_missing" Then PutS "generic_shapes", CLng(parts(0)) - 1
End Sub

Class MockFeature
    Public Name
End Class

' The ablation macro of tools/ablate129.py opens the K5 plate with streams that
' disagree. A test names them: MockAblations.Add FILE, "SPEC SOLID PADOFF POCKETOFF [CIRCLE MARKED NOSOLID]".
' The dimension and the circle follow SPEC, the stored solid has a pocket of
' SOLID, and the two flags say which features the specification switches off.
' What CATIA does with such a part is unknown. The stand-in rebuilds on every
' Update. With the scenario lazy it rebuilds only what was touched.
Sub LoadAblation(name)
    Dim parts
    parts = Split(MockAblations.Item(name), " ")
    PutS "radius_spec", CDbl(parts(0))
    PutS "radius_geom", CDbl(parts(0))
    PutS "solid_radius", CDbl(parts(1))
    PutS "pad_off", (parts(2) = "1")
    PutS "pocket_off", (parts(3) = "1")
    ' Optional: the circle radius where it differs from the dimension, and a pending mark.
    If UBound(parts) >= 4 Then PutS "radius_geom", CDbl(parts(4))
    If UBound(parts) >= 5 Then
        If parts(5) = "1" Then
            PutS "sketch_dirty", True
            PutS "pocket_dirty", True
        End If
    End If
    ' Optional: the part stores no solid at all.
    If UBound(parts) >= 6 Then
        If parts(6) = "1" Then
            PutS "solid_pad", False
            PutS "solid_pocket", False
        End If
    End If
    ' Optional: a pocket depth other than 10 mm.
    If UBound(parts) >= 7 Then
        PutS "pocket_depth", CDbl(parts(7))
        PutS "solid_depth", CDbl(parts(7))
    End If
End Sub

' The session macro of tools/session2.py opens parts with one dimension that it
' edits. A test names them:
'   MockEdits.Add FILE, "SHAPES|FEATURE|MEMBER|FROM|TO|VOL0|X0|Y0|Z0|VOL1|X1|Y1|Z1|START"
' MEMBER is the member of the feature that leads to the dimension, or Sketch14 or
' Sketch1 for a sketch constraint of that type. The part shows solid 0 while the
' dimension reads FROM and solid 1 once it reads TO and the part was updated.
' START is 1 for a part that was edited before it was saved.
Sub LoadEdit(name)
    Dim parts, i
    parts = Split(MockEdits.Item(name), "|")
    PutS "epart", True
    PutS "e_shapes", CLng(parts(0))
    PutS "e_feature", parts(1)
    PutS "e_member", parts(2)
    PutS "e_from", CDbl(parts(3))
    PutS "e_to", CDbl(parts(4))
    For i = 0 To 3
        PutS "e_a" & i, CDbl(parts(5 + i))
        PutS "e_b" & i, CDbl(parts(9 + i))
    Next
    PutS "e_solid", CLng(parts(13))
    PutS "e_value", CDbl(parts(3))
    If parts(13) = "1" Then PutS "e_value", CDbl(parts(4))
    ' 2: the dimension holds the new value and the solid is still the old one.
    If parts(13) = "2" Then
        PutS "e_value", CDbl(parts(4))
        PutS "e_solid", 0
    End If
    PutS "e_off", False
    PutS "e_forced", False
    PutS "e_dirty", False
    PutS "sketches", 1
End Sub

' The one dimension of such a part.
Class MockEDim
    Public Property Get Value
        Value = GetS("e_value")
    End Property
    Public Property Let Value(v)
        If MockScenario = "read_only" Then Err.Raise 1052
        PutS "e_value", CDbl(v)
        PutS "e_dirty", True
    End Property
End Class

Class MockELimit
    Public Property Get Dimension
        Set Dimension = New MockEDim
    End Property
End Class

Class MockECon
    Public Property Get [Type]
        [Type] = CLng(Mid(GetS("e_member"), 7))
    End Property
    Public Property Get Mode
        Mode = 0
    End Property
    Public Property Get Status
        Status = 0
    End Property
    Public Property Get Dimension
        Set Dimension = New MockEDim
    End Property
End Class

Class MockECons
    Public Property Get Count
        Count = 1
    End Property
    Public Function Item(index)
        If index <> 1 Then Err.Raise 1016
        Set Item = New MockECon
    End Function
End Class

Class MockESketch
    Public Name
    Public Property Get Constraints
        Set Constraints = New MockECons
    End Property
End Class

' A feature of such a part. Only the member that the test named leads anywhere.
Class MockEFeature
    Public Name
    Public Editable
    Private Function Reach(member)
        If Not Editable Or GetS("e_member") <> member Then Err.Raise 438
        Set Reach = New MockEDim
    End Function
    Private Function Limit(member)
        If Not Editable Or GetS("e_member") <> member Then Err.Raise 438
        Set Limit = New MockELimit
    End Function
    Public Property Get FirstLimit
        Set FirstLimit = Limit("FirstLimit.Dimension")
    End Property
    Public Property Get BottomLimit
        Set BottomLimit = Limit("BottomLimit.Dimension")
    End Property
    Public Property Get Diameter
        Set Diameter = Reach("Diameter")
    End Property
    Public Property Get HeadDiameter
        Set HeadDiameter = Reach("HeadDiameter")
    End Property
    Public Property Get HeadDepth
        Set HeadDepth = Reach("HeadDepth")
    End Property
    Public Property Get ThreadDepth
        Set ThreadDepth = Reach("ThreadDepth")
    End Property
    Public Property Get Sketch
        Dim s
        If Not Editable Or Left(GetS("e_member"), 6) <> "Sketch" Then Err.Raise 438
        Set s = New MockESketch
        s.Name = "Sketch_Of_" & Name
        Set Sketch = s
    End Property
End Class

Class MockParameter
    Public Name
    Public Function ValueAsString()
        ValueAsString = CStr(GetS("e_value")) & "mm"
    End Function
End Class

Class MockParameters
    Public Property Get Count
        Count = 0
        If GetS("epart") Then Count = 1
    End Property
    Public Function Item(index)
        If index <> 1 Or Not GetS("epart") Then Err.Raise 1016
        Set Item = New MockParameter
        Item.Name = "Part1\" & GetS("e_feature") & "\" & GetS("e_member")
    End Function
End Class

' rung:PREFIX:NAME selects a scenario for one file.
Sub AimScenario(name)
    Dim parts
    If Left(MockPlan, 5) <> "rung:" Then Exit Sub
    parts = Split(MockPlan, ":")
    MockScenario = ""
    If UBound(parts) = 2 Then
        If Left(name, Len(parts(1))) = parts(1) Then MockScenario = parts(2)
    End If
End Sub

Function DirectionCuts(direction)
    DirectionCuts = (direction = 0)
    If MockScenario = "regular" Then DirectionCuts = (direction = 1)
    If MockScenario = "default_cuts" Then DirectionCuts = (direction <> 0)
    If MockScenario = "never_cuts" Then DirectionCuts = False
End Function

' Each line ends where the next one starts.
Sub CloseBlock()
    Dim keys, i, line, nextLine, area, ok
    ok = (MockLines.Count = 4)
    area = 0
    If ok Then
        keys = MockLines.Keys
        For i = 0 To 3
            Set line = MockLines.Item(keys(i))
            Set nextLine = MockLines.Item(keys((i + 1) Mod 4))
            If line.X2 <> nextLine.X1 Or line.Y2 <> nextLine.Y1 Then ok = False
            area = area + (line.X1 * line.Y2 - line.X2 * line.Y1) / 2
        Next
    End If
    PutS "block_closed", ok
    PutS "block_area", Abs(area)
    PutS "block_points", 2 * MockLines.Count
    If ok Then PutS "block_coincidences", 4
End Sub

Class MockPoint
    Public Id
    Public X
    Public Y
    Public Default Property Get Handle
        Handle = Id
    End Property
End Class

Class MockLine
    Public Id
    Public X1
    Public Y1
    Public X2
    Public Y2
End Class

Class MockCircle
    Public Id
    Public Default Property Get Handle
        Handle = Id
    End Property
    Public Property Get Radius
        Radius = GetS("radius_geom")
    End Property
    Public Property Let CenterPoint(v)
        PutS "centre_on_origin", (HandleOf(v) = MockOrigin)
        PutS "sketch_dirty", GetS("pocket_exists")
        PutS "pocket_dirty", GetS("pocket_exists")
    End Property
End Class

Class MockDirection
    Public Id
End Class

Class MockAxis
    Public Id
    Public Origin
End Class

Class MockFactory
    Public Function CreateLine(x1, y1, x2, y2)
        Dim l
        Set l = New MockLine
        Register l
        l.X1 = x1
        l.Y1 = y1
        l.X2 = x2
        l.Y2 = y2
        MockLines.Add l.Id, l
        Set CreateLine = l
    End Function
    Public Function CreateClosedCircle(x, y, r)
        Dim c
        If x <> 0 Or y <> 0 Then Err.Raise 1010
        Set c = New MockCircle
        Register c
        PutS "radius_geom", r
        PutS "radius_spec", r
        Set CreateClosedCircle = c
    End Function
End Class

Class MockLength
    Public Role
    Public Property Get Value
        Value = GetS(Role)
        If Role = "radius_spec" And MockScenario = "diameter" Then Value = 2 * GetS(Role)
    End Property
    Public Property Let Value(v)
        PutS Role, v
        If Role = "radius_spec" And MockScenario = "diameter" Then PutS Role, v / 2
        If Role = "radius_spec" Then
            PutS "sketch_dirty", True
            PutS "pocket_dirty", True
        End If
    End Property
End Class

Class MockLimit
    Public Dimension
End Class

Class MockConstraint
    Public Kind
    Public Property Get [Type]
        [Type] = Kind
    End Property
    Public Property Get Mode
        Mode = GetS("radius_mode")
    End Property
    Public Property Let Mode(v)
        PutS "radius_mode", v
    End Property
    Public Property Get Status
        Status = 0
    End Property
    Public Property Get Dimension
        Dim l
        Set l = New MockLength
        l.Role = "radius_spec"
        Set Dimension = l
    End Property
End Class

Class MockReference
    Public Target
End Class

Class MockConstraints
    Public Circle
    Public Property Get Count
        If Circle Then
            Count = GetS("circle_constraints")
        Else
            Count = GetS("block_coincidences")
        End If
    End Property
    Public Function AddMonoEltCst(kind, a)
        If kind <> 14 Or Not Circle Then Err.Raise 1012
        If GetS("circle_constraints") <> 0 Then Err.Raise 1012
        PutS "sketch_dirty", GetS("pocket_exists")
        PutS "pocket_dirty", GetS("pocket_exists")
        PutS "circle_constraints", GetS("circle_constraints") + 1
        Set AddMonoEltCst = Item(1)
    End Function
    Public Function Item(index)
        Dim c
        If Not Circle Or index <> 1 Or GetS("circle_constraints") < 1 Then Err.Raise 1013
        Set c = New MockConstraint
        c.Kind = 14
        Set Item = c
    End Function
End Class

Class MockElements
    Public Circle
    Public Property Get Count
        Count = 2
    End Property
    Public Function Item(index)
        If Circle And index = 2 Then
            Set Item = New MockCircle
        Else
            Set Item = New MockDirection
        End If
    End Function
End Class

Class MockSketch
    Public Id
    Public Circle
    Private mName
    Private mAxis
    Public Default Property Get Handle
        Handle = Id
    End Property
    Public Property Get Name
        Name = mName
    End Property
    Public Property Let Name(v)
        mName = v
        Circle = (v = "Sketch_Circle")
    End Property
    Public Function OpenEdition()
        Set OpenEdition = New MockFactory
    End Function
    Public Sub CloseEdition()
        If Not Circle Then CloseBlock
    End Sub
    Public Property Get AbsoluteAxis
        Dim origin
        If IsEmpty(mAxis) Then
            Set mAxis = New MockAxis
            Set origin = New MockPoint
            Register origin
            MockOrigin = origin.Id
            Set mAxis.Origin = origin
        End If
        Set AbsoluteAxis = mAxis
    End Property
    Public Property Get GeometricElements
        Dim e
        Set e = New MockElements
        e.Circle = Circle
        Set GeometricElements = e
    End Property
    Public Property Get Constraints
        Dim c
        Set c = New MockConstraints
        c.Circle = Circle
        Set Constraints = c
    End Property
End Class

Function NewSketch(name)
    Dim s
    Set s = New MockSketch
    Register s
    s.Name = name
    Set NewSketch = s
End Function

Class MockSketches
    Public Property Get Count
        Count = GetS("sketches")
    End Property
    Public Function Add(plane)
        If plane.Label <> "xy" Then Err.Raise 1015
        PutS "sketches", GetS("sketches") + 1
        Set Add = NewSketch("Sketch." & GetS("sketches"))
    End Function
End Class

Class MockPrism
    Public Id
    Public Pocket
    Public Name
    Public Default Property Get Handle
        Handle = Id
    End Property
    Public Property Get FirstLimit
        Dim limit, l
        Set limit = New MockLimit
        Set l = New MockLength
        If Pocket Then
            l.Role = "pocket_depth"
        Else
            l.Role = "pad_height"
        End If
        Set limit.Dimension = l
        Set FirstLimit = limit
    End Property
    Public Property Let DirectionOrientation(v)
        PutS "direction", v
    End Property
    Public Property Get Sketch
        If Pocket Then
            Set Sketch = NewSketch("Sketch_Circle")
        Else
            Set Sketch = NewSketch("Sketch_Block")
        End If
    End Property
End Class

Function NewPrism(pocket)
    Dim p
    Set p = New MockPrism
    Register p
    p.Pocket = pocket
    Set NewPrism = p
End Function

Class MockShapes
    Public Property Get Count
        Count = 0
        If GetS("generic") Then
            Count = GetS("generic_shapes")
            Exit Property
        End If
        If GetS("epart") Then
            Count = GetS("e_shapes")
            Exit Property
        End If
        If GetS("pad_exists") Then Count = Count + 1
        If GetS("pocket_exists") Then Count = Count + 1
    End Property
    Public Function Item(name)
        If GetS("epart") Then
            Set Item = New MockEFeature
            If IsNumeric(name) Then
                If name < 1 Or name > GetS("e_shapes") Then Err.Raise 1016
                Item.Name = "Shape." & name
                Item.Editable = False
                If name = GetS("e_shapes") Then Item.Name = GetS("e_feature")
            ElseIf name = GetS("e_feature") Then
                Item.Name = name
                Item.Editable = True
            Else
                Err.Raise 1016
            End If
        ElseIf GetS("generic") Then
            If Not IsNumeric(name) Then Err.Raise 1016
            If name < 1 Or name > GetS("generic_shapes") Then Err.Raise 1016
            Set Item = New MockFeature
            Item.Name = "Shape." & name
        ElseIf IsNumeric(name) Then
            ' By number: the pad is the first feature and the pocket the second.
            If name = 1 And GetS("pad_exists") Then
                Set Item = NewPrism(False)
                Item.Name = "Pad_Block"
            ElseIf name = 2 And GetS("pocket_exists") Then
                Set Item = NewPrism(True)
                Item.Name = "Pocket_Circle"
            Else
                Err.Raise 1016
            End If
        ElseIf name = "Pad_Block" And GetS("pad_exists") Then
            Set Item = NewPrism(False)
            Item.Name = name
        ElseIf name = "Pocket_Circle" And GetS("pocket_exists") Then
            Set Item = NewPrism(True)
            Item.Name = name
        Else
            Err.Raise 1016
        End If
    End Function
End Class

Class MockShapeFactory
    Public Function AddNewPad(sketch, height)
        If sketch.Circle Then Err.Raise 1017
        PutS "pad_exists", True
        PutS "pad_height", height
        PutS "pad_dirty", True
        Set AddNewPad = NewPrism(False)
    End Function
    Public Function AddNewPocket(sketch, depth)
        If Not sketch.Circle Then Err.Raise 1018
        PutS "pocket_exists", True
        PutS "pocket_depth", depth
        PutS "pocket_dirty", True
        Set AddNewPocket = NewPrism(True)
    End Function
End Class

Class MockPlane
    Public Label
End Class

Class MockOriginElements
    Public PlaneXY
End Class

Class MockBody
    Public Id
    Public Sketches
    Public Shapes
    Public Default Property Get Handle
        Handle = Id
    End Property
End Class

Class MockPart
    Public MainBody
    Public OriginElements
    Public ShapeFactory
    Public Property Get Parameters
        Set Parameters = New MockParameters
    End Property
    Public Property Let InWorkObject(v)
        If HandleOf(v) < 1 Then Err.Raise 1019
    End Property
    Public Function CreateReferenceFromObject(o)
        Dim r
        Set r = New MockReference
        Set r.Target = o
        Set CreateReferenceFromObject = r
    End Function
    Public Sub Update()
        Dim cuts
        If MockScenario = "fail_update_of_edit" And GetS("radius_spec") > 15.5 Then Err.Raise 1020
        If MockScenario = "update_fails" And GetS("candidate") Then Err.Raise 1040
        If GetS("generic") Then
            If MockScenario = "volume_shifts" Then PutS "generic_volume", GetS("generic_volume") * 0.99
            PutS "generic_dirty", (MockScenario = "stays_stale")
            Exit Sub
        End If
        If GetS("epart") Then
            ' lazy: only a feature that was touched or switched is rebuilt. frozen: only a switched one.
            If MockScenario = "lazy" And Not (GetS("e_dirty") Or GetS("e_forced")) Then Exit Sub
            If MockScenario = "frozen" And Not GetS("e_forced") Then
                PutS "e_dirty", False
                Exit Sub
            End If
            If GetS("e_off") Then Exit Sub
            PutS "e_forced", False
            If MockScenario <> "edit_ignored" Then
                If Abs(GetS("e_value") - GetS("e_to")) < 0.000001 Then
                    PutS "e_solid", 1
                ElseIf Abs(GetS("e_value") - GetS("e_from")) < 0.000001 Then
                    PutS "e_solid", 0
                Else
                    Err.Raise 1050
                End If
            End If
            PutS "e_dirty", False
            Exit Sub
        End If
        If MockScenario = "lazy" Then
            If Not (GetS("sketch_dirty") Or GetS("pad_dirty") Or GetS("pocket_dirty")) Then Exit Sub
        End If
        If MockScenario <> "edit_ignored" Then PutS "radius_geom", GetS("radius_spec")
        If MockScenario = "centre_moves" And GetS("radius_spec") > 15.5 Then PutS "centre_x", 2
        If GetS("pad_exists") And Not GetS("pad_off") Then
            If Not GetS("block_closed") Then Err.Raise 1021
            PutS "solid_pad", True
            PutS "solid_area", GetS("block_area")
            PutS "solid_height", GetS("pad_height")
        Else
            PutS "solid_pad", False
        End If
        If GetS("pocket_exists") And Not GetS("pocket_off") Then
            If Not GetS("solid_pad") Then Err.Raise 1022
            cuts = DirectionCuts(GetS("direction"))
            If Not cuts And MockScenario = "raise_on_miss" Then Err.Raise 1024
            PutS "solid_pocket", cuts
            PutS "solid_radius", GetS("radius_geom")
            PutS "solid_depth", GetS("pocket_depth")
        Else
            PutS "solid_pocket", False
        End If
        PutS "sketch_dirty", False
        PutS "pad_dirty", False
        PutS "pocket_dirty", False
    End Sub
    Public Function IsUpToDate(o)
        If TypeOfMock(o) = "pocket" Then
            IsUpToDate = Not GetS("pocket_dirty")
        ElseIf TypeOfMock(o) = "pad" Then
            IsUpToDate = Not GetS("pad_dirty")
        ElseIf TypeOfMock(o) = "circle_sketch" Then
            IsUpToDate = Not GetS("sketch_dirty")
        ElseIf GetS("epart") Then
            IsUpToDate = Not GetS("e_dirty")
        ElseIf GetS("generic") Then
            IsUpToDate = Not GetS("generic_dirty")
        Else
            IsUpToDate = True
        End If
    End Function
    Public Function IsInactive(o)
        IsInactive = False
        If GetS("epart") Then
            IsInactive = GetS("e_off")
            Exit Function
        End If
        If TypeOfMock(o) = "pocket" Then IsInactive = GetS("pocket_off")
        If TypeOfMock(o) = "pad" Then IsInactive = GetS("pad_off")
    End Function
    Public Sub Activate(o)
        If GetS("epart") Then
            PutS "e_off", False
            PutS "e_forced", True
            Exit Sub
        End If
        If TypeOfMock(o) = "pocket" Then
            PutS "pocket_off", False
            PutS "pocket_dirty", True
        ElseIf TypeOfMock(o) = "pad" Then
            PutS "pad_off", False
            PutS "pad_dirty", True
        Else
            Err.Raise 1025
        End If
    End Sub
    Public Sub Inactivate(o)
        If GetS("epart") Then
            PutS "e_off", True
            Exit Sub
        End If
        If TypeOfMock(o) = "pocket" Then
            PutS "pocket_off", True
            PutS "pocket_dirty", True
        ElseIf TypeOfMock(o) = "pad" Then
            PutS "pad_off", True
            PutS "pad_dirty", True
        Else
            Err.Raise 1025
        End If
    End Sub
End Class

' TypeName gives only "Object" in some engines. Probe a member instead.
Function TypeOfMock(o)
    Dim probe
    TypeOfMock = "other"
    On Error Resume Next
    Err.Clear
    probe = o.Pocket
    If Err.Number = 0 Then
        If probe Then
            TypeOfMock = "pocket"
        Else
            TypeOfMock = "pad"
        End If
    Else
        Err.Clear
        probe = o.Circle
        If Err.Number = 0 Then
            If probe Then TypeOfMock = "circle_sketch"
        End If
    End If
    Err.Clear
End Function

Class MockMeasurable
    Private Function Removed()
        Removed = 0
        If GetS("solid_pocket") Then Removed = 3.14159265358979 * GetS("solid_radius") * GetS("solid_radius") * GetS("solid_depth")
    End Function
    Public Property Get Volume
        If GetS("epart") Then
            Volume = GetS("e_a0")
            If GetS("e_solid") = 1 Then Volume = GetS("e_b0")
            Exit Property
        End If
        If GetS("generic") Then
            Volume = GetS("generic_volume")
            Exit Property
        End If
        If Not GetS("solid_pad") Then Err.Raise 1026
        Volume = (GetS("solid_area") * GetS("solid_height") - Removed()) * 0.000000001
    End Property
    Public Sub GetCOG(cog)
        Dim block, axis
        ' An installation whose measure gives a volume and no centre.
        If MockScenario = "no_cog" Then Err.Raise 1053
        If GetS("epart") Then
            For axis = 0 To 2
                cog(axis) = GetS("e_a" & (axis + 1))
                If GetS("e_solid") = 1 Then cog(axis) = GetS("e_b" & (axis + 1))
            Next
            Exit Sub
        End If
        If GetS("generic") Then
            cog(0) = 0
            cog(1) = 0
            cog(2) = 0
            Exit Sub
        End If
        If Not GetS("solid_pad") Then Err.Raise 1026
        block = GetS("solid_area") * GetS("solid_height")
        cog(0) = -Removed() * GetS("centre_x") / (block - Removed())
        cog(1) = 0
        cog(2) = (block * GetS("solid_height") / 2 - Removed() * GetS("solid_depth") / 2) / (block - Removed())
    End Sub
End Class

Class MockSpa
    Public Function GetMeasurable(reference)
        If reference.Target.Id < 1 Then Err.Raise 1027
        Set GetMeasurable = New MockMeasurable
    End Function
End Class

' The product analysis reports cubic millimetres here, Space Analysis cubic metres.
Class MockAnalyze
    Public Property Get Volume
        Dim m
        Set m = New MockMeasurable
        Volume = m.Volume * 1000000000
    End Property
End Class

Class MockProduct
    Public Property Let PartNumber(v)
        If MockScenario = "no_part_number" Then Err.Raise 1028
        PutS "part_number", v
    End Property
    Public Property Get Analyze
        Set Analyze = New MockAnalyze
    End Property
End Class

Class MockDocument
    Public Part
    Public Product
    Public Function GetWorkbench(name)
        If name <> "SPAWorkbench" Or MockScenario = "no_spa" Then Err.Raise 1029
        Set GetWorkbench = New MockSpa
    End Function
    Public Sub SaveAs(path)
        Dim f, key
        Set f = MockFso.CreateTextFile(path, False)
        For Each key In MockState.Keys
            f.WriteLine key & "=" & TypeName(MockState.Item(key)) & ":" & CStr(MockState.Item(key))
        Next
        ' The lengths a test named, as bytes, in the order in which a native part holds them:
        ' the specification first, then the solid.
        For Each key In Array("pad_height", "pocket_depth", "radius_spec", "radius_geom")
            If MockState.Exists(key) Then
                If MockDoubles.Exists(CStr(MockState.Item(key))) Then
                    f.WriteLine "blob." & key & "=String:" & MockDoubles.Item(CStr(MockState.Item(key)))
                End If
            End If
        Next
        For Each key In Array("solid_height", "solid_depth", "solid_radius")
            If MockState.Exists(key) Then
                If MockDoubles.Exists(CStr(MockState.Item(key))) Then
                    f.WriteLine "blob." & key & "=String:" & MockDoubles.Item(CStr(MockState.Item(key)))
                End If
            End If
        Next
        f.Close
    End Sub
    Public Sub ExportData(path, kind)
        Dim f
        If MockScenario = "no_step" Or kind <> "stp" Then Err.Raise 1054
        Set f = MockFso.CreateTextFile(path, False)
        f.WriteLine "ISO-10303-21;"
        f.WriteLine "/* stand-in, no geometry */"
        f.Close
    End Sub
    Public Sub Close()
        MockDocs.Count = MockDocs.Count - 1
    End Sub
End Class

Function NewDocument()
    Dim d, p, body
    Set d = New MockDocument
    Set p = New MockPart
    Set body = New MockBody
    Register body
    Set body.Sketches = New MockSketches
    Set body.Shapes = New MockShapes
    Set p.MainBody = body
    Set p.OriginElements = New MockOriginElements
    Set p.OriginElements.PlaneXY = New MockPlane
    p.OriginElements.PlaneXY.Label = "xy"
    Set p.ShapeFactory = New MockShapeFactory
    Set d.Part = p
    Set d.Product = New MockProduct
    Set NewDocument = d
End Function

Class MockDocuments
    Public Count
    Public Function Add(kind)
        If kind <> "Part" Or Count <> 0 Then Err.Raise 1030
        ResetPart
        Count = Count + 1
        Set Add = NewDocument()
    End Function
    Public Function Open(path)
        Dim f, line, cut, colon, key, kind, text, head
        If Count <> 0 Or Not MockFso.FileExists(path) Then Err.Raise 1031
        head = ""
        Set f = MockFso.OpenTextFile(path, 1)
        If Not f.AtEndOfStream Then head = f.Read(7)
        f.Close
        If head = "V5_CFV2" Then
            AimScenario MockFso.GetFileName(path)
            If MockScenario = "crash_on_open" Then WScript.Quit 3
            If MockScenario = "open_fails" Then Err.Raise 1041
            LoadRung MockFso.GetFileName(path)
            Count = Count + 1
            Set Open = NewDocument()
            Exit Function
        End If
        ResetPart
        AimScenario MockFso.GetFileName(path)
        Set f = MockFso.OpenTextFile(path, 1)
        Do While Not f.AtEndOfStream
            line = f.ReadLine
            cut = InStr(line, "=")
            colon = InStr(line, ":")
            key = Left(line, cut - 1)
            kind = Mid(line, cut + 1, colon - cut - 1)
            text = Mid(line, colon + 1)
            If kind = "Boolean" Then
                PutS key, (text = "True")
            ElseIf kind = "String" Then
                PutS key, text
            Else
                PutS key, CDbl(text)
            End If
        Loop
        f.Close
        ' Bytes win over the text: that is how a changed file shows.
        For Each key In MockState.Keys
            If Left(key, 5) = "blob." Then
                If IsEmpty(DoubleOf(MockState.Item(key))) Then Err.Raise 1055
                PutS Mid(key, 6), DoubleOf(MockState.Item(key))
            End If
        Next
        For Each key In MockState.Keys
            If Left(key, 5) = "blob." Then MockState.Remove key
        Next
        If MockScenario = "reopen_loses_edit" Then
            PutS "radius_spec", 15
            PutS "radius_geom", 15
            PutS "solid_radius", 15
        End If
        Count = Count + 1
        Set Open = NewDocument()
    End Function
End Class

Class MockConfiguration
    Public Version
    Public Release
    Public ServicePack
End Class

Class MockApplication
    Public Documents
    Public SystemConfiguration
End Class

Function NewMockApplication()
    Dim app
    If WScript.Arguments.Count >= 2 Then MockScenario = WScript.Arguments(1)
    MockPlan = MockScenario
    Set app = New MockApplication
    Set MockDocs = New MockDocuments
    MockDocs.Count = 0
    If MockScenario = "busy" Then MockDocs.Count = 1
    Set app.Documents = MockDocs
    Set app.SystemConfiguration = New MockConfiguration
    app.SystemConfiguration.Version = 5
    app.SystemConfiguration.Release = 21
    app.SystemConfiguration.ServicePack = 0
    Set NewMockApplication = app
End Function

