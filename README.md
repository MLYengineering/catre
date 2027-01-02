# catre · Read and write CATIA V5 CATPart files with Python

catre is an experimental, open-source **CATIA V5 R21** reader and writer. Its Python generators build complete `.CATPart` examples from dimensions, without a template or a running copy of CATIA.

**A generated part passed a native edit, Update, save and reopen after restart.** On 27 December 2026 a tester changed the existing driving radius in K5.13 from 15 to 18 mm. CATIA V5R21 SP0 rebuilt the pocket and kept the new geometry on one installation.

## Design a part in the browser

[**Open catre CAD**](https://mlyengineering.github.io/catre/cad/) · [What it does and what CATIA has confirmed](docs/CAD.md)

Sketch with constraints, build pads, pockets, threaded holes, fillets and patterns, and save a native V5R21 CATPart, a CATIA macro, a FreeCAD or SolidCraft file, STEP or STL, and a dimensioned drawing as PDF or DXF. Open FreeCAD, SolidCraft and STEP files and take them to CATIA. Nothing is installed or uploaded. Plates of the tested families are written complete. Other parts are written as a feature tree that CATIA has to build with Update. **No CATIA has opened a part of that second kind yet.**

It opens CATParts too. **Of 822 public designs it had never seen, 576 came out right**, 70 %: with every feature or as the imported solid they hold, equal to the solid CATIA stored or showed. They come from 42 producers, one of which stands for a quarter. [How that was counted and what stops the others](docs/READING.md#parts-the-program-had-never-seen).

## What changed on 1 January 2027

[**CATPart research and open tests**](https://mlyengineering.github.io/catre/catpart-research.html) · [**Compare seven related projects**](docs/REFERENCES.md#collaboration-questions) · [**Coordinate in #18**](https://github.com/MLYengineering/catre/issues/18)

The [writer rules](docs/PATTERNS.md) cover 2,006 public designs. They explain how sketches, bodies and named faces connect. The [extended writer](formats/h212.md) uses these observations to write nine more feature types. In a separate [feature transfer trial](formats/h208.md), 18 of 49 transfers passed all 17 offline checks. The tool refused the rest.

Start with [two holes at the same coordinates](examples/interop/README.md#hole-position-before-and-after-conversion). Compare which distances the file stores and which a new writer generates. No CATIA installation is needed. The [second native session](docs/NATIVE-RUN-2.md) confirmed 31 of 32 generated edits on the first installation. An external edit to a CATIA-created part remains the [next native test](docs/ROADMAP.md#next-combined-test).

## The research behind it

[**Explore the plate**](https://mlyengineering.github.io/catre/) · [**Read the native evidence**](docs/NATIVE-RUN-2.md) · [**Start with Python**](#inspect-two-catpart-files-without-catia) · [**SDK plan**](docs/SDK-PLAN.md) · [**Contribute**](CONTRIBUTING.md#first-contributions)

## Compose a plate without CATIA

[Build a slotted plate from STEP](docs/M5.md#plates-with-through-slots).
The experimental `--slots` route reconstructs a limit switch plate,
a motor mount and a [NEMA 23 stand-off](formats/h242.md). The last
has six straight sides, eleven Holes and five independent Pockets.
Edit the middle slot from the CATPart alone and compare the placed
STEP export with a separate cut. Native verification remains open.

[Keep the same Hole after moving a plate](docs/M5.md#transfer-a-hole-pick).
On seven rounded plates, rotating the STEP changed 28 of 35 Hole
numbers. The experimental `edit --pick-from` command checks the whole
pattern and refuses tied selections. A known base face resolved 27
picks in total. The [evidence](formats/h254.md) is offline.

[Convert a rounded machine part from STEP](formats/h214.md). The
PixiePlacer Z-axis riser becomes one R21 CATPart with four arcs, a Pad
and four positioned Holes. Reopen it without STEP, change one corner
and one diameter, then export and reimport the solid. With
`--rounded --constrain-outline` all 19 editable dimensions agree
offline. The Pad sketch has zero local freedoms in the rank check.
The older `--tangencies` option preserves 17 dimensions and leaves
eight freedoms. Native regeneration of this design remains open.

[Rebuild a real lathe head plate from STEP](formats/h180.md). The
generated R21 CATPart has a Pad, four positioned Holes and 13 editable
dimensions. Change both mounting pitches, thickness and diameter in
one regeneration. A second reader and an independent solid check agree
offline. Native CATIA acceptance is open for this part.

[STEP import and export](formats/h178-step.md) infer a new tree. Plain
plates support up to seven through Holes within the mesh budget. The
20-Hole strip remains a neutral STEP result. Use `--rounded` explicitly
for the four-corner family.

[Turn a STEP plate into an editable R21 CATPart](formats/h175.md).
The offline example infers five features and 15 dimensions from one
solid. Reopen the result and change plate thickness and pocket depth
together. The original design history is unknown.

[Drill through a moving pocket floor](docs/M5.md#drill-through-a-moving-pocket-floor).
Deepen a rectangular pocket from 6 to 9 mm. A through hole inside it
loses 3 mm of wall while its exit stays fixed. The [R21 offline test](formats/h168.md)
checks which face changed, measures both rims and refuses a wall that
extends into empty space. A native test is still open.

[Build a mounting plate with a rectangular pocket and three Holes](docs/M5.md#a-mounting-plate-with-a-rectangular-pocket).
Change the stock height, pocket depth and one blind depth together.
The [offline check](formats/h166.md) follows each floor, the through
exit and the sketch dimensions. Turning the rectangle through 90°
preserves the volume and centroid. The corner check catches the error.
This design still needs a native edit cycle.

[Choose the depth of each Hole and edit several dimensions together](docs/M5.md#choose-each-hole-and-edit-several-dimensions-together).
The example exchanges two Hole positions in one regeneration. Either
single move would put one cutter on top of the other. The
[offline comparison](formats/h163.md) checks which Hole owns each
depth even when two edits give the same physical shape.

From a checkout with SciPy, build three Ø10 holes. Remove the middle
one, check that the original owners survived, then widen Hole 3 to
Ø14. Each command reads a saved file without a sidecar. Use new file
names on each run. All dimensions are in mm.

```sh
python3 -m catre compose --pad 180 110 20 --pocket 15 10 --hole -55 24 10 --hole 12 -32 10 --hole 54 18 10 three.CATPart
python3 -m catre compose --from-part three.CATPart --remove-hole 2 two.CATPart
python3 -m tools.ordered162 --compare three.CATPart two.CATPart --removed 2
python3 -m catre inspect two.CATPart
python3 -m catre edit two.CATPart hole3.diameter 14 wide.CATPart
python3 -m catre compose --from-part wide.CATPart --hole 12 -32 10 restored.CATPart
```

The two-hole revision should list `hole_slots` as `[1, 3]`. The third
diameter keeps ID 4328 as it moves from row 179 to 140. Reusing the
old row would select the wrong object or no object. See the [walkthrough](docs/M5.md#remove-the-middle-hole)
and [offline measurements](formats/h162-holes.md).

[Give Hole 2 a flat bottom](docs/M5.md#edit-a-blind-middle-hole) with
`--blind-hole 12 -32 10 8` in place of `--hole 12 -32 10`. Editing
`hole2.depth` to 13 leaves 7 mm of material in this 20 mm plate.
[The offline check](formats/h162-blind.md) can distinguish a Hole edit
from a Pocket edit that removes the same volume.

[100 different plate designs](formats/h157.md) passed offline comparisons
with independent Open CASCADE solids. These cover four operation sequences
in five generated layouts. A [fifth sequence](formats/h158.md) adds two
independently positioned Holes. Widening the wrong one preserves volume
but moves the centroid. [Removing the Pocket](formats/h159.md) gives
a sixth sequence. Both Holes keep their own dimensions and positions.
[Removing either Hole](docs/M5.md#remove-one-hole) preserves the other's
sketch and driving dimensions. [H-162-holes](formats/h162-holes.md) adds two
three-Hole sequences, with and without a centered Pocket. The composer
rebuilds canonical documents.
Acceptance in CATIA and feature insertion into foreign files remain open.

[Three parallel routes](docs/PARALLEL.md) · [M4 native inputs](docs/M4.md) · [M5 generator](docs/M5.md) · [M6 geometry](docs/M6.md)

## Native evidence and limits

| Evidence | What it establishes | What remains open |
|---|---|---|
| [Seven generated parts](docs/LADDER.md) | All seven opened, updated and saved. The three older circle controls also took the edit. | Generalization to another installation and other designs. |
| [K5.13 acceptance](state/native/2026-12-27-r21sp0/) | Volume changed from 172,131.42 to 169,021.24 mm³. After the reported restart the pocket was Ø36 mm, centered, 10 mm deep with a 6 mm roof. | Independent replication of the full cycle. |
| [Nine native twin saves](formats/h124.md) | With a pending 18 mm dimension the circle and stored wall still measured R15. Five of eight file predictions held. | A [pending Pad thickness change](formats/h125.md) before enabling writes on this layout. |
| [Session 2](docs/NATIVE-RUN-2.md) | 31 of 32 generated edit pairs passed on the same installation. | K7 failed. No native-source copy reached CATIA. Permission for this student installation was unconfirmed. |

**Help with the next combined test.** [Register interest on another authorized installation](https://github.com/MLYengineering/catre/issues/1) or [compare two Hole sketches without CATIA](CONTRIBUTING.md#compare-two-hole-sketches). We are preparing one coordinated session. Please wait for the [complete package](docs/ROADMAP.md#next-combined-test) before running tests. [Questions for related projects](docs/REFERENCES.md#collaboration-questions) are open to independent readers and CAD engineers.

![K5.9 plate viewed from below. The centered pocket grows from 30 to 36 mm in diameter. A section shows the unchanged 10 mm depth and 6 mm roof.](docs/k59.svg)

## Can the radius drive a sketch edit?

The [offline sketch checker](formats/h095.md) reads point references, constraint targets and solver membership. In [55 native CAAclean circles](formats/h094.md) it found no radius binding. K5.11 adds one. Its R18 edit predicts 22 mm minimum clearance if the center stays fixed. The [first ladder](docs/NATIVE-RUN-1.md) confirmed the radius edit on K5.11 as well as K5.9, K5.12 and K5.13. Only K5.13 went through the separate restart test.

```sh
python -m tools.sketch95 examples/native/K5_11.CATPart --sketch 53 --outline 15 --radius 18 --hold-center
```

## K24 · Edit your own native part and let CATIA rebuild it

[Native test protocol](docs/K24-TEST.md) · [Evidence](formats/h103.md) · [How the state is stored](formats/h102.md)

K24 changes a Pad length in a V5R21 part that you built yourself. It marks the dependent features as not up to date and computes no geometry. CATIA should rebuild them with Update. The script needs Python 3.11+ and no packages.

```sh
python3 -S -m tools.k24 part.CATPart part_20.CATPart --pad-length 20
```

On a known pair, all 273 records have the same content as the file that CATIA saved after the same edit without Update. **CATIA has not opened a K24 file yet.** The [16 → 20 mm plan](formats/h125.md) for the returned native twin remains read-only.

## K23 · Can a complete 31 mm revision be built from the earlier save?

[The offline reconstruction](formats/h092.md) produces a full file from a 25 mm Pad, four Pockets and a declared edit. Its translated STEP solid matches a [separately built reference](formats/h092_solid.md) in both Boolean directions. This is one known R21 design. A second design and the native edit test remain open.

| Comparison | Result |
|---|---|
| Source file and edit alone | 37/45 region payloads match v2 exactly, including six of the 14 changed payloads. |
| With measured save times, counters and history order | 44/45 payloads match. The freshly rendered JPEG differs. |
| [Independent reader](state/h092_interop.json) | Geometry and 15 features agree with v2. Zero parameters were compared. Both originals and the reconstruction have orientation warnings. |

## Does a part look like the ones CATIA writes?

[Rules mined from 196 public R21 parts](formats/h098.md) of four producers show where a file leaves the native population. K5.11 passes 598 of 620 checks. Every part in that sample has a preview stream. K5.11 lacks one. The check needs no CAD file of yours to leave your machine and no corpus.

```sh
python3 -S -m tools.profile98 check examples/native/K5_11.CATPart
```

A rule is a lead. Only the [native test](docs/CATIA-TESTING.md) decides.

[K5.12](formats/h099.md) follows two of those rules. It adds a preview picture and the Pad defaults that native parts keep, and leaves no rule that every native part follows. [Download it](examples/native/K5_12.CATPart) or generate it with `python -m tools.k512 K5_12.CATPart`. [K5.13](formats/h101.md) also gives its sketch lines and points the graphic attributes that native elements carry. [Download it](examples/native/K5_13.CATPart) or generate it with `python -m tools.k513 K5_13.CATPart`. [One macro run](docs/ACCEPT.md) tests such a part in CATIA and writes a report.

## K21 and K22 · Reader and circle controls

| Check | Result | Open question |
|---|---|---|
| [Short object IDs](formats/h083.md) | 3,566 of 4,332 records decoded, up from 1,552. Confirmed histories rose from 10 to 31 across 37 readable R21 files. | Can the remaining layouts be read safely? |
| [K5.11 circle](formats/h084.md) | Both serials and IDs follow the same body order in 35/35 native comparisons. Four synthetic controls isolate the order and ID changes. | Will the [successful edit](docs/NATIVE-RUN-1.md) repeat on another installation? |
| [25 → 31 mm edit](formats/h085.md) | Predicted all 145 common value bodies and 145 common link bodies on a known revision pair. | Can a new, independently authored pair reproduce the same rule? |
| [Separate geometry check](formats/h086.md) | One of six cylindrical walls grows. All 220 display vertices and 440 triangles match the prediction. | Can a separately authored part reproduce the same movement? |

[Build K5.11](#write-a-catpart-from-dimensions) · [Test the circle](#test-one-sketch-in-catia-v5) · [Research priorities](docs/ROADMAP.md) · [Dependency versions and data rights](docs/REFERENCES.md#dependency-versions-and-data-rights)

<details>
<summary>Previous experiments from K20 to K9, geometry checks and examples</summary>

## K20 · Move a through Hole using its two stored sketch distances

[Edit a file](formats/h078.md) · [Check the solver](formats/h077.md) · [Compare STEP and mesh](formats/h079.md) · [Native test protocol](docs/K20-TEST.md)

Change the distance to the vertical axis from 55 to 50 mm. The through Hole moves from (−55, −25) to (−50, −25) mm while the centered Pocket stays fixed. The same change on the horizontal axis moves Y. The file editor preserves the quadrant and can reverse either change byte for byte. CATIA driving mode and persistence are unverified.

The [dictionary audit](formats/h080.md) found a repeated key written with the wrong index in 37 earlier generated examples. [Generate corrected comparison files](formats/h081.md) separately from the historical controls. The historical readers reject the revised encodings.

## K19 · Edit a mixed feature chain from a CATPart file

[Reproduce the thickness change](formats/h074.md) · [Inspect all 58 model fields](formats/h075.md) · [Read the hardening review](formats/h076.md)

K19 generates a Pad, a blind circular Pocket and a separate through Hole. The offline editor reads a generated file, changes the thickness from 25 to 30 mm and rebuilds the display. The Pocket stays 10 mm deep. Returning to 25 mm restores every byte. This experiment accepts canonical K19 files. Native update and reopening remain open.

## K18 · Move one Hole and keep the other fixed

[Build the two-Hole plate](formats/h071.md) · [Trace each face to its section](formats/h070.md) · [Compare two R21 saves](formats/h072.md)

Moving a blind Hole by 5 mm leaves the through Hole's specification and cutter unchanged. The two solids have equal volume, yet differ by 1147.93 mm³ where the Hole moved. K18 checks the geometry at each step. Native editing and reopening remain open.

## K17 · Does the hole depth reach the cone tip?

[Compare the four STEP targets](formats/h069.md) · [Test 120° → 90° in CATIA](docs/K17-TEST.md) · [Position a Hole from two edge distances](formats/h068.md)

Changing only the angle of a Ø12 V bottom gives opposite volume changes depending on where the 15 mm limit ends. The native convention remains open. K17 supplies STEP controls and a measurement tool.

## K16 · Can a thread change while the pilot stays fixed?

[Generate a tapped Hole](formats/h065.md) · [Test 10 → 12 mm in CATIA](docs/K16-TEST.md) · [Rebuild from named dimensions](formats/h066.md) · [Roadmap](docs/ROADMAP.md)

The experimental M10 Hole has an Ø8.376 mm pilot, a 1.5 mm pitch and a flat floor at 15 mm. Changing only the thread depth leaves the stored geometry unchanged. The two CAAclean saves show why dimensions alone cannot identify a thread. Native editing is open. The [two-reader comparison](formats/h067.md) traces the STEP radius to a binary32 value already in the display.

## K15 · Can one Hole keep both diameters when its shoulder moves?

[**Generate K15**](formats/h064.md) · [Test 5 → 7 mm in CATIA](docs/K15-TEST.md) · [Compare six faces with CAAclean](examples/interop/README.md#k15-counterbore)

K15 puts a Ø18 counterbore and a Ø10 pilot in a single Hole. Moving only the shoulder should remove another 112π mm³ while leaving total depth at 15 mm. All six translated solids matched separate CadQuery targets. The native edit and restart test is open.

![K15 section with shoulder at 5 and 7 mm. The pilot ends at 15 mm in both cases.](docs/k15.svg)

## K14 · Will a through Hole follow a thicker plate?

[**Generate K14**](formats/h063.md) · [Test 16 → 20 mm in CATIA](docs/K14-TEST.md) · [Compare readers](examples/interop/README.md#contributions-by-project)

Five offline examples have openings on both sides. A one-line section stays 12 mm long while the stock changes from 10 to 20 mm. The next question is whether CATIA recognizes Up To Last and keeps the hole open when the designer changes only the Pad.

## K13 · Can CATIA regenerate a blind Hole?

[**Generate the experimental part**](formats/h059.md) · [Test 9 → 11 mm in CATIA](docs/K13-TEST.md) · [Trace the 33 objects](formats/h058.md)

K13 builds a plate with one off-center Hole, its positioning sketch and an open radial section. Five variants passed offline inspection. An independent display reader recovered both position changes even when its face summary reported no changed groups. **Native editing is still unverified.**

## Can the reader tell when a depth change reaches the solid?

[**Try the one-byte experiment**](examples/interop/depth57.py) · [Compare nine cases](formats/h057.md) · [Inspect bore geometry](formats/h056.md)

Changing one byte moves a synthetic pocket limit from 10 to 12 mm while the saved solid and display stay at 10 mm. The probe checks the specification, cylinder and two display readings separately. On a native R21 plate, the reader also follows face boundaries to distinguish the bore depth from the longer cylinder underneath it.

## One hole, two sketches

[**Follow a native R21 hole by byte offset**](formats/h055.md) · [Try a small graph without CATIA](examples/interop/README.md#two-sketches-on-one-operation)

A position point and an axial section belong to the same hole. The reader now distinguishes their roles on a public five-hole plate and retains the surrounding Pad and Pocket paths. A through hole shows why measuring a sketch alone can give the wrong depth.

[![Position and section of an R21 counterbore](docs/h055.svg)](formats/h055.md)

## Comparing sketch references with cadmpeg

[**NIST FTC-07 findings**](formats/h054.md) · [Per-record offsets and IDs](state/h054.json) · [Join the comparison on GitHub](https://github.com/cadmpeg/cadmpeg/issues/3938)

Two sketches share a parent. Which one bounds the fill? The R29 file identifies one sketch twice and contains no eligible Pad or Pocket in the inspected graph. Help check the field offsets with a second reader or contribute a synthetic graph with a separate construction sketch.

## K12 · Can an offset dimension move a circular pocket?

[**See the position test**](formats/h052.md) · [Build from JSON](examples/mounting/K12.json) · [Inspect a native control](tools/observe52.py)

Change one distance to move an opening 15 mm along X or Y. The volume stays constant. The Python writer now uses a separate center point, two positional relationships and a radius constraint. A CATIA-saved control would tell us whether the same bindings drive the native sketch solver.

![The independent X and Y edits as seen in sketch coordinates](docs/k12.svg)

[**Writer integrity tests**](formats/h053.md) now cover full document reconstruction, conflicting edits, exact clearance boundaries and incomplete writes. The mounting editor accepts only matching synthetic files. Use the read-only probe for a CATIA-saved comparison.

## K11 · Which of four equal radii changed?

[**Compare your reader**](examples/interop/) · [Generate and edit K11](formats/h051.md) · [Results and byte spans](state/h051.json)

Six circular pockets now have separate radius dimensions. Rebuild one from 5 to 4 mm, or move its center 15 mm while keeping the radius. All 18 single changes preserved the other five circles in our offline checks. The centers are stored coordinates. Native editing and XY constraints remain open.

Reader developers can contribute one observation using [a standalone Python check](examples/interop/check.py) and [seven hash-keyed cases](examples/interop/expected.json). The first check needs only the Python standard library.

## K10 · Can your reader find a moved opening?

[**Try the two 3D comparisons**](https://mlyengineering.github.io/catre/reader-lab.html) · [Get the input](examples/mounting/K10.json) · [Reproduce the results](formats/h050.md)

Move one of four Ø10 through cuts by 15 mm. The volume stays constant and the area and normal comparison finds zero changed groups. Comparing surface centroids locates both halves of the shifted wall. The generator now supports one to six independent round cuts after a rectangular recess. Native CATIA editing is still open.

## Shared controls for reader developers

[Reader collaboration guide](formats/h049.md) · [Reference paths and dimensions](state/h049.json) · [catpart-diff output](state/h049_parser.json)

A 15 → 18 mm radius change appears in four display groups. The parameter diff is empty. Follow the feature links, inspect the byte spans or try to disprove the single-profile assumption. The guide separates generated controls from measurements that still require CATIA.

## K9 · Two round openings and a rectangular pocket

[**Rotate the plate and cut through both openings**](https://mlyengineering.github.io/catre/k9.html) · [Change the JSON](examples/mounting/K9.json) · [Inspect all 16 cases](formats/h048.md)

Move one opening by 24 mm and the volume stays identical. A shape comparison catches the change. The new R21 experiment follows a Pad and three Pockets through four stages. All 64 offline shape comparisons passed. The two circles have independent positions and radii in the input. CATIA editability is still open.

From the project root using Python 3.12 in a virtual environment, run

```sh
python -m pip install scipy==1.17.0
python -m tools.mount48 build examples/mounting/K9.json local.CATPart
python -m tools.mount48 inspect local.CATPart
```

The example requires a new output file. Use the [native test precautions](docs/CATIA-TESTING.md#before-opening-a-file) before opening any generated part.

## Build a dimensioned plate from JSON

The [H-047 experiment](formats/h047.md) combines a dimensioned rectangular Pad with a centered circular or rectangular blind pocket. Choose a fixed depth or set the remaining wall thickness in the [source graph](examples/centered/K5_10.json). The writer resolves that thickness before saving. K5.10 is a separate offline experiment. Please keep K5.9 as the original native control.

</details>

## Test one sketch in CATIA V5

The [acceptance protocol](docs/ACCEPT.md) and [manual measurements](docs/CATIA-TESTING.md#circle-test) document how to check the original driving dimension. The [native twin](docs/TWIN.md) supplies a separate control built inside CATIA. The [attended Windows adapter](docs/ORACLE.md) still needs a live pycatia trial.

For the next coordinated session, start from the [precautions](docs/CATIA-TESTING.md#before-opening-a-file) and [test plan](docs/ROADMAP.md#next-combined-test). Use a fresh copy in an empty session outside PLM. Stop at the first warning. Keep original files and raw returns private. For generated K14, K18, K19 or K20, [compare the specification, solid and both displayed openings](docs/RETURNED.md#through-hole-consistency) with `python3 -S -m tools.returned --parts examples/features/K20_positioned.CATPart`. [Review returned folders locally](docs/RETURNED.md) with `python3 -m tools.returned work/ladder work/twin work/acceptance`. Omit missing folders. Report observations separately for the initial Update, edit, save, reopen and restart.

## Edit a generated CATPart without CATIA

Use [one tool to open, change and create parts](docs/UNIVERSAL.md), or the [offline editor](docs/EDITOR.md) underneath it, from a checkout with SciPy 1.17.0.
It reads the file to find supported dimensions. Each edit writes a new file.

```sh
python -m catre inspect examples/native/K5_13.CATPart
python -m catre edit examples/native/K5_13.CATPart pocket.radius 18 R18.CATPart
```

This changes the radius from 15 to 18 mm and keeps the depth at 10 mm.
[H-128](formats/h128.md) covers 16 generated layouts. The native run tested
the change inside CATIA. Regenerated outputs still need a native trial.

## Inspect two CATPart files without CATIA

Use Python 3.11+ with its standard library. On Windows substitute `py -3` for `python3`.

```sh
git clone https://github.com/MLYengineering/catre.git
cd catre
python3 -S -m tools.tour
```

The [read-only tour](tools/tour.py) follows references inside the [two bundled parts](examples/native/). Look at how each Pad describes the same rectangular base.

```text
K5.7 Pad | 4 lines, 4 distinct endpoint IDs, 8 solver entries
K5.9 Pad | 4 lines, 8 distinct endpoint IDs, 4 solver entries
K5.9 Pocket | 2DCircle.1 -> type 44, radius 15 mm, linked length 15 mm
```

K5.7 shares corner points. K5.9 keeps separate endpoints and links them with coincidence constraints. Both encodings can describe a rectangle. Next, [distinguish two different sketches behind the same solid](CONTRIBUTING.md#compare-two-hole-sketches).

**Why test in CATIA?** In one experiment, three deliberately inconsistent parts each produced a valid STEP solid. [See which bytes changed and what the converter actually measured](docs/CATPart-to-STEP.md).

[Write a complete part](#write-a-catpart-from-dimensions) · [Run the R21 experiment](#run-the-r21-experiment) · [Research register](docs/RESEARCH.md) · [Sources](docs/REFERENCES.md) · [Agent guide](AGENTS.md)

## What you can reproduce

| Path | Available evidence | Limit |
|---|---|---|
| Read and patch | [Python API](catre/api.py), [parser dependency](requirements.txt) and [parameter experiments](hypotheses/H-001.md) | Only recognized slots can be edited. A value can change while stored geometry stays stale. |
| Generate from numbers | [R21 specification writer](catre/spec_stream.py) and [object references](catre/assembly.py) | The example below produces an internal object stream. It has no outer CATPart container. |
| Modify a document | [Fixed-layout experiment](catre/r21_trial.py) and [recorded controls](state/r21_trial.json) | Requires specific external source files. A byte-identical control does not prove regeneration. |
| Generate complete documents | [Rectangle writer](tools/k57.py), [circle writer](tools/k59.py) and [raw results](state/h044.json) | The R21 run covers the circular-pocket family. The rectangular K5.7 awaits the next package. |
| Combine multiple cuts | [K9 source](examples/mounting/K9.json), [writer](catre/mounting.py) and [audit](state/h048.json) | A centered recess and two disjoint round through cuts. The generator resolves limits before writing. |
| Edit in CATIA | [K5.13 passed on V5R21 SP0](docs/NATIVE-RUN-1.md). | The earlier [K5.1 self-intersection](formats/h038.md) remains unexplained. A separate K24 parameter patch still needs native validation. |

Independent research focused on **CATIA V5 R21**. Treat generated documents as experimental. Keep them outside production and PLM. Never open the K8 family for this test. A viewer crash was reported.

## Write a CATPart from dimensions

From the repository root, use Python 3.12 and a virtual environment. The default cases have fixed document identities so their bytes can be checked against the supplied examples. Writers refuse to overwrite files. Use fresh output names on repeat runs.

```sh
python3 -m venv .venv
.venv/bin/python -S -m tools.k57 K5_7.CATPart
.venv/bin/python -m pip install scipy==1.17.0
.venv/bin/python -m tools.k59 K5_9.CATPart
.venv/bin/python -m tools.k511 K5_11.CATPart
.venv/bin/python -m tools.verify_examples
```

On Windows use `.venv\Scripts\python.exe` instead of `.venv/bin/python`. The rectangle uses the standard library. The circle uses SciPy for its display mesh. The verification command regenerates all three cases in a temporary directory, compares their digests and checks the two bundled files and any local outputs.

To vary one design, run `.venv/bin/python -m tools.k59 radius18.CATPart --circle 18 10`. Inputs are radius and depth in millimetres. This generates a new document with a new identity. A native edit requires changing the dimension inside CATIA. See [measurements and limitations](docs/H044.md).

## Run the R21 experiment

Use Python 3.11 or later from the repository root. This example needs no CAD file, third-party packages or CATIA installation. Use a fresh output directory.

```sh
python3 -m catre.assembly --width 140 --depth 80 --height 16 --out work/plate
python3 -m unittest discover -s tools -p 'test_spec_stream.py' -v
```

Inspect `work/plate/design.json` alongside `assembly.bin`. The latter holds objects, references and a dictionary. Keep the `.bin` extension. The stream tests include deliberately damaged inputs. The fixture-dependent test can skip on a fresh clone. [Reproduce the separate OSMX stream and hash](docs/METHOD.md#reproduce-one-result).

## Help answer one question

* **CATIA users** can [offer a second installation](https://github.com/MLYengineering/catre/issues/1). A release and service pack are enough for now.
* **Reader developers** can [compare K19 with K20](CONTRIBUTING.md#compare-two-hole-sketches). Which sketch operands prove the Hole position is dimensioned?
* **CAD engineers** can [challenge the three-copy comparison](docs/REFERENCES.md#collaboration-questions). Can a second method identify stale geometry while an edit is pending?
* **Researchers** can [propose a synthetic counterexample](https://github.com/MLYengineering/catre/issues/new?template=research.yml). State the prediction and the first result that would disprove it.

## Credits and scope

This project builds on [catpart-parser (now Cardis)](https://github.com/MadManJohnSmith/cardis) and uses [cadmpeg](https://github.com/cadmpeg/cadmpeg) for independent translation experiments. [References and attribution](docs/REFERENCES.md) distinguish source material, comparisons and local results. Older lab notes are in German. The English [research register](docs/RESEARCH.md) is the entry point.

**K5.9, K5.11, K5.12 and K5.13 test files** · The unchanged synthetic [K5_9.CATPart](examples/native/K5_9.CATPart), [K5_11.CATPart](examples/native/K5_11.CATPart), [K5_12.CATPart](examples/native/K5_12.CATPart) and [K5_13.CATPart](examples/native/K5_13.CATPart) are available under [CC0 1.0 Universal](examples/native/CC0-1.0.txt). The file-specific dedications for [K5.9](examples/native/K5_9.CATPart.license), [K5.11](examples/native/K5_11.CATPart.license), [K5.12](examples/native/K5_12.CATPart.license) and [K5.13](examples/native/K5_13.CATPart.license) identify each exact sample by size and SHA-256. They exclude K5.7, other generated files and the Python generators.

Independent project, unaffiliated with Dassault Systèmes. Original catre code is licensed under the [Apache License 2.0](LICENSE). Third-party works and external CAD inputs are excluded. Dependencies retain their own licenses. Feedback, independent measurements and proposed changes are welcome.
