# What native parts show, as rules for a writer

[Research register](RESEARCH.md) · [The corpus](../formats/h187.md#the-corpus) · [Coordination](https://github.com/MLYengineering/catre/issues/18)

One page for whoever writes a CATPart: what CATIA wrote in public parts, said
as a rule, with the command that prints the rows and the note that holds the
counts. Offline. CATIA opened none of our files for this page. A rule says
what native files look like. It does not say that CATIA refuses the rest.

Base: about 4,050 specifications of R19 to R34, 2,006 designs, 53 producers,
2,491 pairs of consecutive saves. Released rule by rule. "Checked" means that
a second program, written without the first, came to the same result.

**Applying the rules on 1 January.** The original observations below describe the generators at the time of each study. [H-208](../formats/h208.md) now remaps catalogue numbers and repairs the older body result. The [Studio update](https://github.com/MLYengineering/catre/commit/238fa26) adds the two display fields for diameter constraints. Keep historical fixtures separate from freshly generated outputs. [Check both sides of a conversion](../examples/interop/README.md#hole-position-before-and-after-conversion).

Building the CAD program? [Every rule by operation](FOR-CAD.md), with how well it is known.

## References between objects · H-187, checked

1. In front of a synchronized input stands the highest identifier among the objects it names, also for a list. For a field of another object it is the number in front of that field.
2. A target with identifier 0 has nothing to hold. Its owner mostly holds 1.
3. Check a part: `python3 -m tools.seen187 PART`. [Counts](../formats/h187.md#the-number-in-front-of-a-synchronized-input).

Codex found rule 1 independently in [H-195](https://github.com/MLYengineering/catre/blob/0c1f06c1ae184edbd98eb8ea842ccd232e4823e1/formats/h195.md).

## Any object: what its row holds · H-188, its findings on our parts checked

`python3 -m tools.table188 show KIND` prints fields, types, markers, owner and
targets from up to 50 producers, `--release R19`, `R20` or `R23+` for others.
`judge PART` compares a part with it. Neither needs the corpus. No finding is
no promise: the one design that failed in CATIA has none. [Counts](../formats/h188.md).

1. **Hole:** leave out the second `HoleLimit` that nothing owns, with the three rows it owns. No public Hole has one, all seven shipped hole parts do.
2. **Hole:** `ThdBottomType` holds a number, normally 0, never an empty field. Same seven parts.
3. Body and properties go together: a `MechanicalTool` with `ResultIN` leading to its `ResultOUT`, or a `HybridBody` with `ResultIN` leading to the body itself. Both are native.
4. Drop the other leads of H-173 and H-176: a missing `LastReportName`, a constraint naming the axis origin and the order of fields. CATIA does all three. It even reorders the fields of one object between two saves.
5. One catalogue has one number in front of its type records within a part. Parts differ in that number, so a row moved from another part needs the number of its new part. `graft172.append` copies the donor's.
6. Type, tag and marker of a field are the same from R19 to R34. Later releases add fields.

## Empty part, sketch, pad, and a writer for any specification · H-192, round trip checked

`tools.empty192.read(spec)` takes a specification stream apart into plain
values, `write(doc)` puts it together again: byte for byte in 3,781 of 3,781
parts that read. So a list of rows is a complete description of that stream.

```sh
python3 -m tools.empty192 write -h      # an empty part, with a sketch, with a circular pad
python3 -m tools.empty192 rows PART
```

This is the specification stream only. Solid, history and the container with
the current identifiers have to match it. [Template, streams, counts](../formats/h192.md).

1. An empty R21 part is 14 rows, 15 with a geometrical set. The first sketch adds 6, always in this order: `PRTSketch`, `SolveManager`, `SketchSupport`, `2DAxis_Origin`, `2DAxis_HDirection`, `2DAxis_VDirection`. The first pad adds 16.
2. Sketch axes: XY is H (1,0,0), V (0,1,0). YZ is H (0,1,0), V (0,0,1). **ZX is H (−1,0,0), V (0,0,1).** 3,355 of 3,426 sketches, the rest were turned or moved by hand. The plane is written twice, as link `GenerElts` and as nine numbers in `DataBloc`.
3. A pad that owns its sketch lists it in `_FtrList`, and the body does not. A sketch that stays in the body is not listed in the pad. Both are native.
4. Numbers below 5,120 take one or two bytes, the numbers 1, 0 and −1 one byte, a word of 49 bytes or more `00` and a four byte length. Dictionary and type table stand in order of first use. Our shipped parts write identifiers near 4,200 in five bytes, which no native part does.
5. The number in front of a type record is the place of the catalogue in `CATDocumentProperty`. Before the first sketch or pad its catalogue has to be added there.
6. Smallest part for geometry without a history, such as an import: the empty part and one `Solid` owned by the body.

## Adding a feature to a part · H-189, rules 1 and 2 checked

From 2,425 pairs of saves in which a designer changed a public part.
`python3 -m tools.revisions189 -h`. [Counts](../formats/h189.md).

1. Look at the main body first. There are two forms and they do not mix:

| | `MechanicalTool` | `HybridBody` |
|---|---|---|
| `ResultOUT` of the body | leads to (last solid feature, `ResultOUT`) | does not exist |
| the sketch belongs to | the body, which lists it | the feature, which lists it |
| `ResultIN` of the properties | (body, `ResultOUT`) | the body |

2. So in a `MechanicalTool` a new last feature also takes over `ResultOUT` of the body. The transplant leaves it on the earlier feature when the donor did not name it.
3. `ResultIN` of the new feature leads to (feature before, `ResultOUT`), also if it came first in its donor. Inserted in the middle, the one behind is led to the new one.
4. `CurrentFeature` of the part leads to the new feature: 203 of 216.
5. New and changed rows get identifiers above all others and a second no earlier than the latest in the part. Serials go on from the count.
6. A writer switches a feature off with `NewActivity` 0, adds 1 to the number in front of it, and changes nothing else. [The count](../formats/h189.md#the-count-of-switches) starts at 1020. A reader needs a second form: where `NewActivity` is unset, the feature's own Boolean under `Activity` decides. 1 is off, 0 and 2 are on. All 120 features with a 1 hold `_MechModInactiveResultOUT`, none of the 5,507 others does, and none of 56 such Pads is in the stored mesh ([H-193](../formats/h193.md#another-reading), one producer so far). Removing one leads the feature behind it to the result before.
7. Display entries exist for sketch rows, not for features, parameters, limits or solids.

## Names of faces and edges: fillet, chamfer, sketch on a face · H-190, grammar checked

`python3 -m tools.names190 faces PART` lists the faces a Pad or Pocket has and
what they are called, `name` prints the rows for a use. [Counts](../formats/h190.md).

A name does not describe geometry. It says which feature made the face and
from which sketch element.

| Face | Text | Made by |
|---|---|---|
| end of a Pad or Pocket, at `EndLimit` | `2(E,2)` | the feature |
| start, at `StartLimit` | `2(E,1)` | the feature |
| side face of a sketch element | `2(E,0(E,n))` | the feature, then its sketch. n is the last number of the element's `ReportName` |

1. Rows for a face: `FeatureRSUR` or `FeatureFSUR`, then `BrpRsur`, then `ShortBrpLocation` with the text and the makers. For an edge: `FeatureREDGE`, then `BrpIRedge`, then one such chain for the face on the left and one for the face on the right. Each row is owned by the one above.
2. A side face is only found while its sketch element keeps its report number. Keep these numbers when a sketch is edited, or every fillet on it loses its edge.
3. A sketch on a face: `FeatureFSUR`, named by `GenerElts` of the `SketchSupport`, `SupportMode` 4, and the sketch plane at the height of the limit.
4. The name is older than what uses it. Its identifier is below that of the sketch support in 10,313 of 10,315. E29, the one design that failed in CATIA, has it the other way round. The missing catalogue of H-151 is the other candidate. A corrected part should fix both.
5. `CurrentResolveScopeInfo` is the number of the support's newest result in the history, so the host needs that result. What to write for a feature without one is open.
6. Not predicted yet: faces of holes, shafts and ribs, and faces that were split or merged.

## Recipes per feature kind · H-194, rules 1 and 2 checked

`python3 -m tools.recipes194 show Shaft` prints the rows a feature owns, with
fields, markers, defaults and references. `check PART` compares a part. 25
kinds: Pad, Pocket, EdgeFillet, Chamfer, Hole, Shaft, CircPattern, Mirror,
RectPattern, Thread, Remove, MultiPad, Rib, Add, Split, CloseSurface,
Intersect, UserPattern, Groove, Shell, Slot, Assemble, ThickSurface,
Thickness, Draft. [Counts, and how well each carries over](../formats/h194.md).
The last seven rest on few designs. ThickSurface and Thickness did not
carry over to other producers.

1. **A dimension in force has a driving row:** an `MFparameter` owned by the feature, with `MAvalue` at the dimension. One that only stands there has none. 10,865 of 10,865 pads and pockets.
2. **Limits of Pad and Pocket:**

| `Type` | | Driving row | `Init` | `OffsetFromSurface` |
|---:|---|---|---|---|
| 0, 1 | dimension | yes | unset | not needed |
| 2 | up to next | no | unset | 0 mm |
| 3 | up to last | no | unset | 0 mm |
| 4 | up to plane | no | the plane or flat face | 0 mm or an offset |
| 5 | up to surface | no | the face | 0 mm |
| 6 | up through next | no | unset | 0 mm |

   The rows do not tell 2, 3 and 6 apart. Those names are cadmpeg's. Changing the type byte alone leaves a part CATIA never wrote.
3. `Rev` 0 grows the first limit to the side of the sketch normal, 1 to the other: 271 of 275 against the stored solid. Mirrored extent: `SymRel` holds 2, the second length names it in `Valby` and has no driving row. `Sym` stays 0.
4. **Shaft, Groove:** first angle 360, second 0, both driven. `Axis` is unset only if the sketch has a centre line.
5. **EdgeFillet, Chamfer:** the first ribbon holds the size, each ribbon names one edge. Chamfer `Mode` 1 is length and angle, 0 two lengths.
6. **Patterns:** `Site.Posj` is the two counts and then −1 for each place but the seed's, 3 in a few. A copy stands at a 3 too, in 8 of 8 designs decided by the stored solid ([H-199](../formats/h199.md)). The first reading, a place left empty, was wrong. Neither `Item` nor `ListSpec`: the solid so far is repeated. A full turn has `CompleteCrown` 1 and a relation that computes the step.
7. **Bodies:** a boolean holds one body in `ToolList`. In a `HybridBody` the boolean owns that body, in a `MechanicalTool` the part keeps it.
8. **Hole:** `StartLimit.OffsetFromSurface` is always there, 3,315 of 3,315, and missing in our eight. `BottomType` is 2 when the hole ends at something.

With these kinds 926 of 1,028 public designs are covered by kind, with Pad,
Pocket and Hole 278. Only 152 of them name no face, edge or corner, so the
names of H-190 are needed for nearly everything.

## Combinations: bodies, booleans, patterns · H-196, chain checked

`python3 -m tools.combine196 check PART` reports broken combinations. [Counts](../formats/h196.md).

1. **A body is a chain.** Each feature takes the result of the one before it in the list, 6,538 of 6,539. Surface operations in the list (`GSMLoft`, `GSMTranslate` and their like, never a sketch) are links of the same chain. Put in the middle: lead the next one to it and touch nothing further behind.
2. **Work object:** only `CurrentFeature` and the display say where it is. Features behind it stay listed, chained and built, and `ResultOUT` of a `MechanicalTool` stays at the last solid.
3. **Boolean:** the host's result first, the other body second. `ToolList` holds exactly one body, with a chain of its own. No body is taken twice, the main body never. 364 of 364.
4. **Bodies side by side are normal:** 1,860 further bodies with a solid are taken by no boolean, 364 are.
5. **Pattern of one feature:** `Item` and no copies. **Of several:** `ListSpec`, and in `GenerTool` a full copy of each, place by place. Each copied row names its original. Inside a copy links stay in the copy.
6. **Order of copies:** all features of one place, then the next place. Doing one feature at all places first gives another solid where a pad and a pocket overlap.
7. **Mirror** in R19 to R21: a list with copies, also for one feature. Both sketch directions are mirrored and `Rev` turned round.
8. A mesh hangs on the last feature, never on its `Solid`: 1,062 of 1,062. Our parts hang it on the `Solid`.

## Sketch content: splines, construction, islands · H-197, lines checked

`python3 -m tools.sketch197 -h`. The module turns a native sketch into
entities and constraints of the solver of catre CAD and lists what has no word
there: every element in 5,515 of 5,662 sketches, everything in 4,063.
[Numbers of each element](../formats/h197.md).

1. Line: x, y, dx, dy, t0, t1, 1. Arc: x, y, turn, r, t0, t1, s, against the clock for s 1. Ellipse: x, y, turn, r1, r2, t0, t1, s. The start point lies at t0, the end at t1.
2. **A spline is fixed by its points:** degree 5, parameter the sum of the chords, continuous up to the fourth derivative, third and fourth zero at both ends. Found again in the stored solid for 28 of 30 curves. A cubic through the same points lies up to some percent of its length beside it.
3. First byte of `MngFlgs`: 02 construction, 01 centre line, 80 the point of a Hole.
4. `Sense` times the last number of `DataBloc` makes every outline run against the clock, islands too.
5. A Pad or Pocket takes the whole sketch. An outline inside another is a hole. To choose outlines, CATIA uses a `MultiPad` with one `ExtrusionDomain` each.
6. A slot or hexagon is lines, arcs and constraints, nothing of its own.
7. Gaps between curves stay below 1e-6 mm in nearly all native sketches.

## A built feature · H-226, checked and corrected

What a file holds once CATIA has built a feature. `python3 -m tools.built226 PART` looks for each of these.

1. **Adding is appending.** In 23 of 25 clean pairs of saves every older result and cell of `CATMFBRP` stays as it was, only the old solid is no longer marked as shown. New tags of `CGMGeom` lie above all older ones.
2. **Three streams carry the design:** the specification, the stored solid after every step, and the history. All others name or repeat what is in them, and have to be written too. `CATSeeBodyCont` names the tags of shown bodies, `CATDocumentProperty` needs a place for the type of every row.
3. **Two results for each Pad, Pocket, Hole, Shaft and Groove:** its tool, and the `Solid` made from the tool and the solid before. An edge feature has only the `Solid`.
4. **A type without a place in the catalogue** is the one known suspect for a part CATIA would not update (E29, [H-151](../formats/h151.md)).
5. **The outlines stored with the solid count.** CATIA rebuilt from them in A2 and A3 of the [second session](NATIVE-RUN-2.md), not from the rows.

## Is a rebuilt solid the right one? · H-234, adjusted on the parts it is measured on

Do not compare volumes with CATIA's mesh: it may show a circle as an octagon. Its corners lie exactly on the faces. So ask whether all corners are on the skin, whether the corners of each triangle share a face, and whether every sharp edge has corners. Where the mesh is closed, also whether every face holds a triangle and the volume is right but for the chords. `judge` in `tools/cad/shown.mjs`, [note](../formats/h234.md).

## Placement · H-198, reference planes checked

`python3 -m tools.place198 sketch --plane zx --offset 20` prints what to store,
`check PART` compares rows with the stored solid. [Formulas](../formats/h198.md).

1. **A sketch point (x, y) lies at o + x h + y v.** `DataBloc` holds h, v, o, the normal is h × v. The stored geometry has that plane in 4,765 of 4,765.
2. New sketch on any plane: o is the part origin dropped onto the plane, v is z dropped onto it, h = v × n. On a level plane h is +x. On tilted supports that held for only 151 of 200: write your own h and v there.
3. Offset plane: p + d n. With `Orientation` 1 it is p − d n, and the normal stays.
4. Angled plane: the normal turned about the line by the right-hand rule.
5. **A sketch on a face looks out of the material. A plane offset from a face looks into it.** So the distance turns its sign between the two.
6. Sketches that were moved or turned, and most that place a Hole, have numbers nobody can derive. Read them, and keep them.

## Sketch constraints and dimensions · H-191, kinds checked in a sample

`python3 -m tools.constraints191 recipe KIND` prints the complete R21 row,
with `--reference` for a reference dimension. `check PART` judges a part.
[Counts and exceptions](../formats/h191.md).

| Solver of catre CAD | In the file, R19 to R22 | Names, in this order |
|---|---|---|
| `coincident` | `22` | point and point, line or circle. Two lines: collinear |
| `horizontal`, `vertical` | `31`, `32` | the line, then the H or V axis of the sketch |
| `parallel`, `perpendicular` | `28`, `2a` | two lines |
| `tangent` | `24` | circle and line, or two circles |
| `concentric` | `23` | two circles, or point and circle |
| `midpoint` | `33` | point, line |
| `symmetric` | `2d` | two elements of one kind, then the line |
| `fix` | `20` | one element. No geometry can confirm this one |
| `equal` | none before R28 | in R21 two dimensions have to say it |
| `length` | `25` | the line, which is also the `father` |
| `distance` | `21` | two elements. Two lines: also keeps them parallel |
| `distanceX`, `distanceY` | `21` | two points, then the axis they are measured along |
| `radius`, `diameter` | `2c` | the circle, which is also the `father`. The value is always the radius |
| `angle` | `26` | two lines. [Side and orientation](../formats/h191.md#the-row) say which angle |
| no name yet | `2e` | two lines or points at equal distance from a point |

1. The kind is byte 30 of the 52 byte description. In the 65 byte form, R23 and later, it is byte 46 and three higher.
2. `blocs` repeats `elts`. `father` is the sketch, except for length and radius.
3. A driving dimension has `mode_integer` 1 and `values` with marker F4. A reference has 2 and E0, and its value leads back to the constraint by `Valby`.
4. A circle that shows a diameter has `CstAttr_Dimension` 1 and then also `Tolerance`, an empty list, and `Range`, four zeros. An arc mostly has 2 and neither. Our generators write 1 without the two fields.
5. New constraints go to the end of the sketch's list and of the solver's list.
6. R21 has no mark for a solved or fully constrained sketch. A sketch with freedom left is normal: 7,004 of 19,398.
7. Rectangle about the origin: four shared points, four lines, 2 × `31`, 2 × `32`, 2 × `2e` with the origin, 2 × `25`. Located circle: a point, `21` to V, `21` to H, and `2c`.

## Features that are not built yet · H-193, rule 1 checked in a sample

`python3 -m tools.unbuilt193 state PART` lists what is pending, failed or off.
`compare PART` lists states no public part was seen to hold. [Counts](../formats/h193.md).

1. Open an input only if its target is stale or has another identifier than the one held. The transplant opens more: `python3 -m tools.unbuilt193 settle IN OUT --from SERIAL` takes those marks back. Two checks of `graft172` then fail by design.
2. A pending feature that is on and was never built is rare in native files: 1 of 484, after a failed update. Of 70 features that were new in a pending save, 69 had a result. So a part that holds only a specification for its features is a state CATIA hardly ever saves. Whether it takes one is the open native question.
3. A feature that is off, `NewActivity` 0, passes the solid before it through: 1,427 of 1,427. A new feature inserted switched off is a second form to test. It needs an entry in the history with the cells of the feature before.
4. A sketch CATIA never solved holds fixed start numbers in its references, all open. [The list](../formats/h193.md#a-sketch-that-was-never-solved).
5. A failed update leaves a field `__UpdateError`. Read it after a native test before asking what went wrong.

## The whole tree, rebuilt · H-199, checked and corrected

`python3 -m tools.rebuild199 read PART` gives the document of the CAD program,
or says why not. From the rows alone 652 of 749 public designs give the solid
CATIA stored, 643 of them held against the exact solid in the file. It decides the senses the recipes left open: sides of Pads,
Pockets and Holes, uneven chamfers, directions of patterns.
[Counts and the designs against](../formats/h199.md). The rules by operation,
for whoever writes parts, stand in [one table](FOR-CAD.md).

## Parameters and formulas · H-246

`python3 -m tools.formulas246 PART` computes each formula and says what does not agree.
CATIA computes in metres and radians: 45,523 of 45,529 give the stored number.
A bare number beside a length is in metres, so always write `5mm`. A formula that
is on is named by its result in `Valby`, one that is off never.
[Rows, texts and states](../formats/h246.md).

## What a pattern repeats · `DesignIntent`

With 0, the common form, each copy takes away only the piece that the Hole or
Pocket itself cut. With 1 it cuts anew with the whole tool.
[Five designs decide](../formats/h196.md), three producers.

## A curve without a shape · look at the stored sketch

Curves taken from a face, from another feature or frozen hold only where they
begin and end. CATIA keeps the finished sketch in `CGMGeom`, in the coordinates
of the sketch, with [every one of these curves](../formats/h248.md). 64 of 65
were found, 18 designs of 8 producers.

## Coming

Names of faces on Holes, Shafts and Grooves (H-213), and whole files with
every result stored (H-232, [the ring](../formats/h232.md)).
