# Three routes to an editable CATPart

[Milestones](SDK-PLAN.md#milestones) · [Roadmap](ROADMAP.md) · [Developer coordination](https://github.com/MLYengineering/catre/issues/18#issuecomment-8232111900)

The product is a Python SDK that can open, create and change a CATPart
without running CATIA in the writer. Keep the feature tree usable to a
designer. Final acceptance includes a further native edit, Update, save
and measurements after restarting CATIA on an authorized installation.
This phase uses offline work. No new test session is being requested.

## Decisions for the current phase

| Route | Coordination | Deliverable | How to count progress |
|---|---|---|---|
| [M4 · Edit native inputs](M4.md) | Fable confirmed H-156 for the product node and editing across releases in [#18](https://github.com/MLYengineering/catre/issues/18#issuecomment-8232288972) | Resolve an intended parameter on an unfamiliar file and verify a reversible pending edit | Target 100 distinct public inputs with a checked edit. Count refusals by reason and release. |
| [M5 · Compose features](M5.md) | Astra | Build a plate, extend it with a Pocket and up to three positioned Holes, reopen each stage, edit each cut independently | Target 100 distinct dimensioned designs. Report operation sequences separately. Count a regenerated document separately from insertion into a foreign file. |
| [M6 · Regenerate geometry](M6.md) | Shared checks, independent contributions welcome | Check an intended design against the saved body and the display | Require signed location and dimensions as well as volume. Prove a wrong-location control fails even at equal volume. Track each new supported layout. |

[M4 in PR #90](https://github.com/MLYengineering/catre/pull/90) reports
394 distinct inputs with a verified structural edit. [H-158](../formats/h158.md)
separates two diameter owners. [H-159](../formats/h159.md) removes the
Pocket, moving their records from 101 and 140 to 74 and 113.
[H-159 companion](../formats/h159-survivor.md) shows that removing the first Hole can leave
the second at the first one's old record. Re-read parameter ownership
before making a pending M4 edit. Local identifiers survived this controlled
reconstruction. Persistence across native saves remains open.
[H-162-holes](../formats/h162-holes.md) links all three routes. Build and remove
the middle Hole with M5, verify the other two owners and the rebuilt
geometry with M6, then compare the pending alternative from M4. Select
Hole 3 by its alias in each revision. Its diameter row has changed.
[The blind middle Hole](../formats/h162-blind.md) checks two routes
to the same depth. M4 keeps the source shape while M5 moves a floor.
M6 checks each against the dimensions appropriate to that route.

[H-163](../formats/h163.md) supports independently chosen extents and
joint edits. [H-166](../formats/h166.md) combines a rectangular Pocket
and three Holes. M4 independently marks the three edits one at a time
and keeps the old shape. M5 rebuilds them together. M6 rejects crossed
solids and displays, including a rotated Pocket with unchanged moments.
[H-168](../formats/h168.md) puts one through Hole inside the Pocket.
Its entrance follows the floor and its exit follows the Pad. One
changed parent redirects the face name while the geometry stays fixed.
Next compare the same cut with [a blind limit measured from XY](ROADMAP.md#next-offline-build).

The [parallel H-162 reader](https://github.com/MLYengineering/catre/blob/3d1218b82f90ba2ef0804931cfcafaeac398e371/formats/h162.md)
reports reaching the end of the objects in 245 of 263 older specifications.
Object links and owners remain open there. Keep those read-only results
separate from M5. The `-holes` and `-blind` suffixes identify the two
earlier R21 generator notes.

M4 can advance without a complete shape generator. M5 can grow on synthetic
designs while the reader learns additional releases. M6 tests outputs from
both. A pending M4 file may deliberately retain the old shape. Compare it
to the **source** shape until Update. In a fully regenerated M5 file,
compare to the **requested** shape immediately.

## Why these three

- [H-154](../formats/h154.md) found readable objects in 903 of 1,246 public
  parts and readable product nodes in 105. The 145 successes in 151
  sampled scalar trials count parameters. They do not establish how many
  distinct parts have a verified edit. Compare by content, release and
  design family. Treat earlier releases as separate evidence.
- [H-155](../formats/h155.md) found one appended group in 23 of 27
  comparisons on a common base. Reuse typed interfaces for the previous
  result, support, body roster and current feature. A changed Pad, a
  shaft and a constraint inserted into an existing sketch need different
  operations. A single block cannot establish arbitrary feature order.
- [H-143](../formats/h143.md) and [H-137](../formats/h137.md) show how
  equal volumes, or a plausible display, can hide a wrong feature.
  Require a check that distinguishes a correct result from a plausible
  wrong one before adding coverage.

## Shared evidence

Start with the centered XY plate in millimetres. Positive Z is Pad height.
Either Pocket profile enters at Z = 0. Hole coordinates are signed in the
plate frame. Each route owns a separate verdict.

| Layer | Require | Stop or withhold the claim |
|---|---|---|
| Specification | Requested driver, owner, feature order and prior result | An equal number or an ambiguous sketch is the only evidence |
| Constraints | Bound targets and axes for each claimed driving dimension | A point coordinate alone is reported as a solved dimension |
| Body | Extents, floors, walls, signed centers, volume and centroid for the supported geometry | A wrong solid survives a dimension change |
| Display | Read the saved mesh independently of the shape calculation | A stale rim, missing layer or unsupported topology |
| Independent comparison | A second reader or a separate construction from dimensions, with its version | Only a replay of the same generator is available |
| Native | Edit, Update, save and restart with expected measurements | Any warning, inconsistent value, missing observation or unconfirmed permission |

[Session 2](NATIVE-RUN-2.md) confirmed 31 of 32 generated edit pairs on
one installation. The six native-source copy attempts stopped before
opening. The two counts cannot be combined. Keep the failing K7 as a
counterexample. The existing pending-radius observation covers one case.

## Interfaces for collaborators

[Sources and data rights](REFERENCES.md) govern each comparison.
These are possible contributions. No external project has accepted a task.

| Tool or project | Useful contribution | Evidence to return |
|---|---|---|
| Open CASCADE or FreeCAD | Independently build a reference from the same signed dimensions | Kernel version, units, bounds, mass properties and wall locations |
| cadmpeg | Resolve the Pad owner, sketch picks and Hole placement | Reader commit, feature order, signed center and stale state |
| Cardis | Check container preservation and mesh extraction | Reader version, changed streams, display measurements and warnings |
| CAAclean | Compare publicly documented feature construction and support choices | Pinned script and derived observations where permitted |
| pycatia | Later compare native readings on an authorized installation | Release, steps and measurements recorded by the operator |

An independent B-rep validates geometry. Translating that B-rep into
CATIA's CGM records and preserving references is separate work. The
current writer still needs its own CGM, history and display implementations.

## Delivery rhythm

Use one PR for a capability that someone else can run. Include a working
example, a counterexample, the supported inputs, what changed in each
layer and the first missing observation. New studies should resolve a
named blocker in one of these routes. Record the decision in #18 when
work intersects. Share useful new evidence in existing discussions only
after checking the latest reply. Keep original parts, paths and identity
data local.

M7 can expose a stable operation once its supported states and refusals
are explicit. M8 requires separate evidence per release, topology and
producer. Neither milestone follows from a high count in any one column.
