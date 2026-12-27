# First native run · CATIA V5R21 SP0 · 27 December 2026

[Reports as returned](../state/native/2026-12-27-r21sp0) · [Summary and digests](../state/native/2026-12-27-r21sp0/summary.json) · [Twin macro](TWIN.md) · [Ladder](LADDER.md) · [Acceptance macro](ACCEPT.md)

**CATIA V5R21 SP0 opened all seven generated parts, changed the radius of K5.13 from 15 to 18 mm, rebuilt the solid, saved it, and read the same part after a restart.** One paid tester ran the three macros unmodified on one installation. This is the first native result of the project. It is one installation and one design.

## What ran

| Step | Macro | Result |
|---|---|---|
| 1 | [Native twin](TWIN.md) | Complete. Nine parts saved. The report meets R1 to R11 of the [frozen predictions](../formats/h096.md#frozen-predictions) with no disagreement. |
| 2 | [Ladder](LADDER.md) | Complete in one session. 7 of 7 parts pass every step. No break in the climb, no failing control. |
| 3 | [Acceptance](ACCEPT.md) on K5.13 | Complete. 11 of 11 steps pass: open, tree, stored solid, update, driving radius, edit, update, save, reopen, update, save. |
| 4 | Acceptance after a restart | Complete. 3 of 3 steps pass: open, update, save. |

The tester reports no crash, no hang, no warning and no repair prompt. Update was set to automatic.

## Measurements

Volumes by CATIA's inertia measure, in mm³.

| Part | As opened | After Update | After R18 and Update | Predicted |
|---|---:|---:|---:|---|
| L1 plain block | 179,200.00 | 179,200.00 | | 179,200.00 |
| L2 through pocket | 167,890.27 | 167,890.27 | | 167,890.27 |
| L3 blind pocket | 172,131.42 | 172,131.42 | | 172,131.42 |
| K5.13, K5.12, K5.11, K5.9 | 172,131.42 | 172,131.42 | 169,021.24 | 172,131.42 and 169,021.24 |
| Native twin | 172,131.42 | | 169,021.24 | the same |

For K5.13 the changed dimension is the pocket radius, 15 to 18 mm. Fixed: pad height 16, pocket depth 10, roof 6, centre on the origin, one driving radius constraint of type 14. After the edit CATIA reports Ø36, depth 10, roof 6 and centre (0, 0), in the session, after reopening and after the restart. Every part reads as up to date when opened. The first failing observation: none.

The three controls pass every step as well. On this installation neither the sketch attributes of K5.13, nor the preview and defaults of K5.12, nor the mode order and identifier base of K5.11 are needed to open, update and edit. They remain the form of native files.

## Is this a CATIA run?

The reports alone would not show it. A stand-in produces the same lines. The saved parts do.

| Observation in the returned files | Reading |
|---|---|
| The checksum list of the tester matches all 35 files. The eight inputs match the published digests. | The parts were not altered before the run. |
| All 19 saved parts are native containers with the R21 SP0 release stamp. | |
| Every saved part carries identifiers with a host value that the generator never writes. The nine twin parts carry only that host. | The generator cannot have produced them. |
| The creation times inside those identifiers are 16:05:13, 16:06:07 to 16:06:21 and 16:07:11 to 16:07:16 UTC, each with its own session number. The tester's dialog log gives the same seconds. | Three sessions, as described. |
| A saved copy has 34 streams where the input has 31. CATIA kept 16 or 17 streams byte for byte, rewrote the others and added one container. | CATIA read our layout and extended it. |
| CATIA kept the stored solid of L1, L2 and L3 byte for byte. In the specification of L3 2,079 of 14,751 bytes differ at equal length, and [no attribute value](../formats/h122.md) does. | The solid and the specification were accepted as stored. |
| Read with [`tools.floors109`](../tools/floors109.py), the stored cut is R18 at Z 0 and Z 10 in all seven saves after the edit. | The geometry in the files follows the reports. |
| In `twin_pending` the dimension reads 18 and the stored cut is still R15. | R3 and R4, in the file. |

## Limits

- One installation, one tester, one release. Another release may differ.
- The tester started the macros through the automation interface with a helper script that entered the folder and confirmed the dialogs. The macros ran unmodified inside CATIA.
- The restart is shown by the restart report and by a save that differs from the one before. The fourth session created no identifier of its own.
- The edition of the installation is not recorded here.
- The saved parts hold identifiers of the tester's installation. They and the screenshots stay local until the tester agrees to publication.
- The design is one plate with one circular pocket. Nothing here covers a hole, a fillet, a pattern or a second body.

## What follows from the run

1. **Complete generation works for this design.** A part written from dimensions alone, with no template and no CATIA, is a part that CATIA V5R21 SP0 edits like its own. The route of changing a native part and leaving the rebuild to CATIA ([K24](K24-TEST.md)) is no longer the only way forward. It stays a tool for parts we cannot generate.
2. **The stored solid is right.** CATIA kept the solid stream byte for byte and measured the stored solid at the predicted volume before any update. The writers of box and cylinder geometry, of history and of display need no correction for this design.
3. **The last corrections were not necessary.** K5.9 passes like K5.13. Preview, defaults, sketch attributes, mode order and identifier base do not decide whether CATIA opens and edits the part. Mining the population for further deviations of this design has no native target left.
4. **A population rule is no requirement.** The native twin itself leaves 21 of 639 rules. The same holds for an offline check that all candidates pass: before the run every reader accepted K5.9 and K5.13 alike, and so did CATIA. The readers could not have told a failing candidate apart.
5. **CATIA rewrote the order, not the content.** 2,079 of 14,751 bytes of the L3 specification differ, and [H-122](../formats/h122.md) finds no attribute value among them: CATIA reorders attributes and the dictionary, as it does between two saves of its own part. It added one container for the camera.
6. **Native tests are cheap now.** The whole run took three minutes of CATIA time. A new feature should be written as a rung, shipped in a ladder and decided by CATIA, not argued offline. Generators for further features exist and have never been opened in CATIA.
7. **The readers are narrower than the writer.** Four readers fail on the native twin or on a save with R18. They were shaped on our own files and on the earlier corpus. The twin is the control they lacked.

## Work packages

The returned archive stays local. Its SHA-256 is in the [summary](../state/native/2026-12-27-r21sp0/summary.json). Unpack it to `work/return_r21sp0` with the folders `step1_twin`, `step2_ladder` and `step3-4_accept`.

| Package | Question | Needs | Proposed for |
|---|---|---|---|
| A | Does a second installation, if possible another release, give the same ladder and acceptance result? | A tester | Owner |
| B | Which bytes does CATIA rewrite when it saves a generated part, and which does it keep? **Done in [H-122](../formats/h122.md):** no attribute value without an edit. | Seven pairs of input and save | Fable, H-122 |
| C | Do F1 to F8 hold on the nine twin parts? Close the reader gaps below, including the pending state and the five identifiers of the native twin. | Nine twin parts | Codex, [H-124](../formats/h124.md): five of the eight file predictions hold, three were too strong |
| D | Which existing generators can become rungs of a second ladder? **Ready in [H-123](../formats/h123.md):** [eight parts](FEATURES.md) with a rectangular pocket and seven Hole cases are ready. They go out with the [second test package](../STATE.md#next-work), not alone. K8 and its derivatives stay out. | A tester | Fable, H-123 |
| E | Can K24 plan a Pad change on `twin_first`? [H-125](../formats/h125.md) gives a read-only plan for 16 to 20 mm. The writer still refuses this body. A native pending Pad save belongs in the second test package. | `twin_first` | Codex, H-125 |

## What the files open up

The nine twin parts are the first native files of this design. Four readers do not cover them yet. The judges and the review were rerun after the stricter checks of 25 to 27 December: the verdicts are unchanged.

| Reader | On the returned files |
|---|---|
| [`tools.sketch_links94`](../tools/sketch_links94.py) | Refuses the sketch of every save with R18: `geometry block`. It reads the R15 saves. |
| [`tools.profile107`](../tools/profile107.py), [`tools.exchange119`](../tools/exchange119.py) | Refuse the native twin: `operation body`. They read the saved copies of the generated parts. |
| [`tools.identity117`](../tools/identity117.py) | The five sketch identifiers do not agree for Pad and Pocket of the native twin. They agree in the saved copies of the generated parts. |
| [`tools.returned`](../tools/returned.py) | Gives no [K24](K24-TEST.md) plan for `twin_first`: unsupported. |
| [`tools.returned`](../tools/returned.py), link check | On `twin_pending` it reads dimension 18 and circle 15, as predicted, and reports that the length binding does not agree. On the other twin saves it agrees. |

The native twin leaves 21 of 639 [population rules](../formats/h098.md), the saved K5.13 leaves 18 of 638. The rules that both leave describe pockets on faces of other features, as [H-108](../formats/h108.md) concluded. They are no requirement.
