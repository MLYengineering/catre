# Second native session · CATIA V5R21 SP0 · 29 December 2026

[Summary of all verdicts](../state/native/2026-12-29-r21sp0-session2/summary.json) · [Macro report as returned](../state/native/2026-12-29-r21sp0-session2/session2_report.txt) · [CATIA messages](../state/native/2026-12-29-r21sp0-session2/catia_messages.txt) · [Pending marks](../state/native/2026-12-29-r21sp0-session2/pending_marks.json) · [Guide of the session](SESSION-2.md) · [First run](NATIVE-RUN-1.md)

**CATIA ran the [session macro](SESSION-2.md) to the end, in two runs with a
restart between them. 250 of 264 cases are complete, 7 stopped, 7 were
skipped as a consequence, and CATIA did not crash.** 31 of 32 offline edits
are confirmed on both sides. All 28 native features were built and saved in
five states. A marked pending edit is taken by a plain update. A stale solid
without that mark is never noticed.

It is the same installation as in the first run, so every result here still
stands on one installation.

## What ran

One tester, CATIA V5R21 SP0, student edition, update automatic, no PLM. The
package is the [shipped archive](../examples/session2/catre_session2.zip) at
`0c35e89`. The tester reports 3 h 14 min for the first run and 1 h 47 min for
the second, on a busy laptop and with about 30 minutes waiting at two message
windows. The guide had said 25 minutes. That estimate was wrong.

| Stage | Cases | Complete | Stopped |
|---|---:|---:|---:|
| 1 Native features, built by CATIA | 28 | 28 | 0 |
| 2 Original, edited by CATIA | 32 | 31 | 1 |
| 2 Part of the offline editor | 32 | 32 | 0 |
| 2a Plates with unusual values | 8 | 8 | 0 |
| 2b Files with replaced bytes | 6 | 0 | 6 |
| 2c Mixed parts | 31 | 31 | 0 |
| 3 Ablation | 9 | 9 | 0 |
| 4 After the restart | 118 | 111 | 7 skipped |

## The editor: 31 of 32 pairs

For each pair CATIA made the edit on the original, and CATIA opened the part
the [offline editor](EDITOR.md) had made. Volume, signed centroid and the
dimension read back agree with the [prediction](../formats/h144.md) in every
state, on both sides and after the restart, for 31 pairs.

| Layout | Dimensions confirmed |
|---|---|
| K5.13, K5.7 | pocket radius, pocket depth, pad height |
| K13, K14 | Hole diameter, Hole depth, pad height |
| K15 | Hole diameter and depth, head diameter and depth |
| K16 | Hole depth, thread depth by its reading |
| K18 | pad height, both Hole diameters, depth of the blind Hole |
| K19, K20 | pad height, pocket diameter and depth, Hole diameter, Hole position in X and in Y |
| K9, K11, K12 | pocket depth, radius of one of several circles, pocket position |

The three moves at equal volume agree in the signed centroid to nine digits.
Both distance constraints of K20 were found through `Hole.Sketch`, type 1,
one candidate each. The STEP files of both sides are the same solid by
faces, radii and extent for all 31.

**E29 fails.** K7, a block with a second Pad. CATIA opens it and reads 16 mm.
After the change to 22 mm `Update` fails. For every save of this layout,
original, edited or mixed, CATIA shows `ERR_OSM_DA01: Cannot save document
due to invalid OSM data` and writes the file all the same. The macro report
says `saved=done` for these files. The error is only in the tester's list of
messages. The reader cannot see a save that CATIA warns about.

## Native features: 28 of 28

Every specimen of the [harvest](HARVEST.md) completed in all five states:
Pad with second limit and symmetric, Pocket blind and through, sketch
radius, ten Hole variants, shaft, rectangular pattern, mirror, added and
removed body, fillet, chamfer, shell, constrained sketch and a formula. 23 of
these builds had never run anywhere. The volumes of the 21 predicted
specimens agree, with one exception below.

**What CATIA writes for a pending edit is the same for every feature.**
Between `built` and `pending` the solid is identical in 27 of 28 specimens
and differs in one byte in the last. In the 22 specimens whose specification
keeps its width, 12 to 24 bytes change. 9 to 18 of them are five single-byte
changes that recur everywhere: `00→04`, `08→0c`, `f4→e4`, `d4→c4`, `d8→c8`.
The other 3 to 6 bytes are the value and two bytes beside it.
[Counts per specimen](../state/native/2026-12-29-r21sp0-session2/pending_marks.json).

**Finding against our prediction.** `pattern_rect` measures 116,073.01 mm³
before and after its edit instead of 115,287.61 and 113,716.81. The tester
traced it: the first pattern direction runs along Y, two holes are cut in
half by the edge and the added ones miss the block. The specimen cannot show
its edit by volume. All Holes needed `Reverse` to cut into the block.

## Ablation: which stream CATIA trusts

All nine parts of [H-129](../formats/h129.md) completed and read the same
after the restart.

