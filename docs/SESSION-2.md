# Second native session: one macro, two runs

[Archive for the tester](https://github.com/MLYengineering/catre/raw/main/examples/session2/catre_session2.zip) · [Macro for CATIA](../examples/session2/K_session2.CATScript) · [Macro for cscript](../examples/session2/K_session2.vbs) · [Digests](../examples/session2/SHA256SUMS) · [Design and evidence](../formats/h145.md) · [First native run](NATIVE-RUN-1.md) · [What each outcome decides](SDK-PLAN.md#decide-from-the-next-session)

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

1. Download [`catre_session2.zip`](https://github.com/MLYengineering/catre/raw/main/examples/session2/catre_session2.zip)
   and unpack it into a new empty folder, for example `C:\catre-session2`.
   Its SHA-256 is `45b4b281bfaf8cea98d3cc3ce5a394205745596effe3792ad3186974126d9df8`.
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
size, and the copies it saved itself. In test 2b it also writes six copies
of parts that CATIA saved a moment before, each with at most 16 bytes
replaced. Expect about twenty minutes, up to 595 saved parts of about
60 kB and up to 137 STEP files.

## The four stages

| Stage | Cases | States, each measured | Opens a file from us |
|---|---|---|---|
| 1 [Harvest](HARVEST.md) | 28 parts built natively, one feature each | built, pending, updated, reopened, off. All saved | no |
| 2 Matched edits | 32 pairs of [H-144](../formats/h144.md) | On the original: opened, updated, pending, edited, reopened. On the part the editor made: opened, updated, reopened | yes |
| 2a Plates, [H-146](../formats/h146.md) | 8 plates with unusual values | opened, updated, pocket off, pocket on, reopened | yes |
| 2b Patch | 6 parts built natively | built, then a copy with 8 bytes replaced: opened, updated, touched, switched, reopened | CATIA's own save, changed by the macro |
| 2c Mixed | 31 parts | opened, updated, touched, switched, reopened | yes, specification ahead of the solid |
| 3 [Ablation](ABLATE.md) | 9 copies of one plate | opened, updated, pad alone, pocket on, radius 20, reopened. All saved | yes, inconsistent on purpose |
| 4 After the restart | the 118 final saves of stages 2 and 3 | opened and measured, not saved | CATIA's own saves |

The order goes from safe to risky. A session that ends in stage 3 has
delivered stages 1 and 2.

Each state records the shapes of the main body with their state flags, the
volume and the signed centroid. The first and the last state of a case also
record every parameter as CATIA lists it and every constraint of the sketches
of the body.

## Five tests that can fail

The stages above mostly test what we hold for likely. These five are chosen
so that either outcome changes what is built next.
[What each outcome leads to](../formats/h146.md#what-each-outcome-leads-to).

| Test | Question | How |
|---|---|---|
| 1 Mixed parts | Does CATIA build the edited solid when only the number in the specification changed? | 31 parts with the new value and the old solid. Three steps, each stronger: update, the dimension set to its own value, every feature off and on |
| 2 Patch | Does CATIA take a file of its own in which a length was replaced? | The macro builds a part, saves it, replaces eight bytes in a copy and opens the copy. One copy is made unchanged as the control |
| 3 Plates | Does the generator hold for values it was never tried with? | 8 plates, pocket off and on |
| 4 STEP | Are CATIA's edit and the editor's part the same solid, face by face? | A STEP file of every final state, if the installation can write one |
| 5 CATDUA | What does CATIA's own check say about a generated part? | By hand, see below |

`check` reports under `bold` which step first rebuilt each mixed and each
patched part, and four answers: `stored_solid_is_not_needed`,
`plain_update_is_enough`, `native_file_takes_a_blind_patch`,
`generator_is_a_function`. An answer stays open while an observation is
missing.

For mixed parts, [H-148](../formats/h148.md) separates the first observed
match (`first_seen`) from the earliest supported step (`rebuilt_by`).
If E27 has no centroid after Update and first matches after touch, the
reader keeps `first_seen=touch` and reports `rebuilt_by=not_measured`.
Check `attribution_gap` for the reason. `target_after_update` tells
whether the measured solid matched just after Update. It can be true
even when the solid matched on open. A positive group result requires
all 31 cases. Persistence also needs both completed case runs, the saves,
reopen and a continuous match through the fresh measurement.
Use the same shipped archive and report format.

### Optional: CATDUA, three minutes by hand

After `Done` and before zipping. Open one part at a time and run CATDUA V5
in mode **Check**, not Clean. We remember the way as File, Desk, right-click
the document, CATDUA V5. Use the way you know. Save each report into the
folder under a name that starts with `catdua`.

| Part | Why |
|---|---|
| `E27_original.CATPart` | the generated part with the most features |
| `M05_mixed.CATPart` | a part whose solid is behind its specification |
| `s2_h_hole_cbore__updated.CATPart` | built by CATIA in this session: what the check says about a native part |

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

It needs SciPy. It builds the 64 pair parts, the 31 mixed parts and the 8
plates from their generators, checks each against its recorded digest, and
adds the nine ablation parts, both macros and a short text. The archive
that goes to a tester is the [shipped one](../examples/session2/catre_session2.zip).
A rebuild has the same entries. Its own digest can differ with another zlib.

## What this session does not cover

Features beyond the 28 specimens. A second installation. A writer for parts
that CATIA created: test 2 changes one length in such a part by its bytes,
which is the evidence a writer would start from.
