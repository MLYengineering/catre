# Build the native twin of K5.9 with one macro

[Macro for CATIA](../examples/twin/K5_9_twin.CATScript) · [Macro for cscript](../examples/twin/K5_9_twin.vbs) · [Digests](../examples/twin/SHA256SUMS) · [What we predict](../formats/h096.md#frozen-predictions) · [Report a result](https://github.com/MLYengineering/catre/issues/1)

**The macro has not run in CATIA yet.** It was executed only against a stand-in for the CATIA object model. Your run is the first real one. A stop at the first step is a useful result.

The macro builds, inside your own CATIA V5, the plate that our generated files K5.9 and K5.11 describe. It opens no file from us. CATIA then saves nine small parts and the macro writes a text report. The saved parts show how CATIA itself stores this design, a pending edit, an inactive feature and each of the two bindings on the circle. We compare our generated files against them.

![Bottom view of the pocket and axial section with dimensions in millimetres](k59.svg)

## Before you run it

You decide where you are allowed to run this. See the [conditions](CATIA-TESTING.md#before-opening-a-file). Read the macro first. It is plain text, 452 lines, and the part is built in the 49 lines of `BuildPlate`.

* Start CATIA V5 with **no document open**, outside a PLM session.
* Create a **new empty folder with a neutral name**, for example `C:\catre-twin`. CATIA stores the save path inside a part.
* The macro changes no setting, deletes nothing, overwrites nothing and opens no document of yours. It refuses to start if a document is open or the folder is not empty.

## Run it inside CATIA

1. Download [K5_9_twin.CATScript](https://github.com/MLYengineering/catre/raw/main/examples/twin/K5_9_twin.CATScript). Compare its SHA-256 with the [published digest](../examples/twin/SHA256SUMS), for example with `Get-FileHash .\K5_9_twin.CATScript -Algorithm SHA256` in PowerShell.
2. In CATIA choose **Tools → Macro → Macros**, add the folder that holds the script as a macro library of type Directories, select `K5_9_twin.CATScript` and choose **Run**.
3. Enter the path of your empty folder when asked.
4. Watch the run. It takes well under a minute. If CATIA asks whether to save an untitled part, answer **No**. If anything else appears, stop and note the text.

To run it from a command prompt instead, keep the same empty CATIA session open and use the second file.

```bat
cscript //nologo K5_9_twin.vbs C:\catre-twin
```

## What happens

The macro first finds out, on up to three scratch parts that it closes unsaved, which orientation makes the pocket cut upwards into the plate. The saved twin is then built once, with no correction afterwards.

| File | How it is made | What it shows |
|---|---|---|
| `twin_first.CATPart` | Plate 140 × 80 × 16 mm, centred pocket R15, 10 mm deep from below. Updated, first save. | The native twin of K5.9 and K5.11 |
| `twin_resave.CATPart` | Reopen the first save. Save under a new name without any change. | What a save alone changes |
| `twin_pending.CATPart` | Reopen. Set the radius to 18. Save **without Update**. | A specification that is ahead of its solid |
| `twin_updated.CATPart` | Reopen. Set the radius to 18. Update. Save. | The same edit after Update |
| `twin_pocket_off.CATPart` | Reopen. Deactivate the pocket. Update. Save. | A feature without a result |
| `twin_all_off.CATPart` | Reopen. Deactivate pocket and pad. Update. Save. | A part without any solid |
| `twin_stage_free.CATPart` | Build the plate again, with a free circle and no constraint. Save. | The circle as the scripted native fixtures have it |
| `twin_stage_radius.CATPart` | Add only a driving radius. Update. Save. | What the radius binding adds |
| `twin_stage_centre.CATPart` | Set only the centre to the sketch origin. Update. Save. | What the centre link adds |
| `twin_report.txt` | Written as the run proceeds. | Release, measurements and update flags of each state |

Every trial starts from the first save. The pending save is also reopened once and measured, to see whether opening it triggers an update. The plate is drawn as four bare lines, as in the [scripted native fixtures](../formats/h093.md). We expect CATIA to add two endpoints per line and one coincidence per join, which is what K5.9 holds. The plate sketch carries no dimensions. Only the circle has a driving radius.

## If it stops

The macro stops at the first failure and says where. Close any open part **without saving** and do not run it again. The report then ends with `result=stopped`, a stage and a short reason code. Please send it as it is. A reading that fails is written as `unreadable` and does not stop the run.

## What to send back

**The text of `twin_report.txt` is enough.** Paste it into the [shared test thread](https://github.com/MLYengineering/catre/issues/1) and add your release, service pack and whether Update is set to automatic or manual. The report holds numbers and flags only. It names no path, user or machine.

The nine parts are the more valuable result, because they let us compare bytes. Sharing them is your choice. The design is ours and synthetic, but the files come from your installation. They contain the folder path, and they may contain other details of your installation that we have not mapped. Use a neutral folder, check your license terms and tell us the edition. A student edition marks its files. Our readers decode **R21** saves in full. Parts from other releases are still useful for the report and for a first look at the container.

## For maintainers

```sh
python -m tools.twin96 check path/to/returned/folder
python -m unittest tools.test_twin96
```

The first command compares the report with the [frozen predictions](../formats/h096.md#frozen-predictions), hashes the returned parts and compares the sketches of the first save and of the three stages with K5.9 and K5.11, using the readers of [H-045](ORACLE.md#compare-a-local-native-control-without-sharing-it) and [H-095](../formats/h095.md). Its output names no folder. A disagreement with a prediction is a finding, never a reason to discard a run. Seven of its tests are skipped without cscript or Wine. See [H-096](../formats/h096.md) for what these checks cover and what they cannot.
