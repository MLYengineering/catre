# From a generated plate to a standalone CATPart SDK

[Current experiments](ROADMAP.md#next-combined-test) · [Native evidence](NATIVE-RUN-1.md) · [Working editor](EDITOR.md) · [Coordination](https://github.com/MLYengineering/catre/issues/18)

**The next product milestone is one verified edit to a file created by
CATIA.** Start with a known V5R21 SP0 plate. Change one driving dimension
in Python without running CATIA. Then show that a designer can still edit
the same feature in CATIA, update it, save a copy and recover the expected
geometry after a restart.

The long-term goal is an open-source Python SDK that reads, constructs, edits, regenerates
and saves parametric CATParts without a CATIA installation. Start with a
documented R21 subset. Expand support for parts from other producers, complex
feature trees and releases as each passes its own tests.

## Handoff for the combined test

* **Fable's H-129 and H-130 work** aims to establish which stored results
  CATIA rebuilds and collect the native reference saves. Keep the missing-solid
  experiment separate from the pending-radius comparison.
* **Astra's H-128 and H-131 work** supplies the complete rebuild and the
  pending candidate. The [return checks](RETURNED.md#feature-returns) can
  compare stored results with predeclared dimensions. Agree on any added
  cases in [issue 18](https://github.com/MLYengineering/catre/issues/18)
  before changing the package.
* **After the return**, compare the built and pending `twin_pad` saves first. If it disagrees,
  publish the first unexplained difference and keep that native layout
  read-only. Continue independent regeneration work in parallel.

## What a successful pending edit would buy us

On the [first installation](NATIVE-RUN-1.md), catre wrote the entire K5.13
part and **CATIA made the edit**. In [H-131](https://github.com/MLYengineering/catre/pull/53),
**catre makes the edit** and leaves CATIA a pending update. A successful
trial would let us test this shorter route on a CATIA-created part. The
offline SDK would still need its own regeneration path to deliver current
geometry before anyone opens the file.

| Layer | Pending route, if CATIA accepts it | Fully offline route |
|---|---|---|
| Specification and history | Change the intended driver and mark its dependants. Preserve unrelated records. | Resolve the affected operations in dependency order. |
| Sketch and constraints | Keep the prior solved circle and its bindings until Update. | Solve constraints, verify the center and reject inconsistent profiles. |
| CGM and topology | Leave the old body and references in place. Check what CATIA rebuilds. | Recompute affected solids and maintain references to faces, edges and supports. |
| Display | Keep the old display and measure when it changes. | Rebuild the display and compare it with the solid. |
| Save and reopen | Label the output as pending until CATIA recomputes it. | Re-read the new file and check every layer before publication. |

## Decide from the next session

The [H-129 experiment](../formats/h129.md) and the
[H-131 controls](../formats/h131.md)
answer different questions. A2 already stores the new sketch circle.
H-131 leaves it at the old radius. For H-131, the dimension must drive
the sketch as well as the cut.

| Comparison on the same design | Radius parameter | Sketch circle | Saved wall and display |
|---|---:|---:|---:|
| Unchanged K5.13 | 15 | 15 | 15 |
| H-129 A2 | 18 | 18 | 15 |
| A7 number-only negative control | 18 | 15 | 15 |
| A6 marked candidate | 18 | 15 | 15 |
| Fully regenerated reference | 18 | 18 | 18 |

All radii are in mm. Keep the 140 × 80 × 16 mm plate, centered cut, 10 mm
depth and 6 mm roof fixed. Volumes should be **172,131.42 mm³ at R15** and
**169,021.24 mm³ at R18**. Separate observations at open, explicit Update,
any off/on cycle, Save As and fresh reopen. Record unmeasured steps as open.
The current [ablation macro](ABLATE.md) includes a further edit to R20
and reopens in the same session. Expect 166,633.63 mm³. The restart
check requires separate package coverage.

* **Only the marked case reaches R18 on Update in the matched pair.**
  Test the same dependency rule on the native twin. Individual marker necessity remains open.
* **Both the marked and number-only variants reach R18.** Record when each rebuilt.
  Keep both controls. No specific marker has been shown necessary.
* **A2 reaches R18 but the marked case stays at R15.** Compare ownership,
  driving mode, solver links and prior LENGTH operands before changing CGM.
* **Only toggling the feature forces a rebuild.** Ordinary Update remains
  unproven. Keep the complete writer as the delivery path.
* **Open fails, repair is requested, or the result changes after restart.**
  Stop that case, retain the first failing observation and isolate one
  difference against the unchanged control.

A4 and A5 retain a stored solid under disabled features. The integrated
[A8 case](../formats/h132.md) keeps the A5 specification and removes
the stored solid. Native reactivation is open.
A successful rebuild would cover this combination of omissions. Test
history, display and topology separately before simplifying the writer.

## Milestones

| Step | Evidence today | Next acceptance criterion |
|---|---|---|
| M1 · Native edit of a generated part | [K5.13 passed](NATIVE-RUN-1.md) on one R21 SP0 installation | Repeat the complete cycle on a second installation. |
| M2 · Shared generated-part editor | [16 layouts and 45 single changes](../formats/h128.md) passed offline | Natively edit a regenerated output and verify the result after restart. |
| M3 · Rebuild after an offline edit | H-131 is an offline candidate | Identify when the sketch and wall reach R18 and verify persistence. |
| M4 · Modify a CATIA-created part | [Two Hole edits](../formats/h139.md) commute in memory on one native plate. The [Pad forecast](../formats/h125.md) stays read-only. | Match a separate manual pending save, then verify the external change and a further native edit. |
| M5 · Generalize by feature | Generated Pad, Pocket and Hole examples exist | Change each supported driver on another design, preserve siblings and refuse ambiguous bindings. |
| M6 · Regenerate independently | [H-133](../formats/h133.md) rebuilt the pending radius into a new synthetic plate. The updated twin matches all 423 normalized CGM records. | Resolve the display warning and test signed Hole position when volume is unchanged. |
| M7 · Stable Python SDK | [Current commands](EDITOR.md) work on canonical generated files | Publish a supported-feature matrix, stable calls, explicit refusal reasons and regression fixtures. |
| M8 · Complex parts and releases | Open | Validate each new producer, topology and release separately with native edit cycles. |

**M6 · Hole dependency.** [H-140](../formats/h140.md) carries a Pad change
to the through exit and display in two states of one plate, with seven
matching solids per trial. Repeat with a driven position and independent
targets. Resolve the detached Depth against an updated native save.

## Three development tracks

### A. Edit native inputs first

Use H-130's controlled native saves in the built, pending, updated and
disabled states. Freeze the [H-125 Pad prediction](../state/h125.json)
before opening the manual return. For 16 → 20 mm, expect the old 16 mm
solid before Update, eight changed markers, six changed object flags and
one product flag. After Update expect **216,931.42 mm³**, a centered R15
pocket 10 mm deep and a 10 mm roof. Reject any unexplained change.

The [native radius pair](../formats/h124.md) has 13 changed reference
markers. The generated case has 14 because its body also publishes
`ResultOUT`. The two specifications each change in 26 byte positions.
Their layouts and identifier allocations differ. Copying absolute offsets
or assuming the next product identifier would be unsafe.

[H-152](../formats/h152.md) checks two independent requirements for M4.
First copy binary data and verify every byte. Then require the driving
record selected by the feature, ownership links and value operand.
A through Hole and a blind Hole can share a diameter. Two circle
profiles can also trade links while preserving their local identifiers.
Use the operation history to check the selected sketch. In 21 generated
controls the first numerical match missed seven drivers. Every pending
candidate still needs its own native result. The offline Python check
leaves the actual delivery path unverified.

Enable a narrowly scoped native edit only after the matching manual
comparison succeeds. Keep the source intact, write a separate copy and
verify the feature bindings, fixed dimensions and unaffected data. In the
next combined trial, verify the offline change after Update. Then try
another native edit of the same Pad, for example 20 → 22 mm. At 22 mm
the predicted volume is 239,331.42 mm³ and the roof is 12 mm. Update,
save, restart and measure again. Repeat on an authorized independent
design before claiming general support.

### B. Build independent regeneration in parallel

[H-133](../formats/h133.md) used the pending R18 dimension, solved the
origin-attached circle and predicted 18 changed geometry records. The
complete writer and the updated twin agree on geometry and adjacency.
The twin's mesh export raised a warning. [H-134](../formats/h134.md)
matched the limits and geometry of seven R18 saves. Both reopened
acceptance saves passed the strict display check. Five earlier saves
still warn. A second offline edit reached R20.
The output still needs native acceptance. Next test a
[position change](K20-TEST.md) that preserves volume and a
[thread-depth edit](K16-TEST.md) that preserves the pilot. Check signed
position and actual thread data. Volume alone misses both errors.

[H-138](../formats/h138.md) completes the isolated thread experiment
proposed in [#62](https://github.com/MLYengineering/catre/pull/62).
A 10 → 12 mm change on the M10 Hole preserves the pilot and display.
The smooth neighbor demonstrates why the depth must be checked by
owner. [H-139](../formats/h139.md) combines that edit with the X +5 mm
move below. Both orders change the same 66 bytes and undo exactly.

[H-140](../formats/h140.md) raises the Pad to 27 mm on both the original
and the combined state. The exit follows the Pad. The 12 mm section and
all blind floors stay fixed. Only the two bound lengths change in the
specification. Changing a detached length too gives the same independent
readings. Keep native writes disabled. Next derive a direct height edit
on a driven K20 without using a fresh build to locate the changes.
Compare the signed center, both offsets, all three solids and the
display against independent targets before checking the cold build.

[H-135](../formats/h135.md) moved a free through Hole along each axis
on one CATIA-created plate in memory. Every stored stage matched the
independent solid target. [H-136](../formats/h136.md) brings the two
display openings into agreement at X +5 and Y +5 mm. At Y +6 mm,
[H-137](../formats/h137.md) corrects two crossings by changing only
two planar fans after translation. The two readers agree on every
oriented triangle. This example has no positioning constraints. Keep
native file output disabled and retain the separate K20 driving test.

Next apply the [K16 semantic check](../formats/h065.md) to an in-memory
thread depth change on the same plate. Distinguish the tapped Hole from
the smooth neighbor with identical thread values. Reject any change to
the pilot, solid or mesh.

On generated K20, [H-141](../formats/h141.md) changed thickness from
25 to 27 mm. [H-142](../formats/h142.md) combines that edit with one
driving distance. All ten combinations returned the same bytes in both
orders and undid exactly. The tested STEP export followed the display
in all four inconsistent controls. For M6, the [return checker](RETURNED.md#through-hole-consistency)
now compares the specification, CGM and both display rims. It isolated
[60/60 position disagreements](../formats/h143.md) and abstained on
60/60 incomplete inputs. Next separate the radius driver from its
sketch in the pending and updated twin. M4 still requires the manual
pending Pad save.

### C. Construct new features from evidence

Use H-129 to decide which streams can be rebuilt and H-130 to identify
which attributes drive each feature. Require a native comparison and a
negative control for every new template. A successful pending route can
reduce what the writer must compute for an assisted workflow. Retain the
complete path for offline consumers.

## Python interface under consideration

This is proposed syntax for a future supported part. The current public
slot API and [generated-file editor](EDITOR.md) remain separate.

```python
# Design sketch only. These calls are not implemented.
import catre

part = catre.open("MountingPlate.CATPart")
part.feature("Pad.1").length = 25
part.feature("Hole.1").diameter = 12
part.save("MountingPlate-edited.CATPart")
```

First validate each change separately. A multi-feature save needs an
explicit dependency order, stable feature identities and a clear distinction
between a pending output and a fully regenerated file.

## Cooperation and reuse

| Project | Concrete use or evaluation |
|---|---|
| [cadmpeg](RETURNED.md#independent-reader-comparison) | Cross-check sketch selection and dimensions. Its Rust reader reports the same 3 mm discrepancy for both pending controls. |
| [Cardis and the pinned catpart-parser](REFERENCES.md#dependency-versions-and-data-rights) | Independently read stored meshes and compare geometry across saves. Track the exact revision and license. |
| [CAAclean](REFERENCES.md#native-r21-hole-controls) | Compare script-defined dimensions and authorized native pairs. Verify provenance and keep original files local. |
| Open CASCADE and CadQuery | Use the existing [independent solid checks](../formats/h127.md) and evaluate reconstruction of dependent operations. |
| SolveSpace and FreeCAD's PlaneGCS | Evaluate as alternative sketch solvers on the same constrained profile and contradictory controls. Compare with native results. |
| [pycatia and Catia_writer](REFERENCES.md#collaboration-questions) | Compare measurement practice and format observations with the published evidence. |

Review technical fit, licensing and redistribution rights before adopting a
dependency. The solver options are proposals. No new integration or agreement
with another project is implied.

## Planning estimates from 27 December 2026

These are the initial engineering judgments behind the proposed priorities.
They have no measured denominator, overlap and cannot be averaged. They
are unsuitable for release decisions or predictions of CATIA acceptance.

| Area | Rough estimate |
|---|---:|
| Understanding the CATPart container | 85% |
| Reading simple construction histories | 65% |
| Generating supported simple parts | 60% |
| Editing our own generated parts | 55% |
| Editing externally created native parts | 25% |
| Independent parametric regeneration | 20% |
| Complex industrial parts | 10% |
| Production-ready general SDK | 15–20% |

For progress reports use the [project's reporting rule](../STATE.md#next-work).
Track construction, editing a generated part, editing a native part and
reading by feature and installation. Record input origin, software version,
driver, fixed measurements, observed result and first failure. The first
native run supports two claims on one design and installation. The 45
offline changes add no native verdicts. Prioritize work that changes what
we can read, construct, edit, regenerate or save, or rules out a specific
approach to one of those capabilities.
