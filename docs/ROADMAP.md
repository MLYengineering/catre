# Route to editable CATParts

**Acceptance test.** Generate a native V5 part from dimensions without a CATIA runtime in the writer. On an authorized isolated installation, a designer edits one driving dimension, updates, saves a copy, restarts CATIA and measures the expected geometry and dependent parameters. Repeat on a second installation. Keep the release, service pack and first failing observation with each result. A successful export alone leaves this test open.

[Current evidence](../STATE.md) · [Research questions](RESEARCH.md) · [K5.9 control](CATIA-TESTING.md) · [K15 shoulder](K15-TEST.md) · [K16 thread](K16-TEST.md)

## Order of work

Resolve the earliest observed native failure first. Keep three lines of work connected by a single change per trial. K16, the [offline rebuild](../formats/h066.md), [XY positioning](../formats/h068.md), [K17 control solids](../formats/h069.md) and [K18 Hole pair](../formats/h071.md) have offline results.

[K19](../formats/h074.md) now supports a [file-only thickness edit](../formats/h075.md) and comparison to independently sewn CGM solids. The [hardening review](../formats/h076.md) checks both the single-feature reader and the graph path. [K5.11](../formats/h078.md) settles the Pocket ordering offline. Test it before the K20 constraint test. Require input, solver and geometry checks for each new driving dimension.

| Step | Experiment | Decisive observation |
|---|---|---|
| K16 | Change the M10 threading depth from 10 to 12 mm | Thread designation and pitch persist with the same Ø8.376 pilot and 15 mm floor. |
| K17 | Run the [native angle test](K17-TEST.md) on one conical bottom. Derive a countersink separately. | First identify which dimension reaches the cone tip. Predict the junction, cone angle and analytic volume before writing. |
| K18 | [Move one Hole](../formats/h071.md) | [Face ancestry](../formats/h070.md) and independent centers passed offline. Check persistence after a native edit. |
| K19 | [Pad → Pocket → Hole](../formats/h074.md) | The 25 → 30 → 25 mm edit restores the input bytes offline. Test the same edit in CATIA. |
| K20 | Drive the sketch from dimensions and constraints | The [offline rank checks](../formats/h068.md) pass. Compare two native Hole position dimensions with the stored point and confirm driving mode in CATIA. |
| K21 | Regenerate all dependent stages | Extend H-066 to K19. Compare a cold build to a rebuild after one edit. Reject stale references, topology and display independently. |
| K22 | Chamfer, then a separately researched fillet | Track adjacent faces across a size change. Keep K8 and its derivatives offline and out of viewers. |
| K23 | Linear, then circular pattern | Change spacing or count and verify independent instance identities, locations and volume. |
| K24 | Revolved profile | Change one radius. Inspect the axis, seam, partial revolution limits and volume. |
| K25 | Combine verified generators | Read, modify and re-emit supported graphs. Preserve untouched data and refuse unsupported dependencies. Repeat the native test on new examples. |

## Next independent comparisons

* Apply the frozen [H-072 record rule](../formats/h072.md) to a separately authored R21 save pair when available. Compare the first unexpected operand and retain any failed prediction.

* [CAAclean #1](https://github.com/huanhuan233/CAAclean/issues/1) needs a separately authored smooth Hole after a tapped Hole. Compare the table roster, description, pitch and active thread state. Include a smooth-first control to test creation order. The [Python replay](../examples/interop/k16_caa.py) measures the limits of geometry alone.
* [cadmpeg](https://github.com/cadmpeg/cadmpeg/issues/3938) has a separate FTC-07 question. Compare that change when available. The [two-version probe](../formats/h067.md) traced both cylinder and arc radii to display fields. Seek separate evidence for CGM-only transfer.
* [catpart-parser](https://github.com/MadManJohnSmith/catpart-parser/issues/86) and VTK provide display checks. The K16 depth-only pair is a negative control for inferring parameter changes from a mesh.
* [pycatia](https://github.com/evereux/pycatia/issues/316) can record attended measurements. Compare the same edit on a control authored in CATIA or replayed with [Catia_writer](https://github.com/0ut5ider/Catia_writer/issues/2). Record which path produced each file.
* CadQuery and Open CASCADE provide separate solid targets. Retain the exact comparison alongside any test of a rounding hypothesis.

## Working rhythm

Daily, check new partner and native reports before choosing one falsifiable test. Use one hypothesis, a control, a measured outcome and a reproducible change. Publish the evidence in catre. Link existing discussions when there is a new observation to compare. Keep negative outcomes visible. Weekly, review new native stages, rejected controls, exact solid matches, skipped checks and unresolved dependencies. Update [Next work](../STATE.md#next-work) and the ordering here. Keep research work separate from the public patch API until its input bounds are supported.
