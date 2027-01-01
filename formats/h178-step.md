# H-178-step · From a public STEP solid to a new editable CATPart and back

**Offline result.** The R21 generator now accepts a through Hole on
one or both sketch axes. The STEP reader can infer a rigid local frame,
and the exporter can put the rebuilt or edited part back in that frame's
original location. A separate neutral plan handles larger drill layouts.
The source contributes geometry. The new feature order and constraints
are hypotheses about how to build it.

[Measurements](../state/h178-step.json) · [Inputs and repository notices](../docs/REFERENCES.md#public-step-development-inputs)
· [Tests](../tools/test_step_exchange.py) · [Structural controls](../tools/test_structure_check.py)

## What passed

| Development group | Inputs | H-175 read and build | H-178-step complete with edit | Refused |
|---|---:|---:|---:|---:|
| Fixed size and directory selection from four repositories | 24 | 1 | 5 | 19 |
| Targeted selection of drilled parts from three repositories | 10 | 0 | 8 | 2 |

The first five are **four plain blocks and one drilled plate**. The second
group was chosen specifically for the feature and includes sibling designs.
These are development observations. They provide no estimate of success
on an arbitrary STEP file. Baseline [2b11c8f](https://github.com/MLYengineering/catre/commit/2b11c8f0db187fbd9cc189bc071bba7880b40168)
uses the original strict frame convention. Only its rectangular bar built.
For the new result, every successful build also had to pass every check
below. No original part, derivative model or header data is in this record.

| Source indicated by the STEP header | Layout | Diameter of first Hole, mm | Before, mm³ | After, mm³ |
|---|---|---:|---:|---:|
| Inventor 2020, Gmsh plate | Pad and two Holes | 6.647 → 7.647 | 34,305.981201 | 34,193.716387 |
| SolidWorks, two-hole strip | Pad and two Holes | 5.1 → 6.1 | 2,716.574350 | 2,681.388512 |
| SolidWorks, three-hole strip | Pad and three Holes | 5.1 → 6.1 | 4,074.861525 | 4,039.675688 |

The strips share a design family. Exporter names are provenance clues.
We did not run those CAD systems. In all 13 completed cases the measured
symmetric differences were **0 mm³** at kernel precision. Maximum error
against the analytic volume after editing was below 1e-9 mm³. One geometry
kernel handles both STEP directions. The independent Rust reader below
checks the design separately.

In the 24, eight transfers had additional shapes, two had nonparallel
cylinder axes, one failed the stock direction check, one used other surfaces
and seven failed the remaining layout rules. These are first-stop reasons.
In the ten, one plate had four bores and one file had unresolved STEP
references. OCCT could return a solid from the latter. We refuse failed
model or transfer checks even when the shape looks complete.

## Run locally

From a source checkout, use fresh output names and inputs you may process.
The recorded environment was Python 3.12.14, SciPy 1.17.0 and
cadquery-ocp 7.8.1.1.post1. Keep untrusted CAD inputs in an isolated
environment. The worker timeout is a resource limit, not a sandbox.

```sh
python3 -m pip install --only-binary=:all: cadquery-ocp==7.8.1.1.post1 scipy==1.17.0
python3 -m unittest tools.test_step_exchange tools.test_step_import tools.test_structure_check
python3 -m catre import-step plate_with_two_holes.stp plate.CATPart --normalize
python3 -m catre inspect plate.CATPart
python3 -m catre export-step plate.CATPart restored.step --place-like plate_with_two_holes.stp
python3 -m catre edit plate.CATPart hole1.diameter 7.647 edited.CATPart
python3 -m catre export-step edited.CATPart edited.step --place-like plate_with_two_holes.stp
python3 -m tools.exchange178 FOLDER --cadmpeg PATH_TO_CADMPEG
```

The [survey](../tools/exchange178.py) reads direct children ending in
`.step`, `.stp` or `.CATPart`, one child process per input. Run once per
group. The CLI reports aggregate counts without filenames. Omit
`--cadmpeg` to skip the separate reader. Keep that count distinct.
The record uses the same `audit` and `summarize` functions with the reader
enabled. No downloads occur during testing.

1. Transfer one complete solid. Without `--normalize`, keep the strict
   centered XY frame at Z = 0. With it, try rigid right-handed frames from
   face normals, giving cylindrical axes precedence. For a box with no cut
   the smallest dimension becomes thickness. A centered bar 40 × 100 ×
   1125 and the same bar shifted 1 mm both get 40 mm. Symmetric geometry
   cannot reveal which axis its designer intended.
2. Check every planar opening, complete cylindrical wall, bound, volume
   and centroid. Subtract the rebuilt primitives from the source and vice
   versa, including in the original pose. Reject any residual face. Length
   tolerance is 1e-7 mm. Volume tolerance is max(1e-6 mm³, volume × 1e-10).
3. Generate a fresh CATPart. Decode the specification, check owners and links,
   history, CGM shell and display. Reopen from bytes alone. Export an analytic
   STEP from the verified design and read it again. With `--place-like`,
   require the same footprint, pocket type, count, order, support and signed
   hole centers. Only an unchanged design sets `placement_reference_checked`
   after direct source comparison. The placement matrix is in the JSON
   report. The generated CATPart uses local coordinates.
4. Increase the first bore diameter by 1 mm or the block height by 1 mm.
   All other drivers must survive the editor's reverse check. Predict
   the volume change of a through bore as −π(2D + 1)h/4 in mm³.
   Read the edited STEP again using the **original** inverse placement,
   without fitting a new origin to the edited result. Compare both Boolean
   differences and the independently predicted volume.
5. On the nine through-drilled plates, [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
   read both states. The [adapter](../tools/axis178.py) matched 32 Hole
   instances, their diameter owners, signed points, through extents,
   30 distances and 34 point-on-axis coincidences across 18 files.
   Both axes constrain the origin of the middle Hole in the three-hole strip.
   These are repeated measurements of 16 bores. No native solver ran.

## Which bytes are constrained

Zero at the recovered coordinate precision selects a point-on-axis
coincidence (FT34). A nonzero coordinate gets an offset (FT33) and a
LENGTH. The writer compacts serials without renumbering the local object
IDs, and the reader checks the actual target axis and solver order. It
offers no offset driver for a coincidence. A nonzero offset smaller than
0.01 mm is unsupported. Coincidences here require through Holes on a plain Pad.

The generator's `build(verify_structure=True)` is mandatory on STEP import.
The [checker](../catre/structure_check.py) consumes Fable's [H-176 table](../state/h176.json).
For each Pad, Pocket and Hole it checks the observed type, tag and current
marker of StartLimit, EndLimit, Profile, Sketch, ResultIN and ResultOUT.
Each rule needs three designs, complete field coverage and no demotion in
the published leave-one-design-out controls. A direction swap D4 → D8 at
logical byte 9197 in K5.13 keeps the operand and target and fails this check.

Checking the target kind alone misses a different Hole's limit.
The concrete check also follows the owner, roster, synchronized operand,
predecessor and terminal result. On H-175 changing logical byte 32456
from 6C to 95 redirects the first Hole to a later Hole's limit. It is
rejected even though both targets have type HoleLimit. Counts, unread
rows and opaque bindings also have negative controls.

The 26 generated states of the public STEP inputs covered **2,602 rows
and 348 reference fields**. Separately, a bounded comparison with H-176
counts **218 observations on 90 rows** from spare limits, missing fields
and indirect property results. H-175 still shows 19 observations on seven
of 215 rows in each state. These differences remain visible. The table
does not establish which forms CATIA accepts. This subset does not
replace the full native comparison.

## Going beyond three Holes

Three refused files have disjoint circular through cuts. The [neutral
plan](../catre/drill_plan.py) extracts the dimensions and keeps every
Hole as a separate editable operation. Its resource limit is 64.
Measured examples have 4, 20 and 4 Holes in the order shown below.
Both the source reconstruction and a local STEP after increasing the first
diameter by 1 mm had zero residual volume. The largest error in volume
change was below 5e-9 mm³. **No CATPart was emitted for these three.**
Calling `as_design()` refuses a fourth Hole before any file is published.

```sh
python3 -m catre plan-step perforated_strip.stp
```

```python
from catre import drill_plan

for name in ("flat_bar_with_holes.stp", "perforated_strip.stp", "through_holes.step"):
    plan, before = drill_plan.read(name)
    changed = plan.with_diameter(1, plan.holes[0][2] + 1)
    data, after = changed.step_bytes()
    print(len(plan.holes), before["restored_difference_mm3"], after["symmetric_difference_mm3"])
```

## From CATPart through STEP and back

```sh
python3 -m catre export-step examples/native/K5_13.CATPart circle.step
python3 -m catre import-step circle.step new.CATPart
python3 -m catre edit new.CATPart pocket.diameter 36 larger.CATPart
python3 -m catre export-step larger.CATPart larger.step
```

Only canonical catre plates that pass full replay are eligible. The
shipped K5.13 control starts with a 15 mm radius driver. Its geometry
survives neutral transfer, but the new tree uses a 30 mm **diameter**
driver. Changing it to 36 gives 169,021.24 mm³. The separate automatic
+1 mm control in the record changes 30 to 31. The earlier native pass
applies to the original K5.13. No native acceptance transfers to this
rebuilt file or to the public STEP reconstructions.

**Next decision.** Replace the three fixed Hole slots with repeated
bindings across specification, history, CGM and display. First require a
fourth Hole with the same diameter as another, edit only the fourth,
then apply the same compiler to the 20-Hole strip. Stop on any wrong
owner, missing constraint, changed sibling, stale surface or residual
face. For native validation use a newly generated two-bore control in
the next authorized combined test. Change one diameter, Update, save
and measure both bores again after restarting CATIA.
