# Route to editable CATParts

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
| 5. Area A · Does CATIA build a feature that arrived from another part? | [H-172](../formats/h172.md) appends a feature in the specification and marks it as pending. First the one of [H-177](../formats/h177.md): K14 with the pocket of K5.13, built by one command from two shipped parts, expected volume 169,668.408 mm³ after Update against 176,736.991 mm³ before. Then one plate with a transplanted hole and one with a fillet, each beside the plate without it. And one sketch changed by [H-178](../formats/h178.md): the plate of K14 scaled to 210 × 60 mm, which CATIA has to build anew from the sketch alone, and the same plate as an L of six corners, which holds rows CATIA never wrote, expected volume 131,936.991 mm³. After it the combined L of the tests, with the round pocket moved in and across and the rectangular pocket behind it: 124,868.408 and then 112,959.647 mm³ by Astra's independent solids, with the places of the cuts to be checked too. And K14 with four round corners of 10 mm from [H-182](../formats/h182.md), which holds arcs made of circle rows, expected volume 175,363.540 mm³. Expected volume 199,136.991 mm³ against 176,736.991 mm³ before. | Update before any save. Expect the feature in the tree and in the solid, with the volume of the same feature built natively. A warning, a broken feature or an unchanged solid ends this route for that kind. |
| 4. Area A · Foreign parts | Parts we did not generate. One [public edit](../formats/h156.md) per release at hand, each beside its unmarked control. One part with a sketch that uses geometry of another, where the edit is [refused today](../formats/h169.md): written narrow and written with [`--follow`](../formats/h170.md). One [part before R18](../formats/h167.md), whose header numbers we leave alone. | Update before any save. A part that updates to the new geometry with narrow marks makes `follow` unnecessary. One that needs `follow` makes it the default. The older part tells whether marks carry an edit without a new identifier. Use only parts the tester may use. |

For row 5, after the simple L succeeds, check the [combined L](SDK.md#a-combined-part-with-overlapping-cuts)
with both Pockets. Expect 112,959.647 mm³ after Update. Confirm the
Hole position and the cut boundaries. Stop on unchanged K14 geometry,
a misplaced cut, a warning or a failed save. Record the result again
after a dimension change and a fresh reopen.

For every feature, resolve **document catalog → type → object → driver and
support** before relying on the stored shape. Compare the sketch and
constraints, CGM, display and [independent measurements](RETURNED.md#through-hole-consistency)
separately. A clean shape comparison missed the K7 catalog defect.
Preserve the [earlier controls](ABLATE.md), including the missing-solid
case. Repeat K5.13 and the new cases on an independent installation.

Use an authorized empty session outside PLM. Stop at a warning or
unexpected behavior. Review [returns locally](RETURNED.md) and share
redacted measurements only. The stand-in verifies the test procedure.

## Next SDK milestones

Use the [shared graph](SDK.md) and [cross-format plan](SDK-PLAN.md#sdk-path-from-public-inputs-to-verified-output)
as the default offline track. The native transfer above remains first
when an authorized installation is available.

1. **Resolve the 63 disagreement cases.** Reuse the same 1,064
   comparisons. Trace each additional or missing site by dependency and
   compare against independently saved pending edits. Do not copy the
   33 extra chains into the writer until the extra inputs are explained.
2. **Close the release gap.** The 47 framed refusals split into 37
   dictionary and 10 object-header failures. Freeze the 933 verified
   inputs, measure R17 and R18 separately and require exact preservation
   of known owner and value checks. Stop on any new confirmed mismatch.
3. **Compile from the graph.** Turn externally read and generated
   Pad, profile, Pocket and Hole operations into the same representation.
   Test two independent end conditions on the moving floor, and require
   a separate design not built by catre. Rebuild and compare constraints,
   signed positions, boundary faces and display individually.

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
