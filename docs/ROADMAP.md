# Route to editable CATParts

**Second native session, 29 December 2026.** [31 of 32 offline edits confirmed, 28 native features harvested, and a marked pending edit taken by a plain update](NATIVE-RUN-2.md), still on one installation. The next package follows its [work packages](NATIVE-RUN-2.md#work-packages).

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

The [native run](NATIVE-RUN-1.md#work-packages) changed the order of work. [H-122](../formats/h122.md) found unchanged values in 995 of 995 attributes on three unedited saves. The [native twin](../formats/h124.md) confirmed all eleven report predictions and five of eight file predictions. Its pending edit exposed an R18 dimension over an R15 circle and wall. A successful native edit of a generated part and a successful rebuild after an offline parameter change are separate milestones.

[SDK plan and milestones](SDK-PLAN.md) · [Decision criteria for each outcome](SDK-PLAN.md#decide-from-the-next-session)

**Offline progress on M4 and M6.** On one CATIA-created plate, [two edits](../formats/h139.md) commute and [a thicker Pad](../formats/h140.md) carries the through cut to its new exit in all five affected stages. Both starting states preserve the blind floors. A second 25 mm depth has no proven owner. The next native decision for M4 remains the manual Pad comparison below. No new test package or CAD output.

Prepare **one package for one coordinated session**. The first question is
whether CATIA recomputes a feature when the saved specification and result
disagree. The next is whether we can use that behavior to change a file
created by CATIA. Regenerating current geometry offline remains a separate
engineering goal.

| Priority | Current evidence | What the next session should decide |
|---|---|---|
| 1. [K5.13 ablation](ABLATE.md) | [H-129](../formats/h129.md) has eight variants and a control. A6 and A7 test [pending radius edits](../formats/h131.md). A8 tests [reactivation without a stored solid](../formats/h132.md). [H-133](../formats/h133.md) supplies an offline reconstruction for comparison. | Compare the parameter, sketch, solid and display at open and Update. Separate a rebuild caused by toggling a feature from an ordinary Update. A4 and A5 retain their solid. |
| 2. Native reference saves, H-130 | The [harvest macro](HARVEST.md) covers 28 specimens and awaits a native run. The [first twin](../formats/h124.md) provides a radius change. [H-125](../formats/h125.md) predicts the Pad change. | Collect built, pending, updated and disabled states after controlled edits. Check the [16 → 20 mm Pad change](K24-TEST.md#native-twin-for-package-e) and Hole variants. Any unexplained difference keeps the affected native write disabled. |
| 3. Generated features in one batch | [Eight H-123 cases](FEATURES.md) and [four H-127 cases](../formats/h127.md) have offline controls. [H-144](../formats/h144.md) pairs 28 named edits and four H-127 controls with signed measurements. | Compare each reachable edit with the regenerated part after restart. Check fixed dimensions, signed position, thread data and feature order. Integrate the [return checks](RETURNED.md#feature-returns). Stop each case at its first discrepancy. |
| 4. Independent replication | One R21 SP0 installation has completed the original acceptance cycle. | Repeat on a second installation if available, ideally another release. Keep results separate by installation, release and service pack. |

Before handoff, check that each macro isolates cases, resumes after a crash,
uses reviewed members and passes against the stand-in. Provide one command
to assess returns and a written decision for each outcome. The stand-in
tests the procedure. Only observations in CATIA count as native evidence.

Keep the earlier request for a second K5.13 dimension set as a follow-up
to test generalization. Include it in a coordinated package when ready.

Use an authorized empty session outside PLM. Stop at a warning or unexpected behavior. Keep the failing step and mark subsequent observations untested. Review [returns locally](RETURNED.md) and share redacted measurements only.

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
