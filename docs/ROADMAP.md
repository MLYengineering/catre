# Route to editable CATParts

## Current offline work

[Three parallel routes and ownership](PARALLEL.md) · [M4 scorecard](M4.md) · [M5 generator](M5.md) · [M6 geometry](M6.md)

| Route | Current measurement | Next decision |
|---|---|---|
| M4 · Existing inputs | [H-165](https://github.com/MLYengineering/catre/blob/915f2e48538c06690d11e5418ee47e97d1f21e37/formats/h165.md) verified 1,067 corrected edits on 394 inputs, including 620 on R19. | Check a native input through transport, Update and a further edit. The public survey is offline. |
| M5 · Construction | [H-254](../formats/h254.md) tracks two successive Hole edits across eight placements on three designs. | [Can slot geometry remove ambiguity?](#next-offline-build) |
| M6 · Regeneration | On A19, swapping diagonal slot pairs preserves volume, centroid and bounds. The two cuts differ by 84.111288 mm³ each way. | Check both rims and each center after native Update, save and fresh reopen. |

The SDK and broader release goals remain [M7 and M8](SDK-PLAN.md#milestones).
Keep the native gates below separate from this offline phase.

**Second native session, 29 December 2026.** [31 of 32 offline edits confirmed, 28 native features harvested, and a marked pending edit taken by a plain update](NATIVE-RUN-2.md), still on one installation. The next package follows its [work packages](NATIVE-RUN-2.md#work-packages).

**Package A.** An open-state save preceded the plain Update above. The
session cannot separate their effects. [H-165](../formats/h165.md) checks the pending writer on
all 32 generated [H-150](../formats/h150.md) requests and audits the
public H-156 cohort. Reject a reused product identifier or a wrong input
even if all header flags agree. For the next combined test, compare
marked and unmarked copies of the same requested move at the E27 and E32
signed position checkpoints. Keep the first Update separate from any
save. The [R21 clock comparison](../formats/h165.md#does-catia-require-a-later-second)
found 28 lower values on 32 generated inputs. Use the same marked edit
with and without each header change, then omit both. Vary the product
bit separately. A warning or missing measurement leaves the case open.

**One complete native edit cycle on one installation.** The [first run](NATIVE-RUN-1.md) on 27 December 2026 passed all seven ladder cases. K5.13 passed all 11 acceptance steps and all three steps after the reported restart on V5R21 SP0. The earlier K5.9, K5.11 and K5.12 controls also accepted the edit. The result covers a circular pocket in one plate design. It leaves replication, other feature families and external edits to native files open.

**Acceptance test.** Generate a native V5 part from dimensions without a CATIA runtime in the writer. On an installation the tester is [allowed to use for this](CATIA-TESTING.md#before-opening-a-file), in an empty session, a designer edits one driving dimension, updates, saves a copy, restarts CATIA and measures the expected geometry and dependent parameters. Repeat on a second installation. Keep the release, service pack and first failing observation with each result. A successful export alone leaves this test open.

**M4 · Driver selection before delivery.** [H-152](../formats/h152.md)
verified binary transfer, a single LENGTH change and a pending alternative
for 21 synthetic R21 requests. The first equal number selected the wrong
field in seven. Require both the owner and a byte-exact check on the
actual delivery path. Start with the 16 → 20 mm twin Pad, then test
20 → 22 mm in CATIA and measure after restart. The six earlier patch
trials never reached CATIA. No new native verdict.

[Current evidence](../STATE.md) · [Research questions](RESEARCH.md) · [K5.9 control](CATIA-TESTING.md) · [K15 shoulder](K15-TEST.md) · [K16 thread](K16-TEST.md)

## Import a plate from geometry

[H-175](../formats/h175.md) infers five features from a synthetic STEP
solid and reopens the CATPart with 15 dimensions. [H-178-step](../formats/h178-step.md)
adds a verified round trip for public Inventor and SolidWorks plates.
The fixed group yielded five complete edits in 24. A targeted group
yielded eight in ten. The original feature order is unknown.

[H-180](../formats/h180.md) raises those counts to six and nine.
A separate FreeCAD lathe head plate passed a 13-dimension edit offline.
The complete part is the unit of success. Keep the 20-Hole strip as a
display limit control. Avoid optimizing for counts of simple blocks.

[H-181](../formats/h181.md) recovers and edits a curved riser from its
saved CGM and display. The separate H-182 sketch matches the wire on
eight edges before and after an edit. These are separate streams.

[H-184](../formats/h184.md) joins the PixiePlacer riser in one R21
document. A Pad and four Holes survive the two planned edits offline.
All 17 dimensions return through STEP. This is one additional component
outside both surveys. [H-200](../formats/h200.md) adds eight explicit
tangencies and leaves the original H-184 layout available as a control.

**Next conversion milestone.** Preserve those transitions through a
native solver edit. [H-185](../formats/h185.md) identifies the tangent
relation. The [separate operand check](../formats/h185-tangency.md)
distinguishes the closed kink. The [H-214 branch in #87](https://github.com/MLYengineering/catre/blob/44c01eb4416c39e77cd97d6823e3faf9edff2f4c/formats/h214.md)
constrains both spans offline. Retain the closed, kinked H-181 control.
In the next combined
authorized run, change only the lower left radius to 2.5 mm, then widen
the Hole at (−10, −10) to 3.5 mm. Require 6,099.681646 and 6,090.209744
mm³ respectively, unchanged centers and eight tangent joins after Update,
save and fresh-session reopen. Stop on any warning, kink or displaced
corner even if the volume is right.

**Next native decision.** On an authorized installation open the lathe
reconstruction, change only its last diameter from 10.2 to 10.7 mm,
Update, save, restart and measure all four holes. Require three unchanged
diameters, unchanged centers and 244,649.413 mm³. Record any warning.

## Next offline build

Transfer the selection check to the slotted plates from [H-238](../formats/h238.md).
Match both endpoints and the width of every slot along with the Hole
pattern. On a synthetic plate with mirrored Holes, require one off-axis
slot to distinguish the two targets without a face hint. Add its mirror
and require refusal if two targets fit again. Replay on A18 and A27,
measuring resolved and unresolved selections before and after the slots
are considered. Accept a tie as a result. Stop on any wrong physical
selection, unrelated driver change or unexplained material difference.
Keep native testing in the combined session.

### Different questions for the same SDK

* [The unseen-input check](READING.md#parts-the-program-had-never-seen)
  counted 576 matching shapes among 822 inputs, including 235 imported
  solids. The equally weighted producer average was 59%. Count a
  reconstructed tree separately from a finished solid.
* [H-249](../formats/h249.md) wrote 586 of 621 stored solids, up from
  351. A rolling-ball fillet can become a spline patch. The editor
  needs independent evidence before offering the original radius.
* [H-254](../formats/h254.md) tests whether the intended location
  survives a new inference. Store the number of possible selections
  alongside the geometry comparison. A physical pick on a regenerated
  part still needs a native edit, Update, save and fresh reopen.

### Completed offline · physical selections across placements

[H-254](../formats/h254.md) found that 28/35 Hole ordinals changed on
a quarter turn. Of seven existing designs, all admitted multiple
registrations. Shape alone resolved 11 picks and a known base cap
resolved 27 in total. The [editor](M5.md#transfer-a-hole-pick) refuses
the remaining eight. The 16 edits across eight placements on three of
those designs add no inputs to the transfer count or native evidence.

### Completed offline · two successive edits on a gantry plate

[H-252](../formats/h252.md) reaches **19 of 61** targeted STEP designs.
The shared allocation covers slotted and unslotted stock. A20 passed
the [earlier gate](https://github.com/MLYengineering/catre/blob/813471c4b2fe8bb91ad40dc086eebc2539930495/docs/ROADMAP.md#next-offline-build)
and a further reconstruction. All 36 exposed values returned after STEP
exchange. An edit on that new file restored only the first Hole.
The wrong selection preserved volume and failed both directed cuts.
A19, A18 and A27 reproduced their recorded measurements. Native testing
is still required.

### Completed offline · a middle cut on a NEMA 23 stand-off

[H-242](../formats/h242.md) transfers A19 and takes the targeted sample
to **18 of 61** whole STEP inputs. A 38.2 → 37.2 mm third slot changes
the last three results by 403.314129 mm³ each. All 85 stages across
five states and the five placed exports match separate constructions.
The previous [prediction](https://github.com/MLYengineering/catre/blob/924745fa51f3baf843aace75b11034103ef49851/docs/ROADMAP.md#next-offline-build)
covered the single width edit. The joint edit and the two wrong-pair
controls add coverage on the same input. A native run must still
confirm the two radius constraints, all tangent joins and both subsequent
cuts after Update, save and fresh reopen.

### Completed offline · through slots

[H-238](../formats/h238.md) transfers the A27 limit switch plate
with five slots and the A18 motor mount with seven Holes and four
diagonal slots. All 36 original and edited stages and four placed
exports agree with separate solids. A wrong diagonal slot yields
the expected volume but changes 7.352445 mm³ each way. The cumulative
targeted result then reached 17 of 61. In the combined native run, check both
arc radii, all tangent joins and the two centres after Update, save
and fresh reopen. No native result for this family.

### Completed offline · variable sharp sides

[H-231](../formats/h231.md) completes A14 and A15, with A16 as a
six-side control. The 14 original and 14 edited stages on the new
parts agree with separate construction. Two different contour edits
on A15 retain the same scalar measurements but differ by 160 mm³ in
each direction. Across all three parts the separate sewn-shell check
misses the strict bounds on 34/40 stages. The cumulative targeted
result is 15 of 61. This is separate from the native CATPart reader
survey. No native verdict.

### Completed offline · longer Hole series

[H-228](../formats/h228.md) adds the spacer, idler plate and T plate.
All 40 original and edited stages agree with separate construction.
A second reconstruction agrees in material but fails the additional
box comparison in 38. The three selected cases bring the prior
sample to 13 offline transfers out of 61. No native session.

### Completed offline · driven slopes

[H-222](../formats/h222.md) resolves two previously selected refusals
from different projects. The gripper jaw and encoder plate pass whole
STEP, independent recut and moved-slope comparisons. All 24 stages
agree with a separate solid. A second chart reader still fails the
strict box comparison in 11. The combined sample now has ten offline
transfers. No additional native result.

### Completed offline · whole component transfer

[H-221](../formats/h221.md) locates the first box expansion on a
straight seam before sewing. The unchanged generators then complete
one of 51 initial files and seven of ten directed discoveries. Both
eight-turn transfers come from the same project. All 16 final
states agree in material with the additional chart reconstruction.
Its strict bounds still fail on 14. Keep the threshold and the native
gate. Five of eleven readable plans without a complete writer have
sharp, nonrectangular profiles and bores alone.

### Completed offline · body and display from a fitted specification

[H-218](../formats/h218.md) builds the nominal SuperAntennaz back
plate without consulting STEP again. The outer R5 → R4, inside
R20 → R18 and four Ø5 → Ø6 edits each regenerate the five stored
stages and display. All 20 stages agree with a separate solid. A
reversed inward wall and a stale display both fail. The new family
still needs a permitted native edit, Update, save and fresh reopen.
Use a synthetic case in a combined session, keeping source files local.

### Antenna back plate · exact conversion refused

The frozen importer rejected the SuperAntennaz back plate. A separate
Studio specification retained 16 tangent pairs and zero local Pad
freedoms. Keep the 0.001453 mm³ nominal deviation and the strict
recut failure visible. Do not relax the complete writer or score the
nominal fit as a second completed part. A four-corner public input
with unequal radii and asymmetric bores is still wanted.

### Completed offline · driven outline

[H-214](../formats/h214.md) writes the [eight additional relations](../formats/h200.md#eight-remaining-freedoms).
The full sketch rank is 60 and drops to 59 if width replaces length.
Keep H-200 as a control in the combined native test. Measure the
36.3 × 29 mm bounds and both origin offsets as well as the holes.
A standalone native width edit has no formula for recentering.

### Completed offline · full tangent profile

[H-200](../formats/h200.md) preserved all eight tangent relations
through both edits and three inverse checks. A same-identity display
swap, duplicate pair and reordered solver list all failed inspection.
The next native decision for this design remains the two edits above.

### Completed offline · blind Hole inside the Pocket

[H-180](../formats/h180.md) checks the same inner position (10, 4) and Ø10 as
H-168, with a **blind limit at Z = 16 mm measured from XY**. Only
the remaining material below the Pocket is removed. Keep the end fixed
as the floor moves from 6 to 9. The wall shortens from 10 to 7 mm.
The Pad height change from 20 to 24 leaves 4 and 8 mm of material
behind the Hole.

The [regression cases](../tools/test_floor_blind180.py) include a
floor-only edit to 380,300.885142 mm³. In the separate OCP construction
below replace the last cylinder tuple with `(10, 4, 16)` and the last
term `first+13+height` with `first+13+16-window`. The two cuts give
**384,565.265693** and **459,186.725877 mm³**. Require both starts
and ends to match the requested drivers. Confirm the outer exit face
remains intact. Reverse at fixed identity and compare to the through
case. Refuse a blind limit Z ≤ Pocket depth or Z ≥ stock height, and any
contact with a side wall.

### Completed offline · through Hole inside the Pocket

[H-168](../formats/h168.md) moved Hole 3 of the table below to (10, 4).
Its XY sketch remains at Z = 0 while the visible wall runs from 6 to
20 mm and then from 9 to 24 mm. The independent targets were frozen
[before implementation](https://github.com/MLYengineering/catre/blob/490c8e8edd569970790877a2519f8a1879fde30c/docs/ROADMAP.md#next-offline-build).
Both saved solids matched **384,251.106428** and **458,558.407346 mm³**.
Changing the Pocket alone moves only the entrance rim of Hole 3.
No native result for this design. In a combined test, change the edited
Pocket depth to 11 mm, check the opening, Update, save and verify the
[expected 455,715.49 mm³](../formats/h168.md#native-gate) after restart.

### Completed offline · disjoint mounting plate

[H-166](../formats/h166.md) combines the centered rectangular profile
with three independent Hole operations. The original targets follow.

| Feature | Initial request in mm | Joint edit in mm |
|---|---|---|
| Centered XY Pad | 180 × 110 × 20 | Height 24 |
| Centered rectangular Pocket | 50 × 30, depth 6 | Depth 9 |
| Ø10 Hole 1 at (−65, 24) | Depth 8 | Depth 12 |
| Ø10 Hole 2 at (−35, 24) | Depth 13 | Unchanged |
| Ø10 Hole 3 at (54, 18) | Through | Still through |
| Predicted volume | 383,779.87 mm³ | 457,851.55 mm³ |

The volume predictions subtract a rectangular prism and three disjoint
cylinders from the Pad. Independent Open CASCADE 7.8.1.1 cuts agreed
within 0.000001 mm³. The signed centroids in mm were (−0.02148805,
−0.17681595, 10.18329120) and (−0.01046393, −0.17702919, 12.24575753).
Both [saved revisions](../state/h166.json) match these targets. The
new plate still needs an independent native edit.

<details>
<summary>Reproduce the two geometry targets with the OCP Python bindings</summary>

```python
from math import pi, isclose
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

for height, window, first in [(20, 6, 8), (24, 9, 12)]:
    stock = BRepPrimAPI_MakeBox(gp_Pnt(-90, -55, 0), 180, 110, height).Shape()
    tools = [BRepPrimAPI_MakeBox(gp_Pnt(-25, -15, -1), 50, 30, window+1).Shape()]
    for x, y, depth in [(-65, 24, first), (-35, 24, 13), (54, 18, height+1)]:
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        tools.append(BRepPrimAPI_MakeCylinder(axis, 5, depth+1).Shape())
    for cutter in tools:
        stock = BRepAlgoAPI_Cut(stock, cutter).Shape()
        assert BRepCheck_Analyzer(stock).IsValid()
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(stock, props, True, False, False)
    predicted = 180*110*height - 50*30*window - 25*pi*(first+13+height)
    assert isclose(props.Mass(), predicted, abs_tol=1e-6, rel_tol=0)
    print(round(props.Mass(),6), [round(v,8) for v in props.CentreOfMass().Coord()])
```

</details>

1. Reopen from the CATPart alone. Resolve the rectangle's four corners
   and profile owner, the three Hole positions and the two depth links.
   Stop if any selection depends on a coincident value or a saved row number.
2. Apply the three changes in one regeneration. Compare with an independent
   solid and the displayed mesh. Require the rectangle floor at 9, blind
   floors at 12 and 13, and the through exit at 24. The 12 mm floor is
   deliberately distinct from the 13 mm neighbor. Reverse all three
   dimensions at fixed identity and require the source bytes.
3. Refuse an old rectangle floor or an old stock and exit even if other
   layers agree. In the next combined trial change the rectangle width
   from 50 to 54 on the edited plate. Require X corners ±27 and
   [456,771.55 mm³](../formats/h166.md#native-gate) after Update,
   save and restart. The [M4 native transfer](#next-combined-test) retains
   priority in the next authorized session.

## Next combined test

[Current work](../STATE.md#next-work) · [Offer a second installation](https://github.com/MLYengineering/catre/issues/1) · [Contribute without CATIA](../CONTRIBUTING.md#compare-two-hole-sketches)

[SDK plan and milestones](SDK-PLAN.md#milestones) · [Decision criteria](SDK-PLAN.md#decide-from-the-next-session) · [Session 2 evidence and limits](NATIVE-RUN-2.md)

**Next product gate, M4.** A CATIA-created part must take an external change
and a further native edit. The copy step stopped all six previous trials
before opening. Keep this count separate from the 31 confirmed generated
edits and the one successful pending-radius experiment. The two runs used
the same installation and its licence was unconfirmed.

Prepare one coordinated package for an authorized installation. Keep
each case independent and save the first failing observation.

| Priority | What to compare | Stop or advance |
|---|---|---|
| 1. M4 · Edit a native input | Prove byte-identical transport with an unchanged copy. Compare one uniquely owned Pad change with a manual pending save, then Update, edit again, save and measure after restart. | Any unexpected byte change, ambiguous owner, warning or measurement mismatch keeps that layout read-only. Count the other five separately. |
| 2. M2 and M5 · Resolve feature dependencies | [H-151](../formats/h151.md) isolates two unresolved types in the second Pad's support. Test a catalog-only candidate at 16 mm. Check an unchanged save before editing to 22 mm. | Stop on a warning even if a file appears. Require two Pads, a fixed 10 mm boss, 32 mm height and 264,400 mm³ after restart. Replicate on another design before changing defaults. |
| 3. M3 and M6 · Separate pending from current geometry | A6 reached R18 after an intervening save and Update. A7 stayed at R15. Compare Update before any save against save and restart without the later 20 mm radius edit. [H-149](../formats/h149.md) predicts 23/28 pending marks and 21/28 complete pending specifications. Compare another driver against its unmarked control and an independent geometry target. | Record the first change at open, Update or a later action. A stale body, missing signed position or incorrect driver blocks the corresponding claim. |
| 5. Area A · Does CATIA build a feature that arrived from another part? | [H-172](../formats/h172.md) appends a feature in the specification and marks it as pending. First the one of [H-177](../formats/h177.md): K14 with the pocket of K5.13, built by one command from two shipped parts, expected volume 169,668.408 mm³ after Update against 176,736.991 mm³ before. Then one plate with a transplanted hole and one with a fillet, each beside the plate without it. And one sketch changed by [H-178](../formats/h178.md): the plate of K14 scaled to 210 × 60 mm, which CATIA has to build anew from the sketch alone, and the same plate as an L of six corners, which holds rows CATIA never wrote, expected volume 131,936.991 mm³. After it the combined L of the tests, with the round pocket moved in and across and the rectangular pocket behind it: 124,868.408 and then 112,959.647 mm³ by Astra's independent solids, with the places of the cuts to be checked too. And from [H-185](../formats/h185.md) K14 with a slot-shaped pocket: the rectangular pocket of K5.7 moved in, stripped of its dimensions and given a slot with four tangencies, which tests tangency, removal and a free outline at once. Beside it the same pocket driven by a radius, a length and two distances from [H-186](../formats/h186.md), with the radius changed from 8 to 9.5 mm and not updated: CATIA has to solve the sketch and move the slot. And K14 with four round corners of 10 mm from [H-182](../formats/h182.md), which holds arcs made of circle rows, expected volume 175,363.540 mm³. Expected volume 199,136.991 mm³ against 176,736.991 mm³ before. | Update before any save. Expect the feature in the tree and in the solid, with the volume of the same feature built natively. A warning, a broken feature or an unchanged solid ends this route for that kind. |
| 4. Area A · Foreign parts | Parts we did not generate. One [public edit](../formats/h156.md) per release at hand, each beside its unmarked control. One part with a sketch that uses geometry of another, where the edit is [refused today](../formats/h169.md): written narrow and written with [`--follow`](../formats/h170.md). One [part before R18](../formats/h167.md), whose header numbers we leave alone. | Update before any save. A part that updates to the new geometry with narrow marks makes `follow` unnecessary. One that needs `follow` makes it the default. The older part tells whether marks carry an edit without a new identifier. Use only parts the tester may use. |

For every feature, resolve **document catalog → type → object → driver and
support** before relying on the stored shape. Compare the sketch and
constraints, CGM, display and [independent measurements](RETURNED.md#through-hole-consistency)
separately. A clean shape comparison missed the K7 catalog defect.
Preserve the [earlier controls](ABLATE.md), including the missing-solid
case. Repeat K5.13 and the new cases on an independent installation.

Use an authorized empty session outside PLM. Stop at a warning or
unexpected behavior. Review [returns locally](RETURNED.md) and share
redacted measurements only. The stand-in verifies the test procedure.

## Weekly review · 21–27 December 2026

**Historical snapshot before the return, through `08ee078`.** The review and the experiment order below describe the evidence available then. The [current plan](#next-combined-test) supersedes that order. At the cutoff both native confirmations were missing. The [earlier K5.1 report](../formats/h038.md) described the correct tree and stored shape, followed by a sketch self-intersection warning on edit. Its cause remains open.

[Main from 4ac46ca to 08ee078](https://github.com/MLYengineering/catre/compare/4ac46ca...08ee078) gained 86 commits including 27 merges. Of these, 29 appear on the first-parent path. The tree gained 68 [hypothesis notes](../hypotheses/INDEX.md) (H-054 to H-121). Of [28 PRs opened by 27 December at 16:16 UTC](https://github.com/MLYengineering/catre/pulls?q=is%3Apr+created%3A2026-12-21..2026-12-27T16%3A16%3A26Z), 23 merged and two closed with their work integrated via [#15](https://github.com/MLYengineering/catre/pull/15). Three remained open, including the [K5.7 corner test](https://github.com/MLYengineering/catre/pull/3).

| Evidence | What changed this week | Limit or counterexample |
|---|---|---|
| Specification | [Short IDs](../formats/h083.md) raised decoded records from 1,552 to 3,566 of 4,332 and confirmed histories from 10 to 31 across 37 readable files. [K23](../formats/h092.md) rebuilt a known 25 → 31 mm revision with a declared String addition. | Three more files lacked supported framing. Of 37/45 matching K23 regions, 31 already matched before the edit. Only 6/14 changed payloads matched exactly from v1 alone. Both revisions informed the rules. |
| Constraints | [102/105 named sketches](../formats/h094.md) matched their ordered script geometry. [H-120](../formats/h120.md) moved two points, three lines and two wire edges for a 1 mm input change. | None of the 55 CAAclean circles had a radius binding. In [K5.11](../formats/h095.md) the explicit equations constrain only one of three circle variables. Check the center separately. The shaft solid and display stayed 1 mm short. |
| Stored CGM | [K23](../formats/h088.md) matched 928/928 allocation payloads, with one timestamp byte different in the region. [K20](../formats/h115.md) matched 14/14 fresh builds after redisplay and rejected 38/38 stale scalars. | The direct edit and the fresh build share a display generator. Two related native Hole saves have no position distances and yield no edit plan. |
| Display | Both [K23 geometry streams](../formats/h090.md) matched using the original triangulation. [H-136](../formats/h136.md) moves both bore openings at X +5 and Y +5 mm. [H-137](../formats/h137.md) corrects two inverted triangles at Y +6 mm in memory on the same R21 plate. | Solid measurements miss both crossings. [K19 and K20](../formats/h079.md) share identical CGM and display payloads despite two added position constraints. A mesh cannot establish the binding. |
| Independent geometry | [K23 STEP against a separate CadQuery solid](../formats/h092_solid.md) gave 0 mm³ extra and 0 missing. Moving the bore 1 mm preserved volume but exposed 1,239.48 mm³ of symmetric difference. [K20](../formats/h115.md) matched 9/9 stage solids over three edits. | For K23, cadmpeg 0.7.12 compared zero parameters. Its 23 face conflicts, one body volume conflict and unresolved history remain open. |
| Native edit, Update, save and reopen | [Twin](TWIN.md), [ladder](LADDER.md) and [acceptance](ACCEPT.md) protocols are ready. | For K5.13 there is no report of a driving edit, Update, saved copy, same-session reopen or measurement after a confirmed restart. |

## Next three experiments

Follow [Next work](../STATE.md#next-work). A tester must be authorized and use an isolated session. Keep files and raw reports private. Record the release, service pack and first unexpected observation. The generated-file test can proceed independently of K24.

1. **Native twin.** Compare the first save, unchanged resave, pending edit and Update. Expect R18 in the pending dimension beside an R15 circle and solid, then R18 and 169,021.24 mm³ after Update. Separate free, radius-bound and origin-attached sketches. Reject each [frozen prediction](../formats/h096.md#frozen-predictions) at its first contradiction. Stop on warning or interruption and preserve the last step. Missing observations stay open.
2. **K24 on a native control.** Use the first R21 SP0 twin save only if the tool accepts it and the affected features have been reviewed. Compare a 16 → 20 mm edit with a separate [manual pending save](K24-TEST.md) of the same original. Expect a 20 mm parameter over a 16 mm body before Update, then 20 mm thickness and 10 mm pocket depth after Update and restart. Stop on refusal, warning, absent expected update flags in manual mode or a stale result. Automatic Update on open leaves the prior state unknown. Success applies to a native template only.
3. **Generated K5.13.** Use the [ladder](LADDER.md) first. Locate the first break across block, through pocket, blind pocket and K5.13. Score the three older controls separately. The ladder saves copies but never reopens them. If K5.13 passes, start the [acceptance test](ACCEPT.md) from a fresh verified original. Change the existing driving R15 to R18, Update, Save As, reopen, then repeat measurements after a confirmed restart. Require Ø36, 10 mm depth, 6 mm roof and center (0, 0) mm. Record the first failure. A missing reading or unconfirmed restart leaves acceptance open. Repeat a complete success on a second independent installation.

## After the first native result

Review the twin and acceptance folders [offline](RETURNED.md). At `08ee078` use `python3 -m tools.ladder121 check FOLDER` for the ladder. Verify the input digest. Keep the operator's restart confirmation separate from the [diameter, depth, roof and center inferred from volume and centroid](../formats/h106.md#judgement).

| First observation | Decision |
|---|---|
| Twin report alone or another release | Check R1–R11. Reserve F1–F8 for R21 files. Preserve K5.11 as the frozen F1 comparator even though K5.13 leads acceptance. |
| Pending twin reopens stale and updates cleanly | Compare K24 with the manual control. Keep inactive saves separate from stale active features. |
| Ladder breaks at open or first Update | Compare the failing layer to the last working one and the native twin. [L1 → L2](../formats/h121.md) also changes the generator and defaults. A failed rung alone cannot isolate the cause. |
| Missing or ineffective radius | Compare solver membership, mode, LENGTH identity and origin attachment against the staged twin. Distinguish an unchanged circle from a stale wall. |
| Correct after Update but lost on reopen | Compare the last good and first failing snapshots before any repair or second Update. Separate save, same-session reopen and fresh reopen. |

## What the daily work changed

[Four candidates](https://github.com/MLYengineering/catre/issues/18#issuecomment-8007523470) passed the same eleven applicable checks. Repeating them cannot choose between K5.9, K5.11, K5.12 and K5.13. The [ladder](https://github.com/MLYengineering/catre/pull/38) records where an attempt stops. After main reached H-121 on 24 December, six commits on two open PRs improved diagnostics without changing the writer.

* [#39](https://github.com/MLYengineering/catre/pull/39) corrected false matches. The [link check](https://github.com/MLYengineering/catre/blob/61cd0b9ad85bea6b9fdc5f80d8ea80846976de5e/docs/RETURNED.md#pending-length-controls) accepted 54/54 conflicting LENGTH identities before the fix and 0/54 after it. All 18 consistent controls still passed. An ambiguous ID leaves a pending edit unresolved.
* [#40](https://github.com/MLYengineering/catre/pull/40) tested [cadmpeg #5302](https://github.com/cadmpeg/cadmpeg/pull/5302) on one R29 part. Fill continuity changed the reader's warning while all 17,974 triangles stayed identical. Three broken boundary references still returned `ok`. This limits what reader agreement can establish for a writer.

**Decision.** Keep the pause on new studies, variants and feature families. A new return, a partner result that changes a prediction or a reproducible error in the acceptance checks can justify work. With none of these, record no change. Repeating a regression suite gives no new evidence of native editing.

## Distance to the goal after K20

The [five K20 cases](../formats/h078.md) restore the starting bytes. [15 stored stage solids and five STEP targets](../formats/h079.md) agree. A [native point pair](K20-TEST.md) must still isolate Hole positioning. A successful generated edit would establish feasibility for that design and release only. Broader reader coverage and preservation of unknown data require separate evaluation.

## Order of work

Revisit this backlog after the first native result. Keep the [offline rebuild](../formats/h066.md), [XY positioning](../formats/h068.md), [K17 control solids](../formats/h069.md), [K19 thickness edit](../formats/h075.md) and [two validation paths](../formats/h076.md) as controls.

| Step | Experiment | Decisive observation |
|---|---|---|
| K16 | [H-138](../formats/h138.md) distinguishes a 10 → 12 mm M10 edit from the smooth neighbor in memory. | Check the actual tapped owner, designation, pitch and 12 mm depth after Update and restart. Keep the Ø8.376 × 15 mm pilot fixed. |
| K17 | Run the [native angle test](K17-TEST.md) on one conical bottom. Derive a countersink separately. | First identify which dimension reaches the cone tip. Predict the junction, cone angle and analytic volume before writing. |
| K18 | [Move one Hole](../formats/h071.md) | [Face ancestry](../formats/h070.md) and independent centers passed offline. Check persistence after a native edit. |
| K19 | [Pad → Pocket → Hole](../formats/h074.md) | The 25 → 30 → 25 mm edit restores the input bytes offline. Test the same edit in CATIA. |
| K20 | [Move one axis at a time](../formats/h078.md) | [Thickness plus one distance](../formats/h142.md) commutes in 10/10 offline trials. The [three-source check](../formats/h143.md) isolates 60/60 position swaps without STEP. Keep the equal-distance control and verify driving mode, update and restart in [CATIA](K20-TEST.md). |
| K21 | [Read compact IDs](../formats/h083.md) | 31/37 histories confirmed. Keep the 95 flag-04 identifiers separate from graph coverage. |
| K22 | [Isolate order and ID changes](../formats/h084.md) | Four offline controls checked. Test K5.11 and K5.9 separately. |
| K23 | [Reconstruct a complete height change](../formats/h092.md) | One full file built from v1 alone. Both [STEP differences](../formats/h092_solid.md) are zero. Test the fitted rules on a separate pair. |
| K24 | [Change a length and let CATIA rebuild](../formats/h103.md) | A known 25 → 27 mm pending edit matched 273/273 normalized records using a timestamp from the target. On a shaft, 11 of 47 records with inputs contradicted the [header rule](../formats/h114.md). Check the affected records on each design. |
| K25 | Demonstrate a native edit | On two independent installations, verify the existing radius drives the cut after Update, save and a fresh session. |

## Next independent comparisons

* For [K23](../formats/h092.md), freeze predictions on a separately authored pair before seeing the target. Isolate the Pad edit from adding a parameter. Compare [logical face order](../formats/h089.md) and the [save-only control](https://github.com/MLYengineering/catre/issues/12). Reserve [H-072](../formats/h072.md) for a design with Holes.
* [CAAclean #1](https://github.com/huanhuan233/CAAclean/issues/1) still lacks a smooth-first control for the tapped Hole comparison. Keep the [K20 positioning pair](../examples/interop/#k20-hole-positioning) separate.
* [cadmpeg #3938](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-8023872716) confirmed the key convention after checks at 149 positions and the 202/203 boundary. [#4741](https://github.com/cadmpeg/cadmpeg/pull/4741) checks member against roster. Two matching wrong IDs can still pass that comparison. Retain the [header check](../formats/h117.md).
* The [cardis discussion](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-7924183487) includes our centroid control for equal-volume translations. [pycatia #316](https://github.com/evereux/pycatia/issues/316#issuecomment-7949413244) advises measuring after Update. The [Catia_writer replay question](https://github.com/0ut5ider/Catia_writer/issues/2) remains unanswered.

## Working rhythm

Check for new evidence daily. For any follow-up, name the decision it could change, a prediction, a negative control and an independent comparison. Each week review the first missing native step, counterexamples and skipped checks against [Next work](../STATE.md#next-work). Keep research changes separate from the public patch API.
