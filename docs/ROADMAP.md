# Route to editable CATParts

**Acceptance test.** Generate a native V5 part from dimensions without a CATIA runtime in the writer. On an installation the tester is [allowed to use for this](CATIA-TESTING.md#before-opening-a-file), in an empty session, a designer edits one driving dimension, updates, saves a copy, restarts CATIA and measures the expected geometry and dependent parameters. Repeat on a second installation. Keep the release, service pack and first failing observation with each result. A successful export alone leaves this test open.

[Current evidence](../STATE.md) · [Research questions](RESEARCH.md) · [K5.9 control](CATIA-TESTING.md) · [K15 shoulder](K15-TEST.md) · [K16 thread](K16-TEST.md)

## K24 first

[K24](../formats/h103.md) changes one length in a native part, marks the dependent features and leaves the geometry to CATIA. Its record content matches a file that CATIA saved itself. Test it before another generated candidate. If CATIA rebuilds the part, extend the same method to further dimensions. If it does not, compare with the native control of the [protocol](K24-TEST.md).

## K23 and K24 priorities

Keep the native test open in parallel with offline work. The [twin macro](TWIN.md) is the first thing to run in any native session. It needs no file from us and returns CATIA's own encoding of the K5.9 design in six states and of the circle bindings in three stages. Pause new feature families until the first native results identify which dependency to address. The earlier coupled width edit and the chamfer, pattern and revolution studies are deferred.

Use the [read-only sketch comparison](../formats/h095.md) on any native circle control before interpreting a changed solid. [The scripted CAAclean cases](../formats/h094.md) show that equal circles can have different solver memberships. Record the initial radius mode, center attachment and both opposing margins after the edit. The K24 save and Update comparison remains open.

## After the first native result

| Observation on K5.11 | Next step |
|---|---|
| The radius drives the cut after Update, save and restart | Repeat on a second installation. Then test one K19 edit before adding a feature family. |
| It opens, but the dimension is missing or does not drive | Study the sketch constraint and its solver links. Compare them with a native radius constraint. |
| Update reports an error | Record the first message and feature. Compare the first failing dependency with the corresponding feature of a separately authored control. |
| It does not open, or only K5.9 fails | Bisect with the [four controlled variants](../formats/h084.md#controlled-comparison). Then test the missing camera container. Compare with the [native twin](TWIN.md) when one exists. |
| Direct writing stays blocked | Patch a native template or replay the design through pycatia in a licensed CATIA session. |

## After the first twin run

| Observation from the [twin macro](TWIN.md) | Next step |
|---|---|
| The macro stops before the first save | Fix the named stage against the first message. Keep the failing text as a control. |
| R21 parts come back | Run `python -m tools.twin96 check`. Follow the first sketch difference to K5.11. Then test F2 to F8. |
| Only a report comes back, or parts of another release | Compare the report with R1 to R11. Ask for an R21 run before changing the writer. |
| CATIA saves and reopens the two inactive states | Study a specification-only writer that leaves the solid to Update. Compare the stored streams of `twin_all_off` with the first save. |
| The pending save reopens stale and updates cleanly | Study an edit path that changes the specification and the stale markers of a native part and leaves the rebuild to CATIA. |

## Distance to the goal after K20

| Milestone | Evidence | What remains |
|---|---|---|
| Offline edit on a bounded design | [Five K20 cases](../formats/h078.md) restore the starting file. The editor moves one Hole on its current side of each axis. | Handle a new dependency without assuming this layout or regenerating unknown bytes. |
| Independent geometry | [15 stored stage solids and five STEP targets](../formats/h079.md) agree. Equal-volume edits require measuring location. | Test a separately authored change, including the solver, active mode and stored result. |
| Native editing and persistence | 0 of 2 independent installations have reported a complete successful edit, update, save and fresh-session measurement on a generated control. | Obtain the first [K5.11 and K5.9 observations](CATIA-TESTING.md). Use a [native point pair](K20-TEST.md) to isolate Hole positioning. |
| General reader and writer | Examples cover a limited family of R21 documents. The current checkout lacks the full evaluation corpus. | Evaluate the locked gates, preserve unknowns on external documents and measure unsupported layouts. |

K numbers identify experiments. Their count gives no completion percentage. A working narrow native edit would establish feasibility for that design. Wider compatibility needs its own evidence.

## Order of work

Resolve the earliest observed native failure first. Keep three lines of work connected by a single change per trial. K16, the [offline rebuild](../formats/h066.md), [XY positioning](../formats/h068.md), [K17 control solids](../formats/h069.md) and [K18 Hole pair](../formats/h071.md) have offline results.

[K19](../formats/h074.md) now supports a [file-only thickness edit](../formats/h075.md) and comparison to independently sewn CGM solids. The [hardening review](../formats/h076.md) checks both the single-feature reader and the graph path. [K5.11](../formats/h084.md) follows the order in all comparable development files. Test it before the K20 constraint test. Require input, solver and geometry checks for each new driving dimension.

| Step | Experiment | Decisive observation |
|---|---|---|
| K16 | Change the M10 threading depth from 10 to 12 mm | Thread designation and pitch persist with the same Ø8.376 pilot and 15 mm floor. |
| K17 | Run the [native angle test](K17-TEST.md) on one conical bottom. Derive a countersink separately. | First identify which dimension reaches the cone tip. Predict the junction, cone angle and analytic volume before writing. |
| K18 | [Move one Hole](../formats/h071.md) | [Face ancestry](../formats/h070.md) and independent centers passed offline. Check persistence after a native edit. |
| K19 | [Pad → Pocket → Hole](../formats/h074.md) | The 25 → 30 → 25 mm edit restores the input bytes offline. Test the same edit in CATIA. |
| K20 | [Move one axis at a time](../formats/h078.md) | The equal-distance substitution fails offline. Check driving mode, update and restart in [CATIA](K20-TEST.md). |
| K21 | [Read compact IDs](../formats/h083.md) | 31/37 histories confirmed. Keep the 95 flag-04 identifiers separate from graph coverage. |
| K22 | [Isolate order and ID changes](../formats/h084.md) | Four offline controls checked. Test K5.11 and K5.9 separately. |
| K23 | [Reconstruct a complete height change](../formats/h092.md) | One full file built from v1 alone. Both [STEP differences](../formats/h092_solid.md) are zero. Test the fitted rules on a separate pair. |
| K24 | [Separate save, edit and Update](https://github.com/MLYengineering/catre/issues/12) with the [twin macro](../formats/h096.md) | One run saves the unchanged resave and the radius edit before and after Update on the K5.9 design, and the three circle stages of H-094. Test the [nineteen frozen predictions](../formats/h096.md#frozen-predictions) in order. Require an independent Hole design for the Hole-specific rule. |
| K24 | [Change a length and let CATIA rebuild](../formats/h103.md) | Offline content equals a native save without Update. Open it, run Update and measure. [Issue #12](https://github.com/MLYengineering/catre/issues/12) covers the unchanged resave. |
| K25 | Demonstrate a native edit | On two independent installations, verify the existing radius drives the cut after Update, save and a fresh session. |

## Next independent comparisons

* [The version edit](../formats/h092.md) gives a five-operation test for sketch ownership. Check stable ProfileList serials against renewed scopes. Keep the 24 orientation readings, zero compared parameters and unread CADIR profile selections visible when interpreting geometry agreement.
* Compare [the logical face order](../formats/h089.md) against another producer before changing K5.11. The same observation fits 177/177 native lists from one development cohort.

* Run the [CAAclean comparison](../examples/interop/#k20-hole-positioning) on a native free-point and dimensioned pair. Keep the two original saves together. Compare [dictionary bindings](../formats/h080.md) against an independent vocabulary before expanding the [legacy comparison generator](../formats/h081.md).

* Apply the frozen [H-072 record rule](../formats/h072.md) to a separately authored R21 save pair when available. Compare the first unexpected operand and retain any failed prediction.

* [CAAclean #1](https://github.com/huanhuan233/CAAclean/issues/1) needs a separately authored smooth Hole after a tapped Hole. Compare the table roster, description, pitch and active thread state. Include a smooth-first control to test creation order. The [Python replay](../examples/interop/k16_caa.py) measures the limits of geometry alone.
* [cadmpeg](https://github.com/cadmpeg/cadmpeg/issues/3938) has a separate FTC-07 question. The four [PR #4255](https://github.com/cadmpeg/cadmpeg/pull/4255) checkpoints agree with our H-060 rerun. Compare Deviation next. The [two-version probe](../formats/h067.md) traced both cylinder and arc radii to display fields. Seek separate evidence for CGM-only transfer.
* [catpart-parser](https://github.com/MadManJohnSmith/catpart-parser/issues/86) and VTK provide display checks. The K16 depth-only pair is a negative control for inferring parameter changes from a mesh.
* [pycatia](https://github.com/evereux/pycatia/issues/316) can record attended measurements. Compare the same edit on a control authored in CATIA or replayed with [Catia_writer](https://github.com/0ut5ider/Catia_writer/issues/2). Record which path produced each file.
* CadQuery and Open CASCADE provide separate solid targets. Retain the exact comparison alongside any test of a rounding hypothesis.

## Working rhythm

Daily, check new partner and native reports before choosing one falsifiable test. Use one hypothesis, a control, a measured outcome and a reproducible change. Publish the evidence in catre. Link existing discussions when there is a new observation to compare. Keep negative outcomes visible. Weekly, review new native stages, rejected controls, exact solid matches, skipped checks and unresolved dependencies. Update [Next work](../STATE.md#next-work) and the ordering here. Keep research work separate from the public patch API until its input bounds are supported.
