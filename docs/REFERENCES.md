# Annotated sources and provenance

[Research register](RESEARCH.md) · [Method](METHOD.md) · [How to contribute](../CONTRIBUTING.md)

This is a source map for the experiments. A linked project is not an endorsement or evidence that CATIA will accept a file. References to a commit pin the material used. Links to project homepages and issue discussions can change.

## Dependency versions and data rights

* The optional dependency in requirements.txt remains [catpart-parser 231d154](https://github.com/MadManJohnSmith/catpart-parser/tree/231d15444908726dcb8db1e288e9b5adbe409f4b) under Apache-2.0. The project's [licensing note](https://github.com/MadManJohnSmith/catpart-parser/blob/d975746e790d25feed9e0442ff8ce6439ab4584a/COMMERCIAL.md#L37-L43) places later versions, including d975746 used for separate interoperability comparisons, under AGPL-3.0-only or a commercial license. Do not silently substitute that revision in the dependency pin. Assess applicable obligations before incorporating, distributing or deploying third-party code.
* [CAAclean at 1df402e](https://github.com/huanhuan233/CAAclean/tree/1df402e3dcf057fb11d3d3be1602a12e19f9b88b) supplied development observations. No general permission to redistribute its CAD files is assumed. The local comparisons use public source references, checked digests and derived measurements. Some fixture logs include failed runs. Verify individual provenance separately from the file format.
* [Catia_writer's findings](https://github.com/0ut5ider/Catia_writer/blob/333567e1c6267b7289ca16f5ae1a657edcd4cff1/FINDINGS.md#L219-L229) raise a licensing concern. Check the actual agreement for the intended use and any testing environment. These research notes provide no legal clearance.
* The Catia_writer repository contains `spur_gear.CATPart`, which the catpart-parser manifest marks as held-out. Do not open or analyze it. Check the manifest by SHA-256 before using any file from a linked repository.
* The CC0 dedications of K5.9, K5.11, K5.12 and K5.13 each cover only the specific digest in the sidecar file. Other generated files have no separate dedication.

## K9 shell controls and public development inputs

* [cadmpeg, CATIA V5 format specification, counted 03 61 roster](https://github.com/cadmpeg/cadmpeg/blob/685e11ec2e7d2be3f00c48c0735a3c7bd826aa79/docs/formats/catia.md#L1275) describes the member bit positions. The [H-048 survey](../formats/h048.md#byte-evidence) separately tests the trailing ff ff bytes observed in a different family.
* [catpart-parser dev manifest](https://github.com/MadManJohnSmith/catpart-parser/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/manifests/corpus-manifest.csv) supplies provenance for [five local observations](../state/h048_rosters.json). A shared CGM digest identifies two dependent revisions. The [reader](https://github.com/MadManJohnSmith/catpart-parser/tree/231d15444908726dcb8db1e288e9b5adbe409f4b) also provides the triangle decoder for [the full plate view](k9.html).

[H-165](../formats/h165.md) used the same pinned public development manifest,
filtered to the 394 SHA-256 values recorded by H-156. The edited copies
were regenerated in memory. Release counts come from the specification
stream. A [synthetic product descriptor](../tools/test_crosscheck165.py)
recreates the R20 identifier collision without any third-party part.

## Native R21 hole controls

* [CAAclean fixture description](https://github.com/huanhuan233/CAAclean/blob/1df402e3dcf057fb11d3d3be1602a12e19f9b88b/3DjiexiCAA/docs/CATIA_R21_NATIVE_HOLE_FIXTURES.md) documents the creation procedure, XY plane, hole origins, diameter, counterbore, Up To Last setting and circular Pocket. We compared [H-055](../formats/h055.md) against these published observations.
* [CAAclean native fixture manifest](https://github.com/huanhuan233/CAAclean/blob/1df402e3dcf057fb11d3d3be1602a12e19f9b88b/3DjiexiCAA/tests/fixtures/catia_r21/fixtures_manifest.json) identifies both SHA-256 digests and reports the updated volume. The stale fixture has no verified volume entry. The producer's CATIA session is external evidence.
* [cadmpeg DI-17](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7895316996) motivated the distinction between an unrelated sketch and a possible predecessor. [H-054](../formats/h054.md) defines the offset conventions used again here.

## Collaboration questions

### Repeated source selections in native files

[H-262 at ccebf99](https://github.com/MLYengineering/catre/blob/ccebf99cbbabd7c923159666afe356c480e2b0b5/formats/h262.md)
([PR #214](https://github.com/MLYengineering/catre/pull/214)) checks the
[H-258](../formats/h258.md) prediction against the two development
groups of [H-209](https://github.com/MLYengineering/catre/blob/5db6ab32d3ef91c274f5eeab4a98a72bf6764b41/formats/h209.md).
Both fingerprints match. The [H-190 reader](../tools/names190.py)
uses the ShortBrpLocation grammar discussed in the cadmpeg format
document. Comparing declared supports and ordered end limits separately
distinguishes two more candidate picks. No external reader or CATIA
session confirmed their geometry.

### A selection that survives sketch renumbering

[H-258 at 7b0fc82](https://github.com/MLYengineering/catre/blob/7b0fc82fae3d3d33cb41247badc48996361490f5/formats/h258.md)
([PR #207](https://github.com/MLYengineering/catre/pull/207)) supplies
a generated control for the FreeCAD reference direction and SolidCraft
topology questions below. A sketch line changes number and the same
nested face occurs in two different orders. Compare its endpoints and
the fillet axis after editing. The [cadmpeg face sense example](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-8284108458)
and [Cardis comparison limits](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-8291297443)
motivate a separate geometry check. No partner implementation was used
to certify the generated files.

### What to reuse and what to test

[January research guide](https://mlyengineering.github.io/catre/catpart-research.html) · [Reader exercise](../examples/interop/README.md#hole-position-before-and-after-conversion) · [Coordinate work in #18](https://github.com/MLYengineering/catre/issues/18)

On 1 January 2027 we reviewed these public source revisions alongside the results through [#125](https://github.com/MLYengineering/catre/pull/125). The links pin the code or documentation reviewed. They do not imply a run of the upstream application, an endorsement or a change to the versions used for earlier measurements. Keep the [dependency and data restrictions](#dependency-versions-and-data-rights) in place.

| Project and reusable component | What catre can check next | What a contributor to that project can take from catre |
|---|---|---|
| [cadmpeg · CATIA dialects and SolidCraft support](https://github.com/cadmpeg/cadmpeg/blob/5ca13d5d5291ef9017406138d77f4f24cacd39b3/docs/format-support.md) | Compare a CADIR dump with the sketch and constraint targets in the [K19/K20 exercise](../examples/interop/README.md#hole-position-before-and-after-conversion). Check dialect and units before comparing. Keep the [older adapter](../tools/axis178.py) tied to its measured version. | [#3938](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-8281144113) has the eight single-group Pads. Preserve separate Pad and Solid result status. [H-220 in #126](https://github.com/MLYengineering/catre/blob/2f642cac20a18c82a16434238dba7806b6ea1a73/formats/h220.md) adds a control where the naming report stays identical while cap spacing changes. |
| [Cardis · diff_versions](https://github.com/MadManJohnSmith/cardis/blob/6a730b6b6788d74627ba87c3000e65a43296895f/src/catpart/diff/version_diff.py) | Use the feature, parameter, constraint and mesh sections in a separate comparison environment. Keep unexplained spans visible. The current [AGPL licence](https://github.com/MadManJohnSmith/cardis/blob/6a730b6b6788d74627ba87c3000e65a43296895f/LICENSE) differs from the old parser pin. | The [A6/A7 comparison in #86](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-8280538414) separates identical stored faces from different Update outcomes. Add a report for the original, pending and updated states with separate dimension, curve and wall radii. |
| [pycatia · Part](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/mec_mod_interfaces/part.py) and [Measurable](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/space_analyses_interfaces/measurable.py) | For an authorized attended run, record current state, Update, then measure volume and center of gravity again after a restart. The macro member check still uses 0.11.1. | [Session 2](NATIVE-RUN-2.md) and [H-145](../formats/h145.md) supply controls. A moved hole can keep its volume. A changed thread depth can also keep its centroid. Read the actual dimension separately. |
| [CAAclean · producer sources](https://github.com/huanhuan233/CAAclean/tree/1df402e3dcf057fb11d3d3be1602a12e19f9b88b) | Compare the five [pinned sketch producers](../formats/h093.md) with the H-191 constraint types. Classify a circle by its actual operands, even if a radius can be measured. | Compare the [threaded and smooth cases](../formats/h065.md) against [H-212](../formats/h212.md). Report mode, table binding and pilot diameter separately. Plain thread dimensions cannot establish a standards-table designation. |
| [Catia_writer · research and verification notes](https://github.com/0ut5ider/Catia_writer/blob/333567e1c6267b7289ca16f5ae1a657edcd4cff1/README.md) | Use the history-survival questions to compare direct writing with a [CATScript construction](catscript-sketch-pad-hole.html). Use synthetic instructions only. | Test both [body ownership forms](../formats/h189.md) against [H-208](../formats/h208.md). Follow the sketch owner, previous result and current feature. Compare the first native editable dimension separately from an imported solid. |
| [FreeCAD · PartDesign Chamfer](https://github.com/FreeCAD/FreeCAD/blob/2b4abb39c41c529b855437431d84251bb18c8e19/src/Mod/PartDesign/App/FeatureChamfer.cpp) | Check the selected edge and both values of `FlipDirection` after recompute. Seven of eight [FreeCAD 26.3 exports](CAD.md#freecad) matched volume. The two-length chamfer differed. Treat direction as a testable cause. | The [exchange tests](../tools/cad/freecad.test.mjs) include a contradictory Pocket length and a solid fallback. Report the first feature that loses editability and measure each chamfer leg on its own face. |
| [SolidCraft · document model](https://github.com/tangency-labs/solidcraft/blob/ee833575b6051106fa44831dea7bc48b2ce135b7/crates/doc/src/lib.rs) and [sketch rank analysis](https://github.com/tangency-labs/solidcraft/blob/ee833575b6051106fa44831dea7bc48b2ce135b7/crates/sketch/src/lib.rs) | The [adapter](cad/js/solidcraft.js) writes `solidcraft/40`. Check migration before comparing a later schema. Try the same two hole sketches with construction geometry excluded consistently. | The [XZ orientation and mirrored-hole tests](../tools/cad/solidcraft.test.mjs) include a format-5 control. Reopen a generated file in SolidCraft itself, change one parameter and compare signed centers. The four local round trips still need that independent check. |

The browser already bundles [Open CASCADE, Pyodide and three.js](cad/vendor/README.md). Two paths using the same geometry kernel can check different constructions but share kernel behavior. Compare both material differences, the signed positions and the dimensions that should remain fixed. For independent STEP designs start with [input provenance and exclusions](#public-step-development-inputs).

### Existing discussions and earlier controls

The [December runs](NATIVE-RUN-2.md) cover one installation. The following earlier questions remain useful for reproducing the reader comparisons. Keep contributions in catre and check existing replies before proposing outreach.

| Project | Evidence we can compare | Useful independent contribution |
|---|---|---|
| [cadmpeg · reader update](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-8128720368) | The [Rust comparison](RETURNED.md#independent-reader-comparison) gave 7/7 Pad and 6/6 Pocket picks. A coordinated change to the member and roster escaped a two-copy check. The [native twin](../formats/h124.md) has four matching sketch IDs on 18/18 operation paths and no fifth entry in its body roster. | Can a reader compare the ProfileList member to the sketch header when the operation owns the sketch? Try a synthetic disagreement with the roster absent. |
| [Cardis · formerly catpart-parser](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-8128721707) | In the [three twin states](../formats/h124.md) the pending dimension reads 18 mm while the circle, wall and display still read R15. After Update the circle and wall read R18. | Report all three values separately for unchanged, pending and updated states. Name any value the reader cannot recover. |
| [pycatia #316](https://github.com/evereux/pycatia/issues/316) | [CATScript and SPA on MainBody](../state/native/2026-12-27-r21sp0/accept_report.txt) returned volume in m³ and centroid in mm. Converted volume changed from 172,131.42 to 169,021.24 mm³ and Z from 8.123195 to 8.180665 mm. The [restart report](../state/native/2026-12-27-r21sp0/accept_restart.txt) repeats the final values. | Review unit conversion and how the [Python adapter](ORACLE.md) distinguishes a missing centroid from a wrong reading. Live pycatia validation remains open. |
| [CAAclean #1](https://github.com/huanhuan233/CAAclean/issues/1) | The R21 threaded example has a Ø8.376 mm pilot to 15 mm and M10 × 1.5 to 10 mm. The [120° default](../formats/h069.md) can coexist with a flat floor. A [smooth control](../formats/h065.md) retains thread values. | Which ThreadType and StandardTable links survive switching a threaded Hole to smooth? An existing script description or redacted observation is enough. |
| [Catia_writer #2](https://github.com/0ut5ider/Catia_writer/issues/2) | The generated MechanicalTool lists the sketches in its body roster. In the [native HybridBody](../formats/h124.md) the Pad and Pocket own their sketches. Both describe the plate. | How would a replay implementation compare these paths without requiring identical rosters? A synthetic ownership graph would help. |

[Contribute a test](../CONTRIBUTING.md#first-contributions) or [describe a counterexample](https://github.com/MLYengineering/catre/issues/new?template=research.yml). Include the reader version, expected invariant, observed value and a negative control. Keep inputs and private returns local. The historical dependency pins and data rights above still apply.

### Reader and fixture comparisons

**H-168 · One face name changes at fixed geometry.** On the
[synthetic R21 control](../formats/h168.md#one-byte-changes-the-parent)
[cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
resolves the through Hole's lower face to the end of the Pocket.
Changing one history parent selects the entrance last modified by the
second blind Hole. The Rust geometry and model agree in both cases.
Separate cuts use OCP 7.8.1.1. The optional parser at 231d154 supplies
the independent display triangles. The fixture is synthetic. No native
solver result follows from these checks.

**H-166 · Rectangular profile and separate Hole limits.** On the
[synthetic mounting plate](../formats/h166.md), [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
reads the rectangular sketch pick, dimension endpoints, opposite
edges and three positioned Hole extents. The optional parser at
231d154 independently decodes both meshes. OCP 7.8.1.1 uses separately
constructed cuts to compare the solid, corners and rims. None of these
readers establishes that CATIA will solve the edited sketch.

**H-163 · Matching an arc to its neighbors.** The [two-byte control](../formats/h163.md#two-changed-bytes)
exchanges the two edge identifiers of one flat floor in a synthetic
R21 plate. [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
retains the two changed source references. The remainder of the
compared design, geometry and model agrees and `check --json` has no
findings. The pinned catpart-parser 231d154 returns the original 200
points and 396 triangles. Compare the incident wall and floor, even
for two arcs of the same radius and center. This tests an additional
consistency rule on our own generated layout. Native behavior is open.

**H-162-blind · Choosing the active limit.** On [18 generated R21
states](../formats/h162-blind.md), [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
resolved all 48 Hole occurrences, including 12 blind cuts. Follow the
limit link when two depth literals agree. In the example the active
depth is row 136 and the detached default is row 130. The Rust check
covers interpretation of the saved specification. It establishes no
native update behavior.

**H-162-holes · Selecting by owner after middle removal.** On [24 generated
R21 states](../formats/h162-holes.md), [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
resolved all 60 Hole positions, diameter owners and offset pairs. A
synthetic Pocket example uses `32 CC 00 00 00` for `VPGlobal` before
removal and `FD` after. This is a reproducible writer control for the
[earlier selector discussion](https://github.com/cadmpeg/cadmpeg/issues/3938).
It does not establish a native saving convention or a reader defect.

**H-159 companion · Tracking the surviving Hole.** [The two removal choices](../formats/h159-survivor.md#serial-numbers-can-change-owners)
are synthetic R21 documents. [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
resolves the selected diameter, alias, signed position and both distance
constraints on 96 states. Its neutral feature ID repeats across the
two possible single-Hole files for each of 12 pairs. Use a source
comparison for identity across revisions. No defect in a file-local
identifier is inferred. The separate solid uses Open CASCADE 7.8.1.1.

**H-159 · After removal.** [The two stale serial controls](../formats/h159.md#stale-diameter-controls)
use synthetic R21 bytes. [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
reads the expected Hole parameters in 24 valid states. Reusing an old
serial for a missing object or a different type loses the second diameter
without a finding. These observations apply to the pinned build only.

**H-158 · Repeated through Holes.** [The signed two-Hole control](../formats/h158.md#one-byte-diameter-control)
compares cadmpeg 1fed334 parameter ownership with the generated object
and its roster. A wrong serial changes the selected diameter with the
mesh intact. On the equal pair, swapping two wall descriptors also
preserves the mesh returned by catpart-parser 231d154. Open CASCADE
7.8.1.1 measures the six circular edges on an independent solid.

**H-157 · Rebinding the Hole.** [One byte in the CC0 K20 control](../formats/h157.md#one-byte-predecessor-control)
redirects the end limit to the wrong solid while keeping the Hole after
the Pocket. Tested with [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae).
The later [ordering code](https://github.com/cadmpeg/cadmpeg/blob/75016ca6e33b50b66fb31b64339c33950b05e58f/crates/cadmpeg-codec-catia/src/design_v11/tree.rs#L732-L757)
is a source reference only. [Open CASCADE](https://dev.opencascade.org/)
via cadquery-ocp 7.8.1.1.post1 supplies a separate geometric reference
for the [M6 checks](M6.md), with no CATIA runtime.
[One-byte control shared in cadmpeg #3938](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-8232467744).

28 December 2026

**Offline display.** The [6 mm through-Hole experiment](https://github.com/MLYengineering/catre/blob/00e5908f9705427c7e3f71f1d31ebdee83c9b84c/formats/h137.md)
in [PR #62](https://github.com/MLYengineering/catre/pull/62) changed 19
triangle index bytes after moving the Hole. The repaired and broken meshes
had the same volume and centroid. The [cadmpeg comparison](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-8150482002)
shows where to read the embedded triangles directly. On the source,
failed translation and repair, cadmpeg 3f7773e and catpart-parser 231d154
agreed on 384/384 oriented triangles per display. The Python reader
retained one warning for four inferred loops. The separate solid measurement
missed both crossings.

**Binary editing and the resolution of diff reports.** On the CC0 K5.13
input, [H-152](../formats/h152.md#a-reproducible-limit-of-chunk-comparisons)
changes the driving radius with and without a nearby constraint flag.
The [pinned reader](https://github.com/MadManJohnSmith/cardis/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/src/catpart/diff/version_diff.py#L122-L173)
reports the same 64-byte region in both cases. Keep an exact check on
the intended bytes alongside the region diff.
[Reproducer shared with Cardis](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-8223561393).
Synthetic input only. No CATIA or external patcher was run for this comparison.

**Synthetic control for readers.** The [five-point example shared with Cardis](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-8150485664)
uses no CAD input. Run this from the repository root with Python 3.11+.
The bottom and sides of a 1 mm high prism stay fixed. Only the starting
vertex of the top polygon changes. The first top fan has signed areas
6, −4 and 8 mm². The second has 2, 2 and 6 mm². Both pass the directed
edge check, with a volume of 10 mm³ and centroid (2.2, 1.4, 0.5) mm.
The negative signed area flags the inverted triangle. To check for the
[crossing shown in the illustration](https://mlyengineering.github.io/catre/#display),
test the diagonal from point 1 to point 4 against edge 2–3 (zero-based).
They intersect at (2, 2) mm. The repaired fan omits that diagonal.

```python
from examples.interop.mesh_centroid import measure

xy = [(0, 0), (4, 0), (4, 4), (1, 1), (0, 4)]
points = [(x, y, z) for z in (0, 1) for x, y in xy]

def fan(i):
    route = [(i + j) % 5 for j in range(5)]
    return [(i, a, b) for a, b in zip(route[1:], route[2:])]

shell = [(c, b, a) for a, b, c in fan(3)]
for i in range(5):
    j = (i + 1) % 5
    shell.extend([(i, j, j + 5), (i, j + 5, i + 5)])

for pivot in (1, 3):
    cap = [(a+5, b+5, c+5) for a, b, c in fan(pivot)]
    areas = []
    for i, j, k in cap:
        x, y, _ = points[i]
        u, v, _ = points[j]
        s, t, _ = points[k]
        areas.append(((u-x)*(t-y) - (v-y)*(s-x))/2)
    print(pivot, areas, measure(points, shell + cap))
```

**Sketch support and document catalogs.** [H-151](../formats/h151.md)
checks the catalog behind the
[cadmpeg face traversal](https://github.com/cadmpeg/cadmpeg/blob/9fc96ea4f96f1268e419d31935aef99bfadc4d25/docs/formats/catia.md#L3661-L3725).
In the H-083 CAAclean development set, all 15 files with BrepAccess
types have the matching symbol. In synthetic K7, adding it changes
none of the design, geometry or model output of cadmpeg 1fed334.
[Reproducer shared in cadmpeg #3938](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-8220420922).
The extra locator has no native verdict.

**A control for stale geometry reports.** In [H-147](../formats/h147.md) a single byte changes the generated M10 thread depth from 10 to 12 mm. [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae) reads the new depth and the unchanged nominal diameter under the same owner. The body and display are both current despite identical bytes. Compare with E27/E28, where unchanged geometry really is stale. [Reproduce with generated inputs](../tools/test_split147.py). Offline only.

**Fixture check for [CAAclean #1](https://github.com/huanhuan233/CAAclean/issues/1).**
After the unrelated 6 mm through-Hole move, the [thread records](../formats/h061.md)
and [metric classification](../formats/h065.md) of all five Holes still
matched their original values. EA 182 retained its M10 × 1.5 table binding.
EA 228 remained smooth despite matching nominal diameter, pitch and
thread depth. Flipping only the ThreadType mode on either Hole before
and after the move gave four conflicts out of four. The checks share
code. This does not resolve the native creation order.

To reproduce, use the [tested revision](https://github.com/MLYengineering/catre/blob/00e5908f9705427c7e3f71f1d31ebdee83c9b84c/tools/repair137.py)
with the pinned reader and authorized local H-048 inputs. No files are written.

```python
import os
from pathlib import Path
from tools import k16, repair137, shift135, table61

source = next(shift135.inputs(Path(os.environ["CATRE_DEV48"])))
model = shift135._move(source, repair137.TARGET)
moved, _ = repair137._rebuild(source, model)

def probe(raw):
    e = k16.Experiment(raw)
    return {i: (table61.evidence(e, i), k16.metric(e, i)) for i in e.group("Hole")}

records = probe(source)
assert len(records) == 5 and records == probe(moved)
assert records[182][1]["name"] == "M10" and records[228][1] is None
for raw in (source, moved):
    for i in (182, 228):
        control = bytearray(raw)
        control[records[i][0]["thread"]["span"][1] - 2] ^= 3
        try:
            k16.metric(k16.Experiment(bytes(control)), i)
        except ValueError as exc:
            assert str(exc) == "thread and table conflict"
        else:
            raise AssertionError("contradictory thread state accepted")
```

**Native observations for [pycatia #316](https://github.com/evereux/pycatia/issues/316)
and [Catia_writer #2](https://github.com/0ut5ider/Catia_writer/issues/2).**
On one V5R21 SP0 installation, the [K5.13 CATScript](../examples/accept/K5_accept.CATScript#L287-L288)
queried SPA on MainBody. With the new radius pending, the dimension read
18 mm while the circle still read 15 mm. The volume and centroid also
remained at their old values. After Update and the reported restart,
volume was 169,021.24 mm³ and centroid Z was 8.180665 mm. The
[reports](NATIVE-RUN-1.md) cover CATScript. Live pycatia validation
remains open. For replay comparisons the [native twin](../formats/h124.md)
showed how to follow the sketch through its owning operation when the
body roster lists only Pad and Pocket. The separate Hole display repair
has no native verdict.

## Mixed measurements before restart

[H-148](../formats/h148.md) tests a different gap from the restart controls below. Removing only the E27 centroid **after plain Update** leaves its constant volume. A later match after touch cannot decide which action first reached the target. The [synthetic replay](../tools/test_rebuild148.py) tests all 31 mixed edits without starting CATIA. This is a correction to catre's interpretation of reports. It establishes no behavior of pycatia, the file readers or CATIA itself.

## Session 2 restart controls

**Offline report test, 29 December 2026.** At [2d0e83a](https://github.com/MLYengineering/catre/tree/2d0e83acb575ebf910dc35764186169aef4a1d2b),
the [reader](https://github.com/MLYengineering/catre/blob/2d0e83acb575ebf910dc35764186169aef4a1d2b/tools/session2.py#L661-L704)
compares the signed centroid only when it can read all three components.
The [macro](https://github.com/MLYengineering/catre/blob/2d0e83acb575ebf910dc35764186169aef4a1d2b/examples/session2/K_session2.CATScript#L1340-L1358)
can report a volume and an unmeasurable centroid together. The test below
uses only synthetic reports. Run it at that revision from the repository root.
It starts no CAD application. Each trial changes only the fresh observations
on one side of all 32 pairs. The other side and completion flags stay fixed.

```python
from tools.test_session2 import report_text
from tools.session2 import PAIRS, parse_report, judge

for side in ('n', 'o'):
    for mode in ('clean', 'stale', 'missing', 'unmeasurable'):
        obs = parse_report(report_text())
        for key, pair in PAIRS.items():
            if mode == 'clean':
                continue
            prefix = f'f_{side}_{key.lower()}.fresh.'
            old = pair['original']
            obs[prefix+'volume'] = str(old['volume_mm3'] * 1e-9)
            obs[prefix+'cog'] = ' '.join(map(str, old['centroid_mm']))
            if mode == 'missing':
                del obs[prefix+'cog']
            if mode == 'unmeasurable':
                obs[prefix+'cog'] = mode
        held = judge(obs)['pairs']['hold_after_restart']
        print(side, mode, len(held), held if mode != 'clean' else '')
```

| Fresh observations on the selected side | Pairs counted as holding after restart, on either trial |
|---|---|
| Clean control | 32/32 |
| Original volume and original centroid | 1/32, E14 |
| Original volume, centroid absent or unmeasurable | 4/32, E14, E27, E28 and E32 |

For E27, E28 and E32 require the signed centroid or a direct position
measurement on each reopened part. A missing measurement leaves the move
unverified. E14 changes neither volume nor centroid. Check the tapped Hole's
ThreadDepth (10 → 12 mm) and the unchanged Ø8.376 × 15 mm pilot.
See the [edit manifest and limits](../formats/h144.md#which-dimensions-to-attempt).
These are evidence requirements for review, not native test results.

### Which sketch carries the offset?

In all four generated E27/E28 files (originals and editor outputs),
Hole 93 links to positioning Sketch 82 and separately to Profile 106.
The [pycatia Hole wrapper](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/part_interfaces/hole.py)
inherits [SketchBasedShape.Sketch](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/part_interfaces/sketch_based_shape.py).
That makes the member plausible. Which sketch CATIA exposes remains open.
E32 uses a Pocket, with the [vertical axis driving X](../formats/h052.md).

A distance of 35 mm can match two constraints. Run this separate
[synthetic K20 control](../tools/k20.py) with the normal project dependencies.

```python
from tools import k20

base = k20.build('equal')
for constraint in (118, 120):
    changed = k20.drive(base, constraint, 30)
    print(constraint, k20.check(changed)['point']['xy'])
```

Constraint 118 gives (−30, −35) and 120 gives (−35, −30) mm. A reader
should resolve the axis and point before choosing a driver. The actual
E27/E28 inputs start with distinct magnitudes of 55 and 25 mm.
An independent reader can help by reporting the two target pairs and
their signed coordinates on this synthetic control in [catre #1](https://github.com/MLYengineering/catre/issues/1).

## Technical discussions

These are open questions we raised with other projects. A link records a question, without implying an endorsement or a successful test. Please report measurements in [catre #1](https://github.com/MLYengineering/catre/issues/1) to keep the results together.

| Project | Question | Reproduce or inspect |
|---|---|---|
| [catpart-parser radius comparison](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-7893557753) | Can a read-only decoder distinguish a stale LENGTH from an updated circle? | [Paired fields and spans](../examples/interop/) |
| [cadmpeg four-Pad comparison](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7893561209) | Can a second reader recover four profile uses in order? | [Expected serial triples](../examples/interop/expected.json) |
| [catpart-parser #86](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-7839936284) | Which measurements can we share across native regeneration tests? | [Edit, update, save and reopen](CATIA-TESTING.md#circle-test) |
| [pycatia #316](https://github.com/evereux/pycatia/issues/316) | Which SPA reference is reliable for volume and centroid after a restart? | [Attended script](ORACLE.md) |
| [cadmpeg #3938](https://github.com/cadmpeg/cadmpeg/issues/3938) | Can a feature-to-profile link help distinguish sketch ownership in DI-17? | [Inspect the two examples](../README.md#inspect-two-catpart-files-without-catia) |
| [Catia_writer #2](https://github.com/0ut5ider/Catia_writer/issues/2) | What would distinguish a natively replayed sketch from one written directly? | [Native control](CATIA-TESTING.md#native-control) |

## Source material for reading and writing

| Source | What we used it for | Where to check our work |
|---|---|---|
| [MadManJohnSmith / catpart-parser at 231d154](https://github.com/MadManJohnSmith/catpart-parser/tree/231d15444908726dcb8db1e288e9b5adbe409f4b) | Python baseline for recognized parameter slots, feature scans and lossless container work. See the [exact dependency](../requirements.txt). | [API adapter](../catre/api.py) and [container adapter](../catre/container.py) |
| [Container format index](https://github.com/MadManJohnSmith/catpart-parser/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/docs/format/README.md), [header](https://github.com/MadManJohnSmith/catpart-parser/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/docs/format/header.md), [trailer](https://github.com/MadManJohnSmith/catpart-parser/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/docs/format/trailer.md) | Starting assumptions for boundaries and consistency checks. | [Probe](../tools/container_probe.py), [R21 controls](../state/r21_trial.json) |
| [Parametric records](https://github.com/MadManJohnSmith/catpart-parser/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/docs/format/parametric-records.md) and [dyn-811 stale edits](https://github.com/MadManJohnSmith/catpart-parser/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/docs/evidence/2026-12-14-dyn-811-stale-parameter-edit.md) | Why a successful read-back must be separated from a rebuilt feature. | [H-001](../hypotheses/H-001.md), [H-016](../hypotheses/H-016.md) |
| [Public input manifests](https://github.com/MadManJohnSmith/catpart-parser/tree/231d15444908726dcb8db1e288e9b5adbe409f4b/manifests) | Provenance and hashes for source documents. Availability does not imply redistribution permission. | [Acquisition code](../tools/fetch_manifest.py), [sample file IDs](../state/h005_files.csv) |
| [cadmpeg project, CATIA V5 format specification](https://github.com/cadmpeg/cadmpeg/blob/8990143fc3ebbd44343fde4b3e34f1cc4818b9c2/docs/formats/catia.md) and [layout tables](https://github.com/cadmpeg/cadmpeg/blob/8990143fc3ebbd44343fde4b3e34f1cc4818b9c2/docs/layouts/catia.md) | Geometry records, widths, byte order and stream interpretation. The specification credits the cadmpeg project under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The experiment summaries here are our own. | [H-020 to H-025](RESEARCH.md#document-and-solid-construction), [H-044 edge observations](H044.md) |

## Cross-checks and alternative approaches

* [cadmpeg 0.7.8](https://github.com/cadmpeg/cadmpeg/releases/tag/v0.7.8) was the independent translation path used in the later geometry trials. [H-039 and H-044](RESEARCH.md#display-and-the-limits-of-independent-readers) include failures that a command exit code missed.
* [CadQuery](https://github.com/CadQuery/cadquery) and [Open Cascade Technology](https://github.com/Open-Cascade-SAS/OCCT) provided STEP solid checks and boolean comparisons. They assess translated geometry. They cannot execute a CATIA sketch.
* [0ut5ider / Catia_writer, findings](https://github.com/0ut5ider/Catia_writer/blob/main/FINDINGS.md) presents a skeptical view of direct writing. Compare its feasibility arguments with our narrower R21 examples and the unresolved native editing test.
* [BinaryInferno, NDSS 2023](https://www.ndss-symposium.org/wp-content/uploads/2023-131-paper.pdf) is methodological background for inferring fields from multiple observations. It was not used as a CATPart decoder.
* [pycatia](https://github.com/evereux/pycatia) is used by the experimental [attended Windows test](ORACLE.md). Live COM behavior is unverified. A [manual protocol](CATIA-TESTING.md) is also available.

[H-253 at c320ccd](https://github.com/MLYengineering/catre/blob/c320ccdc97f1d6f9494daee1bd3e4746fb3cf67c/formats/h253.md)
uses [the observed R21 limit rows](https://github.com/MLYengineering/catre/issues/18#issuecomment-8303675072)
and synthetic profiles based on the CAD naming tests. [PR #203](https://github.com/MLYengineering/catre/pull/203)
checks both arcs between two walls and both pieces of a straight edge in offline rebuilds.

## How to cite a result

Link the commit, experiment ID, measurement file and exact sample denominator. Report the external reader version separately from the commit of its documentation. Record the CAD release only when it is known. The early research records in [hypotheses](../hypotheses/) and [state](../state/) are primary project evidence. The [H-044 study](H044.md) links to the [measurement data](../state/h044.json) and audit code.

## Native test adapter

The optional [pycatia 0.11.1 package](https://pypi.org/project/pycatia/0.11.1/) provides the Windows COM wrappers. The [oracle](ORACLE.md) was designed against the following source snapshot. It remains unverified on a live installation.

* [Constraint enums](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/enumeration/enums.py) and [constraint properties](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/mec_mod_interfaces/constraint.py) distinguish the automation radius enum 14 from our binary type descriptor 44.
* [Circle2D](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/sketcher_interfaces/circle_2D.py) supplies local center and radius. [SPA Measurable](https://github.com/evereux/pycatia/blob/779ecc2ecfc4d1a0f4f5bffe8d40341715073e74/pycatia/space_analyses_interfaces/measurable.py) provides volume in cubic metres and the centroid. Some wrapper calls use CATIA's system service for array access.
* [catpart-parser issue 86](https://github.com/MadManJohnSmith/cardis/issues/86) asks about stale geometry after a parameter patch. Editing a dimension inside CATIA tests a separate path.
* The [twin macro](TWIN.md) uses 53 automation members. Each was looked up in the pycatia 0.11.1 wrapper that documents it. The lookup checks names and three enumeration values. It is no substitute for a live run. See [H-096](../formats/h096.md).

## Public STEP development inputs
[H-178-step](../formats/h178-step.md) used local, unmodified STEP inputs.
The notices below identify upstream repository terms. Check the rights
to each model separately for your use. No original files, derived CAD
models or author metadata accompany the measurements.

The fixed group used all `.stp` and `.step` files, ignoring case,
up to 80,000 bytes under these directories at the linked revisions.

| Upstream | Directory | Count | Repository notice |
|---|---|---:|---|
| [Gmsh mirror](https://github.com/live-clones/gmsh/tree/122b00ddc4b2dadb0cf4e6de0b070678c977e8ae/benchmarks/autoextrude) | benchmarks/autoextrude | 15 | GPL v2 or later with exception |
| [Elmer](https://github.com/ElmerCSC/elmerfem/tree/c75b8792b50df68d019ef22d8e8d98cc2c391c1f/ElmerWorkflows/FreeCADBatchFEMTools/tests/stepfiles) | FreeCADBatchFEMTools/tests/stepfiles | 1 | GPL v2 |
| [trimesh](https://github.com/mikedh/trimesh/tree/87548dfe8c31cc4d084ebb75873c43290f2bddf4/models) | models | 4 | MIT |
| [cad_to_dagmc](https://github.com/fusion-energy/cad_to_dagmc/tree/e7b9510aa1761e9ad43e4bf796fe26fecace79be/tests) | tests | 4 | MIT |

The separate targeted group contains ten files. Use a separate input
directory so the two denominators stay visible.

* [M3-CRETE](https://github.com/sunnyday-technologies/M3-CRETE/tree/ef5c8958902a5ce5ad09cc918b29d2d7a641da43/CAD/Advanced/Plates), CERN-OHL-W-2.0. Joining Strip Plate 2 Hole and 3 Hole, both STEP.
* [CamCraftLabs](https://github.com/mkinney/CamCraftLabs/tree/f848eae0df88890da03eeba0b1e004ff46a845ef/data/mold), Apache-2.0. The STEP files `parts/hole`, `parts/hole_edge` and `test-parts/{hole_edge_far,holes_mixed,holes_apart,holes_close}`. Also [through_holes.step](https://github.com/mkinney/CamCraftLabs/tree/b37816e4c3e9a9798fd719a7e5accc1264eaddf1/data/machinability/parts) at the separate revision.
* [Radboud FUS measurement kit](https://github.com/Donders-Institute/Radboud-FUS-measurement-kit/tree/9ea450d8f22042f6dcfe7d452cbf5e85add7933e/SonoRover%20One/hardware/Step), MIT. The stop block STEP ending in `87-stop block.STEP` is the unresolved-reference control.

The [independent adapter](../tools/axis178.py) consumes the JSON from
[cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae).
The R21 reference checks use the [published H-176 aggregates](../state/h176.json).

### Whole component checks for H-180

Local geometry comparisons only. Links identify the inputs and repository
notices. The sample was selected during development. No original or rebuilt
third-party models are included here.

* [Modulathe v2 head plate](https://github.com/kachurovskiy/modulathe/blob/12fb197bc0caeaf15062fc1c5869d2be6af981cf/v2/step/Head-Plate.step), FreeCAD, OCCT 7.8, MIT repository. 34,120 bytes, SHA-256 `8986bd93be9b6459c2ae8c32f58b4576c63ae552d61cae95fd57254c8d11ab0e`. Separate from both H-178-step groups.
* [OpenWorkstation, OpenBuilds library](https://github.com/SebastianEggert/OpenWorkstation_hardware/tree/d0669b64a01a182b8d977d9daba7d86911306e9d/OpenBuilds/STEP%20Parts%20Library%201/8%20-%20Plates), Joining Strip Plate 3 Hole. CC BY-SA 4.0 repository. Same geometry as the M3-CRETE three-Hole strip. No extra independent design counted.
* [PixiePlacer Z-axis riser](https://github.com/PixiePlacer/PixiePlacer/tree/87bffc013bbd635a1baa26d848d688d89592b233/Hardware/4.%20Z-Axis/Manufacturing%20Files%20Z-Axis_Mounting_Plate), CC0-1.0 repository. [H-181](../formats/h181.md) uses `Z-Axis_Riser_Block.step`, SHA-256 `77ee72926f4f65e7b130ec308e11c5b3b198ce23ce59afc8d8d8589196fe9212`. [H-184](../formats/h184.md) combines those streams with the sketch and four positioned Holes in one offline CATPart.
* [Rotor arm connector plate](https://github.com/antonjan/CNC-Plasma-Cutter/tree/a9d2e0664886f2cb3f68af0ae22341def1e6a88e/CNC%20Plate%20Step%20Files), GPL-3.0 repository. Neutral reconstruction only.
* [CamCraftLabs](https://github.com/mkinney/CamCraftLabs/tree/f848eae0df88890da03eeba0b1e004ff46a845ef), Apache-2.0. Neutral controls at `data/machinability/make-it/holes/wall_hole.step` and `crates/make-parametric-plugin/replay/plate.step`.

The other H-180 tests reuse the [two STEP groups above](#public-step-development-inputs).

### Antenna rotator back plate

[SuperAntennaz](https://github.com/YohanHadji/SuperAntennaz/tree/436c490bd300e56e94dcd91bab36b4b11235b599),
[GPL-3.0 repository notice](https://github.com/YohanHadji/SuperAntennaz/blob/436c490bd300e56e94dcd91bab36b4b11235b599/LICENSE).
[H-215-transfer](../formats/h215-transfer.md) uses two public revisions
of one component locally. [V0.3](https://github.com/YohanHadji/SuperAntennaz/blob/436c490bd300e56e94dcd91bab36b4b11235b599/Separated%20Parts/V0.3/Back_Plate.step)
is the source and [V0.2](https://github.com/YohanHadji/SuperAntennaz/blob/436c490bd300e56e94dcd91bab36b4b11235b599/Separated%20Parts/V0.2/Back%20Plate.step)
is the known reference for the reverse edit. See [SHA-256 and measurements](../state/h215-transfer.json).
[H-218](../formats/h218.md) reuses the fitted specification and tests
the saved body in four states with the readers from
[#121](https://github.com/MLYengineering/catre/pull/121) and
[#126](https://github.com/MLYengineering/catre/pull/126). The comparison
to the source remains negative. Only synthetic controls are part of
the test suite. No original or
reconstructed third-party CAD model is included.

### Public transfer sample

[H-221](../formats/h221.md) records 61 distinct public STEP digests
and [repository commits and notice locations](../state/h221.json).
Repository notices describe the sources. They do not establish the
licence of every contributed file. No model or derivative is included.

[H-251 at 309a792](https://github.com/MLYengineering/catre/blob/309a7928d99ad121c28e8e0973a03726722a44f1/formats/h251.md)
uses [Astra’s synthetic shaft and independent volume prediction](https://github.com/MLYengineering/catre/issues/18#issuecomment-8302648700).
The two controls share a profile. [PR #200](https://github.com/MLYengineering/catre/pull/200)
tests the feature references after two edits and the geometry of separate stored solids offline.

[H-254](../formats/h254.md) reuses the [H-221 manifest](../state/h221.json).
The four-corner through-drilled subset is A20, A28, A29, A31, D02, D03
and D04. The edit replay uses A20 and A28 from SolidWorks 2014 and
D04 from Autodesk Translation Framework. All are earlier inputs.
The [cadmpeg revision used for H-242](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
checked the Hole bindings. Only aggregate measurements and independent
synthetic controls are included. No partner verified a native edit.

[H-252](../formats/h252.md) uses the A20 Open Rail gantry plate from
the same H-221 manifest and repository revision as A19. The six states
share one STEP input. Only measurements and unrelated synthetic test
geometry are supplied. cadmpeg 1fed334 checked Hole selections and
catpart-parser 231d154 checked the display separately. Neither reader
establishes native regeneration.

[H-238](../formats/h238.md) uses A27 and A18 from
[M3-CRETE at ef5c895](https://github.com/sunnYday-technologies/M3-CRETE/tree/ef5c8958902a5ce5ad09cc918b29d2d7a641da43)
under the same repository notice. [H-242](../formats/h242.md) uses A19
from that commit, a SolidWorks 2014 STEP export. Its five states share
one source. The [synthetic controls](../tools/test_stand_part242.py)
use different dimensions, positions and slot directions. Only the
digests, aggregate results and independent synthetic tests are shared.
[cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
reads each distinct profile. The 231d154 display reader exposed a
64-run cap limit. Neither check establishes CATIA regeneration.
The [Corpus observation on side bytes](https://github.com/MLYengineering/catre/issues/18#issuecomment-8286200500)
also exposed [44 reversed plane annotations](../formats/h238.md#a-correct-triangle-can-carry-the-wrong-face-side)
in five generated documents with matching triangles. The slotted
writer now carries each face side from the shell.

[H-231](../formats/h231.md) uses A14 and A15 with A16 as the earlier
control from [M3-CRETE at ef5c895](https://github.com/sunnYday-technologies/M3-CRETE/tree/ef5c8958902a5ce5ad09cc918b29d2d7a641da43).
The repository carries a CERN-OHL-W-2.0 notice. Compare each STEP
digest with [the manifest](../state/h221.json). The
[equal-moment test](../tools/test_sides_part231.py) uses a separate
synthetic octagon. The source parts stay local.

[H-228](../formats/h228.md) reuses A29, A28 and A16 from
[M3-CRETE at ef5c895](https://github.com/sunnYday-technologies/M3-CRETE/tree/ef5c8958902a5ce5ad09cc918b29d2d7a641da43)
(CERN-OHL-W-2.0 repository notice). Check the three STEP digests
against the H-221 manifest. The [separate Hole constraint control](../examples/interop/hole_axis228.py)
uses only synthetic dimensions and runs in memory.

[H-222](../formats/h222.md) reuses B09,
[Source Robotics, Jaw_plate.STEP](https://github.com/Source-Robotics/SSG-48-adaptive-electric-gripper/tree/d2b5f6a081e678145433f531055852dfdb2a6641/STEP%20files/Jaws)
(CERN-OHL-S-2.0 repository notice), and B10,
[FSund, rotaryencoder-plate.step](https://github.com/FSund/pteron-keyboard/blob/f89f207e0c58a1c0975aae33f042d84e285a3423/case/38key/stls/rotaryencoder-plate.step)
(CC-BY-SA-4.0 repository notice). Verify the H-221 digests locally.
Only measurements and synthetic tests are published here.

* A covers the existing STEP inventories of 4Pi-SMS CAD-files,
  M3-CRETE and Radboud FUS. Match plate, bracket, brace or block in
  the basename, ignoring case. Exclude the two H-178-step joining
  strips and the stop block. These inventories may omit other files.
* B starts with 141 previously inventoried files with pinned paths.
  93 had a matching repository notice at the recorded commit. After
  digest deduplication 88 remained. Require one MANIFOLD_SOLID_BREP
  (82), at least six planes, at least one cylinder and no toroidal
  or conical surface (35). Exclude 13 previous or sibling examples
  and nine example, teaching or test paths. No assembly is split.
* C selects six candidates by public hardware provenance, file
  names and STEP entity counts. A seventh hit matched B09 by digest.
  The two eight-turn examples are the
  [CUAV](https://github.com/goodrobots/devFrame/tree/c9938178f9b1a9a901f1514f938382c84368daa1/step/Accessory%20Mounts/CUAV)
  and [Seeed](https://github.com/goodrobots/devFrame/tree/c9938178f9b1a9a901f1514f938382c84368daa1/step/Accessory%20Mounts/Seeed)
  flat mounts in [devFrame](https://github.com/goodrobots/devFrame/blob/c9938178f9b1a9a901f1514f938382c84368daa1/README.md).
  D keeps the last four results of this directed search separate.
  Neither group changes the A+B denominator.

## Joint reader experiments

* [catpart-parser #86, maintainer response](https://github.com/MadManJohnSmith/cardis/issues/86#issuecomment-7841082432) proposed the three-copy protocol. [Version diff source](https://github.com/MadManJohnSmith/catpart-parser/blob/d975746e790d25feed9e0442ff8ce6439ab4584a/src/catpart/diff/version_diff.py) and [schema](https://github.com/MadManJohnSmith/catpart-parser/blob/d975746e790d25feed9e0442ff8ce6439ab4584a/src/catpart/schema/version-diff-v1.json) define the upstream comparison in [H-049](../formats/h049.md). The historical reader pin in requirements.txt stays unchanged.
* [cadmpeg #3938, maintainer response](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7842472074) identifies shared sketches, sub-selection, other bodies and replacement as ambiguity cases. The new [incidence tests](../tools/test_bridge49.py) exercise graph analogues. No native fixture or cadmpeg run is implied.
* [cadmpeg, CATIA V5 format specification, section 7.4](https://github.com/cadmpeg/cadmpeg/blob/825d89f5bf70157b81832990a626dffcfbe53404/docs/formats/catia.md#74-7c0b-visualization-value-blocks) documents the group grammar and the value packets of the `7C0B` value block, licensed CC BY 4.0. [H-100](../formats/h100.md) walks 913 public parts with it, adds four inline markers and a counted list, and counts the ordinal base that its [open item DI-30](https://github.com/cadmpeg/cadmpeg/blob/825d89f5bf70157b81832990a626dffcfbe53404/docs/formats/catia-open-items.md) asks for.

### Direct line–arc tangency in R21

[H-214](../formats/h214.md) uses [H-191](../formats/h191.md) to read
the actual rows. [cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae)
agrees on all 20 new distances and 20 side directions across five
states. Its current status also holds for a square with duplicate
width. This control distinguishes an up-to-date record from a fully
constrained sketch. The separate [H-206 reader at c244b54](https://github.com/MLYengineering/catre/blob/c244b54125217f6129472d1ecf1f094f7aab2193/tools/brep206.py)
confirms all five volumes offline.

[H-200](../formats/h200.md) uses the same public riser and the
[H-186 traversal](https://github.com/MLYengineering/catre/blob/8119061f9db4a59fc169c3c1e83c118cb026814a/tools/outline182.py#L71-L110).
cadmpeg 1fed334 agrees on 32/32 ordered references over four states.
A synthetic duplicate in both lists remains geometrically smooth.
Only the assumed one-relation-per-junction contract exposes the gap.
For the [H-195 ordering control](https://github.com/MLYengineering/catre/pull/87#issuecomment-8279096142),
the largest ID survives a permutation that breaks roster agreement.
Neither observation establishes a native update rule.

[H-185](../formats/h185-tangency.md) compares the two ordered operand lists with
[cadmpeg's constraint reader at 1fed334](https://github.com/cadmpeg/cadmpeg/blob/1fed3346eac4a45d8a6cb8d328f78701f07c82ae/crates/cadmpeg-codec-catia/src/sketch/constraints.rs#L674-L690).
The synthetic control changes just one serial in `blocs`. A second
control shortens a line by 1 mm without moving its supporting line.
These are offline probes of different questions. A correct relation
can apply beyond a trim, whereas two disagreeing lists need review.
The public subset uses the H-156 development selection and the R21
release in the [pinned manifest](https://github.com/MadManJohnSmith/cardis/blob/231d15444908726dcb8db1e288e9b5adbe409f4b/manifests/corpus-manifest.csv).

### Same display, different solid

**31 December 2026 · offline comparison with one reported V5R21 SP0 session.**
The [four synthetic inputs](../formats/h129.md) give two pairs of identical
displays. The [native measurements](NATIVE-RUN-2.md#ablation-which-stream-catia-trusts)
separate them at different steps. Here “body radius” means the radius inferred
from the reported volume of this 140 × 80 × 16 mm plate with one centered,
10 mm deep circular cut. It is not a direct measurement of the cylinder.

| Input | Display radius, mm | Dimension / circle on open, mm | Body radius on open → after Update, mm | Sketch and Pocket current on open |
|---|---:|---|---|---|
| A1 display | 18 | 15 / 15 | 15 → 15 | yes |
| A3 ahead | 18 | 15 / 15 | 18 → 18 | yes |
| A6 pending | 15 | 18 / 15 | 15 → 18 | no |
| A7 number | 15 | 18 / 15 | 15 → 15 | yes |

A1 and A3 differ in 211 bytes of the solid stream. A6 and A7 differ in
25 specification bytes and one product byte. The latter pair tests the
[whole pending edit](../formats/h131.md), not the necessity of a particular bit.
The [macro](../examples/session2/K_session2.CATScript#L674-L716) measured and saved
the opened state before calling Update. These observations cannot isolate what
the intervening save did. The later restart measured **R20** on all four
after a separate edit. It did not retest the original R15/R18 discrepancy.

#### Reproduce from public inputs and the report

At [5f5d8d7](https://github.com/MLYengineering/catre/tree/5f5d8d7f7ce97106264d2eb9d893dd98653800b4)
use the reader pinned in requirements.txt. This reads four ZIP entries as
bytes and the [published text](../state/native/2026-12-29-r21sp0-session2/session2_report.txt).
No macro runs. Each equality covers vertices, triangles and face groups.

```python
from math import hypot, pi
from pathlib import Path
from zipfile import ZipFile
from catpart.geometry.export import export_mesh_with_faces
from tools.ablate129 import RUNGS
from tools.identity117 import read_regions

report = Path('state/native/2026-12-29-r21sp0-session2/session2_report.txt')
obs = dict(row.split('=', 1) for row in report.read_text().splitlines() if '=' in row)
with ZipFile('examples/session2/catre_session2.zip') as archive:
    parts = {i: archive.read(RUNGS[i].file) for i in (1, 3, 6, 7)}
display = {i: export_mesh_with_faces(data)[1:] for i, data in parts.items()}
for i, j in ((1, 3), (6, 7)):
    assert display[i] == display[j]
    a, b = read_regions(parts[i]), read_regions(parts[j])
    assert a.keys() == b.keys()
    print({k: sum(x != y for x, y in zip(a[k].payload, b[k].payload, strict=True))
           for k in a if a[k].payload != b[k].payload})
for i, (vertices, triangles, groups) in display.items():
    rim = [hypot(x, y) for x, y, z in vertices if abs(z) < 1e-5 and 1 < hypot(x, y) < 40]
    assert len(rim) == 48
    key = 'a_' + RUNGS[i].key
    for stage in (key+'.opened', key+'.updated', 'f_'+key+'.fresh'):
        volume = float(obs[stage+'.volume']) * 1e9
        radius = ((179200 - volume) / (10*pi)) ** 0.5
        print(i, round(sum(rim)/len(rim), 4), stage, round(radius, 4))
```

**Offline cross-check on private returns.** We compared the four input files
with their returned originals byte for byte and matched the text report after
normalizing line endings. On the four opened and four updated saves, the
stored mesh radius agreed with the volume-derived body radius in 8/8 cases.
A6 and A7 still had identical display tuples in the opened saves. They differed
in the updated saves. The returned files are private, so the snippet above
checks only the public evidence.

**Counterexample to a fixed mesh-volume threshold.** The unchanged K5.13
control kept R15. The input used 48 rim segments and the opened save used 20.
Their mesh volumes were 172,151.59 and 172,247.12 mm³ while the reported
body measured 172,131.42 mm³. For a regular polygon with n sides and
circumradius r, the expected plate volume is
`179200 - 5*n*r²*sin(2π/n)` mm³. This predicts both mesh volumes within
0.001 mm³. Use this check only for an evenly sampled circular cut of these
dimensions. An independent reader can repeat the four input comparisons and
report the rim counts and radii in [catre #1](https://github.com/MLYengineering/catre/issues/1)
without sending CAD files.

### FTC-07 report numbers

**Offline control, 30 December 2026.** [cadmpeg #6123](https://github.com/cadmpeg/cadmpeg/pull/6123)
indexes projected elements alongside stored ones. Its [numbered lookup](https://github.com/cadmpeg/cadmpeg/blob/5d266f92b57d609ea31d1978d54f78b5353d59c8/crates/cadmpeg-codec-catia/src/design_v11/names.rs)
uses the sketch and the last ReportName integer. The [R29 SP3 FTC-07 input](../formats/h054.md)
illustrates why the sketch matters. Numbers 5 and 6 occur in both sketches.
A global index would see nine different numbers for eleven entries.
With the sketch serial included, all eleven keys are unique and each agrees
with the ordinal recorded for that element in CATBRepModeContainer.

None of the four projected sets or their four imported children contains
the ReportName key in its attribute payload. The owner chains are
1756 → 1755 → 1730, 2128 → 2119 → 2110, 2198 → 2197 → 1730 and
2221 → 2220 → 1730. FTC-07 cannot demonstrate successful numbered lookup
of a projected element. Its Fill boundary remains outside the Pad/Pocket
profile test. No Rust execution or CATIA regeneration is claimed.

**Counterexample.** Swap the single bytes at absolute decimal offsets
227198 and 227494 (83 and 84 hex). Lines 2141 and 2143 still have distinct
numbers but now disagree with their mode ordinals. Changing only 227198
to 84 instead duplicates number 3 in sketch 2110. The stored display
remains unchanged in both controls.

The following checks all 31 within-sketch exchanges on the pinned input.
Use [catre 0c35e89](https://github.com/MLYengineering/catre/tree/0c35e89758f53c3f8b242614cb85251015754ed3)
with the reader in requirements.txt and set CATRE_NIST_FTC07 to the local file.
The absolute base and single-byte encoding are specific to this input.

```python
from hashlib import sha256
from itertools import combinations
from os import environ
from pathlib import Path
from catpart.geometry.export import export_mesh_with_faces as mesh
from examples.interop import ftc60
from tools import dependencies113 as d, di54, loops116

raw = Path(environ['CATRE_NIST_FTC07']).read_bytes()
assert sha256(raw).hexdigest() == ftc60.SOURCE

def inspect(data):
    streams = d.streams(data)
    book = d.solver77.Sketches(streams['CATPrtCont'], 0)
    modes = d.audit84.vectors(streams['CATBRepModeContainer'])
    fields = {}
    for ea, rank in zip(modes['geometry'], modes['ordinals'], strict=True):
        byte, pos = d._field(book, ea, 'ReportName', bytes.fromhex('e8e01c378281'))
        assert data[129570 + pos] == byte
        fields[ea] = (book.owners[ea], byte - 129, rank, 129570 + pos)
    return fields, streams, book

fields, streams, book = inspect(raw)
assert len(fields) == 11 and all(n == rank for _, n, rank, _ in fields.values())
for child in (1756, 2128, 2198, 2221):
    for ea in (child, book.owners[child]):
        assert d.ref(book.w, 'ReportName') not in d.attrs(book.data, book.rows[ea])
baseline = ftc60.inspect(raw), di54.observe(raw)['comparison'], mesh(raw)[1:]
assert not baseline[1]['triples']
plan = loops116.predict(book, 2110)
counts = {}
for a, b in combinations(fields.values(), 2):
    if a[0] != b[0]:
        continue
    trial = bytearray(raw)
    i, j = a[3], b[3]
    trial[i], trial[j] = trial[j], trial[i]
    data = bytes(trial)
    rows, st, graph = inspect(data)
    assert len({v[:2] for v in rows.values()}) == 11
    assert sum(n != rank for _, n, rank, _ in rows.values()) == 2
    assert (ftc60.inspect(data), di54.observe(data)['comparison'], mesh(data)[1:]) == baseline
    assert loops116.predict(graph, 2110) == plan
    result = 'matched'
    try:
        loops116.match(graph, plan, st['CATMFBRP'], st['CGMGeom'])
    except ValueError as exc:
        result = str(exc)
    counts[result] = counts.get(result, 0) + 1
assert counts == {'wire order': 15, 'missing line rank': 12, 'matched': 4}
```

All 31 swaps preserve the mesh and both earlier boundary checks.
The sketch 2110 wire check catches 15 line swaps and 12 point/line swaps.
The remaining four swaps touch no line in that sketch. Comparing the mode
ordinals catches all 31 here. A simultaneous rewrite of both copies
requires [another independent check](../formats/h097.md).
A useful next control is a numbered projection in an independently
authored sketch. Share only the release, element class, owner chain and
whether a number was present in [catre #1](https://github.com/MLYengineering/catre/issues/1).

### FreeCAD host checks

**2 January 2027 · FreeCAD 1.0.0, Linux, Node 24.24.0.** The exchange
code is [bcbe65f](https://github.com/MLYengineering/catre/tree/bcbe65f9b6f13e4296761d69c88d58712466b5da).
These checks exercise FreeCAD itself. They do not run CATIA or SolidCraft.

#### From FreeCAD through CATPart and back

FreeCAD made a 100 × 60 × 12 mm plate with a through hole at (−20, 10).
catre inferred a Pad and Hole from STEP, wrote an R21 CATPart, changed
the diameter from 8 to 10 mm in a new CATPart and exported STEP.
The returned solid measured 71,057.522204 mm³ in FreeCAD. Subtraction
against a separately built target left 0 mm³ in either direction.
Moving the reference hole to (+20, 10) preserved the volume but left
942.477796 mm³ in **each** direction. This tests one inferred history.
STEP does not carry the original constraints or prove native regeneration.

From a checkout containing these examples, install SciPy and cadquery-ocp
in the Python environment used for catre. Use FreeCADCmd separately
(command name varies by platform). Use a new directory and only these
synthetic inputs. Require the printed PASS line for each FreeCAD stage,
since a failed script can still return process status zero.

```sh
export CATRE_HOST="$(mktemp -d)"
CATRE_STAGE=source freecadcmd examples/interop/host_step.py
python3 -m catre import-step "$CATRE_HOST/stock.step" "$CATRE_HOST/base.CATPart"
python3 -m catre edit "$CATRE_HOST/base.CATPart" hole.diameter 10 "$CATRE_HOST/edit.CATPart"
python3 -m catre export-step "$CATRE_HOST/edit.CATPart" "$CATRE_HOST/edit.step"
CATRE_STAGE=compare freecadcmd examples/interop/host_step.py
```

#### From catre CAD to FreeCAD

[Generate four designs](../examples/interop/host.mjs), then [edit and
remeasure](../examples/interop/host_check.py) in two separate FreeCAD
processes. Volumes agreed to 0.00001 mm³ at baseline, after the mapped
edit and after reopening. The measured properties persisted too.

| Design | Edit in mm | Reopened volume in mm³ | What the edit requires |
|---|---|---:|---|
| Flange | Ø11 → 12 | 186133.081540 | Change one Hole |
| Bracket | Pocket 40 → 35 | 156659.292489 | Move its sketch from Y40 to Y35 too |
| Housing | Ø9 → 10 | 202910.299562 | Change Hole014 and Hole016 together |
| Shaft | R3 → 2 | 119820.204865 | Change one fillet |

The bracket's reversed cut starts at the other end in the exported
document. Length 35 alone leaves the original volume. Length 5 alone
matches the desired volume but cuts the opposite half of the wall.
Check material at (0, 32.5, 45) and (0, 37.5, 45) in mm. A single
housing Hole edit leaves 203029.680083 mm³. Neither workaround is an
automatic feature mapping in the exporter.

```sh
export CATRE_HOST="$(mktemp -d)/four"
node examples/interop/host.mjs
CATRE_STAGE=edit freecadcmd examples/interop/host_check.py
CATRE_STAGE=restart freecadcmd examples/interop/host_check.py
node --test tools/cad/freecad.test.mjs tools/cad/solidcraft.test.mjs
```

The last command passed 20 tests inside catre. For [SolidCraft](https://github.com/tangency-labs/solidcraft/blob/main/docs/plugins.md)
the open question is whether its own application can rebuild the four
exports, edit a Hole and retain the result after reopening. Report the
version, changed property and measurements only. No CAD uploads needed.
