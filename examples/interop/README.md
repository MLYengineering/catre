# CATPart reader comparison kit · R21

Can your reader identify the sketch that drives a Pad, or tell when a radius disagrees with the stored circle? Pick one field and one file. A single observation is useful. No CATIA seat is needed.

[Expected observations](expected.json) · [Standalone check](check.py) · [Reader comparison](../../state/h051_parser.json) · [Method and limitations](../../formats/h051.md)

## Hole position before and after conversion

The [K19 and K20 inputs](../features/SHA256SUMS) isolate a question for an exchange tool. Can it distinguish coordinates it reads from dimensions it generates? The [original comparison](../../formats/h079.md) explains why the mesh cannot decide.

From the repository root with Python 3.11+ and SciPy, run the following in Python. Both rewrites stay in memory. The example uses the [Studio plan](../../catre/studio.py), [position links](../../tools/solver77.py) and [H-191 local rank](../../formats/h191.md). These paths share code. A second implementation would help.

```python
from pathlib import Path
from catre import studio
from tools import constraints191, solver77

def position(raw):
    sketch, = (s for s in solver77.trace(raw) if s["role"] == "position")
    part = constraints191.Part(constraints191.specification(raw))
    _, ranks = constraints191.check(part)
    origin, horizontal, vertical = sketch["axes"]
    labels = {horizontal: "H", vertical: "V", sketch["point"]: "point"}
    distances = [(d["mm"], [labels[t] for t in d["targets"]])
                 for d in sketch["dimensions"]]
    return sketch["xy"], distances, ranks[sketch["sketch"]]["free"]

plans = []
for name in ("K19_pocket_hole", "K20_positioned"):
    original = Path("examples/features", name + ".CATPart").read_bytes()
    plan, notes = studio.read(original)
    plans.append(plan)
    rebuilt, report = studio.write(plan)
    print(name, "input", position(original), "notes", notes)
    print(name, report["route"], position(rebuilt), "newly dimensioned", report.get("dimensioned", []))
print("Equal plans", plans[0] == plans[1])
```

