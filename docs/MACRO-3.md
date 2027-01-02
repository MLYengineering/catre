# Third native session: one macro, two runs

**DRAFT. Nothing is released and nobody is asked to run this. The owner decides
whether and when it goes to a tester. Nothing here has run in CATIA.**

[Order and stop rules](SESSION-3.md) · [Parts and targets](../tools/session225.py) · [Macro](../tools/macro225.py) · [Second session](SESSION-2.md)

33 small parts, one folder, one report. All but the first are written by our
own tools and were never opened in CATIA.

## Conditions

Use a CATIA V5 installation that you are allowed to use for such a test. R21
is the target release. Work outside PLM, with no document open and nothing
unsaved. **CATIA may warn, refuse or crash on these parts. That is the test.**
Use a new folder with a neutral name: the saved parts contain the folder path.
Send no user name, licence data or other file.

## Steps

1. Unpack the archive into a new empty folder, for example `C:\catre-session3`.
2. Start CATIA. Close every document, also the empty product that CATIA opens
   at start.
3. Run `K_session3.CATScript` from that folder (Tools, Macro, Macros). Enter
   the folder when it asks.
4. **If CATIA shows a message:** write its text into a file `messages.txt` in
   the folder, with the last line of `session3_report.txt`. Then confirm the
   message. The macro cannot see these windows, and it waits at each. A
   screenshot helps too, if its name starts with `screen`.
5. When it says `First run done`: close CATIA, start it again, close every
   document, and run the macro again with the same folder.
6. When it says `Done` or `Stopped`: zip the folder and send it. Say also if
   there was no message at all.

**If CATIA crashes or hangs:** end it, start it again and run the macro again
with the same folder. It skips the part that crashed and goes on.

**If the macro says a part could not be closed:** close it without saving and
run the macro again.

Plan two hours, and about 15 minutes of them at the keyboard. On a fast machine
it can be over in 20 minutes. In the [second session](NATIVE-RUN-2.md) opening,
reading and closing one saved part took about a minute, and the guide had
promised far less than it took. The report now times each step.

The macro writes only into the folder. It changes no setting, deletes nothing
and overwrites nothing. The report holds the names of features and parameters,
numbers, and CATIA's error texts. The folder and anything that looks like a
path are cut from them.

## What it does with a part

1. Opens it alone. **Measures volume and signed centroid of the main body
   before any Update**, then lists windows, bodies, features with their state,
   parameters, relations and the constraints of the sketches.
2. For B3 and R4 switches the feature on.
3. Updates, catches an error, measures.
4. Where the list has an edit: finds the dimension, checks that it holds the
   number of the design, sets it, updates, measures.
5. Saves under a new name, also if a step before failed. Closes, opens the
   copy, measures.
6. In the second run: opens the copy, measures, closes.

A dimension that is not found is reported as that. The part has not failed
then, and it goes on without the edit.

## When it stops or leaves parts out

| If | Then |
|---|---|
| A0 does not do all it should, edit and reopening included | Everything else is left out. The macro says `Stopped` |
| A1 fails | R1, R2, I1 and I2 are left out. It goes on with B1 |
| A2 alone fails | R2 and I2 are left out. R1 and I1 hold no such wall |
| B1, B2 and B3 all fail | R4, R3 and all of C, D, F, H, M and P are left out |
| F1 fails | F2 is left out |

A part fails if a step gives an error, if it crashes, or if volume or centroid
miss the target by more than 0.1 mm³ or 0.001 mm. B3 counts as failed too if it
cannot be switched on. The rules hold over a restart after a crash.

## Calls that are new in CATIA

The rest was used in the first two sessions. These were not. None is checked
against an installation. What is tried next is in the third column.

| Call | For | If it fails |
|---|---|---|
| `Parameters.Item("Width")` | the user parameter of F1, F3 | search of all parameters by name |
| the parameter that ends in `\Wall\ThickThin1` | thin wall of D1. We know no member of a Pad for it | a single parameter of the Wall with the value 2 |
| `Part.FindObjectByName("Top").Offset` | plane of D5 | the same search |
| `FirstDirectionRepartition.Spacing` | step of D7 | the same search |
| the parameter that ends in `\Activity`, set to True | B3, R4, D6 | `Part.Activate`, which worked in the second session |
| `Relations.Item`, `Windows.Count`, `Document.Saved` | lists only | `unreadable` in the report |

`FirstDirectionRepartition.InstancesCount` (D3), the fillet `Radius` (C2) and a
formula were used in the harvest of the second session, on parts that CATIA had
built itself. The number of a sketch constraint (D2) was set there too. D2 has
two distances of 30 mm. The macro takes the second, as our file has them. If
CATIA lists them in another order, the other one changes, and volume and
centroid come out the same.

## Reading the return

```sh
python3 -m tools.macro225 check FOLDER          # words
python3 -m tools.macro225 check FOLDER --json   # all of it
```

For each part: opened or not, then volume and centroid as opened, after Update,
after the edit, after saving and opening again, and after the restart, each
against its target. Where a known wrong number turns up, its sentence from the
list stands beside it. The first deviation is named, and the features in which
CATIA left `__UpdateError` in the save.

Three limits. A save without an error is no clean save: in the second session
CATIA showed `ERR_OSM_DA01` and the macro had written `done`. So the report asks
for the notes of the tester and points at steps that took far longer than usual.
The centroids of D1 to D7 have no target. And a run counts as native only if
every save is a CATIA container that differs from its input.

## Build the archive

```sh
python3 -m tools.macro225 bundle FOLDER         # outside the repository, needs SciPy
python3 -m tools.macro225 plan                  # what it does with each part
python3 -m unittest tools.test_macro225
```

Parts, order, targets and edits come from `tools/session225.py` at that moment.
The macro holds the byte size of each part and opens no other file under its
name. Two builds differ in identifiers, so keep the archive that was sent. Part
list, parts and macro in it belong together.

The engine tests need cscript or Wine and count as skipped without. A run
against the stand-in is no CATIA run.
