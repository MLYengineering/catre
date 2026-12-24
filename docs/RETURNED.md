# Review a twin or acceptance return offline

Use a local checkout with Python 3.11 or later. Give the command one or both **unpacked run folders**. A folder with only a report, only parts, or both protocols also works.

```sh
python3 -m tools.returned work/twin work/acceptance
```

The command prints JSON in argument order. It reads only the two protocols' fixed names and the shipped candidate names directly in each folder. It never searches subdirectories, combines separate runs, executes macros, starts CATIA or writes parts. Use stationary local copies you are authorized to inspect. Symlinks, special files, reports over 64 KiB and parts over 16 MiB are refused. Keep the returns and output private. Paths, aliases, host names and raw error messages are omitted. Retain the originals locally for investigation.

## Reading the result

- **Reports** use the parsers and judges behind [twin96 check](TWIN.md) and [accept106 check](ACCEPT.md) separately. This preserves the first run even if a restart report is missing or malformed. Look first at `stage`, `last_mark` and `first_failed_step`. A mark records entry into a step. Only the tester can explain an interruption. Check the twin's missing states, unreadable fields, dimension scale and disagreements even if the report says complete.
- **Originals** identify candidates by SHA-256. A size match alone cannot distinguish K5.9 from K5.11. An empty list means no original under a shipped name. Check that there is exactly one matching original before attributing a result to K5.13.
- **Offline** lists returned saves. `unchanged_example` identifies a byte-for-byte copy of a shipped part. Other saves remain `unverified`. A container signature cannot establish who saved a file. The report's `passed` refers only to the recorded steps. A missing measurement remains null even on a passing report. Confirm the restart with the tester. The command always leaves `native_edit_verified` false.
- **Missing files** cover both protocols, including optional copies. `unsupported` means a reader could not establish a result. A false match records an observed difference. Exit zero means every folder contained at least one recognized name. Empty or invalid folders give exit 2.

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
