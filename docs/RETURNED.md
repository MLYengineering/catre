# Review a feature, ladder, twin or acceptance return offline

Use a local checkout with Python 3.11 or later. Give the command one or more **unpacked run folders**. A report alone or a save alone is useful. Keep different runs in separate folders.

```sh
python3 -m tools.returned work/ladder work/twin work/acceptance
```

The command prints JSON in argument order. It reads only fixed protocol names and shipped candidate names directly in each folder. It never searches subdirectories, combines separate runs, executes macros, starts CATIA or writes parts. Use stationary local copies you are authorized to inspect. It refuses symlinks and special files. The limits are 256 KiB for the feature and ladder reports, 64 KiB for other reports and 16 MiB per part. Keep the returns and output private. Paths, aliases, host names and raw error messages are omitted. Retain the originals locally for investigation.

## Reading the result

- **Reports** use the parsers and judges behind [ladder121 check](LADDER.md), [twin96 check](TWIN.md) and [accept106 check](ACCEPT.md) separately. This preserves the first run even if a restart report is missing or malformed. Look first at `stage`, `last_mark` and `first_failed_step`. A mark records entry into a step. Only the tester can explain an interruption. Check the twin's missing states, unreadable fields, dimension scale and disagreements even if the report says complete.
- **Originals** identify candidates by SHA-256. A size match alone cannot distinguish K5.9 from K5.11. An empty list means no original under a shipped name. For acceptance, check that there is exactly one matching original before attributing a result to K5.13.
- **Offline** lists returned saves. `unchanged_example` identifies a byte-for-byte copy of a shipped part. Other saves remain `unverified`. A container signature cannot establish who saved a file. The report's `passed` refers only to the recorded steps. A missing measurement remains null even on a passing report. Confirm the restart with the tester. The command always leaves `native_edit_verified` false.
- **Missing files** include optional copies. For a ladder, check the normal save for each started rung. Absence after an interruption is expected. `unsupported` means a reader could not establish a result. A false match records an observed difference. Exit zero means every folder contained at least one recognized name. Empty or invalid folders give exit 2.

## Feature returns