| Part | What it holds | What CATIA did |
|---|---|---|
| A1 | display of R18 over a part of R15 | measures R15. The display is a cache |
| A2 | dimension and circle R18, solid R15 | shows R15. Update: R15. Pocket off and on: **R15** |
| A3 | dimension and circle R15, solid R18 | shows R18. Pocket off and on: **R18** |
| A4, A5 | features switched off in the specification, solid still cut | reads them as inactive. Switched on, it builds block and pocket |
| A6 | dimension R18, circle and solid R15, **marked as pending** | opens with sketch and pocket not up to date. **A plain update gives R18**, circle and solid |
| A7 | the same without the mark | all up to date. Update: R15. Pocket off and on: R15 |
| A8 | no stored solid, both features off | no volume. Pad on: 179,200.00. Pocket on: 172,131.42 |

Every part then took the edit to R20 and kept it after save, reopen and
restart.

A2 and A3 show what a rebuilt pocket is made from: not the dimension and not
the circle of the specification, but the profile that is stored with the
solid. A6 shows the way around it: with the mark, CATIA solves the sketch
and rebuilds.

## The five tests of H-146

| Test | Verdict |
|---|---|
| 1 The stored solid is not needed | **Refuted as stated.** See below |
| 2 A native file takes a blind patch | **Not tested.** The copy routine of the macro was faulty |
| 3 The generator is a function | Holds for 8 of 8 plates, also after the restart |
| 4 STEP | 130 files. Both sides of all 31 pairs are one solid |
| 5 CATDUA | one finding of priority 3 in each generated part, none in the native one |

**Test 1.** All 31 mixed parts open with the old solid and the new value.
A plain update rebuilds none of them. Setting the dimension to its own value
rebuilds none. Switching every feature off and on rebuilds 25, and they keep
the new solid after reopen and restart: every limit of Pad and Pocket, every
Hole dimension, and both Hole positions E27 and E28. Five are never rebuilt:
E01, E20, E24, E31 and E32. All five change the profile of a Pocket sketch,
which agrees with A2. For E29, the broken layout above, the third step
failed, so by the rules of [H-148](../formats/h148.md) nothing is concluded
for it. Every step was measured in all 31 cases, so no credit depends on a
missing reading.

**Test 2.** The routine reads and writes the file as text through ADODB with
the charset `iso-8859-1`. On the tester's Windows that does not return the
bytes 80 to 9F unchanged: 2,045 to 3,436 bytes of each copy differ. The check
of the routine noticed it and stopped all six cases, the control included.
CATIA never opened a copy. This path had not run offline, where only the
fallback was available, and [the note](../formats/h146.md#limits) said so. The
tester found that `windows-1252` copies the same file faithfully. The
question is open. The six parts that CATIA built hold their unique lengths
as little-endian doubles: once or twice in the specification and again in
the solid, at the offsets in the report.

**Test 5.** `DOC_4`: the external links table has entries with an
overestimated usage count, for `Literals.feat` and `ObjectSpecsModeler.feat`.
CATDUA calls it fixable. The same single finding in `E27_original` and
`M05_mixed`. [Reports](../state/native/2026-12-29-r21sp0-session2).

## Is this a CATIA run?

Checked from the returned files, which stay local. All 112 inputs have their
recorded SHA-256. All 576 saved parts are `V5_CFV2` containers. The saved
parts carry the identifier of an installation that the generator never
writes. It is the identifier of the first run. The report has two sessions,
`first` and `second`, and no resumed case.

The tester also sent a validation of his own: volumes by hand, every STEP
file measured with OpenCASCADE, both sides of each pair, the restart and four
negative controls. He reports no disagreement. We read it and did not run it.

## Limits

One installation, the same as in the first run. Student edition. Whether the
tester's licence covers such a test was not confirmed to us, so the result
needs confirmation on an installation that is authorized for it. The saved
parts and the tester's validation are not published. The STEP comparison
uses no kernel and cannot see a pocket that moved inside the plate: for E32
the centroid decides. `saved122` refuses the Hole layouts, so the two final
saves were compared by attribute for six pairs only.

## What follows

1. **An offline edit can leave the geometry to CATIA.** Number plus mark, as
   A6. The harvest holds that mark for 28 feature kinds, and it is regular.
   Reproduce it for each kind and test it in the next session. Until then it
   is confirmed for one case, the pocket radius of K5.13.
2. **Without the mark the stored solid has to be right.** That is what the
   editor does today, and 31 of 32 pairs confirm it. Offline regeneration
   stays necessary for every edit that is not written as pending.
3. **A part can be constructed without its solid**, for a Pad and a Pocket,
   if the profiles are stored. Whether CATIA also builds without the stored
   profile is the next question on that line.
4. **K7 is not a valid layout.** Find what `ERR_OSM_DA01` objects to. The
   three saves of it that CATIA wrote under protest are the material.
5. **`DOC_4`** names two link counters that the generator sets too high.
6. **The patch test has to be repeated** with a faithful routine. The six
   native parts with unique lengths are here and can be changed offline.

## Work packages

| | Package | From |
|---|---|---|
| A | The pending mark for every harvested feature: locate the five flags and the two bytes beside the value, write them into generated and into native parts | `pending_marks.json`, the built and pending saves |
| B | K7 and `ERR_OSM_DA01` | the E29 saves, `profile98` |
| C | `DOC_4`: the two usage counts | CATDUA reports, native control |
| D | Reader: make a save that CATIA warned about visible. `saved122` for Hole layouts | this run |
| E | Macro: a faithful byte copy, the pattern specimen, an honest duration | this run |
| F | A second installation, authorized | the same archive |
