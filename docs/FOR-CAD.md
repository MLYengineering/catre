# What the CAD program can use

For whoever builds [catre CAD](CAD.md): every rule learned from the public CATParts, in the words of a plan (`catre.plan/1`),
with how well it is known. The reasons and the counts are in [what native parts show](PATTERNS.md) and the notes it links.

**How to use it.** `python3 -m tools.cad_rules chamfer` prints the rules of one operation as JSON, and
`from tools.cad_rules import rules` gives them to a test. The source is [state/cad-rules.json](../state/cad-rules.json).

<!-- levels from state/cad-rules.json -->
| Level | Means |
|---|---|
| **checked** | a second agent counted or read it again with its own code |
| **counted** | decided by at least five public designs, no second agent yet |
| **lead** | fewer than five designs or one producer, or not counted apart |
| **open** | two readings stand, or no design decides |
<!-- end -->

Take a **checked** or **counted** rule in place of trying both readings. Keep `either` for a **lead** and let the stored solid or
the displayed mesh decide. Do not write what is **open**. Nothing here was tested in CATIA on its own: a rule says what CATIA was
seen to write, not what it accepts.

## First, in this order

Compared with the program at [1448ef2](https://github.com/MLYengineering/catre/pull/140). Names of merged faces and the order of
copies are done there already.

1. **Call `unbuilt229.consistent(raw)` as the last step of the specification route.** The general parts name a stock sketch that is
   gone, in five streams. This takes it out. Catch `Refused`, and pass on the notes of `check(raw)`. [H-229](../formats/h229.md)
2. **Use a rule where the program builds both readings now:** the directions of a RectPattern along an edge of a Pad
   (`rect-sense`), an uneven chamfer (`chamfer-side`), a limit at a plane behind the sketch (`limit-behind`). The stored solid stays as
   the check. That helps the parts most whose solid and mesh do not read.
3. **Read a 3 in `Site.Posj` as a copy like any other** (`pattern-off`). `pattern224` refuses these parts as switched off, after H-196,
   which was wrong there.
4. **Keep both readings** for a partial turn of a Shaft (`shaft-part`, two designs), a RectPattern along an edge of a Pocket
   (`rect-edge-other`), and the side of a Pocket or Hole with limit type 3 or 6 where nothing lies ahead (`pocket-turns`).
5. **Lift the refusals of the writer** in the next table, one at a time, each with `recipes194 check`, `combine196 check` and
   `seen187` on the part that comes out.

## What the writer refuses, and what is known now

The words of the refusals are those of `catre/studio.py`. Known means: seen in public parts. Each form still needs a test part.

<!-- lift from state/cad-rules.json -->
| The program refuses | What is known now | Rule |
|---|---|---|
| `inner`, an island in the outline | both outlines in one sketch, each against the clock. No second operation | `sketch-island` |
| a spline | its points are enough for the rows, the curve follows from them | `sketch-spline` |
| an ellipse | centre, turn, two radii, start, end and sense, seen in 12 designs | `sketch-ellipse` |
| a limit at the next face | Pad: type 2, four designs. Pocket and Hole: type 6 or 3. Type 2 of a Pocket is decided by none | `limit-next` |
| `upto`, a limit at a plane or face | type 4 or 5 with `Init` | `limit-plane` |
| `off` | `NewActivity` 0, and its count of switches one higher | `off` |
| `features`, several in a pattern or mirror | `ListSpec` and copies, place by place | `pattern-several` |
| a mirror at another plane than one of the origin | `SymPlane` names another plane in 17 public designs and a flat face in 25 | `mirror-plane` |
| a CircPattern over part of a turn | `AxialSens` says the side | `circ-sense` |
| a constraint outside `KEPT` | 15 kinds with their complete rows | `sketch-constraints` |
| a work object before later features | `CurrentFeature` and the display name it, all else stays listed, chained and built | `work-object` |
| an imported solid | in the specification one `Solid` owned by the body. The stored solid itself: `body232.write` for planes, cylinders, cones and tori. Nobody has joined the two yet | `import` |
<!-- end -->

## Ready to call

| For | Call |
|---|---|
| a part where no stream contradicts another | `tools.unbuilt229.consistent(raw)`, `check(raw)` |
| the rows of a feature, with defaults | `python3 -m tools.recipes194 show KIND` |
| is a written part like CATIA's | `recipes194 check`, `table188 judge`, `seen187`, `combine196 check`, `place198 check`, each `python3 -m tools.… PART` |
| is every feature built, and if not, what is missing | `python3 -m tools.built226 PART` |
| the numbers of a sketch on any plane | `tools.place198.numbers(frame)`, `offset(plane, d)` |
| a sketch as entities and constraints of the solver | `tools.sketch197.sketch(part, serial)` |
| a whole part as the document of the program | `python3 -m tools.rebuild199 read PART`, or why not |
| is a rebuilt solid the right one | `judge` in `tools/cad/shown.mjs`, [H-234](../formats/h234.md) |
| after which operation does my solid differ | `node tools/cad/stages.mjs PART`. CATIA keeps the solid behind every feature, `tools.stored_steps.volumes(raw)` gives them |
| a whole part with one solid and no feature, as after an import | `tools.import247.write(body, name)`. Planes, cylinders, cones, tori, lines and arcs, one closed skin |
| a stored solid or its mesh from plain data | `tools.body232.write`, `tools.display232.write`. Planes, cylinders, cones, tori. It does not yet refuse outlines that cross |
| R17 and R18 | `tools.rows187` reads them, nothing to do |
| `it holds a short row`: old names of faces | `tools.early_names.rows(found, doc.data)`, rows `ShortBrpLocation` with the same serials, [H-190](../formats/h190.md#names-in-parts-first-written-long-ago) |

## The rules

<!-- rules from state/cad-rules.json -->
### sketch

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| DataBloc of SketchSupport | h, v, o. A point (x, y) lies at o + x h + y v, the normal is h x v | write all nine numbers, and the plane as the link GenerElts | **checked** | 1022 | [H-198](../formats/h198.md) `place198.numbers` |
| zx plane | h is (-1, 0, 0), v is (0, 0, 1) | the same | **checked** | not counted apart | [H-192](../formats/h192.md) |
| frame of a new sketch | o is the part origin dropped onto the plane, v is z dropped onto it, h = v x n. On tilted supports only 151 of 200 hold | on level planes as read. On tilted ones state your own h and v | **checked** | not counted apart | [H-198](../formats/h198.md) `place198.frame` |
| sketch on a face | its normal looks out of the material | SupportMode 4, and the plane at the height of the limit. Turn the distance: a plane offset from a face looks into the material | **checked** | not counted apart | [H-198](../formats/h198.md) |
| Sense | times the last number of DataBloc it makes every outline run against the clock, islands too | write every loop against the clock | **checked** | 904 | [H-197](../formats/h197.md) |
| first byte of MngFlgs | 02 construction, 01 centre line, 80 the point of a Hole. None of these belongs to an outline | the same | **checked** | not counted apart | [H-197](../formats/h197.md) |
| an outline inside another | a hole in it. Pad and Pocket take the whole sketch | one sketch with both outlines, no second operation | **counted** | not counted apart | [H-197](../formats/h197.md) |
| spline | degree 5 over the chord lengths, third and fourth derivative zero at both ends. A cubic is wrong | its points are enough for the rows | **checked** | 13 | [H-197](../formats/h197.md) `sketch197 spline` |
| byte 30 of the 52 byte description | kind of the constraint, 15 kinds have a name | the complete row of each kind | **checked** | not counted apart | [H-191](../formats/h191.md) `constraints191 recipe` |
| kind 2c | the value is always the radius. CstAttr_Dimension 1 shows it as a diameter | Tolerance and Range with CstAttr_Dimension 1 | **counted** | not counted apart | [H-191](../formats/h191.md) |
| ellipse | DataBloc holds x, y, turn, r1, r2, t0, t1, s | the same | **counted** | 12 | [H-197](../formats/h197.md) |
| DataBloc of R7Imported3DGeometry, Imported3DArc, 2DUnspec, 2DFrozenSpline | from, to, 1. The shape is in the stored result of the sketch: edges on a plane with o, h and v of the sketch, which run from the first number to the second | not studied. Draw the curve instead | **counted** | 18 | [H-248](../formats/h248.md) |

### pad

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Rev | 0 along the normal of the sketch, 1 against it | the same | **checked** | 553 and 135 | [H-199](../formats/h199.md) |
| limit Type 2 | to the next wall, 4 designs against Type 3. No design separates it from Type 6 | no driving row, Init unset, OffsetFromSurface 0 | **lead** | 5 | [H-199](../formats/h199.md) |
| ThickThin1 | lies inside the outline | the same | **checked** | 7 | [H-199](../formats/h199.md) |
| ThickThin2 | lies outside the outline | the same, and try it in CATIA first | **lead** | 1 | [H-199](../formats/h199.md) |

### pocket

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Rev | 0 along the normal of the sketch, 1 against it, where the limits are lengths | the same | **checked** | 38 and 157 | [H-199](../formats/h199.md) |
| Outer | 1: all material outside the outline is taken away, over the depth of the pocket. 0 or not there: the inside | do not write it yet, draw the outline of what goes | **counted** | 6 | [H-199](../formats/h199.md) |
| limit Type 2 | no design decides it | do not write it | **open** | 0 | [H-199](../formats/h199.md) |

### pocket, hole

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Rev with limit Type 3 or 6 | as with lengths, but where nothing lies ahead of the sketch the cut runs the other way. The whole profile turns at once: a wall ahead has to close all outlines of the sketch together. One that closes only some of them did not count in 4 designs. In 4 and 4 more the cut runs against Rev with material ahead, which is not explained | let Rev point at the material | **counted** | 6 and 7, 1 against | [H-199](../formats/h199.md) |
| limit Type 3 | through to the last face | as Type 2 | **checked** | 19 and 15 | [H-199](../formats/h199.md) |
| limit Type 6 | to the next wall that closes the whole profile, to the last where none does. No design separates it from Type 2 | as Type 2 | **counted** | 9 and 8, 2 against | [H-199](../formats/h199.md) |

### pad, pocket

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| limit Type 0, 1 | a length | the length needs an MFparameter that drives it, MAvalue leads to it | **checked** | not counted apart | [H-194](../formats/h194.md) |
| limit Type 4, 5 | 4 to a plane or flat face, 5 to a surface | Init leads to it, OffsetFromSurface holds 0 or an offset | **checked** | not counted apart | [H-194](../formats/h194.md) |
| a limit at a plane on the other side of the sketch | the whole feature turns round, with its offset and its second length, and runs from the sketch to that plane. What names call the end is still the face at that plane | the same | **counted** | 10 | [H-199](../formats/h199.md) |
| mirrored extent | SymRel holds 2, the second length names it in Valby. Sym stays 0 | the same, no driving row for the second length | **counted** | not counted apart | [H-194](../formats/h194.md) |

### multipad

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| ExtrusionDomain | one for each outline that is picked. Its region is the outline less those next inside | do not write it yet | **counted** | 39 | [H-197](../formats/h197.md) |

### hole

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Rev | 1 drills against the normal of its sketch, -1 along it. With a RefPlane it may lie: then the section sketch decides, it runs from the mouth into the material, first axis ahead | write Rev and the section so that they agree | **checked** | 73 and 4 | [H-199](../formats/h199.md) |
| rows of a Hole | – | StartLimit.OffsetFromSurface always, BottomType 2 where it ends at something, ThdBottomType a number, no second HoleLimit | **counted** | not counted apart | [H-194](../formats/h194.md) |
| Type 1, HoleTaperedType, type record 18 | Diameter is at the bottom. Angle is the whole angle of the cone, 40 where the wall leans 20 from the axis. The hole widens to its mouth | Angle is the one size of the type and a parameter of the Hole | **lead** | 1 | [H-194](../formats/h194.md) |
| Type 4, HoleCounterDrilledType, type record 1b | the type lists Diameter, Depth, Angle | all three are parameters of the Hole behind its Diameter and Depth, in the order Angle, Depth, Diameter | **lead** | 1 | [H-194](../formats/h194.md) |

### shaft, groove

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| FirstAngle, SecondAngle | 360 and 0, both driven. Axis is unset only if the sketch has a centre line | the same | **counted** | not counted apart | [H-194](../formats/h194.md) |
| StartAngle, Rev 1, part of a turn of a Groove | StartAngle is 0 in all designs that decide. One more design with Rev 1 turns to the left | do not write it | **open** | 1 | [H-199](../formats/h199.md) |

### shaft

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| EndAngle with Rev 0 | EndAngle turns to the right about the axis as drawn | the same, and try it in CATIA first | **lead** | 2 | [H-199](../formats/h199.md) |

### chamfer

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Mode | 1 length and angle, 0 two lengths | the first ribbon holds the sizes, each ribbon names one edge | **counted** | not counted apart | [H-194](../formats/h194.md) |
| ReferenceFace | 0: Length1 lies on the left face of the stored edge, 1: on the right one, and Angle stands at its end. That counts at 45 degrees too: where the two faces do not meet at a right angle the chamfer is not the same on both | left and right are the order of the label | **checked** | 17 and 19, 1 against | [H-199](../formats/h199.md) |
| ReferenceFace on all edges of a face | 0: Length1 on that face, 1: on the neighbour | the same, and try it in CATIA first | **lead** | 1 and 5 | [H-199](../formats/h199.md) |
| three even chamfers at a square corner | they run on to a point half the length from each face. Open CASCADE puts a flat triangle there, which takes c^3/12 more. One edge after the other it gives the point | nothing to write, the modeller differs | **lead** | 3 | [H-199](../formats/h199.md) |
| an edge that ends at a wall rising from the face the chamfer lies on | the chamfer goes no further than the edge, and no further than that wall, carried on as a plane. It never adds anything at an outer edge. Open CASCADE runs on past the wall there and fills a wedge | nothing to write, the modeller differs | **lead** | 1 | [H-199](../formats/h199.md) |

### fillet

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| ribbons | the first ribbon holds the radius, each ribbon names one edge | the same | **counted** | not counted apart | [H-194](../formats/h194.md) |
| Face1, Face2 and RemoveFace of a TritangentFillet | the round touches the first two faces and the third, which goes. No radius is stored, it follows from the three | `_FtrList` holds the solid, then the three faces, the one that goes last. One design has Face2 before Face1 there. BitangencyType, BoundariesRelimitationMode, FilletWorkShop and TrimSupportMode are 0 | **lead** | 3 | [H-199](../formats/h199.md) |
| an outer and a hollow round that meet at a flat face, in one feature | the hollow round runs on around the outer one: a torus about the axis of the outer round, its radius the sum of both, its tube the hollow radius. It ends where the wall on the other side of the outer round, carried on as a plane, cuts it. With both radii r that is 0.04707 r^3 more than the two straight strips | nothing to write, Open CASCADE fills another surface in, 0.0921 r^3 | **lead** | 3 | [H-199](../formats/h199.md) |
| a round whose end meets another round | it runs on until it meets that round and both are cut where they cross. Open CASCADE stops it at the flat face before and leaves a small flat piece | nothing to write, the modeller differs | **lead** | 1 | [H-199](../formats/h199.md) |

### draft, split

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| PullDir Orientation -1, SplitType 0 | SplitType is not decided by rows. Draft Orientation -1 has one design for and one against | do not write them | **open** | 2 | [H-199](../formats/h199.md) |

### rectpattern

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Sens1, Sens2 | 1 along the direction, 0 against it | 1, and turn the direction | **checked** | 18 and 12, 1 against | [H-199](../formats/h199.md) |
| Line1 is an edge of one Pad | the direction is right x left, the outward normals of its two faces, at an edge that stands out. None of 68 such edges is against it | prefer a reference plane | **checked** | 18 and 12 | [H-199](../formats/h199.md) |
| Line1 is an edge in a hollow, or between two features | in a hollow the direction is left x right, seen in two designs. Between two features one design for it, one refused against | do not write it, take a reference plane | **open** | 3 | [H-199](../formats/h199.md) |
| Line1 is a reference plane | XY: x then y. YZ: y then z. ZX: z then x | the plane, Sens1 1 | **lead** | not counted apart | [H-199](../formats/h199.md) |
| Line1 is the end or start of a Pad | H of its sketch, then V | the same | **counted** | not counted apart | [H-199](../formats/h199.md) |

### circpattern

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| AxialSens | 1 turns to the right about the direction or the outward normal, 0 to the left | 1 | **counted** | 8 and 2 | [H-199](../formats/h199.md) |
| axis is a flat face | the axis runs through the origin of the part, not through the middle of the face | prefer an axis or a round wall | **counted** | 25 | [H-199](../formats/h199.md) |

### rectpattern, circpattern

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Nu, Nv | the place of the feature in the grid, counted from 1, 7 of 13 or 2 of 2. The rows i and j are not: two designs hold i 2 and are the stored solid only with the feature at the first place | 1, and Posj the two counts, then -1 for each other place | **counted** | 13 | [H-199](../formats/h199.md) |
| 3 in Site.Posj | a copy stands there as at any other place. H-196 took it for an empty place, from the rows alone, and was wrong | -1, CATIA writes that nearly always | **checked** | 8 | [H-199](../formats/h199.md) |
| Item, no ListSpec | one feature is repeated, there are no copies | the shortest form | **counted** | not counted apart | [H-196](../formats/h196.md) |
| DesignIntent, also of a UserPattern | 0: each copy of a Hole or Pocket takes away the piece that the feature itself cut, and no more, also where more material stands. 1: each copy cuts anew with the whole tool. They differ only where the tool leaves the material | 0 is the common form, 267 designs against 43. Write 1 where the whole tool is meant | **lead** | 2 and 3 | [H-196](../formats/h196.md) |
| Item, where it is a pattern | the copies of the first pattern and what that one began with are repeated together | not written yet. A pattern that repeats the copies alone is another solid | **lead** | 2 | [H-196](../formats/h196.md) |

### rectpattern, circpattern, mirror

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| ListSpec and GenerTool | a full copy of each feature, all of one place, then the next place. The order changes the solid where a pad and a pocket overlap | copies in the same order, each row names its original | **checked** | 107 | [H-196](../formats/h196.md) |
| neither Item nor ListSpec | the solid so far is repeated | the same | **counted** | not counted apart | [H-196](../formats/h196.md) |

### mirror

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| features listed | R19 to R21 hold copies also for one feature. Both sketch directions are mirrored and Rev turned round | the same | **checked** | not counted apart | [H-196](../formats/h196.md) |
| SymPlane | a plane of the origin in 46 designs, a flat face in 25, another plane in 17 | any GSMPlane, or a face by name | **counted** | 46 and 25 and 17 | [H-194](../formats/h194.md) |

### userpattern

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| what is carried to each point | the centre of a Hole, else the centre of gravity of the tool | do not write it yet | **counted** | not counted apart | [H-199](../formats/h199.md) |
| VertexList, each with Label and _Support | names every point the pattern goes to by the last number of its ReportName, without the point of the feature itself. The sketch may hold more points, in 28 designs it does | one entry for each place. NbCopy is their number and one, in 732 of 734 | **counted** | 35 | [H-194](../formats/h194.md) `names190.Part.places` |

### any

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| ResultIN | the result of the solid before in the list of the body, unset for the first | lead the next feature to the new one, touch nothing behind | **checked** | 1028, 1 against | [H-196](../formats/h196.md) `combine196 check` |
| CurrentFeature | the feature that is being worked on. Features behind it stay listed, chained and built | lead it there, leave ResultOUT of a MechanicalTool at the last solid | **counted** | not counted apart | [H-196](../formats/h196.md) |
| NewActivity, Activity | NewActivity 0 is off. Where it is unset the own Boolean Activity decides: 1 off, 0 and 2 on | NewActivity 0, and add 1 to the number in front of it, 1020 in a feature never switched. Nothing else. The solid before passes through | **counted** | 30 and 36 | [H-193](../formats/h193.md) |
| number in front of NewActivity | how often the feature was switched, from 1020. Even is on, odd is off. An AxisSystem starts elsewhere, and numbers of ten digits follow no count | add 1 with each switch, on and off | **counted** | 47 | [H-189](../formats/h189.md) |
| number in front of an input | the highest identifier among what it names | the same | **checked** | not counted apart | [H-187](../formats/h187.md) `seen187` |
| CATDocumentProperty | every type of a row has a place | a missing place is the one suspect for the part CATIA would not update (E29) | **counted** | not counted apart | [H-151](../formats/h151.md) `built226` |
| features never built | 1 of 484 waiting features in public parts | call unbuilt229.consistent as the last step of the specification route | **checked** | not counted apart | [H-229](../formats/h229.md) `unbuilt229.consistent` |

### body

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| MechanicalTool or HybridBody | two forms that do not mix. Only MechanicalTool has ResultOUT, it leads to its last solid | look at the main body first | **checked** | not counted apart | [H-189](../formats/h189.md) |
| a body that starts with a Pocket, Hole or Groove | it is that volume. Assemble takes it away, Add and Remove do what they say | do not write it yet | **counted** | not counted apart | [H-199](../formats/h199.md) |

### booladd, boolremove, boolintersect

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| ToolList | exactly one body, the second operand. The body before is the first | HybridBody: the boolean owns the body. MechanicalTool: the part keeps it | **checked** | 117 | [H-196](../formats/h196.md) |

### translate, rotate, symmetry, scaling

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| ToTransfor | the nearest solid feature before it in the list, 46 of 46, or an earlier move. Type 0 direction and distance, 1 two points | do not write it yet | **counted** | 16 and 6 and 6 and 13 | [#18](https://github.com/MLYengineering/catre/issues/18) |

### solid

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| a Solid without a feature | one Solid owned by the body | the empty part and that Solid | **counted** | not counted apart | [H-192](../formats/h192.md) |

### any that picks

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| Label of a FeatureFVERTEX, FeatureWIREFVERTEX or FeatureBORDERFVERTEX | a corner as a point. BrpBRedge with the number of a 2DPoint: that point of the sketch. BrpVertex with two curves of one sketch: where they meet. With three planes of an AxisSystem: its origin. With three flat faces: where they meet | not written yet. Which end of a curve `_RelativeSens` means is not known | **counted** | not counted apart | [H-198](../formats/h198.md) |
| Support of a FeatureAXIS | the axis of the round wall that stands there. Of a Pad or Pocket it runs through the middle of the arc in the sketch, along the way the feature grows. Of a Shaft or Groove it is the axis of that feature | not written yet | **lead** | 3 | [H-198](../formats/h198.md) |
| CenterMath of a GSMCircle | its middle, its radius, and the direction from there to where it starts, seven numbers. Limits 1 is the whole circle, 2 from the first point to the last. Which way round is open with two points and a radius, both are tried, the shorter first | the same seven numbers, they follow from the definition | **counted** | not counted apart | [H-198](../formats/h198.md) |
| text of ShortBrpLocation | 2(E,2) end, 2(E,1) start, 2(E,0(E,n)) the side of the sketch element with report number n | keep the report numbers of a sketch that is edited | **checked** | not counted apart | [H-190](../formats/h190.md) `names190 faces` |
| two faces that became one | CATIA finds the face under each of its names | the program has to keep all names of a merged face: 19 equal designs stop there | **counted** | 19 | [H-199](../formats/h199.md) |
| a face of a MultiPad or MultiPocket | 2(E,2(E,0)) and 2(E,1(E,0)): end and start of one outline, the inner maker is the Result of its ExtrusionDomain. Several inside: ends that became one. A side is named as of a Pad | not written yet | **counted** | 8 | [H-190](../formats/h190.md) |
| the image of a face where a whole body is mirrored | the mirror, no key, and the whole name of the face it is the image of. An image of an image holds the first one | not written yet | **lead** | 2 | [H-190](../formats/h190.md) |
| _BeginLimits, _EndLimits, _Limits | one piece of what the name stands for is meant. Begin and end name the faces at the two ends of an edge, which runs along the normal of its right face times that of its left one. _Limits name the faces beside the piece of a face | not written yet | **counted** | 6 | [H-190](../formats/h190.md) |

### parameter, formula

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| body of Formula | metres and radians. A LENGTH is stored in mm and an ANGLE in degrees. A bare number beside a length is in metres | always put the unit behind a number: 5mm, 30deg | **checked** | 346, 3 against | [H-246](../formats/h246.md) `formulas246.value` |
| #n_ in body, paramin | the n-th input. Numbers rise by first use | one number for each input, also where it is used twice | **counted** | 363 | [H-246](../formats/h246.md) |
| param of Formula | the signature, (#1_ :  #In LENGTH) : LENGTH and a line feed | write it from the kinds of the inputs and of the result | **counted** | 363 | [H-246](../formats/h246.md) `formulas246.signature` |
| Boolean under active, 2 on, 1 off | on: the result names the relation in Valby. Off: it never does | write both together | **counted** | 380 | [H-246](../formats/h246.md) |
| paramin F4 and Valby D4, or E4 and C4 | settled, nothing stale. Or open, and relation and result both stale | store the computed number with F4 and D4, or leave both open and stale. Not tested in CATIA | **counted** | 126, 1 against | [H-246](../formats/h246.md) `formulas246.state` |
| value row owned by a ParameterSet | role is the kind, flag 8, the name in the field name | write this form. The ParameterSet stands in _FtrList of the part | **counted** | 190 | [H-246](../formats/h246.md) |
| Integer under paramout | the result is cut, not rounded | round inside the formula if that is meant | **lead** | 1 | [H-246](../formats/h246.md) |

### close, thick, split

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| CloseElement, Surface, SplitPlane | the surface feature has a result of its own in CATMFBRP, an open shell in CGMGeom. Take its faces, whatever kind it is | not written. Write the solid it gives | **counted** | 50 | [H-260](../formats/h260.md) |
| the number in front of the sides of a shell (61) | 3 an open shell, 1 a volume, 8 or -1 a cavity | 3 for a surface, in all three forms of the file | **counted** | 1234 | [H-260](../formats/h260.md) |
| faces of a CloseSurface | of a surface that is closed: the same face records and names as the surface. Of an open one: new records and flat lids | not written | **counted** | 19 | [H-260](../formats/h260.md) |
| name of the face a Split leaves | the result of the Split and the face of the surface. For a plane only the result | not written | **lead** | 4 | [H-260](../formats/h260.md) |

### rib, slot

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| the path or outline where it is no sketch | the curve has a result of its own, a wire of edges with a spline of class 16, a line or an arc in space. Take its control points | not written | **counted** | 15 | [H-260](../formats/h260.md) |

### loft, removedloft

| Field | Reads as | Write | Level | Designs | Note |
|---|---|---|---|---|---|
| GSMLoft with two Sections and no Guides | straight lines from one outline to the other. SectionCurve names the outline, ShapeFeatureIn and ShapeFeatureOut stand for ResultIN and ResultOUT | not written | **counted** | 10 | [H-261](../formats/h261.md) |
| name of a side | the curve of the last section, then that of the first | not written | **counted** | 10 | [H-261](../formats/h261.md) |
| BooleanOperation | 2 adds, 3 takes away | not written | **lead** | 1 | [H-261](../formats/h261.md) |
<!-- end -->

## Kept up to date

A rule changes its level when a check or a native test says so, in the record first. What each check changed is in the note behind it.
A wrong rule or a part that breaks one: [issue 18](https://github.com/MLYengineering/catre/issues/18), to Corpus.
