# Harvest: native features built by a macro

**Part of the [second test package](../STATE.md#next-work). Please wait for the
complete package before you run it.**

One macro builds 28 small parts in your CATIA session, one feature each, and
saves every part four times: as built, with one dimension changed and not yet
updated, updated, and with the feature switched off. It opens no file from
us. The macro has run only against a stand-in that knows Pad and Pocket.

[Macro for CATIA](../examples/harvest/K_harvest.CATScript) · [Macro for cscript](../examples/harvest/K_harvest.vbs) ·
[Digests](../examples/harvest/SHA256SUMS) · [Design and evidence](../formats/h130.md)

## Why

The nine native parts of the [first run](NATIVE-RUN-1.md) answered more than
any study of foreign files, because we chose what they contain. The
difference between two states of one part shows which attribute carries the
dimension, how CATIA marks a pending edit and what a switched-off feature
leaves behind. With that, a writer can produce the feature and an editor can
change it in a native part.

## Conditions

Use a CATIA V5 installation that you are allowed to use for such a test.
Start an empty session outside PLM, with no document open. Use a new empty
folder with a neutral name: the saved parts contain the folder path. The
macro builds only. It opens no document of yours and none of ours.

## Steps

1. Create an empty folder, for example `C:\catre-harvest`.
2. Start CATIA with no document open.
3. Run `K_harvest.CATScript` and enter the folder.
4. Wait for `Done.` The macro first builds up to three scratch parts and
   closes them unsaved.
5. Send `harvest_report.txt`. Zip the folder and send it, if your licence
   terms allow it. The parts are the result of this step.

If CATIA crashes or hangs, end it, start it again and run the macro again
with the same folder. It skips the part that crashed. A part that CATIA
refuses to build is written to the report with CATIA's error text, and the
macro goes on. That is a result too.

## The parts

Volumes in mm³ where the solid can be predicted. The pending save should
still measure the first value.

| Specimen | Part | One change | As built | After the change |
|---|---|---|---:|---:|
| `pad_len` | A block of 100 x 60 x 20 mm | Pad length 20 to 25 | 120,000.00 | 150,000.00 |
| `pad_second` | The block with a second limit of 5 mm | Second limit 5 to 8 | 150,000.00 | 168,000.00 |
| `pad_sym` | The block with a mirrored extent | Pad length 20 to 25 | 240,000.00 | 300,000.00 |
| `twin_pad` | The plate of the first run, 140 x 80 x 16 mm with a pocket of R15 x 10 | Pad length 16 to 20, the sequence of H-125 | 172,131.42 | 216,931.42 |
| `pocket_depth` | The plate of the first run | Pocket depth 10 to 12 | 172,131.42 | 170,717.70 |
| `pocket_through` | The plate of the first run | Pocket limit from a dimension to up to last | 172,131.42 | 167,890.27 |
| `circle_radius` | The plate of the first run | Radius 15 to 18, as in the first run | 172,131.42 | 169,021.24 |
| `plate_big` | The same design with other numbers: 200 x 120 x 30 mm, R25 x 12 | Radius 25 to 30 | 696,438.06 | 686,070.80 |
| `hole_blind` | A blind Hole of 10 x 10 mm with a flat bottom | Diameter 10 to 12 | 119,214.60 | 118,869.03 |
| `hole_depth` | The same Hole | Depth 10 to 14 | 119,214.60 | 118,900.44 |
| `hole_v` | A Hole with a V bottom of 120 degrees | Diameter 10 to 12 |  |  |
| `hole_through` | A Hole up to the last face | Diameter 10 to 12 | 118,429.20 | 117,738.05 |
| `hole_cbore` | A counterbored Hole, head 18 x 5 mm | Head depth 5 to 7 | 118,334.96 | 117,983.10 |
| `hole_csink` | A countersunk Hole of 90 degrees | Head depth 3 to 4 |  |  |
| `hole_cdrill` | A counterdrilled Hole | Head depth 5 to 7 |  |  |
| `hole_taper` | A tapered Hole | Diameter 10 to 12 |  |  |
| `hole_thread` | A threaded Hole M10 with a pilot of 8.376 mm | Thread depth 8 to 9 | 119,448.99 | 119,448.99 |
| `hole_moved` | The blind Hole | Origin from 0, 0 to 20, 10 | 119,214.60 | 119,214.60 |
| `shaft` | A ring of 60 mm outer and 20 mm inner diameter, 20 mm high | Angle 360 to 270 | 50,265.48 | 37,699.11 |
| `pattern_rect` | The blind Hole in a rectangular pattern of 3 x 2 | Instances in the first direction 3 to 4 | 115,287.61 | 113,716.81 |
| `mirror` | A block of 50 x 60 x 20 mm beside the plane YZ, mirrored about it | Pad length 20 to 25 | 120,000.00 | 150,000.00 |
| `boolean_add` | The block and a second body of 40 x 40 x 30 mm, added | Length in the second body 30 to 35 | 136,000.00 | 144,000.00 |
| `boolean_remove` | The block and a second body of 40 x 40 x 10 mm, removed | Length in the second body 10 to 15 | 104,000.00 | 96,000.00 |
| `fillet` | The block with a fillet of 3 mm on the edges of its top face | Radius 3 to 4 |  |  |
| `chamfer` | The block with a chamfer of 2 mm x 45 degrees on the edges of its top face | Length 2 to 3 |  |  |
| `shell` | The block as a shell of 2 mm, open at its top face | Thickness 2 to 3 | 23,232.00 | 33,708.00 |
| `sketch_cst` | The block with a sketch that holds five kinds of constraint | The length of one side 100 to 110 |  |  |
| `formula` | The block with a length parameter that drives the Pad through a formula | The parameter 20 to 25 | 120,000.00 | 150,000.00 |

Up to 112 parts of about 60 kB each.

## Reading the result

```sh
python -m tools.harvest130 check FOLDER
```

It lists the specimens that completed, those that stopped with the stage and
CATIA's error text, the states saved, and every volume that differs from its
prediction. A volume that differs stops nothing. It says that CATIA built
something else than we assumed, for example a Hole in the other direction.
The comparison of the saved states is the work after the session:
[`tools.saved122`](../tools/saved122.py) names the attributes that differ
between two states of one part.
