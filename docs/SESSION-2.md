# Plan for the second native session: one macro, two runs

[Current work](../STATE.md#next-work) · [First native run](NATIVE-RUN-1.md) · [SDK plan](SDK-PLAN.md) · [Combined test](ROADMAP.md#next-combined-test)

**A plan. Nothing here has run in CATIA.** Native sessions are rare. The
second one has to carry the ablation, the harvest, the generated features and
the first native check of the offline editor. Today these are three macros
with three reports, and two of them stop before the acceptance criterion: no
save per state and no check after a restart. This note says how the macros
change before the session.

## What exists

| Macro | Cases | Per case | Missing for the session |
|---|---|---|---|
| [Ablation](ABLATE.md), H-129 | 9 parts | six states measured, one copy saved at the end | a copy per state, a check after a restart |
| [Harvest](HARVEST.md), H-130 | 28 specimens built natively | four states measured and saved | the state flags, a reopened save |
| [Feature parts](FEATURES.md), H-123 | 8 parts | open, Update, save | any edit |
| H-127 | 4 parts with one edit each | offline only | a macro |
| [Editor](EDITOR.md), H-128, and H-133 to H-142 | 28 named dimensions in 9 parts | offline only | a native check |

## The change

**One archive, one macro, one folder, two runs.** The tester unpacks, runs
the macro, restarts CATIA and runs it again. One report. One command reads
the returned folder.

### 1. The same observations for every case and state

| Observation | Why |
|---|---|
| Shapes of the main body with name, up to date and inactive | A pending state is one where a shape is not up to date and the volume is still the old one. No setting is read. |
| Every parameter as CATIA lists it, with name and value | Ground truth for the readers and for the names the editor uses. |
| Constraints of every sketch with type, mode and value | Tells a driving edit from a number that changed alone. |
| Volume and signed centroid | Volume alone misses a move at equal volume ([H-126](../formats/h126.md), [H-142](../formats/h142.md)). |
| A saved copy of every state, named by case and state | The files are the evidence. [H-143](../formats/h143.md) compares specification, solid and display in each. |

### 2. Four stages, the safest first

| Stage | Content | Opens a file from us |
|---|---|---|
| 1 Harvest | The 28 specimens. Five states: built, pending, updated, reopened, off. The reopened save is the clean reference: the first save after an edit carries a display warning that a reopened save does not ([H-133](../formats/h133.md)). | no |
| 2 Matched edits | For each named dimension of the editor: CATIA makes the edit on the original, and CATIA opens the part that the editor made offline. Both are measured, updated and saved. | yes |
| 3 Ablation | The nine parts of H-129, unchanged in content. | yes, inconsistent on purpose |
| 4 After a restart | The second run opens every final save of stages 2 and 3, measures and closes it. | native saves only |

A tester who stops after a crash in stage 3 has delivered stages 1 and 2.

### 3. Matched edits: the native check of the editor

The editor changes 28 named dimensions in nine generated parts, and H-127
adds four parts with one edit each. For each dimension the package holds the
original and the part the editor made. In the session:

| Step | Reading | If it disagrees |
|---|---|---|
| CATIA opens the original, sets the dimension, updates | volume, centroid, parameters | The generated part does not take this edit. The reader of H-121 names the step. |
| CATIA opens the edited part | the same, before and after Update | The editor wrote a part CATIA reads differently. |
| Both saves are compared offline by attribute with [`tools.saved122`](../tools/saved122.py) | which attributes differ | The difference is what the editor does not set. After R18 the first run showed `Sense` and `Activity` ([H-122](../formats/h122.md)). |

The dimension is reached through the feature, not through a name: the length
of a limit, the diameter, depth, head and thread values of a Hole, and a
sketch constraint found by its value. Which parameter name CATIA gives each
is read in the same step.

### 4. What the first run and the offline work taught

| Lesson | Change |
|---|---|
| CATIA starts with an empty product. The macro refused to run until it was closed. | The message says so. The macro still closes nothing that it did not open. |
| Acceptance means a check after a restart. Only K5.13 had one. | Stage 4, for every part. |
| A save right after an edit and a save after reopening differ in the display. | Both are saved in stage 1 and 2. |
| Specification, solid and display can disagree without any measurement showing it. | A copy per state in stage 3, so that the files show what CATIA wrote at each step. |
| A report alone proves nothing. | Unchanged: the saved parts are the evidence, and the reader counts a run as native only by them. |

### 5. One command for the return

`python -m tools.session2 check FOLDER` calls the readers that exist:
[`ablate129`](../tools/ablate129.py), [`harvest130`](../tools/harvest130.py),
[`features123`](../tools/features123.py), the [return review](RETURNED.md)
with the checks of H-126 and H-143, and `saved122` for each matched pair. It
ends with the table of [decisions](SDK-PLAN.md#decide-from-the-next-session):
which streams a writer has to write, whether a marked pending edit is taken,
and for each named dimension whether the edit of the editor equals CATIA's.

## Before the package goes out

- Every case is its own error scope and is skipped by the next run after a crash.
- Every member is documented in pycatia 0.11.1.
- The whole package runs against the stand-in in CI, in both of its modes.
- Every generated part has its population rules recorded.
- Every outcome of the decision table has its next step written down.

## Not in this session

Features beyond the 28 specimens. A second installation, unless one is
offered. Parts changed from CATIA-created files: no writer for them exists,
and the harvest and stage 2 decide whether one is worth building.

## Size

About 28 specimens with 5 saves, 32 dimensions with 4 saves, 9 parts with 6
saves and the second run. Roughly 320 parts of 60 kB, 20 MB unpacked. The
first run took three minutes of CATIA time for 28 parts. Expect ten to
fifteen minutes and one restart.