Run `python3 -m tools.returned work/features` on an unpacked [H-123](FEATURES.md) folder. This is the offline review for the [next combined session](../STATE.md#next-work). No additional test session is requested.

* In `reports.features.rungs`, `h123_passed` preserves the shape, volume and step verdict. Check `size_matches`, `last_mark` and both `center.disagree` lists separately. An empty list means all three signed coordinates agree within 0.01 mm. A null center means missing or unreadable evidence. A move can pass the volume test.
* In `offline`, compare each normal save with its own shipped reference. Look for an unchanged example, another input under the expected name, or an unexpected feature chain. `geometry.cuts` gives X, Y, radius and the two Z limits in mm for each stored cylinder. The rectangular case checks its cutter box instead. `position` reads signed sketch points and axis distances. `thread` reads the metric table and dimension values. Null means the relevant reader abstained. Stopped copies have no passing target.
* The standalone feature checker reports `all_saves_readable` for the expected container layout. Its old `saved_by_catia` flag now returns null for readable containers and false when the set is missing or unreadable. A copied input and a native save can have the same header. Keep both the folder and the full local report private.

[Evidence and counterexamples](../formats/h126.md)

## Through-hole consistency

From the checkout, check one or more local files directly with the
Python 3.11+ standard library. No donor or run report is needed.

```sh
python3 -S -m tools.returned --parts examples/features/K20_positioned.CATPart
```

Read `through_hole` in each list item, in input order. For K20 expect
XY = (−55, −25), R5 and Z = 0 to 25 mm. The driving distances are
positive. K14, K18 and K19 have a free point and report an empty
`axis_distances_mm`. Only one terminal smooth through Hole on these
generated R21 layouts is supported. A CATIA resave may use another layout.

| `through_hole.status` | Meaning | Direct exit |
|---|---|---:|
| `agree` | Specification, stored CGM cylinder and both displayed rims match within tolerance. | 0 |
| `disagree` | All readings are available and at least one comparison fails. | 1 |
| `unknown` | One or more sources in `missing` are unavailable, unsupported or internally inconsistent. | 2 |

Use `differences` to locate the coordinate. For instance, `exit_x`
under `cgm_vs_display` isolates the displayed exit relative to the
stored cylinder. The checker names an `outlier` only with an unambiguous
agreeing pair and complete evidence. Two stale readings can agree.
Even an `unknown` result preserves differences between available sources.
A missing or refused file has a top-level reason and null `through_hole`.
For multiple files the highest exit code wins.

Folder review adds the same observation to `offline` for readable
`features_through.CATPart`, `features_two.CATPart`, `features_mixed.CATPart`
and `features_positioned.CATPart`, including `_stopped` copies. Folder
exit codes and reference checks stay unchanged. A K19 copy labeled K20
agrees internally but fails `checks.position.matches`. Always inspect
both results. Neither establishes a native edit.

[H-143 measurements, tolerances and counterexamples](../formats/h143.md)

## Read the ladder first

Run `python3 -m tools.returned work/ladder`. In `reports.ladder` read `first_break` for the climb and `controls` separately. A complete report may contain failed rungs. Check `rungs.KEY.run` for skipped inputs, especially after a resume. The session count describes the ladder log. It cannot confirm a fresh reopen.

For each `ladder_KEY.CATPart`, `offline` compares against the shipped rung after checking its digest. A returned original never becomes the reference. A `ladder_KEY_stopped.CATPart` can coexist with the normal save if closing failed. It keeps the observations and omits final edit targets because the interruption may precede Update. A true `left_open` means a document remained open and blocked that session.

| Key | What to check in a normal save |
|---|---|
| `l1` | One closed four-edge Pad profile and a 140 × 80 × 16 mm block. No Pocket required. |
| `l2` | Free R15 circle, entry at 0, exit at 16 mm, no floor. |
| `l3` | Same circle, entry at 0, floor at 10 mm, no exit. |
| `k513`, then controls `k512`, `k511`, `k59` | After Update, R18 in the driving dimension, circle and stored walls. The floor stays at 10 mm. Compare mode order with the original as K5.9 already differs from its body list. |

On the first authorized return, identify the earliest failing step and compare its save, if any, with the preceding passing rung using the [outcome table](LADDER.md#reading-the-result). If K5.13 passes, the [acceptance run](ACCEPT.md) must still demonstrate the edit through a confirmed restart.

## Check the driving radius

Read `radius_checks` on each driven rung and in the first and restart reports. A settled sketch must have one radius constraint (type 14) in driving mode (0) with status 0. A false field records a conflicting value. A null field records insufficient evidence. Either prevents a pass. An absent snapshot has no entry. The judge reports the first affected step even if a later Update restores the expected readings.

| Report snapshot | Required reading on this design |
|---|---|
| `updated` after the initial Update | R15 and a valid driving constraint |
| `pending` before the edit Update | R18 in the dimension alone. The solver and geometry may still be stale. |
| `edited`, `reopened`, `reopened_updated`, `fresh`, `fresh_updated` | R18 and a valid driving constraint. Check Ø36, depth 10 and roof 6 mm independently. |

The first session records whether the dimension is a radius or a diameter. The tolerance is 0.001 mm on that reading, before normalizing a diameter. The restart protocol records no scale. For this check we assume the same property uses one convention throughout the restart session. Two readings of 18 or two of 36 pass. A switch in either direction without another edit requires review at `fresh_update`. Compare the first discrepancy with `links_vs_original` or `links_vs_K5_13` in the corresponding save. A stored value alone cannot show that the constraint drove an Update.

### Read the saved radius separately

For a dimensioned circle, read `radius_mode_integer` in `sketch` and `links_vs_original` or `links_vs_K5_13`. The [cadmpeg interpretation](https://github.com/cadmpeg/cadmpeg/pull/5035) uses **1** for driving and **2** for reference in the saved type-44 constraint. The macro reports **0** for driving. Compare their meanings. A reference fails `matches_target` even at the right radius. An unreadable mode leaves an otherwise matching result null. A measured discrepancy remains false. The field key count can still be perfect.

The link check can read a pending edit even when the strict sketch check abstains. Require the radius in the sketch roster and the solver list, targeting the same circle. Check `solver_id_agrees` against the constraint header. The link diff covers selected relationships, so an empty `changed_fields` does not establish driving. Stopped saves keep observations without a final verdict.

In the link result, `length_binding_agrees` checks the next step from the radius constraint to its owned LENGTH. A pending R18 dimension on an R15 circle can match only if this binding holds. A conflicting ID or foreign owner makes the match false. Unreadable or ambiguous evidence leaves an otherwise matching result null. Keep both numbers even when the binding fails. Check the first Update or reopen where the circle and both wall radii stop following the dimension.

The [first R21 run](NATIVE-RUN-1.md) shows why the pending save needs a second comparison. The radius LENGTH gets a new identifier. Both references in its constraint still name the old one. In `links_vs_K5_13`, `length_binding_agrees` and the strict `matches_target` stay false. With the preceding `twin_resave.CATPart` in the same folder, `pending_length_matches_resave` requires R15/R15 → R18/R15 (dimension/circle) with the radius driving and the solver target verified in both saves. It checks that both operands agree with the earlier header, only the LENGTH header ID changed and the [H-102](../formats/h102.md) marker and flag changes match exactly. It was true on this pair (13 markers, 9 flags). Missing or unreadable evidence gives null. This check neither predicts the new ID nor establishes that Update succeeded. Check the updated save separately.

## Compare the native twin

For the [eight original file predictions](../formats/h124.md), run `python3 -m tools.twin124 work/return_r21sp0/step1_twin` on a local twin folder. F1 retains K5.11 as its baseline. The folder review below compares against the later K5.13 candidate.

Start with `twin_first.CATPart`. Check the 140 × 80 × 16 mm plate, centred R15 circle, driving dimension, 10 mm blind cut from below and 6 mm roof. The sketch comparison pairs the four-line profile and the circle by shape. It reports ordered geometry and dependency changes against the shipped K5.13. The separate link comparison follows each operation to its profile. Keep incomplete coverage visible. Inspect the sketch IDs, wire edge counts, two half walls, entry and floor planes, contours, supports and key counts before attributing a difference to a constraint.

Read `id_count` and `available_ids_agree` per operation. In the first twin the HybridBody lists the operation, which owns the sketch. Four copies agree on all 18 paths in nine files. The body roster has no fifth sketch ID, so `five_ids_agree` is null for that layout. Agreement alone cannot select a sketch when its operation is inactive.

The first distinct twin save also gets a read-only [K24](K24-TEST.md) Pad plan check. The first run returns `unsupported` because K24 requires a MechanicalTool at the body serial occupied by a HybridBody. Require an authorized native R21 SP0 source, a 16 mm Pad and review of the affected dependencies before considering the 16 → 20 mm trial with its native control. A supported plan alone cannot establish that CATIA will rebuild the part. [H-114](../formats/h114.md) shows why the marker rule needs a check on each design.

| Twin or acceptance save | Expected observation |
|---|---|
| First and unchanged resave | Dimension and circle R15 |
| Pending | Dimension R18, circle and stored cut still R15. Check the separate link readings if the strict sketch reader abstains. |
| Twin updated, acceptance edited, reopened and fresh | Dimension and circle R18. Check the reported Ø36, depth 10, roof 6 and centre (0, 0) in mm. |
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

### Driving radius controls

We predicted that changing or losing one required radius reading would stop a pass at that step even with the correct solid. The regression test `tools.test_returned.FolderTests.test_each_radius_reading_can_fail_with_the_expected_solid` holds the geometry fixed across eight snapshots, two scales, five fields and two faults per field (wrong or unreadable). These are synthetic report variants.

| Report | False passes at `c103ee1` | False passes after correction |
|---|---:|---:|
| Ladder | 24/40 | 0/40 |
| First acceptance session | 48/80 | 0/80 |
| Restart | 32/40 | 0/40 |

All 160 cases now identify the affected step. All six clean controls pass. On the first real return, record when the driving radius first changes or becomes unreadable and whether the measured diameter still agrees. A missing reading leaves that observation open.

### Saved mode controls

We predicted that switching only the saved radius to reference would preserve the circle, walls and display while invalidating both driving matches. In the R21 controls, field 7 of the selected `ConstraintDYS` has one `mode_integer` selector followed by `E9 D4 1C 01`, the `CstAttr_Mode` key, one compact scalar, the H-080 trailer, the inner `mode` key and `81 81 FE`. The reader follows dictionary keys and record bounds. The offsets below are observations relative to the start of the logical CATPrtCont stream.

| Control | Scalar span in bytes | In-memory change |
|---|---|---|
| K5.9, K5.11 | [10774, 10775) | R15, `82` → `83` |
| K5.12, K5.13, K5.13 R18 regression | [10806, 10807) | R15 or R18, `82` → `83` |
| K20 base, Hole offsets 118 and 120 | [16276, 16277), [16601, 16602) | 55 or 25 mm, one `82` → `83` at a time |

Use the two test commands above and `python3 -m unittest tools.test_key80`. At `b0ac315`, each of the two return checks falsely matched 5/5 settled reference controls. Both now match 0/5 references and 5/5 driving controls. Changing the Pad constraint alone leaves the radius driving. For the pending R18 dimension on an R15 circle, the link check retains both numbers and rejects a reference or a conflicting solver ID. Neither K20 reference can drive an edit. The other offset retains mode 1 in both trials.

**Independent check.** We built [cadmpeg at e6d7c38](https://github.com/cadmpeg/cadmpeg/commit/e6d7c386b224996c31c47161cef19eb31503103c) with the CATIA feature. Pipe each original and its in-memory copy from `tools.test_returned.change_mode_only(raw, 0x83)` separately to `cadmpeg dump - --from catia` and `cadmpeg check - --from catia --json`. Follow the radial relation to its parameter. Repeat for the pending control and for the two distance relations in `tools.test_key80.KeyTests.test_reference_offset_is_readable_but_cannot_drive_k20`.

In all six radius pairs and both offset changes, only the selected dimension switched from `expression` to `driven`. The parameter values, circle and wall radii stayed fixed. Every region outside the specification, including the display, remained byte-identical. Both pending inputs had the same 3 mm discrepancy warning. On K5.13 with an unknown scalar (`84`), cadmpeg retained `expression` and catre abstained. The overall status was `ok` on all 16 inputs, including that unknown. The K5.13 and K20 controls still report `history.object-records-unresolved` as a blocking decode loss.

These are synthetic offline checks. On the first authorized return, compare the saved mode with the reported mode at the same step. Record the first disagreement or missing reading, then check the measured diameter after a confirmed restart.

### Pending length controls

We predicted that a stale identity could escape the pending check even with the right driving mode and both expected readings. The link check now reuses the [H-077](../formats/h077.md) ownership and identity checks without requiring the sketch to have updated. For this indexed R21 layout, compare the LENGTH header with the constraint's `values` reference in the value body and the ID beside its serial in the link list. Require one owned LENGTH in the constraint roster. The native shaft's suffix-87 zero placeholder remains a separate case.

| Synthetic control | Header ID | Value body ID | Indexed ID |
|---|---|---|---|
| K5.9 and K5.11 | [15690,15695) | [15819,15824) | [18342,18347) |
| K5.12 and K5.13, including the R18 build | [15722,15727) | [15851,15856) | [18374,18379) |
| K20 equal offsets, constraint 118 | [21213,21218) | [21342,21347) | [25602,25607) |
| K20 equal offsets, constraint 120 | [21538,21543) | [21667,21672) | [25729,25734) |

These are absolute half-open byte spans including the wide integer lead. Run `python3 -m unittest tools.test_solver77 tools.test_returned`. For each K5 control use the original R15 and the R18 dimension alone. Include the fresh K5.13 R18 build as a ninth state. In each state [length_ids](../tools/test_solver77.py) substitutes ID 70000 in each subset of the three fields. At `0d234f2`, the link check matched all 54 conflicting cases. It now matches 0/54 and retains all 18 originals and consistent renames. On K20 both offsets start at 35 mm. Substituting the other offset's ID in any nonempty subset still blocks all 14 edits. Even three agreeing copies can duplicate an existing ID.

**Independent comparison.** Pipe the same bytes to [cadmpeg at 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae) using `dump - --from catia` and `check - --from catia --json`. Across all 68 conflicts the bound parameter IDs, values, definition kinds, wall radii and finding codes matched the corresponding controls. Status remained `ok`. The pending cases kept the expected 3 mm warning. Unresolved history records remained a blocking decode loss. All regions outside the specification stayed byte-identical.

This checks uniqueness among decoded records. The pending check does not validate the solver's terminal reference or the auxiliary dimension ID. These controls cannot demonstrate a native edit.

### Independent reader comparison

For the radius check we used the [merged cadmpeg reader at 3f7773e](https://github.com/cadmpeg/cadmpeg/commit/3f7773e5cda84865f003ac944e1dd7a536bcea7f) (0.7.16). Start with the shipped R15 plate and `tools.k513.build(radius=18)[0]`. For each, use `tools.test_returned.change_dimension_only` in memory to set the other radius without changing the sketch circle or walls. Pipe each of the four inputs separately to `cadmpeg dump - --from catia` and `cadmpeg check - --from catia --json`.

| Radius parameter and radial literal | Sketch circle and both wall radii | Findings |
|---:|---:|---|
| 15 mm | 15 mm | None |
| 18 mm | 15 mm | 3 mm discrepancy, expected while pending |
| 15 mm | 18 mm | 3 mm discrepancy despite the expected edited geometry |
| 18 mm | 18 mm | None |

The two readers agreed on all four pairs. Pad and Pocket kept picks 15 and 53 throughout. The overall cadmpeg status was `ok` in all four cases. Only the two mismatches produced `design.solved-sketch-geometry-misses-constraint` in `check_report.findings`. This independently checks the stored numbers. It cannot establish driving mode, solver status or an actual restart.

An independent [cadmpeg PR 4741](https://github.com/cadmpeg/cadmpeg/pull/4741) build at [bfe83de](https://github.com/cadmpeg/cadmpeg/commit/bfe83de7c64fada8f311eb4a85fd55cce7e17275) read all seven shipped inputs with `check --json` and `dump`. The Pad selected sketch 15 in 7/7, the Pocket sketch 53 in 6/6. The depth parameters and inner vertex heights agreed at 16 mm for L2 and 10 mm for L3. Only the four K5 parts had a radial relation. The reader reports assumed contours and unresolved history records.

On K5.11 and K5.13, changing only the Pad member ID to 70000 or redirecting its serial to 53 in memory made cadmpeg keep Profile 33, withhold the Pad pick and report both IDs. Pocket still selected 53. Inspect `decode_report.losses` even when `check` says `ok`. Changing member and roster together escaped its two-copy check on both files. The five-copy check caught both conflicts and accepted a consistent rename. These comparisons concern saved data only.
