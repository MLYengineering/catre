# H-159 companion · Which of two equal Holes survived?

[Prediction](../hypotheses/H-159-survivor.md) · [Measured cases](../state/h159-survivor.json) · [CLI and Python tutorial](../docs/M5.md#remove-one-hole) · [Reproducer](../tools/survivor159.py)

**Established offline for the six generated R21 plates.** Either Hole can
be removed. The surviving Hole keeps its two sketches, driving diameter,
two axis distances, signed point and local object identifiers even when its serial
numbers change. Each new document is rebuilt from the supported design.
The removed group has to be supplied again to restore the pair.

## What was counted

The [six H-158 designs](../tools/repeat158.py) start with equal Hole
diameters. Test each with and without its preceding centered Pocket,
then remove either Hole. This gives 24 initial results from 12 pairs.
On fresh copies, widen the survivor to the case's larger diameter,
increase the X distance by 1 mm or increase the Y distance by 1 mm.
Keep each coordinate's sign. These three edits give 72 more states.
They share the same six designs. No foreign part was used.

| Check | Result | Independent input or control |
|---|---:|---|
| Recover the selected group from a saved document | 24/24 | Nine linked IDs from the original pair |
| Reinsert the missing member at its original place | 24/24 | Full source bytes at fixed document identity |
| Undo a dimension change | 72/72 | Full pre-edit bytes at the original identity |
| Reinsert after a change | 72/72 | Direct pair built from the requested dimensions |
| Remove the Pocket before or after a Hole | 12/12 | Both paths produce the same bare document |
| Solid comparison | 96/96 | Open CASCADE 7.8.1.1 from design dimensions |
| External reader comparison | 96/96 | cadmpeg 1fed334, both axis targets, offset values, signed point, alias and diameter owner |
| Native Edit, Update, Save and Reopen | Open | No new CATIA run |

The kernel builds a separate rectangular solid, subtracts the requested
cylinders and measures the volume, signed centroid, bounds and circular
edges. Each surviving Hole needs both rims, at Z = 0 and Z = stock
height. A Pocket adds two more rims. The display has its own wall,
rim and mesh checks. Its faceted volume approximates the analytic volume.

## Serial numbers can change owners

The illustration uses the generated 140 × 80 × 16 mm design. Both
Holes start at Ø10 mm. The first is at (−44, 21), the second at (38, −16).
The centered Pocket has radius 15 and depth 10 mm.

| Binding | Original Hole 1 | Original Hole 2 | Surviving Hole 2 |
|---|---:|---:|---:|
| Operation serial with Pocket | 93 | 132 | 93 |
| Diameter serial with Pocket | 101 | 140 | 101 |
| Operation serial without Pocket | 66 | 105 | 66 |
| Diameter serial without Pocket | 74 | 113 | 74 |
| Operation ID | 4236 | 4296 | 4296 |
| Diameter ID | 4208 | 4268 | 4268 |
| Position sketch ID | 4189 | 4249 | 4249 |
| Section sketch ID | 4213 | 4273 | 4273 |

The two distances, both constraints and the solid result complete
the nine checked IDs. A single group has 39 rows. A pair with a Pocket
shrinks from 159 to 120 specification objects, a bare pair from 132 to
93. The remaining group depends on the Pocket result or the Pad result.
The group keeps its alias (`Bore_Through` or `Bore_Through_2`) and ID
range while its record addresses and ordinals follow the remaining
groups. The first Hole with a Pocket still reproduces K20 exactly.

The pinned Rust build returns the same neutral feature ID for the two
possible survivors in each of 12 comparisons, while their aliases and
signed positions differ. That ID locates an object within one file.
It cannot by itself track an object across these revisions. The local
object IDs above are a property of this generator. Their persistence
across a native Save As is unknown.

## Three controls that volume misses

1. **Keep the opposite Hole.** All 12 pairs have equal analytic volume
   and different signed centroids. With the Pocket on the first plate
   both choices give 170,874.779468 mm³. Keeping Hole 1 gives XY
   (+0.323582, −0.154437) mm. Keeping Hole 2 gives (−0.279457, +0.117666) mm.
2. **Replace only the stored body or the display.** The 12 opposite
   CGM streams fail at the cut center. The 12 opposite displays fail
   at the wall position. History bytes alone agree between these choices.
3. **Recreate Hole 2 as a new Hole 1 at exactly the same point.**
   At fixed identity the CGM, history and display streams agree byte
   for byte in all 12 comparisons. The specification and body mode
   streams differ. The comparison command refuses the wrong owner even
   though each document is valid by itself.

The [specification tests](../tools/test_feature_groups.py) also reject a
reassigned alias, transferred diameter ID, duplicate ID and inconsistent
private roster. The [history tests](../tools/test_mixed_geometry_survivor159.py)
compare the bare example to the free K14 cut. Their journals match.
The 11 different history bytes identify shifted feature records.
The [display tests](../tools/test_display_survivor159.py) isolate the layers in memory.

## Pending edits

The [H-156 editor at f133a26](https://github.com/MLYengineering/catre/blob/f133a26a0db23c6c8e01ac90a011b949d6ee369a/tools/editor156.py)
was checked separately on the first plate. Both survivors, with and
without the Pocket, each have three trials. Change the diameter to
14 mm or add 1 mm to either axis distance. The [H-150 projection](../tools/crosscheck150.py)
selects the driver by the feature alias and its axis or Diameter link
before the edit. The pending writer receives the selected serial.

All 12 trials passed the writer's checks. Comparing the projected and
observed ordinary frames found zero differences in 1,266 bodies or their
1,266 header flags, including repeated measurements. All 198 LENGTH
suffixes and 12 product flags agreed. The old solid and display remained
unchanged as expected for a pending file. The projection uses a separate
frame readback but shares the field decoder and flag locations with the
writer. It cannot independently establish their interpretation. The
public R19 sample was unavailable and H-150 requires an R21 header.

## Reproduce

From a checkout with SciPy 1.17.0, use the [M5 commands](../docs/M5.md#remove-one-hole)
for one saved pair. Run the following for the whole measurement.

```sh
python3 -S -m unittest tools.test_feature_groups tools.test_mixed_geometry_survivor159
python3 -m unittest tools.test_survivor159 tools.test_display_survivor159
python3 -m tools.survivor159 --kernel --cadmpeg "$CATRE_CADMPEG141"
```

The last command uses cadquery-ocp and a local
[cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
executable. Omit either optional flag to skip that comparison. For a
small run use `--case 1`. The pending test requires the H-156 editor
from main. CI runs the first design without the external kernel or Rust
reader. The full local record includes both.

The population check (`python3 -m tools.profile98 check FILE`) reports
31 deviations on either bare survivor and 36 with the Pocket on this
first design. All four lack a preview. The other deviations are conditional
rules. Equal deviation counts do not identify a correct survivor.

## Limits and next decision

This study covers two numbered, separated through Holes on this
plate family. Free K14 points remain free. Removal of the last Hole,
arbitrary native sources and unconstrained feature order are outside
this change. Actual saves receive fresh document identities.

The follow-up [H-162-holes](h162-holes.md) uses an ordered collection of groups with stable identifiers.
Generate three Holes, remove the middle one and edit the last after
reopening. Require both remaining identities, four signed rims, correct
cap ancestry and exact pair restoration on reversal. Stop if the last
Hole acquires the removed group's driver or the display retains a wall.
