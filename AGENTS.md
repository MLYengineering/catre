# Working on catre

The goal is to read, edit and construct native CATIA V5 parts without a CATIA runtime in the writer. The acceptance test is a successful native edit, update, save and reopen with the intended geometry.

## Work on the three product routes

[Parallel plan](docs/PARALLEL.md) · [M4](docs/M4.md) · [M5](docs/M5.md) · [M6](docs/M6.md).
Coordinate overlapping changes in #18. Prefer a runnable capability
and a counterexample over another count on an unchanged fixture.
Report distinct native inputs, generated designs and supported operation
sequences separately. Use `python3 -S -m unittest tools.test_m4_baseline tools.test_feature_groups tools.test_plate_measure.Controls`
for the common checks. With SciPy run `python3 -m unittest tools.test_compose157 tools.test_plate_measure tools.test_plate_reference`.
The optional independent comparison uses `python3 -m tools.compose157 --kernel`.
For repeated Hole groups run `python3 -m unittest tools.test_mixed_geometry158 tools.test_repeat158`
and `python3 -m tools.repeat158 --kernel` with Open CASCADE.
For removal and reinsertion run `python3 -m unittest tools.test_mixed_geometry159 tools.test_reorder159`
and `python3 -m tools.reorder159 --kernel`. Compare at fixed identity.
For a single surviving Hole run `python3 -m unittest tools.test_mixed_geometry_survivor159 tools.test_display_survivor159 tools.test_survivor159`
and `python3 -m tools.survivor159 --kernel`. The optional pending test
requires the H-156 editor. Check identity against the original pair.
For ordered groups run `python3 -m unittest tools.test_groups162 tools.test_geometry162 tools.test_ordered162`
and `python3 -m tools.ordered162 --kernel`. Use `--cadmpeg PATH` to check
the selected sketch and offsets. Keep the default slot writer separate
from the opt-in generator.
For a blind middle Hole run `python3 -m unittest tools.test_blind_groups tools.test_blind_history tools.test_blind_measure tools.test_blind162`
and `python3 -m tools.blind162 --kernel`. Verify depth via the active limit
and check the floor against its own wall, even when two floors are equal.
For mixtures and joint edits run `python3 -m unittest tools.test_extent_groups tools.test_extent_history tools.test_extent163`
and `python3 -m tools.extent163 --kernel`. Use `--exchange-only` for
the colliding single moves and their legal joint change.

For the rectangular Pocket with positioned Holes run `python3 -m unittest tools.test_window_groups tools.test_window_history tools.test_window_measure tools.test_mounting166`.
Use `python3 -m tools.mounting166 --kernel --selections` for the frozen
joint edit and 26 Hole selections. Add `--cadmpeg PATH` for a separate
profile, constraint and Hole binding check.

For one through Hole inside the rectangle run `python3 -m unittest tools.test_floor_journal tools.test_floor_mesh tools.test_floor_measure tools.test_floor168`.
Use `python3 -m tools.floor168 --kernel` and optionally `--cadmpeg PATH`.
Compare the lower rim, its parent and the unchanged stock entrance separately.

## Keep the native edit test in focus

