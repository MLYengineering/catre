# CATPart research register

[Overview](../README.md) · [Method and evidence levels](METHOD.md) · [Annotated references](REFERENCES.md) · [CATIA protocol](CATIA-TESTING.md)

Each ID records a question. A positive count applies only to the cited sample. Several stages reuse the same documents and revisions. Do not add their counts to estimate a success rate. **Candidate** means a pattern worth testing. **Open** means the evidence is insufficient. **Negative** identifies a failed prediction or a test that cannot distinguish alternatives.

[H-262](../formats/h262.md) · In 246 R21 files, two of four duplicate source matches are distinguishable by their begin limits. Six linked nested names share a single pattern. A right-hand Fillet in R24 contradicts a rule extrapolated from R21.

[H-258](../formats/h258.md) · Two chamfers and a fillet. The selected edge followed a 6 → 9 mm edit in four generated plans even though the sketch element number changed. A wrong pick had equal volume. The direct writer now retains equal legs without an explicit side.

## January 2027 reading guide

[H-251](../formats/h251.md) follows the two selected edges of a Shaft through two edits. Compare the ordered names in the reopened specification, the rebuilt circles and the torus patches in a separate stored solid.

[Page with pinned branch results](https://mlyengineering.github.io/catre/catpart-research.html#branches) · [Reader and CAD exchange tasks](REFERENCES.md#collaboration-questions)

[H-223 · Which bore changed?](../formats/h223.md) Two synthetic STEP designs each have two edits with the same volume. The Hole targets and stored cylinder faces distinguish both edits in both designs. A mirrored K19 plan reproduces itself but fails both comparisons with the stored input. The original complete rewrite dimensioned a free Hole on K19. [Prediction](../hypotheses/H-223.md) · [Measurements](../state/h223.json). Offline, native edit open.

[H-257 · Which Hole can still move?](../formats/h257.md) A blind Hole and a through Hole can have different position constraints. All twelve saved states kept the requested binding. Exchanging only the owner fooled the solid comparison in six pairs. The SDK rejected all twelve opposite assignments. [Prediction](../hypotheses/H-257.md) · [Measurements](../state/h257.json). Offline.

[H-255 · Keep free Hole centres on complete plates](../formats/h255.md) Four free centres on K13, K18 and K19 keep two degrees of freedom each. K20 keeps both distances. All twelve saved bodies match independent constructions through a move and a resize. [Prediction](../hypotheses/H-255.md) · [Measurements](../state/h255.json). Offline.

On main, follow [row removal](../formats/h183.md), [constraint types](../formats/h185.md) and [driving values](../formats/h186.md) into [feature transfer](../formats/h208.md). For the rounded STEP example see [H-184](../formats/h184.md).

| File layer | Public observations and reader tools |
|---|---|
| Divided edges | [H-253](../formats/h253.md) checks two named limits, a second sketch edit and the order of two arcs between the same walls. |
| References and object fields | [H-187](../formats/h187.md) compares synchronized inputs. [H-188](../formats/h188.md) checks row types and owners. Treat differences as diagnostics. |
| Feature history | [H-189](../formats/h189.md) compares 2,425 revision pairs. [H-190](../formats/h190.md) follows face and edge names to their sketch elements. |
| Sketch and specification | [H-191](../formats/h191.md) measures constraint rank. [H-192](../formats/h192.md) rebuilds 3,781 readable specification streams exactly. |
| Pending state and construction | [H-193](../formats/h193.md) separates inactive, failed and pending features. [H-194](../formats/h194.md) gives 25 recipes. [H-201](../formats/h201.md) describes the browser modeller and [H-212](../formats/h212.md) applies the recipes to its writer. |

## Reading parameters and associating geometry

| ID | Test and observation | Remaining question |
|---|---|---|
| [H-001](../hypotheses/H-001.md) | Follow short indices into a local name table. Thirteen edits across nine files changed only eight bytes each. | Does CATIA recalculate the solid? |
| [H-002](../hypotheses/H-002.md) | Match proposed diameters to projected cylinders in a stored mesh. 24/36 matched. | How many are chance coincidences? |
| [H-003](../hypotheses/H-003.md) | Extend the name table grammar. 41/54 matched in the expanded set. | Repeat on a fixed cohort before comparing rates. |
| [H-004](../hypotheses/H-004.md) | Locate a numeric difference in a pair of R21 revisions. | Can an isolated change reproduce the native edit? |
| [H-005](../hypotheses/H-005.md) | Trace typed hole references. Five holes and a countersink in the reference, 132 mesh matches for 165 diameters in the wider sample. | Distinguish feature identity from matching size. |
| [H-006](../hypotheses/H-006.md) | Separate existing Pad examples from the proposed unseen-data check. | Fresh sample still needed. |
| [H-007](../hypotheses/H-007.md) | Compare R21 headers. Fourteen bits changed. | Which changes follow update state rather than save metadata? |
| [H-008](../hypotheses/H-008.md) | Classify 21 unresolved hole links. No additional diameter accepted. | Resolve short, missing and ambiguous targets. |
| H-009 | Proposed direct sketch-to-point mapping. Only an index entry survives. | Open. No standalone experiment or positive result claimed. |

[Diameter measurements](../state/h005_dimensions.csv) · [File-level counts](../state/h005_files.csv) · [Indexed reader](../catre/indexed.py)

## Sketches and object tables

| ID | Test and observation | Boundary |
|---|---|---|
| [H-010](../hypotheses/H-010.md) | Reproduce 39/39 records in three centered rectangles. | Centered examples only. |
| [H-011](../hypotheses/H-011.md) | Two R21 sections match 38/38 records each. A counterexample matches 31/38. | Investigate the seven mismatches. |
| [H-012](../hypotheses/H-012.md) | Generate three planes, an XY reference and a PartBody. | Fragment, no file-level claim. |
| [H-013](../hypotheses/H-013.md) | Follow a second table. 3,363/3,368 lines reach targets of the expected type. | Five exceptions remain. |
| [H-014](../hypotheses/H-014.md) | 34/106 documents had the selected marker. 32/34 fit the proposed type stride. | A serial bound equals object count in only 1/34. |
| [H-015](../hypotheses/H-015.md) | Rebuild three controls with no dimension change. All three stayed byte identical. | Unknown content was retained. |
| [H-016](../hypotheses/H-016.md) | Prepare two original controls and three fixed-layout variants with stored results unchanged. | Native regeneration remains open. |

[Object structure](../formats/assembly.md) · [Measured offsets](../state/h014.csv) · [Trial manifest](../state/r21_trial.json) · [Stream experiment](../formats/stream.md)

## Document and solid construction

The H-044 checkpoint includes the [writer modules](../catre/), [experiments](../tools/) and [measurement tables](../state/). Original German research notes are linked by ID. Corpus-dependent analyses require separate inputs.

| ID | Experiment | Finding or unresolved issue |
|---|---|---|
| [H-017](../hypotheses/H-017.md) | Q1 document | Built an R21 archive without an input template. Opening remained unverified. |
| [H-018](../hypotheses/H-018.md) | Symbol counters | Accounted for 190/192 evaluable fields. Two exceptions remain. |
| [H-019](../hypotheses/H-019.md) | Empty-part control | The reference without a solid contained points and a line. A truly empty control is missing. |
| [H-020](../hypotheses/H-020.md) | First block | Matched specification objects, scope records and geometry cells across OSMX, CATMFBRP and CGMGeom. |
| [H-021](../hypotheses/H-021.md) | Boundary loops | Examined 295 geometry records and compared loop closure across feature types. |
| [H-022](../hypotheses/H-022.md) | Q2 rectangular Pad | Generated stored solid geometry. A geometric result leaves editability open. |
| [H-023](../hypotheses/H-023.md) | Z1 circular Pad | Represented a cylindrical wall using two semicircles and a shared support. |
| [H-024](../hypotheses/H-024.md) | K1 circular cut | Combined a Pad and cylindrical through pocket with separate sketches. |
| [H-025](../hypotheses/H-025.md) | Feature history | Traced result links using object ID, serial number and scope. |
| [H-026](../hypotheses/H-026.md) | K2 blind pocket | A 12 mm cut changes which faces and loops survive compared with a through cut. |
| [H-027](../hypotheses/H-027.md) | K3 placement | Varied circle position in XY and checked the earlier plans against output geometry. |
| [H-028](../hypotheses/H-028.md) | K4 successive cuts | Tracked inherited boundaries and references for two disjoint pockets. |
| [H-029](../hypotheses/H-029.md) | K5 rectangular pocket | Reused a rectangle for Pad and cutting tool. Blind and through cuts require different boundaries. |

## Display and the limits of independent readers

| ID | Experiment | Finding or unresolved issue |
|---|---|---|
| [H-030](../hypotheses/H-030.md) | Display from the final shell | Checked generated display meshes with a separate reader. |
| [H-031](../hypotheses/H-031.md) | K6 mixed cuts | Swapped the order of rectangular and circular through cuts. |
| [H-032](../hypotheses/H-032.md) | K7 second Pad | Bound the next sketch to a face via FeatureFSUR. |
| [H-033](../hypotheses/H-033.md) | K8 single vertical fillet | Referred to the edge via adjacent faces and wrote the radius. Later crash report, no user trials. |
| [H-034](../hypotheses/H-034.md) | K6.1 display | Changed the partition of both cap meshes. Did not establish a reliable viewer fix. |
| [H-035](../hypotheses/H-035.md) | Display sampling | Separated topology vertices from mesh samples and checked 13 curved variants offline. |
| [H-036](../hypotheses/H-036.md) | Four rebuilt files | Compared graphics, CAD and STEP paths. Independent paths can disagree. |
| [H-037](../hypotheses/H-037.md) | Viewer feedback | Three through-cut models reportedly loaded. K8 crashed. Exact revision and cause remain unknown. |
| [H-038](../hypotheses/H-038.md) | K5.1 edit failure | CATIA reported a self-intersecting pocket sketch. K5.2 changed the sketch support. Causation remains open. |
| [H-039](../hypotheses/H-039.md) | [Why STEP can hide a CATPart problem](CATPart-to-STEP.md) | A converter wrote 14 STEP files but only eight contained a valid solid. Three deliberate inconsistencies escaped the external check. |

## Reconstructing design intent

| ID | Controlled change | What the check establishes |
|---|---|---|
| [H-040](../hypotheses/H-040.md) | K5.3 shares four corner points. | 3/3 target shapes matched. Point count alone cannot diagnose a self-intersection. |
| [H-041](../hypotheses/H-041.md) | K5.4 adds two horizontal and two vertical conditions. | Directional constraints are encoded. Native solver result pending. |
| [H-042](../hypotheses/H-042.md) | K5.5 adds two lengths. | 159/159 resolved references matched, 12 unresolved. Six target shapes matched. |
| [H-043](../hypotheses/H-043.md) | K5.6 ties the pocket to the origin. | Local equation rank 8. Fourteen separately generated shapes matched. |
| [H-044](H044.md) | K5.7 constrains both rectangles. K5.8 revisits the display stream. K5.9 isolates a radius constraint. | 10 + 10 generated shapes matched. The viewer, independent reader and CATIA solver answer different questions. |

**Next discriminating experiment** — edit only the circle dimension, update, save, close, reopen and measure. A measured change of volume with stable center and depth would support a driving dimension. A display-only change would contradict that prediction. [Submit a result](CATIA-TESTING.md).

## Native edit and control comparison

[H-045](../hypotheses/H-045.md) adds an [attended pycatia test](ORACLE.md) and a local comparison of sketch references against a native R21 control. Simulated failures check the reporting path. [Offline observations](../state/h045.json) do not count as a CATIA run. The first real edit report remains open.

## Editing a circular blind pocket offline

[H-046](../formats/h046.md) traces the circle radius and the separate Pocket end limit, rebuilds CGM and the display, and tests both orders of a combined edit. All 30 inconsistent radius combinations and 14 inconsistent depth combinations were identified in memory. [Recorded comparisons](../state/h046.json) cover one synthetic R21 family. Native regeneration remains open.

## Composing dimensioned sketches

[H-047](../formats/h047.md) builds a centered circle or rectangle on one dimensioned Pad. The 40 Pad rows and their links matched across 6/6 paired designs. The [offline audit](../state/h047.json) compares 12 decoded shapes against separate Open Cascade constructions. The JSON roof rule is evaluated by the writer. Native regeneration remains open.

## Multiple cuts and placement

[H-048](../formats/h048.md) follows one Pad and three Pockets in K9. A 13th face grows the orientation field. The [R21 roster survey](../state/h048_rosters.json) supports the size rule in two distinct positive CGM streams. All [16 synthetic variants](../state/h048.json) passed comparison after each operation. Moving A defeats a volume-only test. Swapping the two through cuts preserves the final solid while changing history. [Explore the section](k9.html). Native editing remains open.

## Cross-reader controls

[H-049](../formats/h049.md) follows serials, object IDs, body membership and tool inputs across multiple operations. A public four-Pad control passed. Four other dev inputs were unsupported. The R15 to R18 mm comparison [changed four display groups](../state/h049_parser.json) with an empty parameter diff. No native observation is inferred.

[H-050](../formats/h050.md) checks twelve histories and 77 intermediate shapes. K10 moves one opening 15 mm. Area and normal checks report no changed groups. A separate [centroid comparison](../state/h050_position.json) detects four. [Inspect both pairs](reader-lab.html).

[H-051](../formats/h051.md) tests independent radius constraints on six displaced circles. All 18 single edits preserved the five siblings in writer readback. A [comparison kit](../examples/interop/) covers six generated documents and one public four-Pad observation. The [parser comparison](../state/h051_parser.json) separates dimension, circle and centroid changes. XY constraints remain open.

[H-052](../formats/h052.md) reports 187 positive distances and 31 axis coincidences. Two 15 mm moves and two reflections preserve volume. The display centroid shifts agree with the intended translations. The [R21 reference](../state/h052_reference.json) contains two separate relationships. Testing their joint use with a circle center in CATIA is open.

[H-053](../formats/h053.md) records an earlier gap in strict readback, its fix and a reproducible [four-file rejection matrix](../state/h053.json). It also covers clearance rounding, revision checks and concurrent output creation.

[H-054](../formats/h054.md) answers [cadmpeg DI-17](https://github.com/cadmpeg/cadmpeg/issues/3938) on NIST FTC-07. Two sketch rosters match their owner groups. One fill boundary points to the second sketch. The R29 graph offers no guarded profile triple. [All 11 roster members](../state/h054.json) have file offsets and IDs for comparison.

[H-055](../formats/h055.md) separates position from axial section on a five-hole R21 plate. Two revisions retain Pad and Pocket incidence. The stale version has a conflicting height ID. [Per-feature observations](../state/h055.json) include field offsets, lengths, point slots, negative results and a conditional volume check.

[H-056](../formats/h056.md) reconstructs eight scalar packets per simple bore, checks six cylindrical walls by face limits in two related R21 saves and compares seven NIST lines against their referenced endpoints. [Programs and wall evidence](../state/h056.json) · [NIST evidence](../state/h056_nist.json).

[H-057](../formats/h057.md) separates a changed limit from stored CGM and display changes on the CC0 plate. The [nine comparisons](../state/h057.json) include the independent parser output. Native freshness remains open.

## Constructing a blind Hole

[H-058](../formats/h058.md) follows all owned records of each R21 Hole on the same pair of saves. Each simple blind operation owns 33 records including itself. The adjacent four-record limit group is separate.

[H-059](../formats/h059.md) uses that distinction to generate K13. The first updated bore matches 37/37 value bodies and 37/37 link bodies after operand remapping. The second differs on StandardTable. The independent [rim checker](../examples/interop/k13_check.py) measures five generated variants. The outstanding test is a [native change from 9 to 11 mm](K13-TEST.md).

[H-060](../formats/h060.md) answers two cadmpeg byte questions on NIST FTC-07. The same integer can be an entity and a dictionary index. A three-way OID check resolves the Fill boundary.

[H-061](../formats/h061.md) identifies a smooth Hole with retained thread dimensions and separates the StandardTable value from a named link.

[H-062](../formats/h062.md) measures signed display centroids with catpart-parser and checks mesh volume with VTK. Two translations move the centroid despite unchanged face group summaries.

[H-063](../formats/h063.md) builds a through Hole with a one-line section and verifies both rims at three stock heights. The [native edit test](K14-TEST.md) checks whether the end condition follows a thickness change.

[H-064](../formats/h064.md) generates K15 with one Hole, a four-segment section and a shared shoulder. Six cadmpeg translations matched independent STEP targets. The [CAAclean comparison](../examples/interop/k15_caa.py) distinguishes a complete transition from a missing plane or one-sided adjacency. The [5 → 7 mm native edit](K15-TEST.md) is open.

[H-065](../formats/h065.md) joins the thread designation to the standard table, pitch, nominal and pilot. A 10 → 12 mm threading edit leaves the cylinder unchanged. All six STEP translations missed the exact volume threshold and matched the binary32 prediction. [Native test](K16-TEST.md).

[H-066](../formats/h066.md) rebuilds a Pad and five cut variants from named dimensions. Twelve offline builds agreed with their plans. Native constraints and mixed Pocket → Hole histories remain on the [roadmap](ROADMAP.md).

[H-067](../formats/h067.md) isolates the display radius in cadmpeg 0.7.8 and 0.7.12. All 24 single-family controls changed the expected CADIR records. No uncached trial transferred a body.

[H-068](../formats/h068.md) adds two independent XY dimensions to the source graph. The center, cylinder and independently measured rims agreed in six builds. Native driving constraints remain open.

[H-069](../formats/h069.md) finds a default 120 degree value even on flat controls. Four conical STEP targets give opposite volume changes for two possible depth conventions. The [K17 measurement](K17-TEST.md) requires a native control.

[H-070](../formats/h070.md) assigns faces by section and history before checking dimensions in two R21 saves. The rim test rejected eight substitutions of a floor on the same plane.

[H-071](../formats/h071.md) generates the K18 blind and through Hole pair. All 21 offline stage comparisons agreed. The normalized native prefix matched on 32 scopes and 103 cells per save, with terminal visibility checked separately.

[H-072](../formats/h072.md) reconstructs all 107 changed value and link bodies in five Hole ownership trees. The later stale save is the input. H-085 corrects the chronology. A second Hole design remains open.

[H-073](../formats/h073.md) traces the native Pocket after five Holes. Its half-wall parents can be checked against the parameter intervals of the sketch arcs. Twelve crossed or stale controls failed as predicted.

[H-074](../formats/h074.md) builds the opposite sequence in K19. Sewing the stored faces produced closed solids matching 24/24 independently constructed stage targets.

[H-075](../formats/h075.md) edits 58 model fields and regenerates the cache from a K19 document alone. Eight inverse edits restored the original bytes. Three native mode payloads matched the body roster. Three older generated families show a different sketch order.

[H-076](../formats/h076.md) compares 31 damaged documents on two paths. The old checks missed 32 of 62 trials. Hardened readers rejected all 62. The [standalone scanner](../examples/interop/k19_modes.py) reads mode order without importing catre.

## Positioning and dictionary references

[H-077](../formats/h077.md) traces 29 solvers in four native R21 documents. The shaft has two equal distances with different formula inputs. Both saves of the five-Hole plate have empty position constraint lists.

[H-113](../formats/h113.md) · Shaft line 43 carries a length and an offset outside the wire. Six perturbations include one cancellation. In FTC-07 constraint 2189 uses line 2186 outside both three-edge wires. R29 solver targets agree as a set and disagree in first-use order. The construction property remains unconfirmed.

[H-116](../formats/h116.md) recovers the oriented FTC-07 labels 2, 7, 8 and 9, 10, 3. Endpoint identity alone fails on R21 in both directions. The revised check matches 214/214 CAAclean edges, including 22 Hole section edges without Sense. Cyclic reassignment requires a separate curve check.

[H-150](../formats/h150.md) checks pending attributes from the source and request across 32 generated R21 edits. E11 and E12 have identical header sets and field counts. Exchanging diameter and depth fails on exactly one attribute body. A7 plus the E01 projection agrees with A6 within the checked scope. The LENGTH check distinguishes twelve additional writes in eight pending candidates at H-149 revision e191ab6. Full stream prediction and native regeneration remain separate gates.

[H-148](../formats/h148.md) separates the first measured match from the first identifiable rebuild step in mixed reports. The previous reader gave 992 unsupported answers across 2,511 synthetic traces. The correction withholds all 1,240 ambiguous decisions and keeps the 1,271 unique answers. Native timing and persistence remain open.

[H-147](../formats/h147.md) isolates an old body and display by replacing only the same-identity specification on 32 generated pairs. Two construction routes agree byte for byte. Of 31 distinguishable edits, three require a signed centroid. The M10 thread depth is a parameter-only control. Native regeneration remains open.

[H-144](../formats/h144.md) supplies [32 matched edits](../state/h144.json) for the proposed second session. On generated inputs one edit can change up to three LENGTH records. The K16 thread-depth trial changes neither volume nor centroid. The 64 candidate inputs are reproducible offline. Native reachability and restart measurements remain open.

[H-143](../formats/h143.md) checks one through Hole across the specification, stored body and both displayed rims. The [command](RETURNED.md#through-hole-consistency) isolated 60/60 position conflicts and 6/6 radius or height conflicts on generated K20. Two old readings can outvote the only current one. All 60 missing-source controls stayed unknown.

[H-142](../formats/h142.md) combines the height edit with X or Y motion on five generated K20 inputs. Both edit orders and both inverses agree in 10/10 trials. The added and removed material passed 20/20 comparisons. In 4/4 inconsistent copies, cadmpeg 0.7.15 exported STEP at the displayed center. Use the CGM directly to check the stored solid.

[H-141](../formats/h141.md) changes thickness 25 → 27 mm on seven generated K20 parts while preserving the two axis distances. All 21 edited solid stages, seven STEP results and seven stored displays match offline. Two swapped trim signs survive a volume check and cadmpeg inspection. Matching each rim to its shared cap edge catches the swap.

[H-078](../formats/h078.md) adds two point-to-axis distances to the private K20 sketch. Reversing both edits restored five starting files. Exchanging axes at equal distances passes two magnitude checks and fails the reference check.

[H-079](../formats/h079.md) tests axis identity with two equal-volume displacements. All 15 stage solids and five STEP transfers agreed with separate targets. Neither external report established dimensional control.

[H-139](../formats/h139.md) combines an X +5 mm through-Hole move and a 10 → 12 mm M10 depth change on one R21 plate. Both orders give the same 66 changed bytes. Both inverse orders restore the input. The point has no driving distances.

[H-140](../formats/h140.md) raises that Pad from 25 to 27 mm before and after the two edits. Seven stages per trial matched independent solids. Both displays follow the exit. A detached Depth remains unresolved because either value gives identical cadmpeg readings. Native persistence is open.

[H-138](../formats/h138.md) changes one M10 thread depth from 10 to 12 mm in memory. The smooth neighbor gives the same sorted depths if edited instead. cadmpeg distinguishes the owners, while a duplicate MAvalue target in generated K16 escapes its general check. The seven stored stages stay fixed. No native persistence result.

[H-115](../formats/h115.md) traces a K20 offset to the moving section axes, wall, bounds and both rims. Direct edits reproduced 14/14 cold files. A separate solid comparison agreed at 9/9 stages. The two CAAclean siblings use four arc centers and an extra tool box. A native driving edit remains open.

[H-135](../formats/h135.md) moves the free point, section and split through Hole on the updated CAAclean plate in memory. All 14 stage comparisons agree with independent solids. The native arc list catches 8/8 missing arc updates that cadmpeg's general check accepts. The mesh still shows the old position. No document is emitted.

[H-136](../formats/h136.md) updates the stored display for both H-135 moves. The mesh and cadmpeg recover the signed position independently. At Y +6 mm the same connectivity inverts one triangle on each supporting plane despite a closed shell and unchanged volume. The experiment refuses that move and emits no CAD file.

[H-137](../formats/h137.md) repairs the Y +6 mm case in memory by changing the starting vertex of two planar fans. Both crossings disappear. Two readers agree on 384/384 oriented triangles in each of the three displays. Independent solid measurements alone cannot tell the broken display from the repaired one.

[H-080](../formats/h080.md) follows 46 native parameter bindings across three dictionaries. A fixed E1 key from one dictionary misbound 112 of 202 parameter records across 37 generated examples.

[H-081](../formats/h081.md) corrects the 112 operands in separate builds and verifies the entire changed byte set. Every historical reader rejects the revised encoding. Native behavior remains open.

[H-082](../formats/h082.md) reproduces the complete K5.5 and K5.6 files against their historical SHA-256 digests. Both regression checks can run without local archives. A supplied archive must still match.

## K21 reader and native revision comparisons

[H-083](../formats/h083.md) adds compact IDs. Across 37 readable R21 files, the graph path recognizes 3,566 of 4,332 records and confirms 31 histories. The lab writer requires a second long-only path.

[H-084](../formats/h084.md) compares 35 native body rosters with the serial and identifier vectors. K5.11 adopts the observed order and one of the two identifier layouts. A four-way comparison isolates the effects.

[H-085](../formats/h085.md) reproduces the 145 common value and link bodies of an updated Pad revision. A different plate saved without Update changes 27 reference markers and keeps the previous geometry.

[H-086](../formats/h086.md) predicts the 20 moving vertices of the 25 → 31 mm edit. Both cylinder rims agree with the native height. The supporting surface extends 1.32 mm farther in this pair.

[H-087](../formats/h087.md) adds a third native pair. Update after an unrelated addition kept the identifiers and body tags of the Pad. After an upstream edit and Update, all five operations received new ones in both channels.

[H-088](../formats/h088.md) · All 928 CGM allocation payloads match on a known pair. One time byte differs without the save clock. The initial gap and support correction need separate controls.

[H-089](../formats/h089.md) · All 177 comparable native scope lists follow descending distinct face tags. A node-only change breaks cell numbering in the synthetic Pocket controls. The physical storage permutation remains open.

[H-090](../formats/h090.md) · The regenerated SceneGraph and SurfacicReps match in full. An extra empty group tracks the ParameterSet count on 37 readable files. Edge ordering varies between saves.

[H-091](../formats/h091.md) · Two save coordinates complete the 24,342-byte specification after a Pad edit and String insertion. The part tick second matches its header in 37/37 readable documents.

[H-092](../formats/h092.md) · One complete file built from v1 alone passes both [STEP Boolean comparisons](../formats/h092_solid.md). The reader reports orientation and history problems on both originals and the rebuild. The separate byte-exact packaging control needs measured save context and the native preview.

[H-105](../formats/h105.md) · Circular wall ancestry on the H-092 revisions and two synthetic controls. The arc start distinguishes the two halves of each circle. A shared shift of both decoded positions escapes the comparison.

[H-109](../formats/h109.md) · Entry and floor loop partitions agree with four circular cuts in each H-092 revision. Substituting a cap with the same rim leaves the outer boundary open.

[H-110](../formats/h110.md) · All eight sibling pocket observations match by circle set. Neither equal volume nor a single sketch member identifies which equal-radius contour was selected.

[H-111](../formats/h111.md) · Local circle labels detect 134 balanced permutations. A coordinated center and label swap requires the separate wire check.

[H-118](../formats/h118.md) · Mixed-slot history digits match 4/4 wire ranks. Geometry catches all 23 coordinated substitutions that preserve the wall-to-digit lookup.

## Sketch comparisons before the first native edit

[H-093](../formats/h093.md) · Five pinned CAAclean producers yield 38 named plans for 30 filenames. The static reader preserves ambiguous and unsuccessful runs separately from recorded reopens.

[H-094](../formats/h094.md) · 102/105 named profiles agree with ordered script geometry. The 112 decoded sketches contain 181 point coincidences, zero linked sketch lengths and 55 full circles. The native pressure fixture matches a generated free circle. The explicit radius and origin links in K5.11 need another native control.

[H-095](../formats/h095.md) · All 89 closed profiles pass the planar checks and 291 edges share their local sketch support. The archived K5.1 pocket passes the planar check and fails the support check. For K5.11 the R18 prediction leaves 22 mm clearance if the center stays fixed. The native edit, update and fresh-session measurements remain open.

[H-097](../formats/h097.md) · Four directed joins predict the inverse of the slot traversal, explaining the H-084 ordinal discrepancy. The R21 right arc crosses zero. Both trimmed halves agree with the script and the separately decoded wire. The local report fields recover 257 geometry entries, including six points, given the stored sketch list. Complete mode payloads predicted from the specification improve from 11/35 to 12/35. Only one profile distinguishes traversal from creation order.

[H-117](../formats/h117.md) compares ProfileList and body IDs with the sketch header, repeated value and mode ID by owner and serial. All 2,610 mixed assignments withheld only the conflicting pick. The 87 consistent renumberings passed. Nine of the 87 native paths use secondary bodies.

[H-119](../formats/h119.md) distinguishes eight controlled sketch changes with equal placed circles even when five ID values stay fixed. All 115 native support faces and ordered boundaries agree with their cells. The three supplied native pairs contain no observed target change.

[H-107](../formats/h107.md) · The operation, history input and sketch wire agree on 87/87 Pad and Pocket paths across 41 bodies. All 41 same-body exchanges of intact references pass the ID checks and fail the history check. Exchanging the scope inputs as well leaves 41/41 detectable parent mismatches. Selection within a multi-contour sketch remains open.

[H-112](../formats/h112.md) · Both center lines are separate from the four reported edges and the stored wire. A 1 mm lateral shift contradicts four saved radii across two operations. Shortening the axis segment passes the internal checks. Matching the two remaining scripted profiles brings the combined total to 105/105.

## Native twin

[H-124](../formats/h124.md) · Package C. F2 and F4–F7 hold. F1, F3 and F8 differ at the dimension attribute, body roster and CurrentAxis. All 18 twin operations have four matching sketch IDs. The pending radius explains 13 reference markers and nine flags. The revised readers follow all eight updated circles to R18. The HybridBody remains outside K24 eligibility.

[H-096](../formats/h096.md) · A [macro](TWIN.md) builds the K5.9 design inside CATIA with the same four bare lines and closed circle as the scripted fixtures of H-093. It saves six states of the twin, including an edit without Update and two inactive states, and three stages of a second part with a free circle, a driving radius and an origin attachment. A VBScript engine ran it against a stand-in and detected seven broken variants. All 53 member names occur in pycatia 0.11.1. The [first native run](NATIVE-RUN-1.md) confirmed 11/11 report predictions. Five of eight [file predictions](../formats/h124.md) held as written.

## Rules from the public population

[H-098](../formats/h098.md) · Candidate. A tolerant catalog walker reads 1,248 of 1,256 fetched public parts. The strict reader accepts 73 of 197 in R21. Rules without exception were mined from 196 R21 parts of four producers. Universal rules carry to a left-out producer with one violation in 196 files. Conditional rules break more often and serve as leads. K5.11 passes 598 of 620 checks. All 196 natives have a preview stream and the generated files have none. Eight natives with a Pad have no camera container. `python -m tools.profile98 check FILE` tests any part without the corpus.

[H-099](../formats/h099.md) · Candidate. K5.12 adds a preview stream and three Pad defaults to the bag of K5.11, in the forms that 197 of 197 and 103 of 104 public R21 parts show. Each addition changes its own stream alone. K5.12 leaves 20 of 636 population checks and no universal rule. The named scalars that H-001 read as dimensions are entries of the default values bag in every public R21 file that has them. No CATIA session ran.

## Keys of the value block

[H-100](../formats/h100.md) · Candidate. The `7C0B` value block holds one group of keys and values per object row. With the group grammar that cadmpeg documents, widened by four inline markers and a counted list, the groups close 913 of 913 public blocks with 428,093 keys. A key is one byte below dictionary index 202 and `32` with a 32-bit ordinal from there on. Behind one byte keys each name has few value forms. Read as index plus one, 394,298 of 394,369 fixed keys carry a form of their name. Read as the index, 109,867 of 388,208 do. No key holds the ordinal 202 or one above its population. The NIST FTC-07 part agrees with the ordinals 876 through 894 for a population of 894. The meaning of the values stays open. No CATIA session ran.

## Graphic attributes of sketch elements

[H-101](../formats/h101.md) · Candidate. In 197 public R21 parts no sketch element of 128,710 carries the general graphic attribute alone, the form that K5.7 through K5.12 write on every line, circle and point. Native elements carry a line or point attribute beside it, or no attribute. K5.13 adds the pair that all four producers share. With the identity of K5.12 the specification stream alone changes. K5.13 leaves 18 of 636 population checks where K5.12 leaves 20. The label offsets of a dimension sit on the constraint object. 483 of 533 native radius constraints have them, and K5.13 keeps the form of the other 50 because the values have no default. No CATIA session ran.

## A macro for the circle test

[H-106](../formats/h106.md) · A macro of 432 lines performs the circle test on one generated part: open, tree, stored solid, update, driving radius, R15 to R18, update, save, reopen and measure, and a second pass after a restart. It marks every step in its report before the step starts. A judge names the first step with a finding and derives diameter, depth and roof from volume and centroid. Against the stand-in of H-096 fourteen scenarios end at their step. A moved centre is reported apart from the radius. A stand-in run never counts as native. The macro uses no member beyond those of the twin macro. K5.13 later passed 11/11 steps and 3/3 after the reported restart on [one V5R21 SP0 installation](NATIVE-RUN-1.md).

[H-121](../formats/h121.md) · One macro opens seven generated parts in order and goes on after a failure or a crash: a plain block, a through pocket, a blind pocket, K5.13, then K5.12, K5.11 and K5.9 as controls. A judge names the first rung that fails and its step. The three new parts are in the form of K5.13. The block leaves 0 of 575 population rules, the plates 17 of 624. Against the stand-in every scenario breaks its rung at its step and a crash costs one part. All seven later passed on [one V5R21 SP0 installation](NATIVE-RUN-1.md).

[First native run](NATIVE-RUN-1.md) · 27 December 2026, CATIA V5R21 SP0, one installation. The twin report meets R1 to R11 of H-096. All seven ladder parts of H-121 pass every step. K5.13 passes the 11 steps of H-106 and the 3 steps after a restart: R15 to R18, 169,021.24 mm³, Ø36, depth 10, roof 6, centre on the origin. The 19 saved parts are native containers with identifiers of another host and creation times that match the dialog log. Four readers do not cover the native twin or the R18 saves yet.

[H-126](../formats/h126.md) · Offline. Signed centroids distinguish two 5 mm Hole moves missed by the feature volume test. Solver bindings distinguish K19 from K20 despite identical solids. A thread-depth change also leaves the pilot unchanged. No native feature result yet.

[H-122](../formats/h122.md) · Established for one installation of V5R21 SP0. When CATIA saves a generated part without an edit, 995 of 995 attributes of L1, L2 and L3 keep their value. The solid and the mode stream stay byte for byte. CATIA reorders attributes in 2 to 7 rows and the dictionary, as it does between two saves of its own twin. After the edit to R18, 12 of 15 changed values depend on the session. `Sense` of the circle and `Activity` of the constraint change with the edit.

[H-123](../formats/h123.md) · Open. Eight generated parts with features that the first native run did not cover: the rectangular pocket K5.7 and the Hole cases K13–K16 and K18–K20, through, blind, counterbored, threaded, two in one body, beside a pocket and positioned. One macro opens each, lists shapes, measures before and after Update and saves. A judge compares shapes and volume with the prediction. No fillet. No CATIA session ran on these parts.

[H-129](../formats/h129.md) · Open. Five copies of K5.13 whose specification, solid and display disagree, built by splicing three streams of equal length, and two with features switched off through one attribute. One macro measures each as opened, after Update, with the pocket off and after switching everything on. The report answers whether the solid and the display are a cache that CATIA rebuilds from the specification. No CATIA session ran on these parts.

[H-130](../formats/h130.md) · Open. One macro builds 28 small parts natively, one feature each: limits of Pad and Pocket, ten Hole specimens, shaft, pattern, mirror, boolean bodies, fillet, chamfer, shell, sketch constraints and a formula. Each is saved as built, pending, updated and switched off. All 43 new members are documented in pycatia. Against the stand-in 5 of 28 complete and 23 stop alone. No CATIA session ran.

[H-145](../formats/h145.md) · Open. One macro for the second native session, generated from the tables of H-129, H-130 and H-144. A first run builds 28 specimens, makes the edit of 32 pairs in CATIA and opens the part the offline editor made, and takes nine ablation parts through six saved states. A second run after a restart opens the 73 final saves. Signed centroid in every state. Against the stand-in both runs complete and all 32 pairs pass on both sides. No CATIA session ran.

[H-146](../formats/h146.md) · Open. Five tests inside the session macro that are chosen to be able to fail. 31 mixed parts hold the new value in the specification and the old solid, across thirteen layouts, built as [H-147](../formats/h147.md) checked: does CATIA rebuild, and at which of three steps? The macro replaces the eight bytes of a length in a part that CATIA saved in the session and opens the copy, with an unchanged copy as control. 8 plates use values that no shipped part has. STEP export of the final states, and CATDUA by hand. The plates lie inside the declared range of the generator: floor at least 0.01 mm, wall at least 0.002 mm, lengths from 0.01 mm. No CATIA session ran.

[Second native session](NATIVE-RUN-2.md) · 29 December 2026, CATIA V5R21 SP0, the installation of the first run. Both runs of the session macro completed, 250 of 264 cases, no crash. H-144: 31 of 32 pairs confirmed on both sides and after a restart, E29 fails with `ERR_OSM_DA01`. H-130: 28 of 28 native features in five states, and a pending edit is 12 to 24 bytes of the specification with the solid unchanged. H-129: a marked pending edit is taken by a plain update, the number alone is not, a Pocket switched off and on is built from the stored profile, and a part without a stored solid is built. H-146: test 1 refuted as stated, test 2 not tested because of a faulty copy routine, test 3 holds. CATDUA reports `DOC_4` in generated parts.

[H-149](../formats/h149.md) · Candidate. The propagation of H-102 predicts every bit that CATIA changes for a pending edit in 23 of the 28 native features of the second session, among them ten Hole parameters, shaft, pattern, mirror, bodies, fillet, chamfer, shell and two relations, none of which the rule was found on. Written into CATIA's built save, value and mark give the specification of CATIA's pending save byte for byte in 21, apart from identifier and second. The same writer reproduces the part that CATIA rebuilt at a plain update. Misses: sketch constraints carry one more reference, a moved point and a changed limit type are other kinds of edit. All 32 pairs of H-144 exist as pending parts. No session has opened them.

[H-154](../formats/h154.md) · Candidate. The prediction of H-149 holds on 32 of 32 further native pairs, the originals of H-144 as CATIA saved them opened and pending. In the 60 native parts of the second session all 455 scalars that hold a number are located and the mark is written and checked for 379. The other 76 have no dependents. On 1,246 public parts the reader first got through 85, all R21, because `di54.graph` accepts five kinds of field head and R19 writes others. Read without that list, the objects of 903 parts of R19 to R32 are read and the mark reaches the part for 7,318 scalars. It can be written in the 105 R21 parts whose product node reads.

[H-155](../formats/h155.md) · Candidate. In 23 of 27 native specimens a feature is one group of objects appended to the 52 of the Pad alone: 2 for a mirror, 9 for a fillet, 31 to 44 for a Hole. The group refers to the result before it and one support. Two references lead into it, and only the body changes its shape. A measurement. No graft is written.

[H-156](../formats/h156.md) · Historical. The fixed-width editor lists scalar parameters and their users. Its original verifier accepted 1,067 pending changes across 394 public parts. It missed product identifier collisions when it could not read the product header.

[H-165](../formats/h165.md) · Negative on the original writer. Seven LENGTH edits in five R20 parts reused the product ID. A separate bounded header and attribute reader confirms 1,067 corrected edits in 394 originals. In 250 cases, following explicit links still reaches the part but misses changes to the predicted fields or flags. The shared link reader and native interpretation remain limitations.

[H-160](../formats/h160.md) · Candidate. Two consequences of the R21 rule, read from single parts: the product node is stale exactly when the part object is, and an object with an input that is not synchronized is stale. On the public parts of R19 to R32 the first holds in 673 of 673, among them 11 that were saved with an edit pending, and the second for 10,355 of 10,357 objects. The two exceptions are driven integers of one part. Native control: 682 of 682 and 2,014 of 2,014. Evidence from files, not from CATIA of those releases.

[H-161](../formats/h161.md) · Candidate, with native ground truth. The editor composes the name of each length and angle from the stored names of the objects that own it and CATIA's defaults for the rest. Against the lists of `Part.Parameters` that CATIA V5R21 SP0 wrote in the second session: 230 of 230 names in the 28 parts CATIA built, 456 of 469 in the 32 generated originals, and no differing value. The misses are running numbers of sketch constraints. A parameter can now be edited by name.

[H-162](../formats/h162.md) · Candidate. The specification streams `SPEC`, `OSMN` and `OSMB` are one older form of the same object model, with one version counter that runs from 8 to 26 and continues in `OSMX` from 28. A sequential reader with six switches by version reads the objects of 250 of 263 public parts, with 2,111 lengths and angles. The bit that goes with an unsynchronized input is the stale bit of the framed form: 618 of 693 objects, the rest with only a feature list open. No CATIA session.

[H-164](../formats/h164.md) · Candidate. Behind the objects of the older form stands one record per object with its owner and the serials its fields point to. They read in 242 of the 250 parts: 33,441 records, and every one of 30,848 owners and 32,224 targets is a serial that exists. All 3,287 lengths and angles hang under the part. 1,958 hold a value and are used by another object, in 220 parts. The product stream is in the same form, and its node is stale exactly when the part object is in 213 of 220 parts, 13 of them saved with an edit pending. Reading only.

[H-167](../formats/h167.md) · Candidate, not shown to any CATIA. A pending edit written into parts before R18 by analogy with the framed form: the value, the synchronized bit of every reference on the way to the part, the stale bit of every object on that way, the product node. No header number is changed. 397 of 397 edits pass checks that do not ask the plan, in 176 of the 229 older public parts that read with their links. Independent support for the rule there: in the 16 older parts that CATIA saved with an edit pending, none of 705 synchronized inputs points at an object with an open input and none of 46 outputs of such objects is synchronized.

[H-169](../formats/h169.md) · Candidate, measured on native states. In a complete pending state no synchronized input points at an object with an open input, and no output of such an object is synchronized. Asked by links alone and by identifiers alone, both counts are zero in the 682 parts of the second native session and in the 11 public parts saved pending. Of our 1,067 public edits, 72 leave such references by identifier, mostly a sketch that imports geometry from the edited one. The editor refuses them: 995 edits in 372 parts. No edit was shown to CATIA.

[H-170](../formats/h170.md) · Candidate, off by default. Asked to follow a filled reference without a link to the one other object whose identifier it holds, the plan completes 31 of the 72 edits refused by H-169: 1,026 of 1,067, 383 parts. The 60 native pairs stay as they were, 23 of 28 and 32 of 32. The byte checker of H-165 shares the link reader and does not confirm the wider masks, so the default is unchanged.

[H-171](../formats/h171.md) · Candidate. `catre.universal` is one interface over the readers and writers: open any part they follow, list lengths and angles, change them by the strongest route, create parts of the generated families. It regenerates where `catre.editor` knows the part and marks the edit as pending elsewhere. The map between the editor's dimensions and CATIA's names is found by experiment: 34 of 34 dimensions of 12 shipped families. Through it 370 framed and 176 older public parts were changed, checked and read back. Names are no address in parts of other origins, 10,962 of 30,406 are unique, so every parameter has an id. No file it wrote was shown to CATIA.

[H-172](../formats/h172.md) · Candidate, not shown to CATIA. Every row of the framed form is read token by token to its last byte: all 67,910 rows of the 682 native session parts. On that a feature is moved from one part into another in the specification, with new serials, identifiers, type tags and dictionary indices, bound to the host's part, body, plane and last feature, and marked as pending. Of 22 features in parts CATIA built, 18 pass every check in a generated and in a native plate: chamfer, fillet, nine holes, mirror, three pockets, rectangular pattern, shaft, shell. Between the shipped parts 154 of 165. R21 form only.

[H-173](../formats/h173.md) · Candidate. A schema per kind of object, learned from the 10,592 rows of the 28 parts CATIA built: fields with type, marker and tag, sets of fields, links and the kinds they lead to, owners, type records. 65 kinds. The 12 shipped generated parts hold 333 deviations in 1,139 rows, of few sorts: the body kind, sets of fields of constraints and solids, a `HoleLimit` without an owner, a sketch without `LastReportName`. In hindsight the one design of 32 that failed in CATIA is among seven that hold something never seen at all. None of the other 25 failed. Leads for the writer, not verdicts.

[H-176](../formats/h176.md) · Candidate. The schema as a table keyed by release, kind and role, with the distinct designs behind every field and the states of a part kept apart. A part is judged in three classes: contradiction, weak, unknown. Left out one at a time, the 28 native designs raise 155 contradictions from 12 checks, all open sets, which are demoted. The plate that H-175 imports from STEP holds 19 contradictions of three sorts: a `HoleLimit` without owner and four fields, sketches without `LastReportName`, and the result link of the part properties. CATIA has opened parts with the same three.

[H-177](../formats/h177.md) · Candidate. A feature moved into the plain plate CATIA built is compared with the part CATIA built with that feature, object by object. 16 designs: 1,286 of 1,286 objects match and 1,275 are the same in every field and link. Ten of the eleven others are the bag of default values. The comparison found two defects in the transplant, both fixed: the second feature moved in took a result already taken, and a mirror arrived without a mark. Of 462 objects CATIA marks in its pending saves, 460 are marked. One transplant is proposed for the combined test with its expected volume.

[H-178](../formats/h178.md) · Candidate. The one-byte reals `E7`, `E8` and `E9` are 1, 0 and −1. A line stores a point, a unit direction and two distances, and 5,214 of 5,214 lines give both end points. 213 of 213 circles give their centre, 149 of 150 arcs their ends. A writer scales and moves a sketch. For the plate CATIA built, the scaled sketch equals the one CATIA wrote at that size in 13 of 13 elements, byte for byte. Dimensioned sketches, constraints on the axes and projected geometry are refused.

[H-182](../formats/h182.md) · Candidate. An arc is a `2DCircle` row with a start and an end point. Its start is the point at its first angle in 150 of 150 arcs of public parts, and its last number is the way round: read by it 139 arcs take half a turn or less, against it 30. A writer gives a sketch a closed profile of lines and arcs. The arc row is a circle row with two fields and two links copied from a line. The shipped plate gets four round corners, one corner another radius, an L a round inner corner, each with 13 checks. 98 of 106 native arcs without a turn carry the writer's numbers. No arc from the R21 session exists to compare with.

[H-183](../formats/h183.md) · Candidate. CATIA does not renumber when it removes rows: 158 of 682 session parts hold gaps in their serials, serials always rise, the count stays at the highest serial, and no link leads to a missing row. In 44 pairs of saves CATIA removed 236 rows. Removing them from the earlier save gives the lists CATIA wrote in 44 of 44. An empty list of references is written `E9 4`. A display attribute says its own length, which lets the reader cut the display section of 677 parts, from 621. With it a slot, a triangle and corners with one shared point are written. The number in front of a list field is a stamp that the writers leave alone.

[H-185](../formats/h185.md) · Candidate. The kind of a sketch constraint is byte 30 of the 52-byte description behind `ftype`: the other 51 bytes are the same in 8,945 of 8,945 constraints. Coincidence `22`, tangency `24`, horizontal `31`, vertical `32`, length `25`, distance `21`, radius `2c`, angle `26`. A tangency is written as a coincidence row with another kind. A sketch can be stripped of its dimensions, and a pocket moved in from another part takes a slot, a rounded rectangle, a hexagon or a triangle. Rows can enter an empty list. The number in front of a plain field is a stamp unrelated to its content, which closes the open point of H-183.

[H-186](../formats/h186.md) · Candidate. A dimension stores a kind, what it names and one value, and the value is what the geometry measures: length 823 of 824, radius 495 of 508, distance 406 of 409, the 17 others being saves with a dimension changed and no Update. `blocs` is `elts` in 8,786 of 8,786. Horizontal, vertical, length, radius and distance are written by copying a row of the kind with its parameter. A slot pocket is driven by a radius, a length and two distances, which the editor lists by name. `drive` changes a dimension and leaves the geometry for CATIA to solve.

[H-208](../formats/h208.md) · Candidate, first part. Corpus measured the transplant against public saves before and after a feature was added and found seven deviations. Five are fixed with a check each: the part works on the new feature, the result of a `MechanicalTool` is that of its last feature, a first feature takes the result before it, one number for each catalogue, long words in the dictionary. Of 49 features of CATIA-built parts moved into the shipped plate, 18 arrive and pass all 17 checks, 31 are refused. A second form marks an unbuilt feature as CATIA marks an edit. Open: where a sketch stands across body kinds.

[H-128](../formats/h128.md) · Offline. One [editor](EDITOR.md) identifies 16 generated R21 layouts from the file and regenerates 45 individual dimension changes. K19 and K20 have the same initial solid. Only K20 exposes axis distances. Reopening in this reader does not establish CATIA acceptance.

[H-127](../formats/h127.md) · Offline. Item 5 adds a second Pad, a rectangular recess with two through cuts, six radius constraints and a positioned circle. Four edits from generated files matched fresh builds and four inverse edits restored the originals. All 34 CGM tool stages matched the predicted volume and centroid. Wrong-circle and wrong-axis controls preserve volume. The K9 order control also preserves the final centroid. The combined native session remains open.

## Surface references

[H-108](../formats/h108.md) · Candidate. All 74 public R21 parts with a Pocket hold `Brp` surface references, which left fifteen population statements against the generated plate. Attributed to the feature that precedes them in row order, the references follow edge fillets and sketches. 302 of 372 native pockets and 494 of 1,446 native sketches have none behind them, and 1,000 of 1,021 edge fillets have. The statements describe parts with fillets or with sketches on faces. They ask nothing of a plate whose sketches lie on a plane. The attribution rests on row order. No CATIA session ran.

## Feature composition and regeneration

[H-254](../formats/h254.md) · Negative for automatic identification in
general. A quarter turn changed 28 of 35 Hole ordinals on seven rounded
plates. Geometry selected 11 uniquely. Knowing which cap was the base
raised this to 27. Eight still tied. Across three designs, 16 edits in
eight placements matched the independently recut source. Offline only.

[H-252](../formats/h252.md) · Offline candidate. Reopened A20 keeps two
successive Hole edits. After a STEP export and fresh inference, restoring
only the middle diameter reproduces the last-only recut. Swapping the
two targets preserves volume but moves 12.723450 mm³ each way. All
84 stored stages agree across six states of one input. Native testing
remains open.

[H-242](../formats/h242.md) · The A19 reduction stand-off combines a
six-line Pad with eleven Holes and five through Pockets. All 85 stored
results across five states and all five placed exports match separate
constructions. Narrowing a different pair of slots changes the material
while preserving volume, centre and bounds. One additional STEP input
brings the targeted sample to 18 of 61. Native editing remains open.

[H-238](../formats/h238.md) · Offline candidate. Two more whole STEP
transfers reach 17 of 61 selected inputs. Nine four-edge slot sketches
drive independent through Pockets. All 36 saved stages in the last-slot
experiment agree with separate solids. Choosing the wrong slot preserves
volume on both plates. Exact cylindrical trims remove a sewing error
without relaxing the thresholds. Native behavior remains open.

[H-231](../formats/h231.md) · Offline candidate. Two more whole STEP
plates support last-Hole and flat-end edits. The writer now counts sharp
sides from five through eight. Exchanging equal-coordinate point handles
can leave every constraint satisfied. On the cross plate, swapping the
trimmed diagonal preserves volume, centroid and bounds. Each output
has 160 mm³ outside the other. Native regeneration remains open.

[H-228](../formats/h228.md) · Offline candidate. Two rounded plates
and a six-sided T plate transfer from STEP and support last-Hole edits
without the source. Forty stored stages agree with separate solids.
The chart reader also agrees in material and fails 38 strict bounds
checks. Redirecting one Y target preserves 42 geometric fits. The
binding check catches it. No new native session.

[H-222](../formats/h222.md) · Offline candidate. Two selected
H-221 refusals now yield six straight sketch lines and through Holes.
Separate diameter and contour edits agree with cuts on the input.
The opposite contour edit preserves volume on both parts. Its centroid
fails. H-206 agrees on material for 24 stages and fails 11 strict box
checks. Native regeneration remains open.

[H-221](../formats/h221.md) · Offline candidate. Eight complete
conversions with edits, one in the initial 51 and seven in a separate
directed search of ten. Both new signed transfers belong to one
project. A 10⁻⁷ mm box expansion begins on the straight spline of an
inward quarter before sewing. Empty Boolean differences coexist with
14 strict failures in 16 additional comparisons.

[H-218](../formats/h218.md) · Offline candidate. Recompile a nominal
six- or eight-turn specification into a driven R21 part. All five
saved stages of the back plate match a filleted control in four
states. The inside and outside edits change material in opposite
directions. The independent H-206 reconstruction sews, but its
optimal box fails a strict comparison to the local STEP.

[H-215-transfer](../formats/h215-transfer.md) · Negative for complete
conversion of the SuperAntennaz back plate. A separate nominal
specification retains 16 ordered tangencies with local Pad rank 88/88
through a corner change and a separate four-Hole change. The two
released revisions differ by 55π mm³. Empty Boolean differences coexist
with a strict volume failure. No verified stored solid or native edit.

[H-214](../formats/h214.md) · Four directions and four point-to-support
distances close the eight remaining local motions of the riser profile.
Rank 60/60 in five saved states. A duplicated width in a square gives
59/60 with all 36 geometric checks satisfied. Two span edits keep the
plate centered offline. CATIA behavior remains open.

[H-200](../formats/h200.md) · On the complete rounded riser, 32/32
ordered line–arc pairs agree with cadmpeg across four generated states.
Eight smooth declarations can cover only seven distinct joins. A second
control preserves the largest ID but breaks roster order. The stored
solid, display and STEP checks pass offline. The outline still has
[eight local freedoms](../formats/h200.md#eight-remaining-freedoms).
Native solver response is open.

[H-185](../formats/h185-tangency.md) · The H-183 reader expands the comparison
from 39 type 36 line–arc pairs in 12 parts to 67 in 19. Only 51
give smooth endpoint joins. A one-byte operand conflict and a shortened
line separate declaration, contact and profile continuity. Native
solver behavior is open.

[H-184](../formats/h184.md) · One generated R21 riser joins the sketch,
five saved solids, history and display. The STEP return preserves 17
dimensions after a radius and a diameter edit. A wrong corner preserves
volume and moves 2.897125 mm³ each way. Native tangent behavior is open.

[H-181](../formats/h181.md) · Saved CGM and display of the PixiePlacer
riser support a combined radius and diameter edit without the STEP file.
The separate H-182 sketch matches eight of eight edges and three of eight
for an equally heavy wrong corner. Public parts support the quarter-turn
chart but show 143 exceptions to the half-turn formula. H-184 adds the
document binding.

[H-180](../formats/h180.md) · The FreeCAD Modulathe head plate
survives a 13-dimension edit offline. The wrong pitch retains volume and
centroid but differs by 710.603 mm³ in each direction. Four independently
checked rounded sections are STEP only. The next R21 target is a riser
with both tangent corners and mounting Holes.

[H-178-step](../formats/h178-step.md) · Established offline for a subset of STEP
plates. Five of 24 public development files and eight of ten targeted
ones pass reconstruction, one edit and geometric return to STEP.
The Rust reader confirms the constraints on nine drilled designs.
Three larger layouts remain neutral plans. Native acceptance is open.

[H-175](../formats/h175.md) · Established offline for a synthetic STEP
plate. Five inferred operations and 15 editable dimensions survive a
joint edit. Mirrored holes can preserve both volume and centroid.
A second exporter and native acceptance remain open.

[H-168](../formats/h168.md) · Established offline for one final through
Hole inside the Pocket. Increasing Pocket depth alone shortens its wall
by 3 mm. The exit and all other rims stay fixed. A one-byte history
change redirects the floor to the stock entrance while both stored
shapes remain identical.

[H-166](../formats/h166.md) · Established offline for the rectangular
mounting plate. Three simultaneous changes matched the predeclared solid
and reversed byte for byte. A rotated Pocket can agree on the volume,
centroid and all six circular rims. Compare its eight corners as well.

[H-163](../formats/h163.md) · Established offline on a numbered Hole
collection. All 52 selections reopened and 54 independent depth
edits reversed. Open CASCADE matched 106 states. A joint swap
of two positions works when both individual moves intersect. Swapping
depths instead gives the same shape. Read the owner and signed position
on each revision. Two exchanged display edge tags can leave every
triangle intact.

[H-162-blind](../formats/h162-blind.md) · Established offline for
a flat-bottom Hole 2. All six recovered outer pairs matched at fixed
identity. A Pocket edit and a Hole edit can remove exactly the same
volume. Check the linked depth, rim location and signed centroid.

[H-162-holes](../formats/h162-holes.md) · Established offline for three positioned
through Holes on three plates, with and without a Pocket. After removing
the middle group, both survivors retained all 18 tracked IDs. Open CASCADE
and cadmpeg agreed with the 24 requested states. A dense replacement
passed shape comparison but failed owner comparison in all six cases.
[Compare two revisions](M5.md#remove-the-middle-hole).

[H-159 companion](../formats/h159-survivor.md) · Established offline for either single
survivor of a positioned pair. All 24 pairs were restored at fixed
identity. The 72 individual edits reversed exactly. The alternative
owner at the same point had identical CGM, history and display in
12/12 controls. See the [source comparison](M5.md#remove-one-hole).

[H-159](../formats/h159.md) · Established offline for the six generated
two-Hole plates. Removing and reinserting a preceding Pocket preserved
the 18 tracked Hole object IDs. Editing Hole 2 before or after removal
gave identical bytes at fixed identity. The pinned Rust reader dropped
its diameter on two stale references with no finding.

[H-158](../formats/h158.md) · Established offline for two positioned
Holes after a Pocket. Six equal-volume swaps all moved the centroid.
The second Hole retained its own driver and both openings through a
thickness edit. A one-byte disagreement redirected the pinned Rust
reader's parameter to the first Hole without changing its mesh.

[H-157](../formats/h157.md) · Established offline for the five generated
layouts. Rebinding the Hole after a Pocket shifts both private sketches
and changes the limit predecessor. All 100 varied designs agreed with
independent Open CASCADE volume, signed centroid and bounds. Six corrupted
predecessors escaped the pinned Rust comparison and failed catre readback.
Insertion into a native source remains open.

## The stored body

[H-206](../formats/h206.md) · Candidate for the compact CGM stream, R21 and some later parts. The sense bit of an edge use, the sign of a face and the bit its shell holds for it fix the orientation: 2,934 of 2,934 volumes, intermediate results included, use every edge of a shell once each way, and all 2,934 placed volumes are positive without a chosen sign. Volume and centroid agree with CATIA on 64 parts of our own, 39 distinct bodies, and the volume on one plate CATIA wrote.

[H-207](../formats/h207.md) · Candidate. A radius edit at a fixed centre resizes two walls, moves four corners and trims two neighbours anew. Forecast from the old body, 12 of 12 edits, ten distinct changes, agree with the edited body and with CATIA after its own Update and after restart. In four of the five public pairs of saves by CATIA where only radii changed it gives every corner and the volume of the later body. One of them became readable only after the forecast was written. The fifth, a bore through a round wall, is refused. It does not hold for a rounded corner, where the axis moves.

[H-216](../formats/h216.md) · Candidate. With fillets of a rolling ball, spline patches, extrusions, revolutions, ruled and offset surfaces read from their records all 361 visible native bodies with a readable boundary are placed, 355 without a finding. No face needed another sign rule. The curve in space of an edge has the parameter of its first chart curve on 58,854 of 58,854 distinct edges that state both numbers, 30,615 of them with another number on the second. Exchanged rails, a doubled width, a turned pole grid and a turned direction fail at the corners. Streams before R21 are not read.

[H-233](../formats/h233.md) · Candidate. The body streams before R21, A8/B5 in 76 parts mostly of R20 and E5 in 615 parts of R16 to R20, mostly R19, store the signs of H-206 as written numbers. The same product of sense, face sign and shell number holds in all 4,356 volumes that read. Translated into the compact form 4,340 are placed, positive but for scraps with less volume than 0.001 mm times their area. The first number of a shell marks a cavity. Open CASCADE accepts all 483 bodies it builds.

[H-240](../formats/h240.md) · Candidate. One counted preface stands in front of every body stream from R6 on. 26 of 1,266 public parts stay closed, 338 before. The product of signs holds in all 9,499 volumes whose boundary reads, and 2,138 of 2,156 shown volumes are placed. The preface lists the groups that are shown, in agreement with the history in 954 of 957 parts below 700 kB where that reads. Three parts of R11 show a volume and list none. Planes, lines, relations and ends of edges that leave out what follows from another record are written out again. The volumes of 35 such parts agree with cadmpeg within 1.9e-6.

## Synchronization state and K24

[H-152](../formats/h152.md) · Negative for replacing the first equal number.
Seven of 21 synthetic R21 requests would hit the wrong field. Binary
transfer and the owner-selected value and pending trials reverse exactly.
An additional status bit escaped a comparison of the reported diff regions.
Acceptance of a native-source edit remains open.

[H-102](../formats/h102.md) reads a marker as role and synchronized bit. A header flag agrees with the inputs of 2,671 objects in 37 R21 files and 273 in an R29 file from another producer. The dependency graph predicts all 29 changed markers and 16 flags of the plate saved without Update.

[H-114](../formats/h114.md) · Candidate for six formula dependencies on a separate R21 shaft. Eleven DataBloc inputs disagree with the header rule. The original CAAclean plate still matches all 29 markers and 16 flags. In ten K20 offset trials the regenerated point and section frame fall outside the marker paths.

[H-120](../formats/h120.md) · Seven input changes on the R21 shaft regenerated the specification and sketch wire in memory. All 90 specification and 156 wire omissions were detected, including 30 map limits. Six inverse edits left byte differences. The original solid and display remain stale controls.

[H-134](../formats/h134.md) · Seven saved R18 plates now pass the H-133 specification checks. cadmpeg independently resolves all 28 limits. Four CAAclean examples with another limit form remain outside the supported case. Five of seven displays still warn.

[H-133](../formats/h133.md) · An offline reconstruction from the first R21 resave and pending dimension changed 18 of 423 normalized CGM records. All 423 match the updated twin, including 18 edge adjacencies. The strict mesh comparison stopped at a reader warning. A second offline edit to R20 succeeded. The output is a new synthetic document and has no native verdict.

[H-132](../formats/h132.md) · Offline candidate for H-129. Keep A5’s two disabled operations and remove the saved solid from four coordinated streams. The first R21 twin and the synthetic file agree on 262/262 normalized geometry records. cadmpeg finds both sketch picks and zero faces. Native reactivation and a further edit remain open.

[H-131](../formats/h131.md) · Candidate for H-129. A 27-byte K5.13 change advances the radius dimension to 18 mm with the R15 result intact. The native twin has 13 marker changes and the generated candidate has 14. Both pass the paired pending check. Only a native session can decide the effect of Update.

[H-125](../formats/h125.md) · Package E. The first R21 twin and its unchanged resave predict eight markers, six object flags and a product flag for a 16 → 20 mm Pad edit. The K5.11 control has an extra ResultOUT marker. The CAAclean pending Pad pair matches and all 46 single omissions fail. A manual pending Pad save of the twin is missing. HybridBody writes remain disabled.

[H-103](../formats/h103.md) uses this state in K24. The tool changes a Pad length in a native part and leaves the rebuild to CATIA. Its output has the same record content as CATIA's own save. [The native test](K24-TEST.md) is open.

[H-104](../formats/h104.md) lists what still separates K5.11 from native files. It also records four exceptions to the face order of H-089.

[H-151](../formats/h151.md) · Candidate for the K7 save failure. Six unresolved descriptors across 112 inputs all belong to three variants of the same two-Pad design. An additional BrepAccess symbol resolves the two types at both heights. The solid, display and cadmpeg checks cannot distinguish the two catalogs. A clean native save and edit remain open.

[H-201](../formats/h201.md) · Candidate for writing a whole design. [catre CAD](CAD.md) compiles pads, pockets and holes with free outlines on three planes into one R21 specification and reads the same design back. Its modeller matches 36 of 36 native volumes. Native acceptance of the written tree is open.

[H-212](../formats/h212.md) · Candidate for nine more kinds of feature. Shafts, grooves, edge fillets, chamfers, shells, mirrors, circular patterns, threads and countersunk holes are written row by row from the recipes of public parts and keep them in every check. None has been opened in CATIA.

[H-224](../formats/h224.md) · Candidate for patterns, bodies and planes in written parts. One row along X or Y is a RectPattern, further bodies are added or taken away or stand beside the part, and sketches follow offset and angled planes and flat faces. 224 of 224 random designs of the program read back and rebuild with the same volumes. The side of a partial CircPattern and an Intersect are open and refused. None has been opened in CATIA.
