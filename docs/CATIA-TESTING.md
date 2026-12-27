# Test a CATPart in CATIA V5

[Shared test thread](https://github.com/MLYengineering/catre/issues/1) · [Report a result](https://github.com/MLYengineering/catre/issues/new?template=catia-test.yml) · [What the writer attempts](H044.md) · [Evidence levels](METHOD.md#evidence-ladder)

**One complete cycle is recorded on V5R21 SP0.** The [first run](NATIVE-RUN-1.md) includes K5.13 through edit, Update, save and a reported restart. To offer another authorized installation, [comment on #1](https://github.com/MLYengineering/catre/issues/1) with just the release and service pack. Please wait for the [combined package](ROADMAP.md#next-combined-test). The protocols below document the cases for comparison.

No Python installation is needed for the manual test. Keep the [CATIA-built control](TWIN.md), generated parts and optional [attended pycatia procedure](ORACLE.md) separate. The first run used CATScript. Do not rename the Python example's `assembly.bin` to `.CATPart`.

## Before opening a file

**You decide where you are allowed to run this.** We cannot check your license or your contract, and we do not ask you to prove either. A personal or student license, a university lab or a work seat can all be fine. A work seat is fine when its owner and its license terms permit a private format test. If you are unsure, ask first or skip the test. These notes give no legal clearance.

On any seat, start CATIA with no other document open and outside a PLM session. Work on a fresh copy in a folder that holds nothing else. Keep company, customer and third-party data out of the session. Record the CATIA release, service pack, update mode and case ID. Do not open K8, derivatives or malformed controls. Stop at the first warning, repair prompt, hang or unexpected behavior. Report the exact step. Do not repeatedly trigger a crash.

Do not upload employer or customer files, third-party designs, personal names, license identifiers, machine paths, internal URLs, screenshots of company applications or crash dumps. Redact identifiers in messages. You can describe what you observed without sharing CAD data.

## Edit your own part

The [K24 test](K24-TEST.md) changes a length in a part that you built in CATIA. It needs Python 3.11+ and no packages. Prefer it if you can run a script. Otherwise use the generated files below.

## Generated test files

[K5_9.CATPart](https://github.com/MLYengineering/catre/raw/bef673f1aebce18ab51c52af4d7ce0003c5cfec3/examples/native/K5_9.CATPart) · [K5_7.CATPart](https://github.com/MLYengineering/catre/raw/bef673f1aebce18ab51c52af4d7ce0003c5cfec3/examples/native/K5_7.CATPart) · [Checksums](../examples/native/SHA256SUMS)

**Start with [K5_13.CATPart](https://github.com/MLYengineering/catre/raw/main/examples/native/K5_13.CATPart).** No Python is needed. Verify its [digest](../examples/native/K5_13.sha256). [One macro run](ACCEPT.md) performs the whole test and writes the report. Use a new CATIA session and a new folder for each part. The separate controls include [K5_12.CATPart](https://github.com/MLYengineering/catre/raw/main/examples/native/K5_12.CATPart) and [K5_11.CATPart](https://github.com/MLYengineering/catre/raw/main/examples/native/K5_11.CATPart). Record each result separately. All three have the same shape and sketch as K5.9. K5.11 removes [two known deviations](../formats/h084.md) from native files, K5.12 adds [a preview and the Pad defaults](../formats/h099.md), and K5.13 adds [the graphic attributes of native sketch elements](../formats/h101.md). A different outcome identifies a change worth isolating. K5.9 remains the control. K5.7 is a rectangular-pocket case in the [feature series](FEATURES.md). Use the same hash when comparing behavior across releases. Record a native control separately.

![Bottom view of the pocket and axial section with dimensions in millimetres](k59.svg)

## Native control

[The twin macro](TWIN.md) builds this control, saves five further states and writes the measurements. To build it by hand, follow these steps.

1. Create a new part in CATIA. On XY, center a 140 × 80 mm rectangle on the origin. Pad it 16 mm along positive Z.
2. On XY draw a circle centered at the origin. Set a driving radius of 15 mm or diameter of 30 mm. Pocket it **from below into the plate**, extending from Z = 0 to Z = 10. There should be 6 mm left above it.
3. Update and save locally. Perform the [circle test](#circle-test). This checks the measurement procedure and your release's native behavior. It cannot validate catre's output.

[The twin macro](TWIN.md) saves the following three stages for you. For a separate optional comparison by hand, save three stages of a native control while keeping the same coordinates. Start with a free R15 circle. Add only a driving radius. Then attach its center to the origin. Record automatic constraints at each stage. If CATIA adds a relationship automatically, report the actual state. The [offline sketch comparison](../formats/h095.md) can distinguish identical coordinates from different bindings. Keep the files local. Do not add constraints to the generated test files.

## Circle test

[One macro run](ACCEPT.md) performs this test on a generated part and writes the report. The steps below are the same test by hand.

For a scheduled K5.13 acceptance run use a fresh `K5_13.CATPart`. Record any designated control separately. Record the initial appearance and tree **before** updating. Then update the whole part and measure. The base sketch in this trial may be under-constrained. Record the circle sketch separately.

1. Inspect `Pocket_Circle` and `Sketch_Circle` or the corresponding native names. Is the existing dimension driving, reference-only or missing? Is the center attached to the origin? If absent or read-only, report that outcome and stop. Do not add constraints.
2. Change **one** dimension, R15 → R18 or Ø30 → Ø36. Leave the depth at 10. Exit the sketch, update the entire part and measure again.
3. Save as a new name. Close CATIA, reopen the saved copy in a new session, update and repeat the measurements. Check that the editable feature still exists.
4. Optionally start from a fresh original copy. Keep Ø30 and change the depth to 12 mm, then 16 mm. The last case is a fixed-depth through cut at this plate thickness.

| Case | Diameter × depth (mm) | Opposite X margins | Opposite Y margins | Roof | Volume (mm³) |
|---|---|---|---|---:|---:|
| Original | 30 × 10 | 55 / 55 | 25 / 25 | 6 | 172,131.42 |
| Circle edit | 36 × 10 | 52 / 52 | 22 / 22 | 6 | 169,021.24 |
| Depth edit | 30 × 12 | 55 / 55 | 25 / 25 | 4 | 170,717.70 |
| Through | 30 × 16 | 55 / 55 | 25 / 25 | 0 | 167,890.27 |

Targets use `V = 140 × 80 × 16 − π × (diameter / 2)² × depth`. Volumes are rounded to two decimals. Report measured precision and units. The margins are from the circumference to the outer sides of the plate.

## Rectangle test

For `K5_7.CATPart` the starting pocket is 60 × 30 × 10 mm and the plate is 140 × 80 × 16 mm. Inspect both sketches. On separate fresh copies change only the named dimension. Update, save and reopen as above.

| Change | X margins (mm) | Y margins (mm) | Volume (mm³) |
|---|---|---|---:|
| Original | 40 / 40 | 25 / 25 | 161,200 |
| Sketch_Block width 140 → 160 | 50 / 50 | 25 / 25 | 186,800 |
| Sketch_Rect width 60 → 70 | 35 / 35 | 25 / 25 | 158,200 |

A separate depth-only trial of 10 → 12 mm in Pocket_Rect tests for the earlier self-intersection warning. Do not repair the sketch before reporting.

## Identify a generated control

Compare only the **unmodified original** against the hashes below. A different hash is a different case. For example, in PowerShell use `Get-FileHash .\K5_9.CATPart -Algorithm SHA256`.

| File | SHA-256 |
|---|---|
| K5_13.CATPart | `9ee7121087805d6fbd8c81f11de7fd34d9ca9e64b4249e3327cfc1ec8f0eed1e` |
| K5_12.CATPart | `217b7b7cc629688475295ac87f1a46e01816a05e66c28ced555b9212e25e479c` |
| K5_11.CATPart | `c7879c19b3714f29e3d506ed417c8cf3247f0e511eae425dbd73b94efa824ba5` |
| K5_9.CATPart | `f70f6445ece83f8a276eedbabcd95ba637c0aff8323cde16ff184d4f5a99fee9` |
| K5_7.CATPart | `fcafc8770fd790a73b27573d33f8fd99c122ead57bd653ba94a23379645fc5d4` |

## What to send back

For a partial test, paste this line into [issue #1](https://github.com/MLYengineering/catre/issues/1#issuecomment-new). Replace brackets with observations. Write “untested” where needed.

```text
[K5.13 or control ID] generated | hash [match?] | CATIA [release / SP / mode] | dimension [mode] | stopped at [step] | observed [redacted result]
```

For a complete test, [open a test report](https://github.com/MLYengineering/catre/issues/new?template=catia-test.yml) or paste the following into [the shared test thread](https://github.com/MLYengineering/catre/issues/1). An early failure with the exact operation is useful.

```text
Case and origin (native control / generated file / other reader)
Release, service pack, update mode
Original hash match (yes / no / native)
Open and first update
Sketch status and driving dimension
Only field changed, old and new values
Volume, depth, opposite margins before and after update
Save, close, reopen, update and remeasure
First unexpected observation or redacted message
```
