# Feature parts: which further features does CATIA accept?

The [first native run](NATIVE-RUN-1.md) decided one design, a plate with one
circular pocket. These eight generated parts hold features that CATIA has not
opened: a rectangular pocket and seven Hole cases. One macro opens each,
measures, updates and saves a copy. The macro has run only against a
stand-in. **This is one part of the [second test package](../STATE.md#next-work).
Please wait for the complete package before you run it.**

[Archive with parts and macros](https://github.com/MLYengineering/catre/raw/main/examples/features/catre_features.zip) ·
[Digests](../examples/features/SHA256SUMS) · [Macro source](../examples/features/K_features.CATScript) ·
[Design and evidence](../formats/h123.md)

## Conditions

Use a CATIA V5 installation that you are allowed to use for such a test. R21
is the target release. Start an empty session outside PLM, with no document
open. Use a new folder with a neutral name. **CATIA may crash on one of these
files.** The Hole parts are more complex than the parts of the first run.
Save other work first. Send no path, user name, licence data or other file.

## Steps

1. Unpack the archive into a new empty folder, for example `C:\catre-features`.
2. Start CATIA with no document open.
3. Run `K_features.CATScript` from that folder. Enter the folder when it asks.
4. Wait for `Done.`
5. Send `features_report.txt`. If you can, also send the `features_*.CATPart`
   files that the macro saved.

**If CATIA crashes or hangs:** end it, start it again and run the macro again
with the same folder. It skips the part that crashed and goes on with the
next. Repeat until it says `Done.`

**If the macro says a part could not be closed:** close it without saving and
run the macro again.

## What the macro does

For each part: open, list the shapes of the main body, measure the solid as
stored, update, list and measure again, save a copy and close it. It changes
no dimension. A part that fails does not end the run. Every step is written
to the report before it starts.

The macro writes only into the folder. It changes no setting, deletes nothing
and overwrites nothing. It opens only files with the names and byte sizes of
the eight parts.

## The parts

| Order | File | Feature | Shapes | Predicted volume, mm³ |
|---|---|---|---:|---:|
| 1 | `K5_7.CATPart` | Rectangular pocket 60 × 30 × 10 mm, dimensioned and centred | 2 | 161,200.00 |
| 2 | `K14_through.CATPart` | Hole Ø14 through the plate | 2 | 176,736.99 |
| 3 | `K13_blind.CATPart` | Blind Hole Ø14, 9 mm deep, flat bottom | 2 | 177,814.56 |
| 4 | `K15_counterbore.CATPart` | Counterbored Hole Ø10 × 15, head Ø18 × 5 | 2 | 447,942.26 |
| 5 | `K16_thread.CATPart` | Threaded Hole M10, pilot Ø8.376 × 15, thread 10 | 2 | 449,173.48 |
| 6 | `K18_two_holes.CATPart` | Two Holes Ø10, one blind 12 mm, one through | 3 | 447,094.03 |
| 7 | `K19_pocket_hole.CATPart` | Circular Pocket Ø30 × 10 and a Hole Ø10 through | 3 | 440,967.92 |
| 8 | `K20_positioned.CATPart` | The same with two position constraints on the Hole | 3 | 440,967.92 |

Parts 1 to 3 use a plate of 140 × 80 × 16 mm, parts 4 to 8 one of
180 × 100 × 25 mm. No part holds a fillet.

## Reading the result

```sh
python -m tools.features123 check FOLDER
```

A part passes when CATIA opens it, shows the predicted number of shapes,
measures the predicted volume before and after Update, reports every shape as
up to date and active, and saves. The tool names the first step that fails
for each part: open, tree, stored solid, update, shapes after update or save.
A subset of the parts may be run.

| Outcome | Meaning | Next |
|---|---|---|
| Stored solid passes, Update changes the volume | CATIA reads the Hole differently than the generator wrote the solid. | Compare the changed dimension in the saved copy with the generator. |
| Open fails for every Hole part, not for the rectangular pocket | The Hole feature itself is at fault, not a variant. | Build one native Hole with a macro and compare. |
| Only one variant fails | That variant's fields are at fault. | Compare it with the nearest passing variant. |
| A part passes | Its feature is accepted as stored and after Update. | Add an edit of its driving dimension as the next test. |

The report can also come from a stand-in. Even a readable CATPart might be a copy of a shipped input. Use the [offline folder review](RETURNED.md#feature-returns) to compare saved solids, centroids, position constraints and thread dimensions. A pass here leaves the driving edit and restart untested.
