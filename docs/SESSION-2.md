# Second native session: one macro, two runs

[Macro for CATIA](../examples/session2/K_session2.CATScript) · [Macro for cscript](../examples/session2/K_session2.vbs) · [Digests](../examples/session2/SHA256SUMS) · [Design and evidence](../formats/h145.md) · [First native run](NATIVE-RUN-1.md) · [What each outcome decides](SDK-PLAN.md#decide-from-the-next-session)

**Nothing here has run in CATIA.** The macro has run only against a stand-in.
It carries the whole second package: the harvest, the matched edits, the
ablation and a check after a restart. One archive, one folder, one report.

## Conditions

Use a CATIA V5 installation that you are allowed to use for such a test. R21
is the target release. Work outside PLM, with no document open and nothing
unsaved. **Some parts are inconsistent on purpose. CATIA may warn, refuse or
crash on them.** Use a new folder with a neutral name: the saved parts contain
the folder path. Send no path, user name, licence data or other file.

## Steps

1. Unpack the archive into a new empty folder, for example `C:\catre-session2`.
2. Start CATIA. Close every document, also the empty product that CATIA opens
   at start.
3. Run `K_session2.CATScript` from that folder. Enter the folder when it asks.
4. When it says `First run done`: close CATIA, start it again, close every
   document, and run the macro again with the same folder.
5. When it says `Done`: zip the folder and send it.

**If CATIA crashes or hangs:** end it, start it again and run the macro again
with the same folder. It skips the part that crashed and goes on. Repeat
until it says `First run done` or `Done`.

**If the macro says a part could not be closed:** close it without saving and
run the macro again.

The macro writes only into the folder. It changes no setting, deletes nothing
and overwrites nothing. It opens the parts of the archive, by name and byte
size, and the copies it saved itself. Expect ten to fifteen minutes and up to
386 saved parts of about 60 kB.

## The four stages

| Stage | Cases | States, each measured | Opens a file from us |
|---|---|---|---|
| 1 [Harvest](HARVEST.md) | 28 parts built natively, one feature each | built, pending, updated, reopened, off. All saved | no |
| 2 Matched edits | 32 pairs of [H-144](../formats/h144.md) | On the original: opened, updated, pending, edited, reopened. On the part the editor made: opened, updated, reopened | yes |
| 3 [Ablation](ABLATE.md) | 9 copies of one plate | opened, updated, pad alone, pocket on, radius 20, reopened. All saved | yes, inconsistent on purpose |
| 4 After the restart | the 73 final saves of stages 2 and 3 | opened and measured, not saved | CATIA's own saves |

The order goes from safe to risky. A session that ends in stage 3 has
delivered stages 1 and 2.

Each state records the shapes of the main body with their state flags, the
volume and the signed centroid. The first and the last state of a case also
record every parameter as CATIA lists it and every constraint of the sketches
of the body.

## Matched edits

For each pair the archive holds two parts with their own identity: an
original, and the same part with one dimension changed by the
[offline editor](EDITOR.md).

| Step | Reading | If it disagrees |
|---|---|---|
| CATIA opens the original, sets the dimension and updates | volume and signed centroid against the prediction for the edited part | CATIA does not take this edit on a generated part. The report names the step and CATIA's error text. |
| Before that update | the solid is still that of the original | The edit did not stay pending. The pending save of this pair is no evidence. |
| CATIA opens the part the editor made, and updates | the same prediction, before and after | The editor wrote a part that CATIA reads differently. |
| Both final saves, compared by attribute | which attributes differ | That is what the editor does not set. |

A pass needs an observation that could have failed. 28 edits change the
volume. Three moves, E27, E28 and E32, show only in the signed centroid:
without a measured centroid they are reported as unverified. The thread
depth E14 changes no mass: it counts only by the dimension that the macro
reads back in every state.

The 32 dimensions: 25 through a member of the feature, such as the length of
a limit or the diameter, depth, head and thread values of a Hole. 4 through a
radius constraint of the feature sketch, 3 through a distance constraint. A
constraint is found by its type and its value. If no constraint of that type
has the value, any constraint with the value is taken and the report says
which type it had.

## Reading the return

```sh
python -m tools.session2 check FOLDER
python -m tools.session2 pairs FOLDER
```

`check` reads the report and the folder. It lists the specimens harvested in
all five states and those that stopped with CATIA's error text. For each pair
it says whether CATIA made the edit, whether CATIA took the edited part and
whether both held after the restart. A pair with no contradiction and a
missing observation is listed under `unverified` with what is missing, and
is in none of the lists of passes. For the ablation it gives the answers of
[H-129](../formats/h129.md). It counts a run as native only if every saved
part is a CATIA container.

`pairs` compares the two final saves of every pair with
[`tools.saved122`](../tools/saved122.py) and names the attributes that differ.

The [return review](RETURNED.md) of the single parts stays as it is and reads
the same saved files.

## Build the archive

```sh
python -m tools.session2 bundle work/catre_session2.zip
```

It needs SciPy. It builds the 64 pair parts from their generators, checks
each against its recorded digest, and adds the nine ablation parts, both
macros and a short text. The pair parts are not in the repository.

## What this session does not cover

Features beyond the 28 specimens. A second installation. Parts changed from
files that CATIA created: no writer for them exists, and stages 1 and 2
decide whether one is worth building.
