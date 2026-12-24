# Review a ladder, twin or acceptance return offline

Use a local checkout with Python 3.11 or later. Give the command one or more **unpacked run folders**. A report alone or a save alone is useful. Keep different runs in separate folders.

```sh
python3 -m tools.returned work/ladder work/twin work/acceptance
```

The command prints JSON in argument order. It reads only fixed protocol names and shipped candidate names directly in each folder. It never searches subdirectories, combines separate runs, executes macros, starts CATIA or writes parts. Use stationary local copies you are authorized to inspect. It refuses symlinks and special files. The limits are 256 KiB for the ladder report, 64 KiB for other reports and 16 MiB per part. Keep the returns and output private. Paths, aliases, host names and raw error messages are omitted. Retain the originals locally for investigation.

## Reading the result

- **Reports** use the parsers and judges behind [ladder121 check](LADDER.md), [twin96 check](TWIN.md) and [accept106 check](ACCEPT.md) separately. This preserves the first run even if a restart report is missing or malformed. Look first at `stage`, `last_mark` and `first_failed_step`. A mark records entry into a step. Only the tester can explain an interruption. Check the twin's missing states, unreadable fields, dimension scale and disagreements even if the report says complete.
- **Originals** identify candidates by SHA-256. A size match alone cannot distinguish K5.9 from K5.11. An empty list means no original under a shipped name. For acceptance, check that there is exactly one matching original before attributing a result to K5.13.
- **Offline** lists returned saves. `unchanged_example` identifies a byte-for-byte copy of a shipped part. Other saves remain `unverified`. A container signature cannot establish who saved a file. The report's `passed` refers only to the recorded steps. A missing measurement remains null even on a passing report. Confirm the restart with the tester. The command always leaves `native_edit_verified` false.
- **Missing files** include optional copies. For a ladder, check the normal save for each started rung. Absence after an interruption is expected. `unsupported` means a reader could not establish a result. A false match records an observed difference. Exit zero means every folder contained at least one recognized name. Empty or invalid folders give exit 2.

## Read the ladder first

Run `python3 -m tools.returned work/ladder`. In `reports.ladder` read `first_break` for the climb and `controls` separately. A complete report may contain failed rungs. Check `rungs.KEY.run` for skipped inputs, especially after a resume. The session count describes the ladder log. It cannot confirm a fresh reopen.

For each `ladder_KEY.CATPart`, `offline` compares against the shipped rung after checking its digest. A returned original never becomes the reference. A `ladder_KEY_stopped.CATPart` can coexist with the normal save if closing failed. It keeps the observations and omits final edit targets because the interruption may precede Update. A true `left_open` means a document remained open and blocked that session.

| Key | What to check in a normal save |
|---|---|
| `l1` | One closed four-edge Pad profile and a 140 × 80 × 16 mm block. No Pocket required. |
| `l2` | Free R15 circle, entry at 0, exit at 16 mm, no floor. |
| `l3` | Same circle, entry at 0, floor at 10 mm, no exit. |
| `k513`, then controls `k512`, `k511`, `k59` | After Update, R18 in the driving dimension, circle and stored walls. The floor stays at 10 mm. Compare mode order with the original as K5.9 already differs from its body list. |

Check `dimension_matches` separately from `passed`. The report judge can accept an edited solid of Ø36 with a final dimension still at R15. The command normalizes a reported diameter to radius using the recorded scale and flags this discrepancy. Missing readings or an unknown scale give null. Check `links_vs_original` for the actual stored dimension and circle when readable.