Read each line as signed center in mm, distances with their targets, then local degrees of freedom of the position sketch. In the originals, expect K19 to have no distance and two free directions. K20 has 55 mm to V and 25 mm to H, with zero free directions. Studio distinguishes the plans. With [H-255](../../formats/h255.md) the default complete rewrite keeps K19 free. K20 keeps both distances. Try `studio.write(plan, "specification")` for each input and compare the results with the [independent SDK check](../../formats/h223.md#does-studio-keep-the-original-distances). A new constraint changes what a designer can edit even when the point stays put.

For a counterexample, exchange the expected axes while keeping the point and both lengths fixed. A comparison of the two bare lengths will still pass. Report the first changed or missing target, your version and which values were inferred. Keep regenerated files local. This exercise cannot show what CATIA will solve.

## K19 · Does the mode order follow the body roster?

**Answered for the R21 development files.** The order agrees in [35 of 35](../../formats/h084.md). K5.11 follows it. A counterexample from another file is still useful.

Run `python -S examples/interop/k19_modes.py examples/native/K5_9.CATPart` from the repository root. This standalone script requires Python 3.11+ and its standard library. It reads a single contiguous candidate, prints serials and a zero-based half-open file range, and rejects ambiguous layouts. It reads up to 16 MiB. No CAD application is needed.

For K5.9 expect members [15, 25, 53, 60] at [36348,36788). The specification has [15, 25, 60, 53]. In the [three CAAclean development samples](../../state/h075.json) the lists agree. For a separately authored Pad and circular Pocket, compare the scanner output with the indexed MechanicalTool roster from an independent specification reader. A useful report gives the release, operation sequence and both lists. Keep source CAD and local paths private. [Scope and limitations](../../formats/h075.md#a-separate-test-of-body-order).

## Two small contributions

* **Profile relationships** · [cadmpeg discussion](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7893561209). For the [public four-Pad development example](https://github.com/huanhuan233/CAAclean/blob/main/3DjiexiCAA/tests/caa_completion/fixtures_manual/pd_pad_primitives.CATPart), can you recover these four ordered triples using an independent implementation? Each triple contains the feature, Profile and PRTSketch **serials** in construction order. [Detailed record offsets and object IDs](../../state/h049_dev.json) are available for diagnosis. Check the digest first. The external CAD file is not bundled.
* **Typed radii** · [catpart-parser discussion](https://github.com/MadManJohnSmith/catpart-parser/issues/86#issuecomment-7893557753). Start with [K5.9](../native/K5_9.CATPart). Can you read the typed Radius LENGTH and the 2DCircle radius independently? Report their agreement even if another representation is stale. No repair or write support is needed. The 18 mm revision is writer-generated. A native revision is still missing.

A complete four-Pad response looks like this.

```json
{
  "sha256": "1ffad5964894f1ff041f5862903798feaf04519a05ad25d4228cb0787e5e02fc",
  "profiles": [[25,33,15],[60,68,53],[87,95,76],[128,136,118]]
}
```

For `radii`, supply an ordered list of observations in constraint record order. Serial fields are `constraint`, `length` and `circle`. Report `length_mm`, `circle_mm`, a boolean `agree`, `xy_mm` in sketch coordinates, and two absolute file spans `length_span` and `circle_span`. Both spans are zero-based, end-exclusive and include the e6 tag. See [the fixture](expected.json) for all seven digests. The external Pad case has no radius expectation. An empty list in a generated case means zero observed type-44 dimensions.

## Run in a clone

Python 3.11+ with the standard library is sufficient for this first check.

```sh
python -S examples/interop/check.py replay examples/native/K5_9.CATPart
python -S -m tools.reader51 --read examples/native/K5_9.CATPart > observation.json
python -S examples/interop/check.py profiles observation.json
python -S examples/interop/check.py radii observation.json
```

For a separate project, copy just check.py and expected.json to the same folder and substitute your reader's JSON. Replay checks tagged values at known offsets for an exact hash. It cannot discover a field or establish ownership. The observation command uses catre's relationship decoder and accepts only its bounded layout. Neither check demonstrates native solving.

A match exits 0. A missing or different requested field exits 1. An unknown input, invalid response or explicit abstention exits 2. To abstain, supply only the actual `sha256` and an `abstain` string explaining the ambiguity. Reuse, selectors and unresolved links warrant investigation. For the other four [development inputs](../../state/h049_dev.json) catre abstains. That is a limit of our reader.

## Extend the comparison

With SciPy 1.17.0, generate six synthetic controls in a new directory. Fixed test identities reproduce the expected hashes in our environment. Keep siblings separate. A regenerated hash may differ on another triangulation stack.

```sh
python -m tools.reader51 --export work/controls
python -m tools.reader51 > work/actual.json
python examples/interop/check.py replay work/controls/K11.CATPart
```

For the additional parser comparison use [the second environment](../../formats/h051.md#reproduce). The output keeps original parser observations separate from catre measurements.

```sh
python -m tools.reader51 --compare work/controls/K11.CATPart work/controls/K11_A_x.CATPart
```

[Report one result](https://github.com/MLYengineering/catre/issues/new) with reader revision, file digest, command, observed fields and first discrepancy. Identify whether the result came from your own reader, a known-offset replay or a native CATIA session. Use public synthetic measurements only. Omit local paths, private files and personal information. No CATIA license is available to the project maintainer.

## Two sketches on one operation

A reader can test this synthetic graph without importing any external fixture. IDs here are arbitrary. [The R21 observations](../../formats/h055.md) provide the corresponding OIDs and absolute fields for readers that also want a file comparison.

| Node | Owner | Reference or contents |
|---|---|---|
| 10 Pad | body | Profile → 11, history sketch → 12 |
| 11 Profile | 10 | ProfileList → 12 with matching object ID, no selector in the fields read |
| 12 PRTSketch | body | Closed base |
| 20 Hole | body | Sketch → 21 with matching object ID, Profile → 22 directly, history sketch → 22 |
| 21 PRTSketch | 20 | One positioning point |
| 22 PRTSketch | 20 | Two connected section lines |
| 30 Pocket | body | Profile → 31, history sketch → 32 |
| 31 Profile | 30 | ProfileList → 32 with matching object ID, no selector in the fields read |
| 32 PRTSketch | body | Circle |

Take one ordered history (10, 20, 30) with one unique result per step. The body roster is {10, 12, 20, 30, 32}. Hole 20 lists both 21 and 22 as children. A reader should retain the two incidence triples (10, 11, 12) and (30, 31, 32). It should report separate structural edges for 20 and abstain on a three-record path there. Neither 21 nor 22 is a spare body sketch.

Try each counterexample separately. Swap 21 and 22 while retaining history. Reuse 12 as the target of 31. Add a sketch without a known owner. Remove 32 from the body roster. Give 31 a contour selector. In each case catre withholds the complete set of guarded paths. Report your reader's field mapping and first disagreement. The [partition tests](../../tools/test_mixed55.py) exercise the underlying rule.

## Depth and stored geometry

[One-byte check](depth57.py) · [Expected output](../../state/h057_single.json) · [Full comparison](../../formats/h057.md)

With catpart-parser d975746 on the Python path, run `python examples/interop/depth57.py` from the repository root. This small standalone reproducer uses the CC0 K5.9 plate and keeps its altered bytes in memory. Report parameter observability and stored mesh change separately.

For cadmpeg, [the seven FTC-07 lines](../../state/h056_nist.json) include one projected endpoint in the shared NIST corpus. [The test](../../formats/h056.md) separates incident records from a proposed point interpretation.

## Detect a translated blind bore

Run the [K13 experiment](../../formats/h059.md) with the pinned catpart-parser version. The [standalone checker](k13_check.py) reads only the displayed mesh. A 4 mm X translation leaves the stock dimensions, analytic volume and number of changed face groups unchanged. Recover the position by pairing the two 48-point rims. The [native edit test](../../docs/K13-TEST.md) is separate.

## NIST FTC-07 namespace comparison

[Run the independent Python script](../../formats/h060.md) to compare the two solver heads and the Fill boundary on cadmpeg’s FTC-07 input.

## K15 counterbore

[Six cases](../../state/h064.json) · [Comparison script](k15_caa.py) · [Full experiment](../../formats/h064.md) · [Attended edit](../../docs/K15-TEST.md)

With [CAAclean 1df402e](https://github.com/huanhuan233/CAAclean/tree/1df402e3dcf057fb11d3d3be1602a12e19f9b88b) checked out next to catre, run from the catre root. Only Python and the CAAclean backend source are needed.

```sh
PYTHONPATH=../CAAclean/backend python examples/interop/k15_caa.py state/h064.json
```

Look at the complete, missing_shoulder and one_sided rows for the base case. Does a verified counterbore require a transition plane adjacent to **both** wall families? Include your revision, role lists and the first discrepancy. Inputs are synthetic test doubles. An upstream status describes the graph comparison only.

## Contributions by project

| Project | Reproducer or input | Useful return observation |
|---|---|---|
| [cadmpeg](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7923931388) | [Two ambiguous heads on FTC-07](ftc60.py) | Compare roster order and the three Boundary OID occurrences. |
| [catpart-parser](https://github.com/MadManJohnSmith/catpart-parser/issues/86) | [Centroid side measurement](mesh_centroid.py) | Run on two translated K13 displays and verify displacement with the same reader revision. |
| [CAAclean](https://github.com/huanhuan233/CAAclean/blob/1df402e3dcf057fb11d3d3be1602a12e19f9b88b/3DjiexiCAA/docs/CAA_NATIVE_HOLE_DECODER.md) | [K15 six-face comparison](#k15-counterbore) and [thread controls](../../formats/h061.md) | Check shared shoulder adjacency and smooth-after-threaded table state. |
| [pycatia](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/part_interfaces/hole.py) | [Optional attended observation](hole_snapshot.py) | Record limit mode and the K15 head diameter and depth across restart. |
| [CadQuery](https://github.com/CadQuery/cadquery) and [VTK](https://github.com/Kitware/VTK) | [K15](k15_step.py) and [K14 STEP solids](k14_step.py) and [VTK volumes](../../tools/centroid62.py) | Compare analytic and tessellated values separately. |

These are integration points. No endorsement or upstream adoption is implied.

## K16 tapped Hole

[Measurements](../../state/h065.json) · [Reproduction and dependencies](../../formats/h065.md) · [Attended observations](../../docs/K16-TEST.md)

* [CAAclean replay](k16_caa.py) compares a split pilot and floor in four cases. Expect identical geometry for smooth and tapped metadata. Substituting nominal diameter or threading depth for the pilot dimensions should require review.
* [Radius probe](k16_radius.py) reads one cylinder allocation and the two STEP cylinder radii using the Python standard library. The H-065 audit includes a STEP-to-STEP control.
* [Read-only pycatia adapter](hole_snapshot.py) records pitch, nominal, threading depth and designation for the K16 dialog comparison. No live result yet.

## K17 and follow-up checks

[Native conical control](../../docs/K17-TEST.md) · [Two cadmpeg versions](../../formats/h067.md) · [Independent XY rim measurements](../../formats/h068.md)

For K17, use the existing observation adapter with the two documented feature names. BottomAngle is read only when BottomType denotes a V bottom. Record junction and tip distances manually. The adapter has only been exercised with stand-ins.

## K20 Hole positioning

Use the [CAAclean fixture directory](https://github.com/huanhuan233/CAAclean/tree/1df402e3dcf057fb11d3d3be1602a12e19f9b88b/3DjiexiCAA/tests/fixtures/catia_r21) in a checkout next to catre. From the catre root, Python 3.11+ can read the original pair without a CAD runtime or third-party packages.

```sh
fixtures=../CAAclean/3DjiexiCAA/tests/fixtures/catia_r21
python3 -ES -m examples.interop.k20_caa "$fixtures/partdesign_holes_updated.CATPart"
python3 -ES -m examples.interop.k20_caa "$fixtures/partdesign_holes_stale.CATPart"
```

The [reader](k20_caa.py) reports local serials and measurements. Both saves have five position points and five sections. The two lists of constraints on each Hole are empty. Compare with a [K20 base](../../formats/h078.md), which has two point-to-axis distances on the positioning sketch. The script handles only the measured R21 layouts up to 1 MiB. Check the [protocol](../../docs/K20-TEST.md) before reporting results. A failed parse gives no evidence about the presence of dimensions. Do not share source parts or identifying information.

[Compare cadmpeg, catpart-parser, VTK and OCCT](../../formats/h079.md) on the same edits. Check signed location as well as volume. Both single-axis changes remove the same amount of material.

## FTC-07 · Can the stored wire distinguish two line marks?

**Negative on one R29 Fill boundary.** In sketch 2110, EA 2186 is an open line outside two triangular loops. Constraint 2189 uses it with 2141. There is no explicit CurrentCenterLine. The original first MngFlgs byte is 02 at absolute decimal [234147,234148). Substituting 01 changes the [cadmpeg line classification](https://github.com/cadmpeg/cadmpeg/blob/ec9725918e10e586b4b9f2650348dc92f944adc5/crates/cadmpeg-codec-catia/src/sketch/geometry.rs) from ordinary construction to centerline construction. Neither wire exclusion nor solver membership resolves this distinction. Preserve the observed byte and record explicit axis links separately.

With the [pinned public input](../../formats/h054.md) and catpart.containers available, run from the repository root.

```sh
export CATRE_NIST_FTC07=/path/to/FTC07.CATPart
python3 -m examples.interop.ftc_marks "$CATRE_NIST_FTC07"
python3 -m unittest tools.test_ftc_marks
```

The [probe](ftc_marks.py) checks the source digest and rereads the field after each in-memory substitution. All 256 values (original plus 255 substitutions) preserve the [H-116](../../formats/h116.md) route prediction and stored wire match, [H-113](../../formats/h113.md) solver targets and explicit axis status. The route predictor uses endpoint incidence and direction, independent of the mark. The H-113 membership filter itself requires particular flag values and is deliberately excluded. In the Python transcription of [#5093](https://github.com/cadmpeg/cadmpeg/pull/5093), 64 values mark centerline construction, 128 other construction, 60 trigger the unread predicate and 4 do neither.

[Countercheck](../../tools/test_ftc_marks.py) changes D9 8A to D9 89 at [406304,406306) or [406317,406319). Each single change breaks target agreement. Changing both passes that comparison and fails the solver roster check.

The line-mark sweep uses Python only. It leaves the meaning of bit 0x10 and native acceptance open. A discriminating sample would vary the line role in an independently authored sketch and record both its explicit axis link and the recomputed wire after reopen.

## FTC-07 · Does Fill continuity change the Rust reading?

On the [same R29 input](../../formats/h054.md), Fill 2167 takes sketch 2110 directly as its Boundary. [The handoff](https://github.com/MLYengineering/catre/issues/18#issuecomment-8113347554) predicts that [cadmpeg #5302](https://github.com/cadmpeg/cadmpeg/pull/5302) will flag the Fill only for nonzero continuity. Its [decision](https://github.com/cadmpeg/cadmpeg/blob/1fed3346eac4a45d8a6cb8d328f78701f07c82ae/crates/cadmpeg-codec-catia/src/design_v11/operands/shapes.rs#L148-L163) also requires a resolved Patch without boundary support.

Use [catpart-parser at 231d154](https://github.com/MadManJohnSmith/cardis/tree/231d15444908726dcb8db1e288e9b5adbe409f4b) on the Python path. In a separate cadmpeg checkout at `1fed3346eac4a45d8a6cb8d328f78701f07c82ae`, build with `cargo build --locked -p cadmpeg --bin cadmpeg --no-default-features --features catia`. From catre, with `CATRE_NIST_FTC07` set as above, run

```sh
export CATRE_CADMPEG=/path/to/cadmpeg/target/debug/cadmpeg
python3 -m examples.interop.ftc_fill "$CATRE_NIST_FTC07" "$CATRE_CADMPEG"
python3 -m unittest tools.test_ftc_fill tools.test_ftc60 tools.test_di54
```

The [probe](ftc_fill.py) checks the source digest and keeps all edits in memory. Catalog entry 611 at [455155,455166) names `Continuity`. Its packet starts at 231755 immediately after the [Boundary value](../../formats/h060.md). Replace just the scalar at [231766,231767), keeping the terminator at 231767. All offsets are absolute, zero-based and decimal.

**Observed on one file.** The Rust CLI resolved a Patch with the same direct sketch pick in 4/4 cases. In `dump`, the only difference in the transferred design was the native option below. In `check --json`, we looked for **object record 405364** in `design.surface-reading-assumed`. The table compares two pinned builds.

| Byte | `catia:Continuity` in the Patch | [e6d7c38](https://github.com/cadmpeg/cadmpeg/commit/e6d7c386b224996c31c47161cef19eb31503103c) flags this Fill | [1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae) flags this Fill |
|---|---|---|---|
| FE (original) | absent | yes | no |
| 81 | literal 0 | yes | no |
| 82 | literal 1 | yes | yes |
| 83 | literal 2 | yes | yes |

The earlier reader grouped the Fill with two intersections, records 396941 and 421290. In the merged build only the Fill appeared, and only for 1 and 2. Within each build the Rust geometry was unchanged. H-060 and the H-054 comparison stayed identical, with zero Profile triples. The independent Python export matched all 8,959 vertices, 17,974 triangles and 304 face groups, including their contents.

**Negative control.** The [tests](../../tools/test_ftc_fill.py) also flip bit 0 separately in each of three Boundary references. H-054 and H-060 reject all three. The mesh remains unchanged. The merged Rust reader returns `ok` without this Fill warning on all three. Changing either object ID at 231745 or 405392 leaves the sketch pick at 2110. Changing the serial at 405390 replaces it with a native reference to record 403114 (SolveManager 2111). A missing warning alone cannot validate a link.

Preserve the distinction between absent and explicit zero in a future writer. These results establish neither a geometric continuity class nor a successful CATIA Update. On an independently authored pair, check the option and both Boundary identities alongside the regenerated surface after reopening.
