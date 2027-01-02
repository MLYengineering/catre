# Research status · 2 January 2027

[January evidence and branch revisions](https://mlyengineering.github.io/catre/catpart-research.html) · [Reader exercise](examples/interop/README.md#hole-position-before-and-after-conversion) · [Upstream comparisons](docs/REFERENCES.md#collaboration-questions) · [Coordination](https://github.com/MLYengineering/catre/issues/18)

The [H-223 comparison](formats/h223.md), [H-255 complete writes](formats/h255.md) and [H-257 mixed Hole positions](formats/h257.md) through #206 are offline. The most recent native evidence is from December.

**[H-251 · Two edits of a Shaft](formats/h251.md).** Both selected inner circles move from ±13 to ±11 mm after reopening and changing the round radius. Rounding the outer pair instead preserves volume, area, centre and bounds. Each directional cut exposes 189.348198 mm³ at R2. The R21 specifications and their separate stored solids were checked offline.
**[H-262](formats/h262.md) · Native R21 files, offline.** Of 239 generated face occurrences, 195 match one source pick by pair. Ordered limits distinguish two more candidates. The six linked nested names share one pattern. The exact two-Chamfer chain of H-258 remains open.

**[H-258](formats/h258.md) · Offline.** The plan writer keeps two equal chamfer lengths when no side is specified. After editing the first of two chamfers, 4/4 generated chains reopened with the intended fillet. Moving the fillet to the other edge kept the volume and moved 0.153770 mm³ of material. Native order is open.

**Second native result.** On 29 December 2026 the same tester ran the [session macro](docs/SESSION-2.md) in CATIA V5R21 SP0: two runs with a restart, 250 of 264 cases complete, no crash. [Record and limits](docs/NATIVE-RUN-2.md). 31 of 32 offline edits across twelve layouts are confirmed on both sides: CATIA makes the same edit, and CATIA takes the editor's part. All 28 native features of the harvest were built and saved in five states. A marked pending edit is taken by a plain update. A stale solid without the mark is never noticed, and a Pocket switched off and on is built from the stored profile. A part without a stored solid is built from its specification. E29, the K7 layout, fails with `ERR_OSM_DA01`. The patch of a native file was not tested because the copy routine of the macro was faulty. It is still one installation, a student edition whose licence was not confirmed to us.

**What native parts show, [one page of rules](docs/PATTERNS.md), H-187 to H-194.** 2,006 public designs of 53 producers, R19 to R34, read row by row, and 2,425 pairs of saves. Rules for references, rows per kind, the empty part, adding a feature, names of faces and edges, 25 feature recipes, constraints and unbuilt features, each with a command. Offline. Open and native only: a feature that was never built, which CATIA hardly ever saves. The [H-196–198 branch](https://github.com/MLYengineering/catre/blob/bbbb39763db0e4255a801c4ccd53d85e84d907c3/docs/PATTERNS.md) covers combinations, sketch content and placement. Rebuilding public parts from their tree remains open.

**catre CAD, [H-201](formats/h201.md).** [A parametric CAD program in the browser](docs/CAD.md) writes whole designs of pads, pockets and holes as CATParts. Simple centered plates are complete. All other parts are a feature tree marked as not built, which no CATIA has opened. Its modeller gives the volumes CATIA measured on 18 native specimens in two states. [H-212](formats/h212.md) adds shafts, grooves, fillets, chamfers, shells, mirrors, rings, threads and countersunk holes from the recipes of public parts. The next native session has to show a second Pad, a negative second limit, sketches on YZ and ZX, one Shaft, one EdgeFillet and one CircPattern alone, and one whole design. [H-224](formats/h224.md) adds rows along X or Y as RectPattern, further bodies with Add and Remove, offset and angled planes, and sketches that follow a plane or a flat face. Of 823 public designs 189 open completely, 177 of them with the right solid as far as it can be checked, and 42 more are imported solids. 5 opened that noon. [The count, every message and its state](docs/READING.md). Next offline: to which side `AxialSens` turns, kept in a record, then faces of holes and shafts.

**The stored body, [H-206](formats/h206.md), [H-207](formats/h207.md) and [H-216](formats/h216.md).** `python3 -S -m tools.brep206 PART` reads the visible solid of an R21 part from CGMGeom alone: shells, faces, loops, edges and vertices in mm with their bytes, or the reason why not. Orientation follows from stored signs in every volume that reads, freeform faces included. All 361 visible native bodies with a readable boundary are placed, 355 without a finding. `tools/radius207` forecasts a radius edit from the old body and matches two boundaries as oriented maps. `tools/older233` reads the older streams by translating them, 1,039 of 1,050 volumes of A8/B5 and 3,301 of 3,306 of E5 ([H-233](formats/h233.md)). [H-240](formats/h240.md) opens every form from R6 on with one call and names the shown volumes, 26 of 1,266 parts stay closed and 2,138 of 2,156 shown volumes are placed. [How a program uses it](docs/STORED-SOLIDS.md). The short records of later files read too. Next: the history of 100 parts, which names the row of a solid.

**Package A, [H-149](formats/h149.md).** The propagation of H-102 predicts the pending mark exactly in 23 of 28 native features. Written into CATIA's built save it gives CATIA's pending specification byte for byte in 21. All 32 pairs exist as pending parts with the solid of the original. Open: a session that opens them, the extra reference of a sketch constraint, sketch geometry, limit types and integers.

**Package B, [H-151](formats/h151.md).** Two types under the K7 face support
select a missing catalog. The two heights now have isolated offline trials.
Adding one document symbol resolves both, leaves 29/30 streams identical
and reverses exactly. Keep the published 31/32 verdict. The next combined
test needs a clean save before the 16 → 22 mm edit, then Update, save
and restart. Stop at any warning.

**Reach, [H-154](formats/h154.md).** 32 of 32 further native pairs are predicted exactly. In the native parts the mark is written for all 379 scalars that something depends on. Of 1,246 public parts the objects of 903 are read, R19 to R32, after the reader was freed from a list of five field heads that had held it at 85. A mark can be written in 105, all R21. Next for parts from elsewhere: the product node outside R21, references that end in `missing indirect result`, other header forms, and evidence that the bits of R21 mean the same in R19.

**The transplant after Corpus, [H-208](formats/h208.md).** Five of seven deviations that Corpus found are fixed, 17 checks. `transplant(..., form='settled')` marks the new feature as CATIA marks an edit. Open: the owner of a sketch across body kinds, and a first feature whose input stands last in its row.

**Dimensions written, [H-186](formats/h186.md).** `constrain186.add` writes horizontal, vertical, length, radius and distance, `align` holds every flat or upright line, `drive` changes a dimension and leaves the solving to CATIA. A stripped and rewritten sketch is driven by parameters again. Next: a feature on another plane than its donor's, and one command that takes a description of a part and writes it.

**Constraint kinds, [H-185](formats/h185.md).** One byte says the kind of a sketch constraint. `outline182.tangent` writes tangency, `outline182.strip` takes the dimensions out of a sketch, and a pocket moved in from another part then takes any outline of lines and arcs at any place.

**Taking rows out, [H-183](formats/h183.md).** `remove183.remove` drops rows the way CATIA does, without renumbering. `outline182.outline` now takes surplus edges out and, with `shared=True`, writes every junction as one point.

**Arcs, [H-182](formats/h182.md).** `python3 -m tools.outline182 outline` gives a sketch a closed profile of lines and arcs from points and edges, the form H-180 hands over. Round corners, one corner changed, an inner corner that runs with the clock. Junctions are two points with a tie.

**Sketch geometry, [H-178](formats/h178.md).** The short reals are 1, 0 and −1, and a line gives its end points from its own numbers in all 5,214 lines. `python3 -m tools.sketch178 resize` scales and moves a sketch, checked byte for byte against sketches CATIA wrote. `polygon` gives a ring of lines other corners and more edges: the plate becomes an L or an octagon, with 10 checks. Nothing native exists to compare a new edge with. Next: profiles closed by shared points, circles and arcs in a profile, and a sketch written from nothing.

**A transplant against CATIA's own part, [H-177](formats/h177.md).** Moved into the plain plate CATIA built, a feature gives the part CATIA built with it: 1,286 of 1,286 objects in 16 designs. Two defects found and fixed. One transplant, K14 with the pocket of K5.13, is ready for the combined test with its expected volume of 169,668.408 mm³.

**A table for the writer, [H-176](formats/h176.md).** The schema keyed by release, kind and role, with the designs behind every field, and a judge with three classes. On the plate imported from STEP by H-175: 19 contradictions of three sorts, none in Hole support, previous result, profile or the owned limits.

**What CATIA writes, [H-173](formats/h173.md).** A schema per kind of object, learned from the rows CATIA wrote, and a check of any part against it: `python3 -m tools.schema173 conform FOLDER PART`. The generated parts differ from what CATIA wrote in a few sorts of places, listed for the generator. The one design that failed natively is among the seven the check sets apart. Run it on every design before a native session.

**Moving features, [H-172](formats/h172.md).** Every row of an R21 specification reads to its last byte, and a feature can be appended to another part from it: `python3 -m catre.universal add HOST DONOR FEATURE OUT`. 18 of 22 features from parts CATIA built pass every offline check, eight kinds. Solid and display stay the host's, the feature is pending. Whether CATIA builds it is the native question that decides this route. `tree` gives everything a specification says as plain data, the first step of taking a design out of CATIA.

**One tool, [H-171](formats/h171.md).** [`catre.universal`](docs/UNIVERSAL.md) opens a part of either form, lists its lengths and angles, changes them by the strongest route that exists and creates parts of the 12 generated families. Regenerated where `catre.editor` knows the part, pending elsewhere, and each report says which and how far CATIA has confirmed that route. 546 public parts changed, checked and read back through it. Free composition joins when [#87](https://github.com/MLYengineering/catre/pull/87) is in.

**Area A, [H-156](formats/h156.md) and [H-165](formats/h165.md).**
An independent check found seven edits across five R20 parts that reused
the product ID. The original verifier accepted them. The editor now
reserves the ID in described product records and refuses an unknown
product ID. All 1,067 corrected edits in 394 public parts passed the
fixed-width byte comparison, including 620 edits in 217 R19 parts.
The public originals have no native edit result.

**Parts before R18, [H-162](formats/h162.md) and [H-164](formats/h164.md).** 263 public parts keep their specification in an older, unframed form. Objects read in 250 of them and links in 242: owner, path from the part and users of every length and angle. The stale bit is the same bit, and the product node follows the part object in 213 of 220. 

**Complete marks, [H-169](formats/h169.md).** No part that CATIA saved with an edit pending leaves a synchronized reference at a changed object. 72 of our 1,067 public edits did, where a sketch imports geometry from the edited one. The editor refuses them now: 995 edits in 372 parts. With `--follow` the plan goes through such a reference by its identifier and 31 of the 72 pass ([H-170](formats/h170.md)). Off by default: the second checker does not see those references. A native test of one such part decides.

**An edit there, [H-167](formats/h167.md).** `tools/elder167` writes a pending edit into such a part by analogy with the framed form, without touching a header number: 176 parts, 397 of 397 edits verified offline. A candidate. Whether CATIA takes marks without a new identifier is the open native question for both forms.

**Names, [H-161](formats/h161.md).** The editor lists each length and angle under the name CATIA gives it, such as `Part1\PartBody\Pad_Block\FirstLimit\Length`, and takes that name for an edit. Against CATIA's own lists of the second session: 230 of 230 in native parts, 456 of 469 in generated ones.

**The marks in other releases, [H-160](formats/h160.md).** Two consequences of the R21 rule hold in every public part that reads, R19 to R32: the product node is stale exactly when the part object is (673 of 673, 11 of them saved pending), and an object with an open input is stale (10,355 of 10,357). Both are now checks of the editor. A gap in its identifier check that [H-158](https://github.com/MLYengineering/catre/blob/2c48223614c07ce22d09324148fa74e910e7cc63/formats/h158.md#pending-edits) found is closed.

**Feature groups, [H-155](formats/h155.md).** In native parts a feature is one appended group of 2 to 47 objects with a short interface. A graft needs a writer that changes lengths, which does not exist yet.

**Generated groups.** [H-157](formats/h157.md) composes
generated groups, rebinds the through Hole to the preceding result and
checks the complete file. [H-158](formats/h158.md) binds two positioned
Holes to separate predecessors. On six plates the second diameter changed
without moving the first wall. All 18 states agreed with separate solids.
[H-159](formats/h159.md) removes and restores the preceding Pocket with
both Hole owners intact. Editing Hole 2 before or after removal produces
identical bytes at fixed identity. Both paths use the same six plates.
[H-159 companion](formats/h159-survivor.md) preserves either Hole after removing the other.
All 24 pair restorations and 72 reverse edits matched at fixed identity.
Replacing the surviving Hole with a new one at exactly the same point
can leave CGM, history and display byte-identical.
[H-162-holes](formats/h162-holes.md) stores an ordered collection of up to three
positioned Holes. After deleting 2, the reopened file still exposes
`hole1.*` and `hole3.*`. Widening 3 before or after removal agreed
byte for byte at fixed identity in six cases. The separate kernel
matched 24 states and cadmpeg resolved all 60 Hole occurrences.
[H-162-blind](formats/h162-blind.md) adds an independent depth to
a flat-bottom Hole 2. Open CASCADE matched 18 states and cadmpeg read
48 Hole occurrences. All six depth reversals and all six restorations
of the outer pair recovered the original bytes at fixed identity.
Changing the wrong floor can remove exactly the requested volume.
[H-163](formats/h163.md) decouples extent from number. Use `--bore`
for each numbered cut and `edit --also` or `editor.edit_many` for
a single rebuild from several named dimensions. All 52 selections
reopened, all 54 depth edits reversed and 96 removals recovered the
original bytes after reinsertion at fixed identity. The kernel matched
106 states. cadmpeg resolved 234 Hole occurrences. Exchanging two Hole
positions and exchanging their depths yield the same shape in the
control. The intended owners differ. A two-byte display swap also
escapes a triangle comparison.
[H-166](formats/h166.md) adds a centered rectangular Pocket with
positioned Holes. All 26 nonempty selections on one plate reopened
and matched the OCP and cadmpeg checks. A joint edit moved three
drivers and kept 12 fixed. The solid, display and reverse reconstruction
passed. Rotating the Pocket preserves the volume, signed centroid and
all six circular rims. Its corners expose the wrong cut.
[H-168](formats/h168.md) puts the last through Hole inside the
rectangle. Its wall spans 6–20 mm, 9–20 after an isolated depth edit
and 9–24 after the joint edit. Both edits reversed byte for byte.
A wrong parent can pass both saved shape checks. Verify the history
and the face name as well as the two rims.
Native-source insertion and native acceptance remain open.

**Whole parts, [H-180](formats/h180.md).** The Modulathe head plate
from FreeCAD survived a last-diameter edit and a separate 13-dimension
mounting change offline. The second reader matched all twelve positions
in the three CATParts. Wrong pitches preserve mass and centroid. The
two [H-178-step](formats/h178-step.md) groups now give six of 24 and nine of
ten complete round trips. The larger group includes four plain blocks.
Seven through Holes can fit on bare stock. The 20-Hole case cannot.
The lathe plate still needs native Edit, Update, save and reopen.

**Curved riser, [H-181](formats/h181.md).** Reopen the saved CGM and
display and edit a corner and a bore without STEP. All three inverse
edits are byte exact. The H-182 sketch in a separate host matches the
wire on eight edges, versus three with the wrong corner.

**One rounded CATPart, [H-184](formats/h184.md).** The riser now has a
Pad, four positioned Holes and 17 offline dimensions. It survives the
two predicted edits and a return through STEP. It is separate from the
two STEP groups. The writer recomputes tangent points. CATIA edit,
Update, save and fresh-session reopen remain open for this design.

**Line–arc tangency, [H-185](formats/h185-tangency.md).** The R21 development
sample gives 39 direct type 36 pairs, including 26 smooth joins.
With the H-183 reader these counts increase to 67 and 51 respectively.
Two smooth joins use different endpoint handles. Matching the constraint
code alone would also admit 16 other cases. The [pending sketch check](formats/h185-tangency.md#checking-the-pending-writer-from-112)
matches all eight smooth joins and only six on the kink with #112.
With [#116](https://github.com/MLYengineering/catre/pull/116), all four
pending controls mark the solver stale and open the list reference.
The shared versions retain the deleted constraint's last seen ID.
Check the operand after native Update and save.

**A physical Hole after a change of frame, [H-254](formats/h254.md).**
The [editor](docs/M5.md#transfer-a-hole-pick) can take a diameter pick
from another congruent rounded CATPart. The original prediction failed
on symmetric parts. Of 35 picks, 11 are unique by geometry and 27 with a
known face. The remaining eight require more information. All 16 selected
edits on three designs reached their intended axes offline.

**Two successive Hole edits, [H-252](formats/h252.md).** The complete
rounded plate writer now reaches thirteen positioned through Holes.
A20 takes the selected sample to 19/61 STEP inputs offline. A new
inference after STEP export recovered all 36 exposed dimensions. Undoing
the first edit retained the second. Native acceptance remains open.

**Interior slot edit, [H-242](formats/h242.md).** A19 adds one
complete NEMA 23 stand-off to M5.14, reaching 18/61 targeted STEP
inputs offline. Eleven Holes precede five slot Pockets. Narrowing
slot 3 by 1 mm preserves the first fourteen stored results and adds
403.314129 mm³ to each remaining result. All 85 stages across five
states and five placed exports agree with separate solids. Native
edit, Update, save and fresh reopen remain unverified for this design.

**Multiple slots, [H-238](formats/h238.md).** M5.14 transfers the
whole A27 and A18 plates, taking the targeted sample to 17/61.
The editor changed the last width without STEP. All 36 stored stages
and four placed exports agree with separate solids. The default
spline fit exceeded the A18 volume threshold. Using exact cylindrical
trims for these parts passes the same limits. No native verdict.

**Variable sharp profiles, [H-231](formats/h231.md).** The same M5.13
writer now handles convex Pads with five to eight straight sides and
one to seven through Holes. A14 and A15 take the selected STEP sample
to 15/61 whole offline transfers. A16 is a repeat. On A15 choosing
the wrong diagonal changes 320 mm³ in total even when mass, centroid
and bounds match. The separate sewn-shell check still fails strict
bounds on 34/40 stages. No native run for these parts.

**Longer Hole series, [H-228](formats/h228.md).** A29, A28 and A16
keep five, seven and five through Holes respectively. All three pass
separate first- and last-bore edits offline. The last edit preserves
all earlier CGM records. All 40 stored stages agree with independent
construction. The additional sewn surface comparison still fails the
box test on 38. A synthetic wrong sketch passes 42 numerical fits.
The three targeted cases bring the H-221 sample to 13 transfers out
of 61. Native editing and wide display support remain unverified in CATIA.

**Oblique edges, [H-222](formats/h222.md).** M5.13 reconstructs the
gripper jaw and encoder plate as six-line Pads and positioned Holes.
The two original parts, two smaller bores and two moved vertices all
agree with separate controls, also after STEP export. cadmpeg matches
144 relations and 72 endpoints. The additional H-206 comparison agrees
in material but fails the strict box check on 11 of 24 stages.
Two known refusals bring the H-221 sample to ten offline transfers.
Native regeneration remains open.

**Whole STEP transfer, [H-221](formats/h221.md).** Eight of 61
public components from 19 projects complete an offline edit. One
of 51 initial files and seven of ten directed discoveries pass.
Both eight-turn mounts come from one additional family. All 48
filleted stage checks and 128 ordered tangent pairs agree. H-206
leaves no material difference in 16 states. Its strict box check
still fails in 14. A straight spline already carries the 10⁻⁷ mm
expansion before sewing. No new native session.

**Stored back plate, [H-218](formats/h218.md).** M5.12 builds the
nominal Pad, two inside turns and four through Holes from the prior
specification alone. All 20 saved stages of four states agree with a
separate filleted solid. All 16 tangencies, 500 display triangles and
244 normals read in each. Editing one inside radius from 20 to 18 mm
removes 81.548698 mm³. H-206 sews the final surface trims, but its
bounding box fails the strict check against the exported STEP. The
original STEP fit and native acceptance remain open.

**Transfer to a second part, [H-215-transfer](formats/h215-transfer.md).**
The full importer refuses the SuperAntennaz back plate. The experimental
Studio bridge keeps two inside and six outside turns, rank 88/88 and
all 16 ordered tangent pairs in three nominal states. The known reverse
edit reproduces the four diameter changes in the fitted model. The
strict volume check on the original recut fails despite two empty
Boolean differences. The unbuilt file alone supplies no verified geometry.

**Constrained Pad outline, [H-214](formats/h214.md).** The opt-in
`--rounded --constrain-outline` path adds four directions and four
distances. The H-191 reader finds rank 60 of 60 on the Pad sketch
in five states of one riser. Giving a square two width constraints
instead of width and length fits all 36 relations but loses one rank.
The reader rejects it. All 19 dimensions return through STEP.
Neither the complete part nor the auxiliary Hole sketches have
a native solver verdict for this layout.

**Complete tangent profile, [H-200](formats/h200.md).** The opt-in
rounded importer preserves eight tangencies, eight ties and four
driving radii through both edits. All 17 dimensions return through
STEP. cadmpeg matches 32/32 ordered pairs across four states of one
design. A repeated pair leaves eight smooth contacts at seven distinct
joins. Two calculations leave [eight local freedoms](formats/h200.md#eight-remaining-freedoms)
in the H-200 layout. H-214 supplies the additional drivers. The
synchronized riser and the pending K14 comparison are separate cases.
Neither has a native solver result.

**Session 2 follow-ups, in their original order.** A: done offline as far as scalar parameters go, see above. B: retest the catalog candidate in the next authorized session. C: the two usage counts of `DOC_4`. D: make a save that CATIA warned about visible to the reader, and let `saved122` read Hole layouts. E: a faithful byte copy in the macro, a pattern specimen that shows its edit, an honest duration. F: a second, authorized installation. [Work packages](docs/NATIVE-RUN-2.md#work-packages).


**First native result.** On 27 December 2026 one tester ran the twin, ladder and acceptance macros unmodified in CATIA V5R21 SP0. All seven generated parts opened, updated and saved. K5.13 took the edit from R15 to R18, rebuilt to 169,021.24 mm³, and read the same after save, reopen and a restart. The twin report meets R1 to R11. The saved parts carry identifiers that the generator never writes. See the [first native run](docs/NATIVE-RUN-1.md). It is one installation and one design. The [current test plan](docs/ROADMAP.md#next-combined-test) and [Next work](#next-work) govern the next run. The historical notes below record what was known at each checkpoint.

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

[H-113](formats/h113.md) finds a constrained R21 center line and an R29 candidate construction line outside the saved wires. All 11 reported lines match CGM independently. Six shaft perturbations distinguish changes in formula values from mere dependency. The two dimensions at 76.2 mm respond to different inputs. No CATIA update was tested.

[H-116](formats/h116.md) reconstructs both FTC-07 triangles from endpoint IDs and signed directions. On the R21 shaft, raw IDs close a false ring. In 60 CAAclean line sketches, explicit point coincidences and separate handling of center lines and Hole sections recover 47 closed and 13 open paths. All 428 curve endpoints agree.

[H-080](formats/h080.md) found 112 misplaced parameter display keys across 37 earlier builds. The [separate comparison generator](formats/h081.md) corrected them without changing any other bytes. The historical inspectors still enforce their old encoding. K20 uses the local key directly. The K12 zero-X child order, K19 repeated constraint ordinal and earlier Pocket mode order remain research questions.

The focused suite passed 114/114 with the local development inputs. Two missing archives initially blocked two of 367 tests. [H-082](formats/h082.md) recovered the exact K5.5 and K5.6 control bytes against their historical digests and added two tests for the recovery process. The final discovery run passed 369/369 with no skips. K5.7 and K5.9 reproduced exactly. Both locked evaluations stopped at G0 because the required corpus was absent. No CATIA session ran. [Progress and remaining gates](docs/ROADMAP.md#distance-to-the-goal-after-k20).

[H-115](formats/h115.md) moves a K20 Hole by editing its stored offset, sketch frames and linked CGM fields. All 14 edits matched fresh builds after redisplay. The locator rejected 38 single stale fields. Two related CAAclean saves have split arcs and an additional tool box. They lack position distances and remain read-only controls.

## K21 · Reader and native revision evidence

The short-ID and K5.11 contributions originated in [f7cc50e](https://github.com/MLYengineering/catre/commit/f7cc50ed577c5e32e340c6b6c3b573705c7754a8) and [6a65169](https://github.com/MLYengineering/catre/commit/6a65169f18a37f6a939cb2222d0753142d5f26c2). Their original numbers 077 and 078 were already used by K20. They are registered below as 083 and 084. Historical K20 measurements and generators remain available.

[H-083](formats/h083.md) checks 40 SHA-verified development files, of which 37 have supported framing. Positive graph decodes rose from 1,552 to 3,566 of 4,332. Confirmed histories rose from 10 to 31. The identifier reader recovers 3,661 positive IDs with zero measured mismatches. The public API remains unchanged. [H-084](formats/h084.md) verifies body member order and IDs in 35/35 cases and the complete mode payload in 11. K5.11 follows the observed order and one native identifier pattern. The four controlled comparisons keep the old K5.9 geometry unchanged. The H-080 check verifies 17/17 keys on K5.11. All 42 named K13 through K20 cases reproduced the 9d9ba30 hashes.

[H-085](formats/h085.md) corrects the direction of H-072 and reconstructs all 145 common value and link bodies in a known CAAclean revision pair. The edit also adds a parameter. [H-086](formats/h086.md) confirms all six cylindrical limits and the 220 vertices and 440 triangles predicted for the second save. A stale save on a different design reorders triangles without changing its surface. No new native file or general update trigger is claimed.

Full discovery passed 401/401 with the SHA-named development sets, FTC-07, SciPy, CadQuery, cadmpeg 0.7.12 and the comparison parser. K5.7, K5.9 and K5.11 matched their digests. Both locked evaluations stopped at G0 because the required corpus is absent. No CATIA session ran.

[H-087](formats/h087.md) adds the native pair version_business_v1 and v2. Update after an unrelated addition kept the Pad's identifiers and body tag. After an upstream edit and Update, all five operations of the version pair received new ones in both channels. The stamp move and marker rule of H-085 hold on this pair without a change. [H-084](formats/h084.md#native-mode-order-and-identifiers) now explains the five mode payload differences. Four come from geometrical sets, one from the numbering of a slot profile.

K5.11 is [included in the repository](examples/native/K5_11.CATPart) under its own [CC0 dedication](examples/native/K5_11.CATPart.license). `.gitignore` names the three public examples, and the tests fail if one is missing.

A fresh clone ran 406 tests with the 40 CAAclean files of H-083. There were 388 passes, 14 skips and four errors. The errors need the H-048 inputs 01bd888d or 13875790, which were absent. The last complete run without H-087 is the 401/401 above. Both locked evaluations stopped at G0. No CATIA session ran.

## K23 · Complete offline version revision

[H-092](formats/h092.md) builds a whole file from the earlier CAAclean version save and the declared 25 → 31 mm edit with one String. The 96,379-byte output agrees with 37/45 native region payloads. [CGM](formats/h088.md) differs in one timestamp byte. [History](formats/h089.md) has the predicted 38 scopes and 125 cells with different clocks and physical order. Both [display geometry streams](formats/h090.md) match. The [full specification](formats/h091.md) matches with two root clock coordinates.

With the measured save context, 44/45 payloads match. Only a separate packaging check using the native JPEG reproduces the complete 96,861-byte v2 digest. The known pair informed the rules. No blind replication or CATIA session ran.

cadmpeg 0.7.12 agrees on geometry and 15 features with v2. It compares no parameters and leaves all five profile selections unread. Its 24 orientation findings and blocking history loss also occur in both original files. The [STEP solid](formats/h092_solid.md) passes both Boolean differences against a separately constructed plate. The same test detects stale height and a 1 mm displaced through bore.

On the current checkout all five H-048 inputs passed SHA verification. The requested mixed55, key80 and solver77 suites passed 17/17 before the rebuild. Full discovery passed 445/445 without skips. All seven H-088 through H-092 reports reproduced with the pinned reader. The three shipped examples retain their hashes. Both locked evaluations stop at G0 because the required corpus is absent.

[H-105](formats/h105.md) checks circular face ancestry. The start parameter distinguishes the two halves missed by center and radius alone. All 66 swaps per H-092 sibling and one per generated control were detected offline. Rotated frames remain open.

[H-109](formats/h109.md) distinguishes an annular floor from two separate floors using shared edges. A through cut retains neither cap. The explicit contour selector remains open.

[H-110](formats/h110.md) catches circle swaps across sketches. A swap within one sketch survives. Compare left and right selection by opening position and centroid X after native reopen.

[H-111](formats/h111.md) matches local circle labels on 110 edges. Retain the wire check. A native reorder could distinguish list position from persistent identity.

[H-118](formats/h118.md) links the mixed slot to four immediate walls. Its history digits follow the wire. Label persistence after a native edit remains open.

## Sketch controls for K24

[H-093](formats/h093.md) extracts five pinned CAAclean construction scripts as data. [H-094](formats/h094.md) matches 102/105 named sketches in local coordinates. The three unresolved sketches contain trimmed circles or lines without the required endpoint links. Among 112 readable sketches all 181 constraints are point coincidences. None of the 55 circles has the bound radius and origin link added by K5.11.

[H-095](formats/h095.md) separates planar geometry, solver links and wire support. All 89 closed CAAclean profiles pass the planar and support checks. The archived K5.1 pocket has a closed rectangle on a different plane identity from its support. That mismatch is absent from all three current examples. Both K5.7 width edits and the two conditional R18 predictions agree with fresh builds. No CATIA edit has been verified.

All 500 local tests passed without skips, including the five H-048 inputs and the 40 H-083 inputs where applicable. All three shipped files and the H-077 report retain their hashes. Both locked evaluations stopped at G0 because the required corpus is absent.

[H-107](formats/h107.md) independently traces 87 Pad and Pocket selections in 32 development files to their saved history and 289 sketch edges. All 41 same-body exchanges pass the specification ID checks. The history detects all 41, and the parent cells still detect all 41 after exchanging the history inputs too. This is a read-only, whole-sketch check. Native editing remains open.

[H-117](formats/h117.md) keeps the raw Profile when sketch IDs conflict. The sketch header detects matching wrong member and body IDs on 87/87 paths. A separate mode ID catches 87 coordinated changes to all four specification copies that pass H-107. Consistent changes to all five copies remain ambiguous.

[H-119](formats/h119.md) checks the support face and four ordered edges on 115/115 R21 sketches. Eight in-memory target changes kept the same circles and cut per Pocket. Stale support cells escaped the plane and cut checks on all eight. A native sketch replacement remains open.

## K24 · A macro for the native twin

[H-096](formats/h096.md) emits a [macro](docs/TWIN.md) that builds the K5.9 design inside CATIA V5. It draws the four bare lines and the closed circle of the [scripted fixtures](formats/h093.md) and adds the centre link and the driving radius that only K5.9 and K5.11 have. It saves six states of this twin. They are the first save, an unchanged resave, the R15 → R18 edit without Update, the same edit after Update, the pocket deactivated and both features deactivated. A second part supplies the control that [H-094](formats/h094.md) asks for, saved with a free circle, then with a driving radius, then with its centre on the origin. The macro opens no generated file. Nineteen predictions for the report and for R21 saves are frozen.

**The macro has not run in CATIA.** The VBScript engine of Wine 9.0 executed it against a [stand-in object model](tools/twin96_mock.vbs). The run completed in four direction scenarios and without Space Analysis, stopped as intended in two and refused five unsuitable starts. Seven deliberately broken macros were detected. All 53 automation members it uses occur in the pycatia 0.11.1 wrappers. The stand-in follows the same reading of the interface as the macro, so none of this is native evidence.

The [test conditions](docs/CATIA-TESTING.md#before-opening-a-file) now leave the choice of seat to the tester. The rules for an empty session, fresh copies, no PLM and no company data are unchanged. [Draft calls for testers](docs/CALL.md) are ready for the project owner to post.

All 21 twin tests passed with Wine and pycatia. Without both, 13 passed and the rest were skipped. Full discovery in a checkout without the development inputs ran 521 tests with SciPy 1.17.0, the pinned reader, pycatia and Wine. There were 436 passes, 83 skips for absent inputs and two errors in test_display and test_mixed_boss, which need CadQuery. The three shipped examples reproduced their digests. The locked evaluator stopped at G0 because the corpus is absent. No CATIA session ran.

## Rounded slot constraints

[H-097](formats/h097.md) resolves the one nonsequential profile in H-084. Following four coincidence links predicts the traversal 1 → 4 → 2 → 3 and hence the ranks 1, 3, 4, 2. Both arc limits match the script after accounting for a turn through zero. The independent CGM wire agrees on all four directed edges. The read-only comparison now covers 103/105 named sketches. The separate research projection reproduces 12/35 complete mode payloads from the specification, up from 11/35. The production path is unchanged.

All five in-memory counterexamples were rejected. The pinned display reader agrees at 36 rim points. All 509 local tests passed without skips. The three example hashes are unchanged. No native edit ran. The locked evaluator stops at G0 without the required corpus.

[H-112](formats/h112.md) completes 105/105 named sketch comparisons in the frozen development set. The Shaft and Groove center lines are absent from both reported contours and saved wires. Shifting either axis by 1 mm preserves those checks and contradicts both of its saved cylinder radii. Both examples come from one R21 file.

## Rules from the public population

[H-098](formats/h098.md) fetched 1,256 public development parts by digest and mined rules without exception from the 196 R21 parts of four producers. A tolerant catalog walker reads 1,248 of the 1,256 files. The strict reader accepts 73 of the 197 in R21. Left-out producers show how far the rules carry. Universal rules hold on an unseen producer with one violation in 196 files. Conditional rules break more often and are leads.

K5.11 and K5.9 pass 598 of 620 applicable checks, K5.7 passes 586 of 605. None of the three leaves a field, order, head or count rule. All 196 natives have a `CATPreview` stream and the generated files have none. Natives with a Pad carry the word `Prism_EndLimit_Length` in 102 of 103 cases, and natives with a dimension axis record carry three offset words in 95 of 95. The generated files lack them. The camera container is absent from eight natives with a Pad, so H-084's 37 of 37 reflects one producer.

`python -m tools.profile98 check FILE` tests any part against the [recorded rules](state/h098_rules.json) without the corpus. The corpus stays local. CAAclean was not fetched in this session. All 16 profile tests passed with the corpus and 15 without. Full discovery in this checkout ran 537 tests with 451 passes, 84 skips for absent inputs and the two errors that need CadQuery. The three shipped examples keep their digests. No CATIA session ran.

## K5.12 · A candidate that follows the population rules

[H-099](formats/h099.md) builds K5.12 from K5.11 with two additions. A `CATPreview` stream holds four zero bytes and a baseline JPEG of 130 × 110 pixels, the form of all 197 public R21 previews. The default values bag holds `Prism_EndLimit_Length`, `Prism_ThickThin1` and `Prism_ThickThin2` in the form and order that most of the 104 native parts with a Pad show. With the identity of K5.11 each addition changes its own stream alone, and the build without either equals the shipped K5.11.

K5.12 leaves 20 of 636 population checks and no universal rule. K5.11 leaves 22 of 620. Fifteen of the remaining statements concern surface references that simple native parts lack as well. The other five are graphic attributes of lines, points and the dimension, whose value forms are not decoded yet. An independent JPEG decoder reads the picture. The sketch readers see the same design as in K5.11.

The named scalars that H-001 read as dimensions are entries of the default values bag in every public R21 file that has them, 111 of 111 for `Prism_EndLimit_Length`. They hold what a dialog proposes for the next feature. Editing one cannot change a stored solid.

K5.12 is generated with `python -m tools.k512`. The [file](examples/native/K5_12.CATPart) is shipped under its own [CC0 dedication](examples/native/K5_12.CATPart.license). All 12 K5.12 tests passed with the corpus and Pillow. Full discovery in this checkout ran 549 tests with 463 passes, 84 skips for absent inputs and the two errors that need CadQuery. K5.7, K5.9 and K5.11 keep their digests. No CATIA session ran.

## Keys of the value block

[H-100](formats/h100.md) answers a question that the [cadmpeg](https://github.com/cadmpeg/cadmpeg) reader lists as open, from files alone. The value block behind the object rows holds one group of keys and values per row. With the group grammar that cadmpeg documents, widened by four inline markers and a counted list, the groups close 913 of 913 public blocks with 428,093 keys. Below dictionary index 202 a key is one byte. From 202 on it is `32` with a 32-bit ordinal, and that ordinal is the index plus one.

The evidence needs no assumption about the base. Behind one byte keys each of 25 names has few value forms. Read as index plus one, 394,298 of 394,369 fixed keys carry a form of their name. Read as the index, 109,867 of 388,208 do. No key holds the ordinal 202 or one above its population. The fixed ordinals of 450 of 454 parts select exactly the last dictionary entries in the order of their first use. The NIST FTC-07 part, which cadmpeg holds, agrees.

The writer already used this form. A candidate that adds `VPLine` or `VPPoint` must append the words in that order, and their value forms per name are now on record. The cadmpeg maintainer answered on 23 December that the count speaks for one-based ordinals and that their zero-based reading is a likely error. Their reader also stopped one byte keys at `7F`, and 18,272 of 30,725 such keys lie above it. All 14 tests pass, two of them only with the population and the NIST part. No CATIA session ran.

## K5.13 · Graphic attributes of sketch elements

[H-101](formats/h101.md) reads the value block of the 197 public R21 parts object by object. No native sketch element of 128,710 carries the general graphic attribute alone. K5.7 through K5.12 write exactly that on all 13 elements. Native lines and circles carry `VPLine` beside it and native points `VPPoint`, and 2,251 elements carry nothing.

K5.13 is K5.12 with the pair that all four producers share. With the identity of K5.12 the specification stream alone changes, and the build without the addition equals K5.12. The sketch readers see the same design. K5.13 leaves 18 of 636 population checks and K5.12 leaves 20. The three label offsets of a dimension sit on the constraint object. 483 of 533 native radius constraints have them. K5.13 keeps the form of the other 50, because the two doubles are a label position without a default.

K5.13 is generated with `python -m tools.k513`. The [file](examples/native/K5_13.CATPart) is shipped under its own [CC0 dedication](examples/native/K5_13.CATPart.license). All 8 tests pass with the population. K5.7, K5.9, K5.11 and K5.12 keep their digests. No CATIA session ran.

## A macro for the circle test

[H-106](formats/h106.md) turns the manual circle test into one macro run. A tester puts one generated part into an empty folder, runs [the macro](docs/ACCEPT.md) and sends back a text report. The macro opens the part, reads the tree, measures the stored solid, updates, requires one driving radius, changes R15 to R18, updates, saves a copy, reopens it and measures. A second run after a restart measures the copy in a fresh session. Each step is marked in the report before it starts, so a crash leaves its step.

`python -m tools.accept106 check FOLDER` names the candidate by its digest and the first step with a finding. Against the stand-in fourteen scenarios end at their step, and a stand-in run never counts as native. All 14 tests pass with Wine and pycatia. The macro has not run in CATIA.

## Surface references

[H-108](formats/h108.md) asks what the fifteen statements mean that K5.13 still leaves. All 74 public R21 parts with a Pocket hold `Brp` surface references. Attributed to the feature that precedes them in row order, 7,079 follow an edge fillet and 5,573 a sketch. 302 of 372 native pockets and 494 of 1,446 native sketches have none behind them. The statements describe parts with fillets or with sketches on faces. They ask nothing of the plate, whose sketches lie on a plane. No writer changed.

With that every population statement against K5.13 is either met, a recorded choice or explained. The population has nothing further to say about this design. Only CATIA can.

## K24 · Edit without geometry

[H-102](formats/h102.md) compares stored input markers with header flag 0x04. They agree on 2,671 objects with inputs in 37 R21 files and 273 in the R29 file from NIST. The dependency graph predicts 29/29 markers and 16/16 flags of the plate saved without Update.

[K24](tools/k24.py) writes this state after changing one Pad length. On the plate, 273/273 records have the content of CATIA's own save, with 51 changed bytes in the source file. The seven features marked for Update are the seven that CATIA reported after reopening. The tool accepts 15 of the 40 development files and refuses the rest with a reason. [H-104](formats/h104.md) lists the remaining differences between K5.11 and native files.

A fresh clone ran 458 tests with the 40 CAAclean files and FTC-07. There were 443 passes, 11 skips and four errors. The errors need the H-048 inputs 01bd888d or 13875790, which were absent. Both locked evaluations stopped at G0. No CATIA session ran. The H-114 follow-up with all five inputs passed all 17 tests in test_mixed55, test_key80 and test_solver77.

[H-114](formats/h114.md) finds eleven exceptions to the H-102 header rule on a separate R21 shaft. Following verified formula arguments and reciprocal LENGTH links reaches all six expected input-to-dimension pairs. The K20 marker paths omit the point and section coordinates that regeneration changes. No writer change.

[H-120](formats/h120.md) solves the same shaft sketch and wire in memory. Increasing the axial length by 1 mm moves points 38 and 40, including changes to unreported line 43. Eight revolved wire models agree with separate cylinder and cone models. This leaves the native solid and display unchanged.

## Built features and a judge of rebuilt solids

* [H-226](formats/h226.md) says what each stream holds once a feature is built. `tools/built226.py` finds the gap in every catre CAD part and in E29, and none in K5.13, L1, K14, K18 and K20. Of 1,576 up-to-date public parts it flags 81.
* The smallest next native case is made: L1 and L2 with only their stored solids written by `tools/body232.py` ([note](formats/h232-l1.md), `python3 -m tools.swap232 write IN OUT`). CATIA opened, updated and saved the plain L1 and L2 in the first session and kept their solids. It did not edit them there, so plain L1 and its height edit belong in the same session. The [ring](formats/h232.md) is written and being mended after its check.
* [H-234](formats/h234.md) compares a rebuilt solid with the displayed mesh by its corners. At e030bcc catre CAD opened 169 of 823 public designs completely. 139 have the right solid, 25 a wrong one, 5 no verdict.
* A feature is switched off in two ways, `NewActivity` 0 or the own `Activity` at 1 ([H-193](formats/h193.md#another-reading)).

## Next work

**Native priority.** The [combined test](docs/ROADMAP.md#next-combined-test) starts with transport of a CATIA-created part. The six incomplete copy trials give no verdict on the edit. Keep generated plates and Studio trees separate.

**[H-253 · Selecting one piece of a divided edge](formats/h253.md).** All 12 synthetic picks follow the edit offline. Opposite arcs between the same walls differ by 1.372060 mm³ in either direction after narrowing the slot. The native order of identifiers and the choice of limits still need a native update test.

**Offline handoff.** [H-223](formats/h223.md) compares both builds against the original stored body. A mirrored K19 Hole passed the round trip and failed both source checks. [H-255](formats/h255.md) keeps both free directions in four Holes on K13, K18 and K19 through a move and a resize. K20 retains its offsets. [H-257](formats/h257.md) keeps the correct member free in both blind/through orders through two edits. Next, remove and reinsert one of two equal-diameter Holes. Check the surviving point and its axis references after renumbering and reject a swapped assignment even if both solids coincide. For the eight Pad gaps in [#126](https://github.com/MLYengineering/catre/pull/126), retain the [H-220 correction](https://github.com/MLYengineering/catre/blob/2f642cac20a18c82a16434238dba7806b6ea1a73/formats/h220.md). The R19/R20 sketches differ in 14 of 16 shared elements. For [#87](https://github.com/MLYengineering/catre/pull/87), isolate the sewing step in the [failed bounds check](https://github.com/MLYengineering/catre/blob/44c01eb4416c39e77cd97d6823e3faf9edff2f4c/formats/h218.md) and preserve the strict STEP refusal.

**[Three parallel product routes](docs/PARALLEL.md).** Continue offline.
[M4](docs/M4.md) counts distinct inputs with reversible edits and
records the first refusal. [H-165](https://github.com/MLYengineering/catre/blob/915f2e48538c06690d11e5418ee47e97d1f21e37/formats/h165.md) verified 1,067 corrected
edits on 394 public inputs. Native transport still comes first.
[M5](docs/M5.md) and [M6](docs/M6.md) cover eight operation sequences
in fourteen layouts. [H-168](formats/h168.md) closes the offline
through Hole case inside a Pocket. [H-180](formats/h180.md) checked
the blind end at fixed Z offline. [H-200](formats/h200.md) completes
the tangent constraint build offline. [H-214](formats/h214.md) drives
the signed outline. [H-218](formats/h218.md) builds the fitted
eight-turn plate and its display. [H-221](formats/h221.md) isolates
the box effect and transfers that writer to two more mounts.
[H-222](formats/h222.md) adds two oblique parts.
[H-228](formats/h228.md) extends both routes to seven Holes.
[H-231](formats/h231.md) varies the number of sharp sides.
[H-238](formats/h238.md) combines straight slots with rounded stock and seven Holes.
[H-242](formats/h242.md) combines polygonal stock, eleven Holes and five slots.
[H-252](formats/h252.md) adds two successive edits on a thirteen-Hole plate.
[H-254](formats/h254.md) checks those selections through changes of frame.
Next [use independent slot landmarks and refuse symmetric alternatives](docs/ROADMAP.md#next-offline-build).
In a combined native test keep the [disjoint control](formats/h166.md#native-gate)
and check the [moving floor](formats/h168.md#native-gate) separately.

**Package A · [H-150](formats/h150.md).** Use the independent attribute check on the writer's proposed specification. E11 and E12 predict the same five stale objects but disagree on the head input. Compare all ordinary attribute bodies and LENGTH suffixes. Eight generated edits would change twelve additional lengths by copying the full rebuild list. Verify the fresh identifier and clock separately. No new native run.

**Package A · [H-165](formats/h165.md).** Run the independent comparison
on the exact copy delivered to a tester. The 32 generated R21 edits agree
with [H-150](formats/h150.md). Seek a matched R19 pending save with an
opaque or indirect dependency. Reject any unexplained field. In the next
combined R21 run isolate Update before any save from saving the pending
copy and restarting without a second edit.

[H-126](formats/h126.md) adds the [feature return review](docs/RETURNED.md#feature-returns) for the combined package. Check signed centroid components before and after Update, then compare the Hole constraints and thread dimensions in each save. The eight feature cases have offline controls only.

Review any available returns with [one offline command](docs/RETURNED.md), `python3 -m tools.returned work/ladder work/twin work/acceptance`. Omit absent folders. Keep the first native twin save for K24 and the unchanged K5.13 for acceptance.

[Package C · H-124](formats/h124.md) tested F1 to F8. Five hold as written. Repeat the file comparisons on a second installation, keeping the three counterexamples visible. [Package E · H-125](formats/h125.md) traced the Pad LENGTH through the operation-owned sketches on the R21 HybridBody. Require a manual pending Pad save to check the affected set before enabling writes. K24 has no native Pad trial yet.

**After session 2.** Follow the [current priorities](docs/ROADMAP.md#next-combined-test).
For [M4](docs/SDK-PLAN.md#milestones) prove byte-identical transport before
the first native-source trial. For [H-151](formats/h151.md) compare the
catalog references independently of the shape, then verify the fixed
boss and 264,400 mm³ after restart. The earlier order below is historical.

Since the [first native run](docs/NATIVE-RUN-1.md) the order follows its [work packages](docs/NATIVE-RUN-1.md#work-packages): A, a second installation. B, what CATIA rewrites when it saves a generated part, answered by [H-122](formats/h122.md): no attribute value without an edit. C, F1 to F8 on the nine twin parts and the reader gaps. D, existing generators as rungs of a second ladder: the [eight feature parts](docs/FEATURES.md) of [H-123](formats/h123.md) are ready and held for the second test package. E, a K24 plan on the native twin. Steps 0 to 3 below have one native result each and stay open for a second installation.

**[From the plate to a standalone SDK](docs/SDK-PLAN.md).** The next product milestone is an offline change to a CATIA-created part that still accepts a further native edit. The [decision criteria](docs/SDK-PLAN.md#decide-from-the-next-session) distinguish a pending rebuild in CATIA from independent offline regeneration.

**M4 · [H-152](formats/h152.md).** First equal double failed on 7/21
generated requests. The binary check passes all 21 source copies, driver
changes and pending alternatives in temporary files. Test the actual
delivery path with an unchanged twin before an external 16 → 20 mm
Pad edit. Stop on any unexpected byte or warning. After ordinary
Update require 216,931.42 mm³. Edit again to 22 mm in CATIA and
verify 239,331.42 mm³ after saving and restarting. The six previous
native-source patch attempts never opened.

**Program after the first native run.** Native sessions are rare and concentrated. Each one must decide many questions at once. Between sessions the work is offline and has two aims: turn the files of the last session into capabilities, and prepare the next package so that every outcome already has its next step. A tester gets one package for one session, not single follow-ups.

Progress is counted in one table: features by capability (construct, edit a generated part, edit a native part, read) by installation, each cell with a native verdict. After the first run one design has two cells on one installation.

**Second test package**, in order of value:

1. **Ablation of K5.13, [H-129](formats/h129.md), [eight parts and a macro](docs/ABLATE.md) ready: disagreeing streams, the pending edit of [H-131](formats/h131.md) with and without its marks, and the part without a stored solid of [H-132](formats/h132.md).** Which streams does CATIA trust and which does it rebuild? The generated R15 and R18 parts differ in three streams of equal length: specification, solid and display. Swapping them gives parts whose specification, solid and display disagree. A native twin stores a switched-off feature as one attribute of equal length, `NewActivity`, and a pending edit in 26 bytes of the specification with the solid unchanged. So the ladder is: stale display, stale solid, switched-off pocket over a stored pocket, and a part with no solid. Test each omission separately before depending on CATIA to reconstruct a missing stream. A4 and A5 retain a stored solid.
2. **Harvest, [H-130](formats/h130.md), [macro](docs/HARVEST.md) ready, 28 specimens.** One macro builds features natively in the tester's session, each with controlled changes of one dimension and in the states built, pending, updated and switched off: Hole variants, limits of Pad and Pocket, shaft and groove, patterns, mirror, bodies with boolean operations, sketch constraints, and fillet and chamfer where a reference resolves. It opens no file from us. The saved parts are plaintext of our choosing. The Pad sequence that [H-125](formats/h125.md) asks for is part of it.
3. **Generated parts in a batch.** The [H-144 handoff](formats/h144.md) prepares 28 edits across the eight H-123 layouts and K5.13, plus the four existing H-127 pairs. Use `python3 -m tools.pairs144 work/matched` to recreate the [manifest](state/h144.json) and all 64 inputs locally for review. The [Session 2 proposal](docs/SESSION-2.md) still needs a macro and native evidence. Check reachability of the two K20 axis constraints separately from the geometry of each offline candidate.
4. **A second installation** runs the same package, if one is available.

**The package is one macro now.** [H-145](formats/h145.md) joins harvest, matched edits and ablation into [one macro with two runs](docs/SESSION-2.md): a saved copy per state, a check after a restart for every part, and for each of the 32 pairs of [H-144](formats/h144.md) the edit by CATIA on the original beside the part the [editor](docs/EDITOR.md) made. Both runs pass against the stand-in. A [counter-check](docs/REFERENCES.md#session-2-restart-controls) of 29 December found that the reader passed three moves without a centroid and the thread depth always. It now [needs an observation that could have failed](formats/h145.md#a-pass-needs-an-observation-that-could-have-failed). `python -m tools.session2 bundle` builds the archive. Open before it goes out: the owner's decision and a tester.

**Five tests that can fail, [H-146](formats/h146.md).** The same macro now asks three questions whose answer decides the next build: whether CATIA rebuilds a feature when only the number in the specification changed (31 mixed parts, three steps), whether a part that CATIA saved takes a length replaced by its bytes (six parts built and changed inside the session), and whether the generator holds for values never used (8 plates). It also exports STEP, and the guide asks for CATDUA by hand. [Each outcome has its next step](formats/h146.md#what-each-outcome-leads-to).

[H-147](formats/h147.md) checks the mixed inputs offline. Keep E14 for thread readback only. For E27/E28 the specification fits the original even when the display size changes. Check the signed X/Y centroid and driver on open, after plain Update, after each stronger trigger and after restart. Stop attributing a change to Update if it was already present on open.

[H-148](formats/h148.md) corrects the mixed report reader for the shipped [Session 2 package](docs/SESSION-2.md). At E27 and E28 compare `first_seen`, `rebuilt_by` and `target_after_update` before interpreting a later successful measurement. Preserve `attribution_gap` and compare the saved Hole with the signed centroid in both runs. The archive and input schema are unchanged.

A package is complete when every macro is resumable after a crash, isolates each step, uses only reviewed members, passes against the stand-in, is judged by one command, and has a next step written down for every outcome.

**[H-134](formats/h134.md) · Saved references.** The seven generated plates saved at R18 pass the scoped H-133 specification and geometry comparison. The four ladder saves and the edited acceptance save still warn on display export. Both reopened saves pass the strict display check. Compare the edited and reopened display records before attributing the warning to geometry. M3 still requires the A6/A7 ordinary Update and persistence measurements.

**Independent regeneration · [H-133](formats/h133.md).** The pending R18 dimension of the first twin drives a new synthetic K5.13. All 423 normalized CGM records match the separately updated save. The reference mesh carries a reader warning. The generated editor took a further R20 change offline. Native-template writes remain disabled. Next compare the H-130 `twin_pad` pair with H-125 and test a Hole move that preserves volume.

**H-129 input · [H-132](formats/h132.md).** Compare A5 with the same disabled specification and no stored solid. Keep both controls. A8 has its own 55,330-byte size check. After reactivation require the Pad alone at 179,200 mm³, then the centered R15 cut at 172,131.42 mm³. The ablation now tests a further R20 edit at 166,633.63 mm³ and a same-session reopen. Check fresh-session persistence separately. A missing volume reading alone is inconclusive.

**H-129 input · [H-131](formats/h131.md).** The offline K5.13 candidate changes the radius dimension to 18 mm and keeps the circle, solid and display at R15. In the combined package record whether opening or explicit Update first changes the wall to R18. Require the 10 mm depth and 169,021.24 mm³ after restart. The native twin uses a different ID allocation. Native template writes remain disabled.

**After the second session.** If the ablation allows it, a writer for the specification alone. From the harvest, the attribute that carries each dimension of each feature, and from that a template per feature and a general edit of one dimension in a native part through the pending state. The third package then tests generated parts with harvested features and edited native and public parts.

0. Run the [ladder](docs/LADDER.md) before K5.13 alone. Record the first break in the climb separately from the three controls. [Compare each save](docs/RETURNED.md#read-the-ladder-first) with its own shipped rung and use the [outcome table](docs/LADDER.md#reading-the-result) for the next comparison. The ladder saves copies. Acceptance still requires reopening after a confirmed restart.
1. For a replication of the [twin macro](docs/TWIN.md), keep the first V5R21 SP0 result as the baseline. Keep the full report private. With the returned parts run `python -m tools.twin96 check`, then test [F1 to F8](formats/h096.md#frozen-predictions) in order with the tools of the cited notes. Keep every disagreement. If the macro stops, fix the named stage and keep the failing text as a control. The inactive and pending saves decide whether a writer may leave the solid to CATIA.
2. **Package E · [H-125](formats/h125.md).** The native R21 twin has a read-only 16 → 20 mm Pad forecast. Obtain a [manual pending save](docs/K24-TEST.md#native-twin-for-package-e) from a copy of the original twin before considering any HybridBody write. Check eight markers, six object flags, the product flag and the still-16 mm solid. The pending radius save contradicts the product + 1 ID prediction. For a separate, eligible MechanicalTool part, follow the [K24 test](docs/K24-TEST.md) with its native control.
3. Test K5.13 first. Keep K5.12, [K5.11 and the unchanged K5.9 control](docs/CATIA-TESTING.md#circle-test) for targeted comparisons in separate CATIA sessions. The [acceptance macro](docs/ACCEPT.md) records the first run and, after a restart, the fresh run. Judge a returned folder with `python -m tools.accept106 check`. K5.13 differs from K5.12 by the graphic attributes of 13 sketch elements, and K5.11 differs from K5.12 by two streams, so a different outcome points to them. In K5.12 also start a new Pad and read the proposed length. The bag predicts 16 mm. First confirm the existing radius is driving. Change R15 → R18, update, save a copy, restart, reopen and measure Ø36, depth 10 and roof 6 mm. Record the first failure and the release. Repeat a success on a second installation. The [roadmap](docs/ROADMAP.md#after-the-first-native-result) lists the next step for each outcome.
4. Offline, extend K24 only where a native save without Update can serve as the target. A Pocket depth, a sketch radius and a second producer are missing. To accept other releases, read their container and specification header first. The marker rule already holds on R29. For the generated plate, see the [population findings](formats/h098.md#where-the-generated-files-leave-the-population). [K5.12](formats/h099.md) has the preview stream and the bag defaults. [K5.13](formats/h101.md) adds the line and point attributes of native sketch elements. [H-108](formats/h108.md) explains the surface references that remain: they follow fillets and sketches on faces. The offline work on this design is at its end. Do not build further K5 variants without a native result. On the development machine add the CAAclean parts to the cohort and mine again. Their simple parts are the counterexamples that the conditional rules lack.
5. For the [native sketch comparison](formats/h095.md#what-to-compare-with-a-native-twin), distinguish a free R15 circle from one with a driving radius and one with an explicit origin attachment. Record which link first changes. The three staged saves of the twin macro are this control. Keep it separate from the edit of the generated file. For the [center-line check](formats/h112.md), predict the selected axis, excluded lines and two cylinder radii on an independently authored sketch with an offset axis and a separate construction line before inspecting the saved wire.
6. Before seeing a new R21 result, freeze the expected body order, ID changes, reference markers, active feature and moving rim set. The [K21 comparison request](https://github.com/MLYengineering/catre/issues/12) covers an unchanged resave and the same Pad change saved with and without Update. The twin macro produces the same three trials for a sketch edit on the circle design. Record the H-087 channels in each trial. The unchanged resave is still missing. Keep siblings together. Test the Hole-specific H-072 rule on a design with Holes.
7. Test the [reconstruction](formats/h092.md) on a separately authored pair. Freeze the predicted operation → profile → sketch paths, descending distinct face tags, cell serials and moving trim set before inspecting the result. Test a Pad-only edit separately from adding a ParameterSet. Compare the first discrepancy in each stream and retain the failing controls. Check the initial CGM allocation gap and support-center correction first.
8. Test the [H-089 history ordering](formats/h089.md#k5-controls) on another R21 producer. The synthetic Pocket and its result disagree with the observed order in K5.11 and K5.9. Compare the corrected order and cell numbering in isolation. Keep both shipped files unchanged. Separate physical slot order from logical face order. On a second rounded slot with a different first primitive, predict the cycle from point links before reading the ranks or the wire. Test which primitive anchors rank 1. Keep new feature families deferred.

**Item 5 · [H-127](formats/h127.md).** Prepare the four inputs locally with `python3 -m tools.package127 prepare work/item5`. Include only `inputs/` in the combined plan. Keep the offline targets separate. Record the support height for K7, intermediate cut order for K9 and signed centroid for K11 and K12. Neither volume nor the display alone identifies the intended change.

**Thread depth · [H-138](formats/h138.md).** The thread trial proposed in [#62](https://github.com/MLYengineering/catre/pull/62) now discriminates a 10 → 12 mm M10 edit from the same change on the smooth neighbor. cadmpeg agrees on both owners. All seven stored solids and the display remain fixed. The native [K16 edit](docs/K16-TEST.md) is open.

**M4 · [H-139](formats/h139.md).** The X +5 mm free through-Hole move and M10 depth change commute on one CATIA-created plate. Both inverse orders recover every byte. The independent targets, signed position and two owners agree. Keep the manual [Pad forecast](formats/h125.md) and a further native edit open.

**M6 · [H-140](formats/h140.md).** Raising the Pad from 25 to 27 mm on both the original and the combined state gave 7/7 matching stage solids each, updated display exits and exact undo. The detached Depth stayed at 25 mm. A 27 mm alternative is indistinguishable in cadmpeg. Only a matching updated native save can resolve that choice. No CAD output.

**Next offline on SDK track B.** Transfer the height dependency to driven K20 without using a fresh generator to locate the fields. Unlike the existing K20 regeneration test, derive the changes from the input. Preserve the signed center and both driving distances. Require independent Boolean agreement on three stages, matching mesh openings, a rejected stale exit and exact undo. Stop on the first discrepancy and keep the native gate separate.

**Offline editor · [H-128](formats/h128.md).** [Inspect and edit](docs/EDITOR.md) a generated part by dimension name. Keep the 16 inputs and 45 baseline dimensions under regression. In the combined package, compare a saved native K20 move with the offline prediction of (−50, −25) mm and unchanged Pocket. Reject a wrong sign or wrong axis even at equal volume. A native edit on a regenerated input remains open.

**Through Hole · [H-135](formats/h135.md) to [H-137](formats/h137.md).** The X +5 and Y +5 mm moves retain their connectivity. At Y +6 mm, changing two planar fans corrects both edge crossings on one updated CAAclean plate. All 110 planar triangles have positive signed area and all seven stored stages match independent solids. The free point gives no evidence for K20 driving distances. Keep file output disabled.

**Next offline · [thread depth](formats/h065.md).** On the same updated plate, bind the threaded Hole to its table and change only its thread depth from 10 to 12 mm in memory. Reject an ambiguous owner, the smooth neighbor with matching values and the pending Pad. Keep the M10 × 1.5 designation, Ø8.376 × 15 mm pilot, solid and display fixed. The native [K16 test](docs/K16-TEST.md) remains separate.

### Follow-up controls

For [H-113](formats/h113.md), test a constrained non-axis line before and after toggling only its construction property. Compare MngFlgs, ReportName, solver membership and the saved wire. On the shaft, a 1 mm increase of input 18 predicts motion of points 38 and 40 while offset 55 stays fixed.

For [H-116](formats/h116.md), use a constrained side of a closed R29 triangle. Keep both endpoint IDs fixed while toggling its construction property. Check whether Sense, both solver lists and the corresponding CGM edge survive Update and restart.

On the next independently authored R21 pair with two disjoint loops in one sketch, keep the sketch fixed and change the selected loop. Compare the [H-107 parent cells](formats/h107.md) with each predicted edge set and the saved cut position.

For [H-117](formats/h117.md) and [H-119](formats/h119.md), compare a separately authored R21 pair with a geometrically equal replacement sketch. Hold the Pocket fixed. Track the five IDs, owner, history input and ordered support cells before and after Update. Drive the new R15 circle to R18. After save and restart measure Ø36 at the same center and depth and check that the unused circle remains R15.

[H-141](formats/h141.md) and [H-142](formats/h142.md) now cover thickness and one driving distance together. All ten K20 pairs commute offline. In four mixed copies the tested STEP export follows the display even when it conflicts with the CGM. [H-143](formats/h143.md) now compares specification, CGM and both displayed rims [in one command](docs/RETURNED.md#through-hole-consistency). On generated K20 it matched 20/20 moves, localized 60/60 position swaps and 6/6 radius or thickness swaps, and withheld judgment on 60/60 missing sources. These controls distinguish the readings but cannot assign freshness.

Next, compare the [H-124](formats/h124.md) radius driver, sketch, CGM and displayed Pocket entry and floor separately. Expect R18 on the pending driver, R15 on the sketch and cut, then R18 throughout after Update with unchanged center and depth. Stop at any unavailable reading or unexplained change. The manual [H-125](formats/h125.md) Pad comparison remains open.

Compare the [K20 free-point and dimensioned controls](docs/K20-TEST.md) with the [CAAclean probe](examples/interop/k20_caa.py) on a separately authored native pair. Record which distances are driving after restart. Check any upstream findings before expanding the test.

For [H-114](formats/h114.md) compare a single formula input edit saved before Update with an unchanged R21 save. Check the first differing marker from paramin through Valby, values and Constraints. Keep the point and line DataBloc fields separate.

For [H-120](formats/h120.md), on an independently authored R21 shaft change only the axial length by 1 mm. Compare curve limits, the type 36 map, both endpoint copies and the small end position before and after Update. Hold the shoulder and radii fixed. Confirm the position after save and restart.

After native validation, revisit the deferred coupled edit. Increase the centered Pad width from 180 to 190 mm, keeping the Hole 35 mm from the left edge. Predict X = −60 mm, Y = −25 mm and a V-axis distance of 60 mm. File-only K20 cannot identify which reference a designer intended to hold fixed. Require an explicit edge rule and compare it with a fixed-axis control. Use separate geometry and stale-state tests. See the [roadmap](docs/ROADMAP.md).

For [H-115](formats/h115.md) compare a separately authored R21 Hole at (−55, −25) mm with a 55 → 50 mm vertical-axis distance edit saved before and after Update. Check the point, section, wall, each opening arc and any tool bounds for a +5 mm X shift after Update and again after restart.

On the next separately authored R21 save pair, test the frozen H-072 rule before adapting it. Obtain the [K17 native control](docs/K17-TEST.md) before assigning a conical depth meaning. Check the [K16 edit](docs/K16-TEST.md) and smooth-after-tapped comparison when available.

Run the [K15 shoulder test](docs/K15-TEST.md) under the [test conditions](docs/CATIA-TESTING.md#before-opening-a-file). Follow the first failing step. If native evidence is unavailable, compare a separate CATIA-created head-depth edit against the [six-face check](examples/interop/k15_caa.py) when an authorized control becomes available. The [cadmpeg reply](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7924210746) confirms the three H-060 findings. The [PR #4255](https://github.com/cadmpeg/cadmpeg/pull/4255) test agrees with the four independently reproduced FTC-07 checkpoints. Check the subsequent Deviation key separately. Read from the public threads on 22 December: PR #4255 is merged. cadmpeg now reads the third token as the owner, as H-060 does. A follow-up pull request covers list counts, separator references and one-based selectors. The selectors of the 7C0B table stay open there as DI-30. That table holds the visual attributes that [H-099](formats/h099.md#what-k512-leaves-alone) names as the next candidate, so a decoded value form is worth sharing. In [pycatia #316](https://github.com/evereux/pycatia/issues/316) the maintainer answered that a measurement is correct once the part is updated. The [twin macro](docs/TWIN.md) measures after Update and records the state without Update separately. No reply was visible on the catpart-parser, Catia_writer and CAAclean threads.

The [K14 thickness edit](docs/K14-TEST.md) or the [K13 blind-depth edit](docs/K13-TEST.md) can isolate simpler limit behavior. Compare the first differing dependency on a native save. Seek a separate smooth-after-threaded control for StandardTable. Track the [centroid comparison](formats/h062.md).
