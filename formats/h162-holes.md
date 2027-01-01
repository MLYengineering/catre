# H-162-holes · Delete the middle Hole and edit the last one

[Prediction](../hypotheses/H-162-holes.md) · [Walkthrough](../docs/M5.md#remove-the-middle-hole) · [Measurement](../state/h162-holes.json) · [Runner](../tools/ordered162.py)

**Established offline for these generated R21 layouts.** Three sets of
dimensions, each with and without a centered Pocket, gave six starting
parts. Removing Hole 2 and widening Hole 3 in either order gave the
same document bytes in 6/6 cases at a fixed target identity. Each
insertion and reverse edit recovered its original bytes. A new
document normally has its own identity. No external parts were used.

## Reproduce

```sh
python3 -S -m unittest tools.test_groups162 tools.test_geometry162.ThirdHistory
python3 -m unittest tools.test_ordered162 tools.test_geometry162.ThirdDisplay
python3 -m tools.ordered162 --kernel --cadmpeg "$CATRE_CADMPEG141"
```

The full run used Python 3.12, SciPy 1.17.0, OCP 7.8.1.1 and
[cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae).
Set the variable to the executable. Omit either optional comparison
if unavailable. The corresponding count stays zero. Use `--case 1` for
the example alone. Both bare stock and the Pocket variant run.

## What moved

The [collection](../catre/feature_groups.py) stores each original number
alongside its dimensions. Only numbers 1 to 3 are admitted in increasing
order. A positioned group contributes 39 objects. The prefix contains 54
objects on the bare plate and 81 with the Pocket. The first, second
and third groups in physical order start at one-based row 82, 121 and
160 with the Pocket. References must follow the current order.

The 180 × 110 × 20 mm example has a centered R15 Pocket 10 mm deep
and three Ø10 holes at (−55, 24), (12, −32) and (54, 18). After
deleting the middle group, the last Hole consumes the result of Hole 1
at row 94, local ID 4237. The original predecessor had ID 4297.
Both `ResultIN` and the limit's `Init` must follow the new solid.

| Original Hole 3 member | Local ID | Before, row | After, row |
|---|---:|---:|---:|
| Operation | 4356 | 171 | 132 |
| Result solid | 4357 | 172 | 133 |
| Position sketch | 4309 | 160 | 121 |
| Section sketch | 4333 | 184 | 145 |
| Diameter | 4328 | 179 | 140 |
| X constraint | 4345 | 196 | 157 |
| Y constraint | 4347 | 198 | 159 |
| X distance | 4344 | 195 | 156 |
| Y distance | 4346 | 197 | 158 |

The verifier reads these nine IDs for **each** remaining Hole through
the links in the two saved documents. The [group tests](../tools/test_groups162.py)
also check the 37 numbered objects per group across all seven nonempty
subsets, with and without a Pocket. Locally assigned IDs are meaningful
within this reconstruction. They are not global names across native saves.

Removing both aliases of Hole 2 also changes the selector width. In the
example, `VPGlobal` moves from dictionary entry 204 (`32 CC 00 00 00`)
to 202 (`FD`), counted from one. Both private sketch attributes must
retain the correct key. Dropping **Hole 1** instead leaves the two
numbered alias pairs present, so the key stays fixed-width. The bare
triple uses `F6`. No new native encoding rule is inferred.

## Controls and independent checks

* In all six cases a dense pair numbered 1 and 2 placed at the exact
  locations of 1 and 3 had identical CGM, history and display bytes at
  fixed identity. The specification and body mode differed. The
  two-file check refused all six replacements. A single valid pair
  cannot establish its own provenance.
* Restoring the deleted solid's ID in either incoming link, or giving
  the final diameter the deleted ID throughout, fails binding checks.
  A stale source hash or removed driver produces no new file.
* The [geometry tests](../tools/test_geometry162.py) mirror the third
  Hole across Y = 0 without changing volume. Substituting either the
  wrong solid or the wrong display fails independently. On the full
  example the final result scope is 255 with cap children 256 and 257.
  The two preceding cuts' journal stays a byte prefix when appending
  the third.
* Four states per starting part cover the original, the removal, the
  widened pair and the widened triple. Open CASCADE separately cut
  solids from the requested dimensions. All 24 matched volume,
  signed centroid, bounds and circular rims. The Rust reader resolved
  60/60 Hole aliases, signed points, diameter values and owners, and
  both driving offsets in these same 24 states. These are counts of
  generated states and occurrences, not additional native inputs.
* For case 1 with a Pocket, `tools.profile98 check` found the same 36
  departures before and after removal against 654 applicable checks
  from 196 R21 parts. The preview stream is absent and 35 conditional
  observations concern specification fields, kinds or vocabulary.
  These observations flag differences. They cannot decide acceptance.

## Pending edits and limits

With the M4 editor from [main at 3825645](https://github.com/MLYengineering/catre/commit/382564533d27809aae83a4e1b74d0b60c82fc3a1),
`tools.test_ordered162.Pending` selects `Bore_Through_3` before and
after removal on case 1, with and without the Pocket. Diameter 10 → 14,
X distance 54 → 57 and Y distance 18 → 23 gave 12/12 agreements on
the projected fields and length suffixes. The pending copy retained
the source body and display. The paths share field decoding. This is
a compatibility check on synthetic R21 data. Native regeneration,
other releases and insertion into foreign parts remain open.

## Parameter names across revisions

The optional `tools.test_ordered162.Pending.test_revision_specific_parameter_paths`
uses [PR #92 at d2b7d67](https://github.com/MLYengineering/catre/blob/d2b7d67454cd1858794c77ba8ec342bb497b3525/tools/editor156.py).
On case 1 with a Pocket, `Part1\PartBody\Bore_Through_3\Diameter`
resolves to row 179 before deletion and 140 after it. The two
distances under `Position_Bore_3` change their path components from
`Offset.14` and `Offset.15` to `Offset.12` and `Offset.13`. Without
the Pocket the change is 13 and 14 to 11 and 12. The local object IDs
and the generator keys `hole3.offset_x` and `hole3.offset_y` stay fixed.

All 12 pending outputs selected by the current full name were byte
identical to selection by the correct serial. The two obsolete offset
paths and the deleted diameter failed on each reduced plate, six
refusals in total. These are names predicted by #92. No native parameter
list for M5.6 was available. Re-resolve the path on the current source
and bind edits to the inspected revision.

## Display limit

The display uses at most 254 point ranks. Four cuts reserve at least
14 segments per half rim. The 0.1 mm chord limit still applies. A
400 × 320 × 20 plate with R40 Pocket and three Ø80 through Holes
exceeded the budget and was refused. No geometry is silently discarded.

**[Follow-up](h162-blind.md).** Put a blind Hole between two through Holes. Change only
its depth, then remove it and reopen the result. Require its floor to
move by the requested amount while all through rims and their drivers
stay fixed. Reject any lost floor, stale display or through conversion
before considering the combined native test.
