# Ablation: which streams does CATIA trust?

**Part of the [second test package](../STATE.md#next-work). Please wait for the
complete package before you run it.**

Six copies of the plate of the [first native run](NATIVE-RUN-1.md). One is
unchanged. In five the specification, the solid and the display disagree on
purpose. One macro opens each, measures, updates, switches the pocket off and
on again, and measures after each step. The macro has run only against a
stand-in.

[Archive with parts and macros](https://github.com/MLYengineering/catre/raw/main/examples/ablate/catre_ablate.zip) ·
[Digests](../examples/ablate/SHA256SUMS) · [Macro source](../examples/ablate/K_ablate.CATScript) ·
[Design and evidence](../formats/h129.md)

## Conditions

As for the [ladder](LADDER.md#conditions). **Five of these parts are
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

Each is 63,418 bytes. The radius is that of the pocket.

| File | Specification | Solid | Display | Switched off | Question |
|---|---:|---:|---:|---|---|
| `K5_13.CATPart` | 15 | 15 | 15 | | Control, as in the first run |
| `A1_display.CATPart` | 15 | 15 | 18 | | Is the display a cache? |
| `A2_solid_behind.CATPart` | 18 | 15 | 15 | | Does CATIA notice a stale solid, and does a rebuild follow the specification? |
| `A3_solid_ahead.CATPart` | 15 | 18 | 18 | | The reverse |
| `A4_pocket_off.CATPart` | 15 | 15 | 15 | Pocket | Is the activity read from the specification? |
| `A5_all_off.CATPart` | 15 | 15 | 15 | Pad, Pocket | Can CATIA build the whole body from the specification? |

Nothing in A2 and A3 is marked as stale. A4 and A5 still store the solid of
the active part.

## Reading the result

```sh
python -m tools.ablate129 check FOLDER
```

The tool gives no pass or fail. It reports what CATIA showed in each state,
as the pocket radius that the measured volume corresponds to, and answers six
questions with yes, no or no answer.

| Question | Yes means | No means |
|---|---|---|
| Display is a cache | A wrong display changes no measurement. A writer may leave it out or write any. | The display has to match. |
| Stored solid is trusted on open | CATIA measures what the file stores, without checking the specification. | CATIA recomputes on open. |
| Plain Update notices a stale solid | Update compares or always rebuilds. | Update trusts the up-to-date marks. A writer has to set them. |
| Rebuild follows the specification | After off and on, the solid has the radius of the specification. **The solid is a cache.** | The stored solid survives. A writer has to write it. |
| Activity is read from the specification | One attribute switches a feature off. | Another stream decides. |
| Body is built from the specification | With both features switched off and on again CATIA builds pad and pocket itself. | A stored solid is needed. |

If the fourth and the sixth answer are yes, the next writer produces a
specification with its features switched off, and CATIA builds the solid.
The answers hold only if the control behaves as in the first run.
