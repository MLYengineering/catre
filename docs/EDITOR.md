# Edit a generated R21 part

From a catre checkout with Python 3.12 and SciPy, inspect a shipped part,
change one dimension in millimetres and inspect the new file.

```sh
python -m pip install scipy==1.17.0
python -m catre inspect examples/native/K5_13.CATPart
python -m catre edit examples/native/K5_13.CATPart pocket.radius 18 R18.CATPart
python -m catre inspect R18.CATPart
python -m catre edit R18.CATPart pocket.depth 12 R18-D12.CATPart
```

The first edit takes the circular Pocket from R15 to R18 and keeps its
10 mm depth. The second keeps R18 and changes the depth to 12 mm. Use a
new output name each time. The JSON report gives the recognized family,
`editable_mm`, the file's SHA-256 and `native_edit_verified`. Copy the
exact dimension name from the report. Append `--expect-sha256 HASH` to
`edit` to bind a change to the revision you inspected.

## Select the same Hole in another placement

On two congruent generated rounded plates, use [`--pick-from`](M5.md#transfer-a-hole-pick)
to transfer a single diameter selection. Check both file revisions.
A changed local row number can still give the expected volume at
the wrong location. The command refuses unresolved symmetries.

## Move a constrained Hole

```sh
python -m catre inspect examples/features/K20_positioned.CATPart
python -m catre edit examples/features/K20_positioned.CATPart hole.offset_x 50 moved.CATPart
```

The distances are positive. The point stays on the original side of each
axis and moves from (−55, −25) to (−50, −25) mm. The centered Pocket stays
fixed. K19 has the same initial solid and lacks these two distance drivers.
Requesting the same move on K19 fails.

## Change several dimensions together

On generated plates with positioned Holes, append `--also DIMENSION MM`
for each additional change. In Python pass a dictionary to
`editor.edit_many(raw, changes, expected_sha256=revision)`. The editor
validates one final design, so two colliding intermediate moves can
be made together when the final cuts are separate. See the
[complete position exchange](M5.md#choose-each-hole-and-edit-several-dimensions-together).

Every key must exist in the source and request a different value.
Repeated CLI keys, a stale digest and invalid final dimensions are
refused. The ordinal in `hole3.depth` is the original Hole number.
For a single survivor use `hole.depth`. Through Holes follow the stock
height and expose no separate depth.

## Python

```python
from catre import editor

src = "examples/native/K5_13.CATPart"
before = editor.inspect_file(src)
after = editor.edit_file(src, "pocket.radius", 18, "new-radius.CATPart",
                         expected_sha256=before["sha256"])
assert after["editable_mm"] == {"pocket.radius": 18, "pocket.depth": 10}
```

For in-memory use, `editor.inspect(raw)` accepts bytes and `editor.edit(raw,
name, mm, expected_sha256=...)` returns bytes. The existing `read`,
`set_param` and `write` interface retains its parameter-slot semantics.

## Scope

Build or extend a generated plate with [the composer](M5.md).
The Pocket constructor takes a radius. The editable diameter on
K5.10, K19, K20, M5.2, M5.5, M5.6 and M5.7 is twice that radius.

| Generated layout | Available dimensions in the baseline |
|---|---|
| Q2 with display | Pad height |
| K5.10 | Pad height, circular Pocket diameter and depth |
| K5.7 | Pad height and blind rectangular Pocket depth |
| K5.9, K5.11, K5.12, K5.13 | Circular Pocket radius and blind depth |
| K7 | First and second Pad heights, offline controls only. [Native save failed](NATIVE-RUN-2.md). |
| K9 | Rectangular Pocket depth |
| K11 | Six radii, A to F in cut order |
| K12 | Distance to each axis for the circular Pocket |
| K13 | Blind Hole diameter and depth |
| K14 | Pad height and through Hole diameter |
| K15 | Pilot diameter and depth, head diameter and depth |
| K16 | Pilot depth and thread depth with fixed pilot diameter |
| K18 | Pad height, blind diameter and depth, through diameter |
| K19 | Pad height, Pocket diameter and depth, through diameter |
| K20 | K19 dimensions plus Hole distances to both axes |
| [M5.2](M5.md#two-positioned-holes) | Pad height, Pocket diameter and depth, each Hole's diameter and two offsets. Use `hole1.*` and `hole2.*` in construction order. |
| [M5.3](M5.md#remove-and-restore-the-pocket) | Pad height and the same six Hole dimensions after removal of the Pocket. Reinspect the new file before selecting a driver by record number. |
| [M5.4](M5.md#remove-one-hole) | Pad height, `hole.diameter`, `hole.offset_x` and `hole.offset_y`. Check `hole_slots` for the surviving number. |
| [M5.5](M5.md#remove-one-hole) | M5.4 dimensions plus Pocket diameter and depth. The original Hole 2 remains. A surviving Hole 1 with a Pocket uses K20. |
| [M5.6](M5.md#remove-the-middle-hole) | Pad height, optional Pocket diameter and depth, each active Hole's diameter and two offsets. Includes original Hole 3, all through. |
| [M5.7](M5.md#choose-each-hole-and-edit-several-dimensions-together) | Same diameters, offsets and Pad and Pocket controls, plus an independent depth for each blind Hole. Use `hole.depth` for one Hole. |
| [M5.8](M5.md#a-mounting-plate-with-a-rectangular-pocket) | `pad.height`, `pocket.width`, `pocket.length`, `pocket.depth` and the positioned Hole dimensions from M5.7. The rectangular Pocket has no diameter. |
| [M5.9](M5.md#drill-through-a-moving-pocket-floor) | M5.8 controls. The last Hole starts at the Pocket floor and stays through. Its visible length is `pad.height - pocket.depth`. |
| [M5.11](M5.md#transfer-a-hole-pick) | Rounded plates have `boreN.diameter`, corner radii, Pad height and nonzero offsets. A constrained outline adds both spans. |
| [M5.12](../formats/h218.md) | For signed sections, use `roundN.radius` in virtual corner order and `boreN.diameter` in Hole order, including for a single bore. Requires SciPy and cadquery-ocp. |

For a single positioned Hole in M5.2 through M5.9 use `hole.*` and inspect `hole_slots` for
its original number. For multiple Holes use the exact numbered keys from
`inspect`. After removing Hole 2 from a triple, `hole3.diameter` remains
editable. The editor rejects `hole2.diameter` even though a second
physical opening exists. A record number alone cannot select a driver
across revisions. In the [optional name comparison](../formats/h162-holes.md#parameter-names-across-revisions)
the path to the third diameter stayed fixed, while both offset paths
changed. The CLI uses the keys from `inspect`.

K7 remains outside native acceptance. The [catalog audit](../formats/h151.md)
finds two unresolved types in the frozen two-Pad layout. The isolated
candidate is an offline comparison and is outside canonical editor replay.

See the [baseline keys and values](../state/h128.json). Each generator
still enforces its own dimensional, clearance and encoding limits. K12
omits any distance replaced by an axis coincidence. Changes cannot switch
the type of constraint, turn a blind Pocket into a through cut or move a
feature across an axis.

Only canonical files from supported catre layouts up to 1 MiB qualify.
The editor checks full byte reproduction before editing and after reading
the output. It then reverses the change in memory with the source identity
and requires the original bytes. Use ordinary local files and a filesystem
that supports hard links for exclusive publication. A modified stream,
stale revision, unsupported change or existing destination stops the edit.

Keep native saves, third-party parts and other layouts out of this workflow.
A new file gets its own document identity. Offline checks leave
`native_edit_verified` false. The [first native run](NATIVE-RUN-1.md)
tested an edit made inside CATIA. New editor outputs still need native
testing. See [the controls and limits](../formats/h128.md).
