# From a generated plate to a standalone CATPart SDK

[Current experiments](ROADMAP.md#next-combined-test) · [Session 1](NATIVE-RUN-1.md) · [Session 2](NATIVE-RUN-2.md) · [Working editor](EDITOR.md) · [Coordination](https://github.com/MLYengineering/catre/issues/18)

**The next product milestone is one verified edit to a file created by
CATIA.** Start with a known V5R21 SP0 plate. Change one driving dimension
in Python without running CATIA. Then show that a designer can still edit
the same feature in CATIA, update it, save a copy and recover the expected
geometry after a restart.

The long-term goal is an open-source Python SDK that reads, constructs, edits, regenerates
and saves parametric CATParts without a CATIA installation. Start with a
documented R21 subset. Expand support for parts from other producers, complex
feature trees and releases as each passes its own tests.

## SDK path from public inputs to verified output

The [first installable reader](SDK.md) separates four specification
formats from the application interface. The next engineering unit is a
**dependency shared by many designs**. A feature-specific generator
supplies a control for that dependency. A new combination of dimensions
on the same layout does not count as another supported design.

| Stage | Acceptance test | Stop or narrow the claim |
|---|---|---|
| 1. Read a common graph | [H-174](../formats/h174.md) reads 866/933 files, finds 16,314 values in 722 files and recovers 23,306 previously opaque link rows. | Keep unknown types, unresolved references and unverified owners visible. R17 and R18 remain weak. |
| 2. Predict updates by dependency | Explain all 63 discrepancies against the current offline masks. Start with the 33 cases involving additional list members. Compare each changed field, flag and owner to independent paired saves. | Refuse an edit when a required edge is unresolved, conflicting or demonstrably missing. Never use root reach alone. |
| 3. Generate from the same model | Lower Pad, Pocket, profile, constraint and Hole nodes to one ordered operation sequence. Use a blind Hole in a moving Pocket as a two-limit test of the compiler. Also recover equivalent operations from a design outside the writer family. | Stop if a new object needs fixed serials, a source file, an unresolved support or a special case keyed to the fixture. |
| 4. Declare the output state | Explicitly distinguish a pending copy from a regenerated object. Reopen without sidecars. Require independent shape, topology and display agreement for a regenerated result. | Keep unsupported regions read-only. Preserve unrelated bytes on an external edit. |
| 5. Verify native acceptance | Run the existing combined transfer, Update, second edit, save and fresh-session protocol. Repeat on another authorized installation. | No native credit from the corpus, a kernel comparison or a self-check. |

**How to scale the public evidence.** Freeze each proposed grammar on
a documented discovery sample. Count distinct file digests, then group
siblings by source repository and design family before holding a whole
producer out of grammar fitting within the authorized development set.
Compare the same links across releases, list failures by grammar and
publish only aggregate counts plus synthetic counterexamples. Keep
the original H-174 population fixed as a regression suite. Expand to
larger, independently sourced designs in a separate denominator. Public
files can establish invariants. A controlled pair with an isolated edit
is needed for cause and effect.

## Handoff for the combined test

[Session 2](NATIVE-RUN-2.md) confirmed 31 generated edit pairs and a
marked radius edit on one installation. It collected five states for
28 native features. All six attempts to edit a native source stopped
at a copy check. M4 is still the next product milestone. Use a separate
authorized installation and measure changes before and after restart.

**Generic writer check.** For each supported layout, walk the serialized
object links to their type descriptors and document catalogs. Then check
the selected support, owning operation, driver and affected dependants.
[H-151](../formats/h151.md) covers the first step for the generated R21
layouts. A readable mesh and matching volume can coexist with a dangling
type. Keep unsupported layouts read-only. Record independently which
bindings are established and which require a new example.

## What a successful pending edit would buy us

A6 shows that a marked pending edit can ask CATIA to rebuild one
generated Pocket. An offline consumer still needs current geometry.
Both routes require resolvable dependencies and a declared output state.

| Layer | Pending route, if CATIA accepts it | Fully offline route |
|---|---|---|
| Specification and history | Change the intended driver and mark its dependants. Preserve unrelated records. | Resolve the affected operations in dependency order. |
| Sketch and constraints | Keep the prior solved circle and its bindings until Update. | Solve constraints, verify the center and reject inconsistent profiles. |
| CGM and topology | Leave the old body and references in place. Check what CATIA rebuilds. | Recompute affected solids and maintain references to faces, edges and supports. |
| Display | Keep the old display and measure when it changes. | Rebuild the display and compare it with the solid. |
| Save and reopen | Label the output as pending until CATIA recomputes it. | Re-read the new file and check every layer before publication. |

## Decide from the next session

| Decision | Existing observation | Evidence required next |
|---|---|---|
| Marked versus unmarked | [A6](../formats/h131.md) reached R18 on ordinary Update. A7 stayed at R15. | Repeat with another driver and the same unmarked control. Measure on open, Update and after restart. |
| Stored profile versus dimension | A2 stayed at R15 despite an R18 value and circle. A3 retained the R18 result. | Check solved contour, cut and driving parameter separately before crediting a rebuild. |
| Missing result | [A8](../formats/h132.md) rebuilt the disabled Pad and Pocket on reactivation. | Attribute that result to the tested omissions only. A missing profile needs its own control. |
| Two dependent Pads | K7 failed to save cleanly. [H-151](../formats/h151.md) changes one document stream. | First require a clean unchanged save. After a 16 → 22 mm edit require a 10 mm boss, 32 mm overall and 264,400 mm³ after restart. |

Stop at any warning, repair, failed Update or missing observation. A
written file is insufficient. Record each step and keep later steps
open. For the circle control, retain the 140 × 80 × 16 mm plate,
10 mm cut and 6 mm roof. Expected volumes at R15, R18 and R20 are
172,131.42, 169,021.24 and 166,633.63 mm³.

## Milestones

The [M7 reader alpha](SDK.md) is available for local installation.
The stable milestone below still requires safe, explicit output states
and a tested edit API. No generic writer is exposed by this release.

| Step | Evidence today | Next acceptance criterion |
|---|---|---|
| M1 · Native edit of a generated part | [K5.13 passed](NATIVE-RUN-1.md) on one R21 SP0 installation | Repeat the complete cycle on a second authorized installation. |
| M2 · Shared generated-part editor | [31/32 edit pairs confirmed](NATIVE-RUN-2.md). One K7 failure. | Retest the isolated catalog change. Keep K7 excluded until a clean edit cycle. |
| M3 · Rebuild after an offline edit | A6 succeeded for one generated radius. [H-149](../formats/h149.md) predicted 23/28 marks and 21/28 full pending specifications offline. | Verify ordinary Update and persistence for another driver against its negative control. |
| M4 · Modify a CATIA-created part | [Two Hole edits](../formats/h139.md) commute in memory. Zero of six external patch trials reached CATIA. | Verify byte transport, match a manual pending save, then confirm the external change and a second native edit. |
| M5 · Generalize by feature | 28 native feature examples in five states. Catalog check on 112 generated inputs with three misses from one design. | Require an independent design per supported binding, including support ownership. Reject ambiguous links. |
| M6 · Regenerate independently | [H-133](../formats/h133.md) matched 423 normalized CGM records on one plate. [H-143](../formats/h143.md) separates inconsistent Hole positions. | Compare signed position, constraints, body and display on another design. Document missing evidence per layer. |
| M7 · Stable Python SDK | [Current commands](EDITOR.md) work on canonical generated files | Publish explicit supported states, refusal reasons and regression fixtures per feature. |
| M8 · Complex parts and releases | Open | Validate each new producer, topology and release separately with native edit cycles. |

## Three development tracks

### A. Edit native inputs first

Use H-130's controlled native saves in the built, pending, updated and
disabled states. Keep the [H-125 Pad prediction](../state/h125.json)
fixed for the manual comparison. For 16 → 20 mm, expect the old 16 mm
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
The [paired trials](NATIVE-RUN-2.md) confirmed generated K20 moves by
signed centroid and K16 thread depth by its reading. Require these
measurements again for an external design. Volume misses both changes.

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
readings. Keep native writes disabled. The subsequent driven K20 tests
are described below.

[H-135](../formats/h135.md) moved a free through Hole along each axis
on one CATIA-created plate in memory. Every stored stage matched the
independent solid target. [H-136](../formats/h136.md) brings the two
display openings into agreement at X +5 and Y +5 mm. At Y +6 mm,
[H-137](../formats/h137.md) corrects two crossings by changing only
two planar fans after translation. The two readers agree on every
oriented triangle. This example has no positioning constraints. Keep
native file output disabled and retain the separate K20 driving test.

On generated K20, [H-141](../formats/h141.md) changed thickness from
25 to 27 mm. [H-142](../formats/h142.md) combines that edit with one
driving distance. All ten combinations returned the same bytes in both
orders and undid exactly. The tested STEP export followed the display
in all four inconsistent controls. For M6, the [return checker](RETURNED.md#through-hole-consistency)
now compares the specification, CGM and both display rims. It isolated
[60/60 position disagreements](../formats/h143.md) and abstained on
60/60 incomplete inputs. For M4 use the same separation of driver,
sketch and result on the manual pending Pad save.

### C. Construct new features from evidence

Use the H-129 ablation limits and H-130 saves to select
which attributes and results to recompute for each feature. Require a native comparison and a
negative control for every new template. A successful pending route can
reduce what the writer must compute for an assisted workflow. Retain the
complete path for offline consumers.

## Available Python interface

Use [catre.sdk](SDK.md) to read a specification, select dimensions by
ancestor kind and trace the effect of a change. The graph is immutable.
Classifying an object by name and finding an input that actually drives
it are separate operations. Each future write operation must declare
the exact binding, evidence, output state and grounds for refusal.

## Python interface under consideration

This is proposed syntax for a future supported part. The current public
slot API and [generated-file editor](EDITOR.md) remain separate.
[`catre.universal`](UNIVERSAL.md) now offers this shape as a research
interface: `universal.open`, `part.feature("Pad_Block").length = 25`,
`part.save`. It tells a pending output from a regenerated one in every
report. It is not the supported SDK of M7.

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
| [cadmpeg](RETURNED.md#independent-reader-comparison) | Cross-check sketch selection and dimensions. Its Rust reader reports the same 3 mm discrepancy for both pending controls. [H-151](../formats/h151.md) also tests catalog coverage independently of face selection. |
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
driver, fixed measurements, observed result and first failure. Both native
sessions used one installation. Keep the 45 offline changes separate from
the 32 paired trials. Prioritize work that changes what
we can read, construct, edit, regenerate or save, or rules out a specific
approach to one of those capabilities.
