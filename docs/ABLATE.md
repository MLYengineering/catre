# Ablation: which streams does CATIA trust?

**Part of the [second test package](../STATE.md#next-work). Please wait for the
complete package before you run it.**

Nine copies of the plate of the [first native run](NATIVE-RUN-1.md). One is
unchanged. In seven the specification, the solid and the display disagree on
purpose, and one stores no solid at all. One macro opens each, measures,
updates, switches the pocket off and on again, sets a new radius, saves,
reopens, and measures after each step. The macro has run only against a
stand-in.

[Archive with parts and macros](https://github.com/MLYengineering/catre/raw/main/examples/ablate/catre_ablate.zip) ·
[Digests](../examples/ablate/SHA256SUMS) · [Macro source](../examples/ablate/K_ablate.CATScript) ·
[Design and evidence](../formats/h129.md)

## Conditions

As for the [ladder](LADDER.md#conditions). **Eight of these parts are
inconsistent on purpose. CATIA may warn, refuse or crash.** That is the test.
Save other work first.

## Steps

1. Unpack the archive into a new empty folder, for example `C:\catre-ablate`.
2. Start CATIA with no document open.
3. Run `K_ablate.CATScript` from that folder. Enter the folder when it asks.
4. Wait for `Done.`
5. Send `ablate_report.txt`, the exact text of any warning and the part it
   belongs to. If you can, also send the `ablate_*.CATPart` files.

If CATIA crashes or hangs, end it, start it again and run the macro again
with the same folder. It skips the part that crashed.

## The parts

Each is 63,418 bytes, A8 is 55,330. The radius is that of the pocket.

| File | Specification | Solid | Display | Switched off | Question |
|---|---:|---:|---:|---|---|
| `K5_13.CATPart` | 15 | 15 | 15 | | Control, as in the first run |
| `A1_display.CATPart` | 15 | 15 | 18 | | Is the display a cache? |
| `A2_solid_behind.CATPart` | 18 | 15 | 15 | | Does CATIA notice a stale solid, and does a rebuild follow the specification? |
| `A3_solid_ahead.CATPart` | 15 | 18 | 18 | | The reverse |
| `A4_pocket_off.CATPart` | 15 | 15 | 15 | Pocket | Is the activity read from the specification? |
| `A5_all_off.CATPart` | 15 | 15 | 15 | Pad, Pocket | Can CATIA build the whole body from the specification? |
| `A6_pending.CATPart` | dimension 18, circle 15 | 15 | 15 | | A pending edit, marked as the native twin marks it ([H-131](../formats/h131.md)). Does a plain Update take it? |
| `A7_number_only.CATPart` | dimension 18, circle 15 | 15 | 15 | | The number alone, with no mark. Is the mark needed? |
| `A8_no_solid.CATPart` | 15 | none | none | Pad, Pocket | No stored solid at all ([H-132](../formats/h132.md)). Can CATIA build the body from the specification alone? |

Nothing in A2 and A3 is marked as stale. A2 stores the circle of R18 as well.
A6 and A7 change the driving dimension and keep the circle of R15. A4 and A5
still store the solid of the active part.

## Reading the result

```sh
python -m tools.ablate129 check FOLDER
```

The tool gives no pass or fail. It reports what CATIA showed in each state,
as the pocket radius that the measured volume corresponds to, and answers
eleven questions with yes, no or no answer. The states are: as opened, after
Update, with the pad on and the pocket off, with the pocket on, after the
radius is set to 20 mm, and after saving and reopening.

| Question | Yes means | No means |
|---|---|---|
| Display is a cache | A wrong display changes no measurement. A writer may leave it out or write any. | The display has to match. |
| Stored solid is trusted on open | CATIA measures what the file stores, without checking the specification. | CATIA recomputes on open. |
| Plain Update notices a stale solid | Update compares or always rebuilds. | Update trusts the up-to-date marks. A writer has to set them. |
| Rebuild follows the specification | After off and on, the solid has the radius of the specification. **The solid is a cache.** | The stored solid survives. A writer has to write it. |
| Activity is read from the specification | One attribute switches a feature off. | Another stream decides. |
| Body is built from the specification | With both features switched off and on again CATIA builds pad and pocket itself. | A stored solid is needed. |
| Marked pending edit is taken by Update | A dimension changed offline, with the marks of H-131, is rebuilt by a plain Update. **A native part can be edited offline.** | The marks are wrong or not enough. |
| Number alone is taken by Update | The marks are not needed. | The marks matter. Compare with the row above. |
| Body is built without a stored solid | From A8 CATIA builds the pad, then the pocket. **A writer needs no solid, history or display.** | A stored solid is needed, or its absence has to be written differently. |
| The part without a stored solid takes an edit | After that it is a normal part: R20, saved and reopened. | It opens and stays unusable. |
| Every completed part takes an edit | No ablation leaves damage behind. | Name the part and the state. |

If the rebuild follows the specification and the body is built without a
stored solid, the next writer produces a specification with its features
switched off, and CATIA builds the solid.
The answers hold only if the control behaves as in the first run.
