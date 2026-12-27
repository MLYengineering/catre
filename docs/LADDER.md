# Ladder test: where does a generated part first break?

This test runs seven generated parts in one macro run, from a plain block to
the full candidate. It shows the first layer that CATIA does not accept. On one
installation with R21 SP0 all seven passed. See the [first native run](NATIVE-RUN-1.md).
Please wait for the [combined package](ROADMAP.md#next-combined-test) before any new run.

[Archive with parts and macros](https://github.com/MLYengineering/catre/raw/main/examples/ladder/catre_ladder.zip) ·
[Digests](../examples/ladder/SHA256SUMS) · [Macro source](../examples/ladder/K5_ladder.CATScript) ·
[Design and evidence](../formats/h121.md)

## Conditions

Use a CATIA V5 installation that you are allowed to use for such a test. R21
is the target release. Start an empty session outside PLM, with no document
open. Use a new folder with a neutral name. **CATIA may crash on one of these
files.** Save other work first. Send no path, user name, licence data or other
file.

## Steps

1. Unpack the archive into a new empty folder, for example `C:\catre-ladder`.
2. Start CATIA with no document open.
3. Tools, Macro, Macros. Select the folder as macro library and run
   `K5_ladder.CATScript`. Enter the folder when it asks.
4. Wait for `Done.` The run takes about a minute.
5. Keep `ladder_report.txt` and saved files private. Report only redacted
   measurements, release, service pack, Update mode and the first unexpected step.

Stop at a warning, repair prompt, hang, crash or failed close. Preserve the last
recorded step. Leave the remaining cases untested until the cause is reviewed.
Follow the [safety precautions](CATIA-TESTING.md#before-opening-a-file).

## What the macro does

For each part: open, read the tree, measure the solid as stored, update,
measure again. Where the pocket has a driving radius it sets R15 to R18,
updates and measures. Then it saves a copy and closes it. A part that fails
does not end the run. Every step is written to the report before it starts.

The macro writes only into the folder. It changes no setting, deletes nothing
and overwrites nothing. It opens only files with the names and byte sizes of
the seven parts.

## The parts

Four parts climb. Each adds one layer to the part before it. Three controls
follow. They are K5.13 without its last corrections.

| Order | File | Adds | Passes when |
|---|---|---|---|
| 1 | `L1_block.CATPart` | The document itself with one sketch, one Pad and the box solid | Tree shows the Pad. Volume 179,200.00 mm³ before and after Update. |
| 2 | `L2_through.CATPart` | A second sketch with a free circle and a Pocket through the plate | Tree shows the Pocket. Volume 167,890.27 mm³. |
| 3 | `L3_blind.CATPart` | A Pocket of 10 mm with a floor | Volume 172,131.42 mm³. |
| 4 | `K5_13.CATPart` | A driving radius of 15 mm with the centre on the origin | As 3. After R18 and Update, volume 169,021.24 mm³. |
| 5 | `K5_12.CATPart` | Control without the line and point attributes of the sketch | As 4. |
| 6 | `K5_11.CATPart` | Control, also without preview and Pad and Pocket defaults | As 4. |
| 7 | `K5_9.CATPart` | Control, also with the older mode order and identifier base | As 4. |

## Reading the result

Use `python3 -m tools.returned FOLDER` to [compare each save with its own shipped rung](RETURNED.md#read-the-ladder-first).
On K5.13 and its three controls, [check that the radius still drives the sketch](RETURNED.md#check-the-driving-radius) after the edit.
The command keeps stopped copies and the three controls separate. For the full report verdict alone, run

```sh
python -m tools.ladder121 check FOLDER
```

It names the first rung of the climb that fails and the step: open, tree,
stored solid, first update, driving radius, edit, edit update or save. The
controls are reported apart. They test which differences matter on this installation. A subset of the parts may be run. The tool judges what is there.

| Outcome | Meaning | Next |
|---|---|---|
| L1 fails at open | Check the container and basic Pad first. | Compare L1 with the first save of the [twin macro](TWIN.md), stream by stream. |
| L1 passes, L2 fails | Inspect the added Pocket, sketch and cylinder. | Compare the Pocket records with a native through pocket. |
| L2 passes, L3 fails | Check the floor face and depth limit. | Compare the blind and the through form. |
| L3 passes, K5.13 fails | Check the radius constraint and origin attachment. | The [native sketch comparison](../formats/h095.md#what-to-compare-with-a-native-twin). |
| K5.13 passes | Run the [acceptance macro](ACCEPT.md) on it for save, reopen and restart. | Repeat on a second installation. |
| A control fails where K5.13 passes | The difference is a candidate explanation. | Isolate one change and repeat. |
| A control passes | That correction is not needed to reach this step. | Keep it. It matches native files. |

The stand-in can produce the same report. A container alone cannot confirm authorship. Read the [native evidence](NATIVE-RUN-1.md) alongside any report.