<<<<<<< HEAD
Start each research session with the first unresolved step in [Next work](STATE.md#next-work). Check any new test reports and linked upstream findings before expanding the feature set. For the current Hole study, run `python3 -m unittest tools.test_k15 tools.test_k16 tools.test_regen66 tools.test_precision67 tools.test_position68 tools.test_k17 tools.test_k18 tools.test_pocket73 tools.test_k19 tools.test_guard76` with SciPy. CadQuery enables the K17 STEP test. The [K17 measurement](docs/K17-TEST.md) uses a native control. Use the [K16 thread](docs/K16-TEST.md) and [K15 shoulder](docs/K15-TEST.md) protocols. Check the [roadmap](docs/ROADMAP.md) for dependency tests. The [first native run](docs/NATIVE-RUN-1.md) confirmed K5.13 on one installation. The [second](docs/NATIVE-RUN-2.md) confirmed 31 of 32 offline edits and a marked pending edit on the same installation. Preserve K5.9, K5.11 and K5.12 as controls and K5.13 as the [circle baseline](docs/CATIA-TESTING.md#circle-test). Keep new tests together under the [combined test plan](docs/ROADMAP.md#next-combined-test). Avoid individual requests to testers. For the [twin macro](docs/TWIN.md) run `python3 -m unittest tools.test_twin96`. For the [acceptance macro](docs/ACCEPT.md) run `python3 -m unittest tools.test_accept106`. For the [ladder macro](docs/LADDER.md) run `python3 -m unittest tools.test_ladder121` with SciPy. For the [feature parts](docs/FEATURES.md) run `python3 -m unittest tools.test_features123` with SciPy. For the [ablation](docs/ABLATE.md) run `python3 -m unittest tools.test_ablate129` with SciPy. For the [harvest macro](docs/HARVEST.md) run `python3 -m unittest tools.test_harvest130`. For the [session macro](docs/SESSION-2.md) run `python3 -m unittest tools.test_session2 tools.test_bold146` with SciPy. For the [pending mark](formats/h149.md) run `python3 -m unittest tools.test_pending149 tools.test_reach154` with SciPy. For the [universal editor](formats/h156.md) run `python3 -m unittest tools.test_editor156 tools.test_complete169` with SciPy. For the [one tool over all of it](docs/UNIVERSAL.md) run `python3 -m unittest tools.test_universal171 tools.test_graft172 tools.test_same177 tools.test_sketch178 tools.test_outline182 tools.test_remove183 tools.test_constraint185` with SciPy. For [catre CAD](docs/CAD.md) run `python3 -m tools.cad_bundle`, `python3 -m unittest tools.test_studio` with SciPy and `node --test tools/cad/*.test.mjs`. Before a generated design goes to a native test, also run `python3 -m tools.schema173 conform FOLDER PART` against parts CATIA wrote and record what it holds that CATIA [was never seen to write](formats/h173.md). For the [older specification form](formats/h162.md) run `python3 -m unittest tools.test_older162 tools.test_links164 tools.test_elder167`. The engine tests of all seven macros need cscript or Wine and their member checks need pycatia 0.11.1. Count either absence as skips. Never treat a run against the stand-in as a CATIA run. Before a generated file goes to a native test, run `python3 -m tools.profile98 check FILE` and record which [population rules](formats/h098.md) it leaves. A rule is a lead. Only CATIA decides.
=======
Start each research session with the first unresolved step in [Next work](STATE.md#next-work). Check any new test reports and linked upstream findings before expanding the feature set. For the current Hole study, run `python3 -m unittest tools.test_k15 tools.test_k16 tools.test_regen66 tools.test_precision67 tools.test_position68 tools.test_k17 tools.test_k18 tools.test_pocket73 tools.test_k19 tools.test_guard76` with SciPy. CadQuery enables the K17 STEP test. The [K17 measurement](docs/K17-TEST.md) uses a native control. Use the [K16 thread](docs/K16-TEST.md) and [K15 shoulder](docs/K15-TEST.md) protocols. Check the [roadmap](docs/ROADMAP.md) for dependency tests. The [first native run](docs/NATIVE-RUN-1.md) confirmed K5.13 on one installation. The [second](docs/NATIVE-RUN-2.md) confirmed 31 of 32 offline edits and a marked pending edit on the same installation. Preserve K5.9, K5.11 and K5.12 as controls and K5.13 as the [circle baseline](docs/CATIA-TESTING.md#circle-test). Keep new tests together under the [combined test plan](docs/ROADMAP.md#next-combined-test). Avoid individual requests to testers. For the [twin macro](docs/TWIN.md) run `python3 -m unittest tools.test_twin96`. For the [acceptance macro](docs/ACCEPT.md) run `python3 -m unittest tools.test_accept106`. For the [ladder macro](docs/LADDER.md) run `python3 -m unittest tools.test_ladder121` with SciPy. For the [feature parts](docs/FEATURES.md) run `python3 -m unittest tools.test_features123` with SciPy. For the [ablation](docs/ABLATE.md) run `python3 -m unittest tools.test_ablate129` with SciPy. For the [harvest macro](docs/HARVEST.md) run `python3 -m unittest tools.test_harvest130`. For the [session macro](docs/SESSION-2.md) run `python3 -m unittest tools.test_session2 tools.test_bold146` with SciPy. For the [pending mark](formats/h149.md) run `python3 -m unittest tools.test_pending149 tools.test_reach154` with SciPy. For the [universal editor](formats/h156.md) run `python3 -m unittest tools.test_editor156 tools.test_complete169` with SciPy. For the [one tool over all of it](docs/UNIVERSAL.md) run `python3 -m unittest tools.test_universal171 tools.test_graft172 tools.test_same177 tools.test_sketch178 tools.test_outline182 tools.test_remove183 tools.test_constraint185 tools.test_constrain186` with SciPy. Before a generated design goes to a native test, also run `python3 -m tools.schema173 conform FOLDER PART` against parts CATIA wrote and record what it holds that CATIA [was never seen to write](formats/h173.md). For the [older specification form](formats/h162.md) run `python3 -m unittest tools.test_older162 tools.test_links164 tools.test_elder167`. The engine tests of all seven macros need cscript or Wine and their member checks need pycatia 0.11.1. Count either absence as skips. Never treat a run against the stand-in as a CATIA run. Before a generated file goes to a native test, run `python3 -m tools.profile98 check FILE` and record which [population rules](formats/h098.md) it leaves. A rule is a lead. Only CATIA decides.
>>>>>>> origin/main

For a fixed-width pending edit, run `python3 -S -m unittest tools.test_crosscheck165 tools.test_records165 tools.test_scalar165`. Compare the delivered bytes to the original request with `python3 -S -m tools.crosscheck165 ORIGINAL EDITED SERIAL VALUE`. See [H-165](formats/h165.md) for the public replay and what remains shared with the writer.

Record the changed dimension, the measurements expected to stay fixed, and the first missing or failing observation. Separate reader, mesh, STEP, native update and fresh-session results. Carry the next measurable step forward in STATE.md. If native access is unavailable, publish only authorized offline evidence and keep the native gate open.

For changes to history, mode encoding or regeneration, run the [paired reader controls](formats/h076.md) and check a known-good document and a malformed state on both paths. Preserve the K5.7 and K5.9 examples as controls for the [K5.11 comparison](formats/h084.md). Keep K5.11 unchanged as the control for [K5.12](formats/h099.md) and run `python3 -m unittest tools.test_k512` with SciPy. Keep K5.12 unchanged as the control for [K5.13](formats/h101.md) and run `python3 -m unittest tools.test_k513` with SciPy. Run `python3 -m unittest tools.test_short83 tools.test_k511 tools.test_audits83 tools.test_revisions85 tools.test_transfer86` with SciPy. Use CATRE_DEV83 for the 40 SHA-named development inputs and CATRE_DEV48 for the revision pairs. Count missing local inputs as skips.

Before repeating a result, identify what new evidence could change the conclusion. Regression tests protect prior work. Count progress when a new dependency predicts bytes or geometry, a counterexample rules out a model, or an independent observation tests a prior prediction. When CATIA is unavailable, take the next offline question in STATE.md. Avoid reposting unchanged requests.

## Share findings at the end of each iteration

* Check the [public page](docs/index.html), [partner discussions](docs/REFERENCES.md#collaboration-questions), open PRs and recent replies. Ask which new measurement, counterexample or correction somebody else can use. Skip unchanged announcements.
* For a public result, update the English page in the relevant PR. Separate offline observations from native runs, give the tested scope and link the evidence. Pin the tested commit for work outside main and link its PR. Check the page on mobile and desktop. After integration verify the Pages deployment and the live result when available.
* When the user has authorized outreach, share one short, relevant update per existing partner discussion. Include the version, a reproducible check or synthetic control and the limit of the finding. Follow each thread's data requirements. Check for duplicates immediately before posting. Keep original files and private details local.
* Record published links and distinguish drafts, access failures and pending deployments. Use [issue 18](https://github.com/MLYengineering/catre/issues/18) for internal coordination. These steps grant no merge or messaging permission by themselves.

## Start here

1. Read [README](README.md), [current checkout status](STATE.md), [research register](docs/RESEARCH.md) and [evidence rules](docs/METHOD.md). Check which modules actually exist. H-044 includes both generators. H-045 adds the attended test adapter and bounded control comparison. Run its offline tests with `python3 -m unittest tools.test_oracle45`. Never launch the native worker as part of CI. Run `python3 -m tools.verify_examples` in the environment described in the README. Keep the two bundled synthetic reference files and the K5.11 digest stable.
2. Check the current branch and local changes. Keep unrelated work intact. Check `state/last_eval.txt` if present. A missing file is normal after cloning.
3. For a first offline check run `python3 -m unittest discover -s tools -p 'test_spec_stream.py' -v`. Count skipped tests separately. See [the self-contained example](docs/METHOD.md#reproduce-one-result).
4. For a research iteration select one falsifiable question at the lowest unmet gate. Start with [the index](hypotheses/INDEX.md). Preserve all existing IDs in the index. Use a fresh ID and a short English hypothesis note. Documentation-only changes need no new hypothesis.

## Constraints

* Keep the public API stable. `catre.read(path)` returns a Part. `catre.set_param(part, name, value)` may only edit supported slots. `catre.write(part, path)` must preserve unmodified data. Do not silently promote a research detector into the public patcher.
* Python 3.11+ and the standard library first. The optional reader is pinned in [requirements.txt](requirements.txt). Read [the sources](docs/REFERENCES.md) before inferring a documented field again.
* Analyze files only. Do not decompile CATIA, commit proprietary software, original CAD files, credentials, local paths or personal and company information. Use only authorized inputs. Network access in the research harness is restricted to phase 0 acquisition. Keep `work/`, the corpus, logs and oracle output local.
* Never list, open, search or tune against `corpus/heldout/`. Only the locked evaluator may access it. Leave `eval/`, its checksums and `run_loop.sh` unchanged. Never hardcode passing hashes, test paths or success metrics into readers or writers.
* Do not open K8 or derivatives in a viewer or ask others to do so. Keep damaged controls offline. A prior crash is unresolved. Native validation belongs on an installation the tester is allowed to use for it, in an empty session outside PLM and production data, with a fresh copy and a human tester.
* Do not publish, contact third parties, acquire credentials or automate a CATIA installation as a side effect of an ordinary research task. Follow the explicit scope of the task.

## One iteration

1. Write the prediction, control, expected metric change and rejection condition. Keep sibling revisions together. Choose an independent comparison before changing code.
2. Work on development inputs. Prefer anchors, controlled revision differences, length and pointer invariants, typed links and negative controls. For grammar work document the bounded layout and validate it over eligible development inputs. Keep unknown bytes intact. Start with fixed-width edits. Require evidence for all affected offsets, lengths and references before a size-changing edit.
3. Add a small regression test, including a counterexample. Check the output from another path. Validate embedded geometry and display independently. A local round trip, a STEP export and a native CATIA rebuild are three different claims.
4. For harness changes in a provisioned checkout run `python3 eval/evaluate.py --limit 50` and then `python3 eval/evaluate.py`. Report missing fixtures, tools, skipped checks and both splits honestly. See [gates](eval/gates.json). Do not lower thresholds.
5. Record half-open byte ranges with base, release, measured numerator and denominator, exceptions and one of `established`, `candidate`, `negative` or `open`. Put evidence in `formats/` and `state/`. Update `STATE.md`, `hypotheses/INDEX.md` and the English register. If an experiment regresses the intended metric, revert only its implementation and retain the finding.
6. Report commands run, exact outcomes and evidence still required. Never describe a cached display as proof of a working feature tree.