On the first authorized return, identify the earliest failing step and compare its save, if any, with the preceding passing rung using the [outcome table](LADDER.md#reading-the-result). If K5.13 passes, the [acceptance run](ACCEPT.md) must still demonstrate the edit through a confirmed restart.

## Compare the first native save first

Start with `twin_first.CATPart`. Check the 140 × 80 × 16 mm plate, centred R15 circle, driving dimension, 10 mm blind cut from below and 6 mm roof. The sketch comparison pairs the four-line profile and the circle by shape. It reports ordered geometry and dependency changes against the shipped K5.13. The separate link comparison follows each operation to its profile. Keep incomplete coverage visible. Inspect the five sketch IDs, wire edge counts, two half walls, entry and floor planes, contours, supports and key counts before attributing a difference to a constraint.

The first distinct twin save also gets a read-only [K24](K24-TEST.md) Pad plan check. Require an authorized native R21 SP0 source, a 16 mm Pad and review of the affected dependencies before considering the 16 → 20 mm trial with its native control. A supported plan alone cannot establish that CATIA will rebuild the part. [H-114](../formats/h114.md) shows why the marker rule needs a check on each design.

| Returned state | Expected observation |
|---|---|
| First and unchanged resave | Dimension and circle R15 |
| Pending | Dimension R18, circle and stored cut still R15. Check the separate link readings if the strict sketch reader abstains. |
| Updated, edited, reopened and fresh | Dimension and circle R18. Check the reported Ø36, depth 10, roof 6 and centre (0, 0) in mm. |
| Free → radius → centre | Start without a radius constraint, add the dimension, then bind the centre to the origin. |
| Pocket or all features off | Skip the active solid checks. Check inactivity in the report. |

## Decisions before the first return

1. If the twin stops, preserve the first failing stage. Resolve that step before changing the writer. On a crash or warning stop and keep the last mark. Do not retry the crash.
2. If K5.13 fails to open, compare the earliest supported difference with the native twin. Only a specific, testable explanation warrants **one** corrected candidate. Keep K5.13 unchanged as its control.
3. If opening succeeds but editing or Update fails, distinguish a missing driving constraint, an unchanged circle and a stale solid. Compare the staged saves. If the result disappears after reopening, isolate the first save or restart that loses it.
4. If the edit, Update, save and confirmed fresh reopen preserve all measurements, repeat on a second independent installation. Until a native result arrives, defer further studies and generated variants.

## Reproduce the offline controls

```sh
python3 -S -m unittest tools.test_returned.FolderTests tools.test_returned.ReaderTests
python3 -m unittest tools.test_returned.GeneratedTests
```

The second command uses SciPy for a fresh synthetic R18 build. K5.9, K5.11, K5.12 and K5.13 all give two closed sketches, 4 and 2 wire edges, both sets of five IDs consistent, R15 on both half walls, planes at 0 and 10 mm and 17 of 17 field keys. The ID, edge order and wall swap counts are in-memory controls. These readings cannot rank the four candidates. The separate [population comparison](../formats/h108.md) leaves 18 of 636 checks on K5.13, covering 15 conditional surface references and three optional dimension label offsets. No native session contributed to these controls.

### Ladder controls

Before this change a synthetic ladder report interrupted at L2 open produced `empty`. It now identifies L2 open even if a later control fails. We predicted that the end of the cut would distinguish L2 from L3 where the circle could not. Swapping the two saves preserved both R15 sketch matches and failed both end-plane comparisons. All four unchanged K5 copies failed the R18 target as expected.

An independent [cadmpeg PR 4741](https://github.com/cadmpeg/cadmpeg/pull/4741) build at [bfe83de](https://github.com/cadmpeg/cadmpeg/commit/bfe83de7c64fada8f311eb4a85fd55cce7e17275) read all seven shipped inputs with `check --json` and `dump`. The Pad selected sketch 15 in 7/7, the Pocket sketch 53 in 6/6. The depth parameters and inner vertex heights agreed at 16 mm for L2 and 10 mm for L3. Only the four K5 parts had a radial relation. The reader reports assumed contours and unresolved history records.

On K5.11 and K5.13, changing only the Pad member ID to 70000 or redirecting its serial to 53 in memory made cadmpeg keep Profile 33, withhold the Pad pick and report both IDs. Pocket still selected 53. Inspect `decode_report.losses` even when `check` says `ok`. Changing member and roster together escaped its two-copy check on both files. The five-copy check caught both conflicts and accepted a consistent rename. These comparisons concern saved data only.
