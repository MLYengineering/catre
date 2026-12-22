# Research status · 22 December 2026

[Research register](docs/RESEARCH.md) · [Native validation](docs/CATIA-TESTING.md) · [Historical checkpoint notes](https://github.com/MLYengineering/catre/blob/37bdc90a13238f45de8d4d1ed36d3134d76b0e2d/STATE.md)

The H-044 checkpoint includes template-free R21 document generators for [K5.7](tools/k57.py) and [K5.9](tools/k59.py), the [two generated test cases](examples/native/) and [measurements](state/h044.json).

[H-044](docs/H044.md) describes the observations and exceptions. Geometry checks passed on separately generated variants. Native CATIA editing, regeneration and persistence remain open.

[H-045](docs/ORACLE.md) adds an attended Windows test and an offline comparison against a locally built control. Native results remain open. No corpus was available in the clean H-045 checkout. The locked evaluator reported G0 for both runs.

[H-046](formats/h046.md) adds an experimental K5.9 radius and depth editor. The generated D36 comparison target is separate from the requested native edit. Five radius and four depth observations agree on complete states. The [offline experiment](state/h046.json) detected all 44 mixed states in two single-dimension matrices. Both evaluator runs still stop at G0 with no corpus. No public patch API change or native validation.

[H-047](formats/h047.md) combines the K5.7 base with the K5.9 pocket in K5.10 and adds a bounded backend for the existing graph language. Twelve synthetic shapes passed the [offline checks](state/h047.json). A fixed roof is resolved before writing. Native driving dimensions and persistence remain unverified.

[H-048](formats/h048.md) adds K9, its [interactive section](https://mlyengineering.github.io/catre/k9.html) and an offline comparison at each operation. All 64 stage checks across 16 related designs matched. The independent reader checked only the embedded display. [Five dev probes](state/h048_rosters.json) include two distinct positive CGM streams for the extended roster framing. No native K9 result. Both locked evaluations stopped at G0 with no corpus in the clean checkout.

[H-049](formats/h049.md) cross-checks sketch paths using the specification and history. One of five public dev inputs yielded four confirmed Pads. The upstream K5.9 comparison found a geometry change without a parameter delta. Native evidence remains open.

[H-050](formats/h050.md) generates one to six round Pockets after a recess. The [interactive lab](https://mlyengineering.github.io/catre/reader-lab.html) compares a radius change and a translated opening. Twelve histories passed 77 stage comparisons. The centroid check detected a shift missed by area and normal comparisons. Arbitrary Pad chains and native editing remain open. The locked evaluator stopped at G0 in both runs.

[H-051](formats/h051.md) adds six independent type-44 radius bindings to the K10 design. Across 24 synthetic builds, 129 dimension readings and 177 solid stages agreed. Twelve stale scalars were detected. The [comparison kit](examples/interop/) supplies profile triples and paired radius fields. XY constraints and native solving remain open. The clean checkout still stops at G0 for both evaluator commands.

[H-052](formats/h052.md) adds two experimental position bindings to displaced circles. All 165 synthetic solid stages agreed. The native reference contains a line-to-point offset and a separate point-on-axis coincidence. Native center-to-axis dimensions remain open.

[H-053](formats/h053.md) closes an integrity gap in mounting readback. The strict reader rejected 320/320 single-bit changes and 448,145/448,145 shorter prefixes across four generated files. A clean selected suite ran 134 tests, with 129 passes and five skips for optional older reader modules and local fixtures. Both locked evaluations still stop at G0 with no corpus.

[H-054](formats/h054.md) reports a CATIA-saved R29 negative control for profile assignment. There are zero eligible Pad/Pocket operations in the observed NIST graph. One GSMFill boundary matches sketch 2110 by EA and OID. Comparison with cadmpeg is pending. The selected clean run had 134 passes across 139 tests and five skips for optional integrations and local fixtures. Both generated reference files reproduced byte-for-byte. The locked evaluator stopped at G0 twice without a corpus. No native session ran.

[H-055](formats/h055.md) separates two hole-owned sketches per operation on one public R21 plate in two states. Pad/Pocket coverage on the H-048 inputs rose from 1/5 to 3/5 files. The [measurements](state/h055.json) include a height ID disagreement on the stale revision. The selected clean run passed 142 tests with five skips for optional integrations and local fixtures. Both generated reference files and the H-052, H-053 and H-055 reports reproduced. The H-054 tests used the pinned NIST file. Both locked evaluations stopped at G0 with no corpus. No CATIA session ran.

[H-056](formats/h056.md) reproduces the scalar programs of three simple bore sections on one R21 plate. One of seven NIST lines has an imported endpoint. [H-057](formats/h057.md) separates limit, CGM and display changes with a synthetic depth matrix. All six mixed cases failed agreement. Native update behavior and a complete Hole writer remain open. The selected clean run passed 150 tests with five skips for optional integrations and local fixtures. Both generated reference files reproduced byte-for-byte. Both locked evaluations stopped at G0 with no corpus.

[H-058](formats/h058.md) identifies four distinct ownership layouts in two saves of one design. [K13 / H-059](formats/h059.md) generates one blind Hole with its own position and section. Five offline cases passed and ten negative controls failed as intended. No native K13 observation. Selected regressions passed 157 tests with five skips. K5.7 and K5.9 reproduced byte-for-byte. Both locked evaluations stopped at G0 with no corpus in the clean checkout.

[H-060](formats/h060.md) compares 1,063 separator heads on one R29 file and distinguishes a Boundary key from a coincident EA. Nine negative controls rejected. No profile attribution.

[H-061](formats/h061.md) separates smooth and threaded table states. [H-062](formats/h062.md) measures two translations missed by a face summary. [H-063](formats/h063.md) adds K14. Five generated through cases passed offline. Six inconsistent states failed. The selected clean run passed 166 tests with five skips. Three additional simulated adapter tests passed. Both locked evaluations stopped at G0 with no provisioned corpus. The public K5.7 and K5.9 examples and the K13 evidence reproduced unchanged.

[H-064](formats/h064.md) builds a single counterbored Hole in K15. The updated CAAclean window matches 46/46 value and 46/46 link bodies after remapping. All six cadmpeg STEP translations matched independent solids. Nine inconsistent files failed. CAAclean's Python verifier reported verified even for incomplete shoulder adjacency. [Measurements](state/h064.json) separate each check. No live CATIA session ran.

Full discovery ran 292 tests with the H-048 inputs, FTC-07, catpart-parser d975746 and cadmpeg 0.7.8. There were 287 passes, three skips for additional development inputs and two missing-archive errors in test_centering and test_radial (K5.5 and K5.6). All seven K15 tests passed. Both H-044 controls reproduced byte-for-byte. Both locked evaluations stopped at G0 with no provisioned corpus.

[H-065](formats/h065.md) joins one M10 per CAAclean save to the metric sheet. A change to threading depth alone left the geometry intact. The six STEP solids were valid. All six missed the exact volume criterion and matched the separate binary32 prediction. [H-066](formats/h066.md) regenerated six height pairs from named dimensions. The native table and edit remain unverified.

The H-066 checkout ran 303 tests with 298 passes, three skips and the same two missing K5.5 and K5.6 archive errors. All 31 focused tests for K13 through K16 and regeneration passed with the dev inputs. Both original examples reproduced byte for byte. Both evaluator runs returned G0 without a provisioned corpus.

[H-067](formats/h067.md) isolates the independent binary32 cylinder and arc display fields on two cadmpeg builds. All 12 uncached trials yielded zero transferred bodies. [H-068](formats/h068.md) solves two XY dimensions offline and detects free, redundant and conflicting equations. Six positions matched direct builds and independent rim measurements. [H-069](formats/h069.md) compares four conical STEP controls. Both R21 plate saves include a default 120 degree value even on a flat Hole.

[H-070](formats/h070.md) tracks section edges to 17 surviving Hole faces in each of two related CAAclean R21 saves. Six crossed parent controls and eight substitutions of a floor on a shared plane were detected. [H-071](formats/h071.md) generates K18 and moves either Hole independently. Seven builds matched separate Boolean targets at all 21 stages. [H-072](formats/h072.md) reconstructs all 71 changed value and 36 changed link bodies across five Hole ownership trees. An independent revision pair is still missing.

[H-073](formats/h073.md) follows the Pocket after five Holes through individual arc intervals. [H-074](formats/h074.md) generates the opposite order in K19. Independent sewing of the CGM faces matched separate Boolean targets on 24/24 stored stages. [H-075](formats/h075.md) changes thickness directly from a canonical K19 document. All eight inverse edits restored the original bytes. [H-076](formats/h076.md) closes 32 missed detections on 62 paired regression checks. Three historical Pocket controls have an unresolved sketch-order discrepancy.

The focused suite passed 83/83 with local development inputs. Full discovery ran 341 tests with 339 passes, no skips and two missing archive errors for K5.5 and K5.6. Both original examples and all 29 prior named Hole variants reproduced. Both locked evaluations stopped at G0 without a provisioned corpus. No CATIA session ran.

[H-077](formats/h077.md) traces 29 native R21 solvers on three designs. The two CAAclean plate saves have ten Hole positions without indexed distances. [K20](formats/h078.md) adds two explicit offsets experimentally. All five inverse sequences restored the original bytes. Twelve malformed states failed on both validation paths. [H-079](formats/h079.md) found that X and Y movements had the same volume and the same difference from the base. Comparing the edited solids to each other distinguished the axes.

[H-080](formats/h080.md) found 112 misplaced parameter display keys across 37 earlier builds. The [separate comparison generator](formats/h081.md) corrected them without changing any other bytes. The historical inspectors still enforce their old encoding. K20 uses the local key directly. The K12 zero-X child order, K19 repeated constraint ordinal and earlier Pocket mode order remain research questions.

The focused suite passed 114/114 with the local development inputs. Two missing archives initially blocked two of 367 tests. [H-082](formats/h082.md) recovered the exact K5.5 and K5.6 control bytes against their historical digests and added two tests for the recovery process. The final discovery run passed 369/369 with no skips. K5.7 and K5.9 reproduced exactly. Both locked evaluations stopped at G0 because the required corpus was absent. No CATIA session ran. [Progress and remaining gates](docs/ROADMAP.md#distance-to-the-goal-after-k20).

[H-083](formats/h083.md) reads short object identifiers. On 37 readable CAAclean development files the decoded records rose from 1,552 to 3,566 of 4,332, confirmed histories from 10 to 31 and complete strict readings from 3 to 16. No operand conflicts with its serial link. [H-084](formats/h084.md) answers the mode order question on 35 of 35 comparable native files and adds [K5.11](tools/k511.py), the K5.9 shape with roster order and a native identifier layout. CATIA has not opened it.

After merging K20, full discovery ran 382 tests with three of the five H-048 inputs. There were 365 passes, 13 skips and four errors. All four need one of the two H-048 inputs that were absent here, and they fail the same way without H-083. Run them with all five inputs before relying on the reader change for those files. K5.7, K5.9 and all 42 named K13 through K20 variants reproduced byte for byte. K5.11 passes the [H-080](formats/h080.md) dictionary check on 17/17 keys. Both locked evaluations stopped at G0 without a provisioned corpus. No CATIA session ran.

## Next work

First obtain one native [circle test](docs/CATIA-TESTING.md#circle-test) of K5.11, then of K5.9 in a new session. Record the first step at which they differ.

Offline, build the native twin. The CAAclean generator for version_part_v1 states every dimension, and version_part_v2 is a CATIA save of the same part after a 25 → 31 mm Pad edit and Update. Predict the records of the first file, then compare the edit with the second. H-083 makes both files readable. The identifier pattern of H-084 is still missing in K5.7, K5.10 and K13 through K20.

Compare the [K20 free-point and dimensioned controls](docs/K20-TEST.md) with the [CAAclean probe](examples/interop/k20_caa.py) on a separately authored native pair. Record which distances are driving after restart. Check any upstream findings before expanding the test.

For K21 offline, test a coupled edit. Increase the centered Pad width from 180 to 190 mm, keeping the Hole 35 mm from the left edge. Predict X = −60 mm, Y = −25 mm and a V-axis distance of 60 mm. File-only K20 cannot identify which reference a designer intended to hold fixed. Require an explicit edge rule and compare it with a fixed-axis control. Use separate geometry and stale-state tests. See the [roadmap](docs/ROADMAP.md).

On the next separately authored R21 save pair, test the frozen H-072 rule before adapting it. Obtain the [K17 native control](docs/K17-TEST.md) before assigning a conical depth meaning. Check the [K16 edit](docs/K16-TEST.md) and smooth-after-tapped comparison when available.

Run the [K15 shoulder test](docs/K15-TEST.md) on an authorized isolated installation. Follow the first failing step. If native evidence is unavailable, compare a separate CATIA-created head-depth edit against the [six-face check](examples/interop/k15_caa.py) when an authorized control becomes available. The [cadmpeg reply](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7924210746) confirms the three H-060 findings. Compare offsets again when the reader change is available.

The [K14 thickness edit](docs/K14-TEST.md) or the [K13 blind-depth edit](docs/K13-TEST.md) can isolate simpler limit behavior. Compare the first differing dependency on a native save. Seek a separate smooth-after-threaded control for StandardTable. Track the [centroid comparison](formats/h062.md).

1. Obtain one isolated K5.11 test and a separate K5.9 control with baseline, edit, save and reopen measurements and a separate restart check. Record the CATIA release.
2. Compare an R21 native control using the same profile. Investigate the first unresolved relationship, separating serialization differences from geometry.
3. Reproduce the result on a second independent installation before broadening scope. Defer fillets and K8. G0, G3 and G5 remain open.
