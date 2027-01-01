# H-185 · A tangent constraint can miss the corner

[Prediction](../hypotheses/H-185-tangency.md) · [Reader](../tools/tangent185.py) · [Tests](../tools/test_tangent185.py) · [Measurements](../state/h185-tangency.json)

**Candidate for R21.** In the direct descriptor layout, type 36 names
a tangent between a line and a circular arc in either operand order.
On #87 alone **26 of 39** pairs form smooth endpoint joins. With the
H-183 reader **51 of 67** do. Treating every tangent as a corner
would change the inferred profile. This matters when
reconstructing a rounded Pad in a part with positioned Holes.

## Three separate checks

1. **What does the sketch declare?** Read the constraint link row.
   Require the exact 52-byte [direct form](../catre/links.py) with
   little-endian 36 in [30, 34) from the start of `ftype`. Require
   identical ordered `elts` and `blocs`, a local `father` and a common
   PRTSketch owner for both entities and the constraint. Check both
   orders. This does not cover prefixed names or other descriptor
   variants. A point pair of type 34 describes a different relation.
2. **Do the supporting curves touch?** Independently read the two
   seven-number DataBlocs and resolve their endpoint handles. Include
   the circle rotation. Project its center onto the infinite line and
   compare the distance with the radius within 0.000001 mm.
3. **Is there a smooth connection?** Check the finite line interval
   and the directed arc sweep, including clockwise arcs and the seam.
   Require the foot of the normal on both endpoints, the same position
   and tangent directions within an absolute sine of 1e−8. The two
   rays *away* from the junction must point in opposite directions.
   A shared point alone cannot decide this. The result is local and
   says nothing about profile membership, construction geometry or
   whether the solver will keep the contact during an edit.

## Offline sample

The figures in this section use the reader at
[f7e0057](https://github.com/MLYengineering/catre/tree/f7e005763f35f7093b44e8fadeb6c3fabe5dbd17).

Take the 62 R21 inputs among the pinned 372 SHA-verified development
files of [H-156](../state/h156.json). The strict framed reader decoded
25 complete specifications. The remaining 37 are **unavailable** for
this test. Twelve of the 25 contain a matching pair, from two source
repositories. Related models can repeat records. These counts describe
observations in the sample, with no population estimate.

| Shape at the declared tangent | Pairs | Same point handle |
|---|---:|---:|
| Smooth endpoint connection | 26 | 24 |
| Both pieces leave along the same ray | 5 | 5 |
| Contact beyond at least one trim | 5 | 0 |
| Contact inside at least one trim, on both curves | 1 | 0 |
| Line length at most 0.000001 mm | 2 | 2 |
| **Total** | **39** | **31** |

All 39 pass the supporting-line distance check, including the two
degenerate segments whose stored direction can still be evaluated.
Nine put the line first and 30 the arc first. Twenty arcs turn clockwise.
The 13 other cases need no repair on this evidence. A designer can
constrain an extension or use a construction element.

**Independent reader.** cadmpeg at
[1fed334](https://github.com/cadmpeg/cadmpeg/blob/1fed3346eac4a45d8a6cb8d328f78701f07c82ae/crates/cadmpeg-codec-catia/src/sketch/constraints.rs#L766-L782)
maps the 39 relations to tangents in the same operand order. Match
the constraint and both entity records by their absolute source offsets
in the neutral design. An earlier run returned results on 11 files
and left four pairs unverified. On repeat, all 12 were available.
Four files had 87 findings in total. None was the solved-sketch
constraint warning seen in the wrong-arc control below.
The Rust check concerns the supporting curves. It does not certify a
smooth profile or validate the second operand list in this example.

## Repeat with the H-183 reader

Use the same input selection and survey command with the reader changes
in [30438c1](https://github.com/MLYengineering/catre/commit/30438c141f32b45f6922757deb312b4d8dbec143).
The two revisions of `tools/graft172.py` and `tools/rows172.py` were
compared on the same specification bytes. All 25 previous documents
give identical results, including operand serials and order. Fourteen
more pass. All 14 previously stopped at the requirement that the
last present serial equal the recorded count. H-183 allows the last
present serial to be lower. **23 of 62 remain unreadable.**

Seven of the additional documents have 28 pairs. We matched their
ordered operands to cadmpeg design dumps at the same three source
offsets per pair as above. The file-level warning counts above apply
only to the original twelve files.

| Reader | Documents read | With pairs | Pairs | Smooth joins | Shared point at a smooth join |
|---|---:|---:|---:|---:|---:|
| #87 alone | 25 | 12 | 39 | 26 | 24 |
| #87 with H-183 | 39 | 19 | 67 | 51 | 49 |

The combined set spans three source repositories. It includes seven
same-ray pairs, five extensions, one interior contact and three
degenerate lines. All 67 direct declarations agree with cadmpeg.
This larger sample still contains just two smooth connections with
distinct endpoint handles. Both counts refer to the same 62 inputs.

## One-byte disagreement

Start with the synthetic [H-184 riser](h184.md). The eight line–arc
joins are smooth and there are zero direct type 36 pairs. In memory
only, repurpose constraint 45 from its type 34 point pair to a direct
type 36 pair on line 21 and arc 22. This drops one point tie. It is a
reader probe and cannot serve as a candidate for CATIA.

Half-open ranges in the synthetic R21 CATPrtCont payload, starting at
byte zero, are `ftype` [32313, 32365), `elts` [32366, 32372),
`blocs` [32373, 32379) and `father` [32380, 32381). Locate them by
field for any other specification.

| In-memory input | Local check | cadmpeg 1fed334 |
|---|---|---|
| 21, 22 in both lists | smooth endpoint | tangent, no finding |
| 22, 21 in both lists | smooth endpoint | reversed operands, no finding |
| Shorten line 21 by 1 mm and move its linked endpoint | contact on extension | tangent, no finding |
| 21, 24 in both lists | supporting curves miss | tangent, one solved-sketch geometry warning |
| Only byte 32377 of the first case changes from 97 to 99 hex | rejected because `blocs` now says 21, 24 | tangent on 21, 22, no finding |

This last check distinguishes a consistent reference to the wrong arc
from an internally contradictory record. It supplies a diagnostic for
this layout. It does not establish a universal rule about `blocs`.

## Closed kink and reproduction

Run in a checkout. No downloads are made. The default controls need
SciPy. The survey can use the standard library. Supply a local copy
of the [pinned development manifest](../docs/REFERENCES.md#direct-linearc-tangency-in-r21)
and unmodified local digest files as in [H-181](h181.md#what-public-catparts-changed).
Add `--cadmpeg PATH` for the independent comparison. An unavailable
reader is a separate outcome.

```sh
python3 -m tools.tangent185
python3 -S -m tools.tangent185 --survey corpus-manifest.csv LOCAL_DIGEST_FOLDER
python3 -S -m tools.tangent185 --part OWN_R21.CATPart
python3 -m unittest tools.test_tangent185
```

`--part` reports only the direct line–arc pairs in scope. An empty list
is inconclusive for other encodings. Keep local record details private.
With the [H-182 writer](https://github.com/MLYengineering/catre/tree/7fad7e334586b68a252fd66fe8cf189bc7f2d04c)
present and cadquery-ocp installed, run `python3 -m tools.tangent185 --kink`.
Moving only the first arc's via point by (+0.1, +0.1) mm retains eight
ties and a closed loop. Smooth joins fall from eight to six. Independent
OCCT derivatives on arcs reconstructed through three points agree.
The largest absolute sine changes from below 2e−15 to 0.175592642.

With [H-183 at 30438c1](https://github.com/MLYengineering/catre/tree/30438c141f32b45f6922757deb312b4d8dbec143)
the same control runs once more after replacing the eight tied pairs
by eight shared points. Each sketch loses 16 rows. The smooth counts
remain eight and six respectively. Shared points enforce closure
without repairing the kink.

## Checking the pending writer from #112

The [writer at 9296338](https://github.com/MLYengineering/catre/commit/9296338d995243a83b7a6c4be61919e8833cf32b)
and this reader share the R21 record parser. The reader measures the
stored endpoints and trims independently of the writer's selection rule.
Open CASCADE checks the smooth count on the input curves. The K14 host
keeps its previous solid. This exercise covers the pending sketch only.

| Input | Endpoints | Smooth joins (OCCT) | Type 36 pairs | All solver members | Last member ID | F4 operand |
|---|---|---:|---:|---:|---:|---:|
| Original | Tied | 8 | 8 | 16 | 4230 | 4129 |
| Original | Shared | 8 | 8 | 8 | 4230 | 4129 |
| Kink | Tied | 6 | 6 | 14 | 4228 | 4129 |
| Kink | Shared | 6 | 6 | 6 | 4228 | 4129 |

Each declaration names exactly one smooth neighbouring pair. Neither
side of the displaced arc receives a declaration. Both shared versions
remove the constraint with ID 4129. Its ID remains in the 7C07
`SolveManager.Constraints` operand even though no object in the
specification has it. With ties retained it is still a member.
These are synthetic object IDs. The synchronized examples in
[H-077](h077.md#a-bounded-solver-rule) point to the last member.
An outstanding edit can retain the [last seen ID](h102.md#identifiers-are-what-an-owner-saw-last).
Whether CATIA needs that old ID during Update remains open. Record it
separately from ordinary field stamps and the 7C0A member list.

Run `python3 -m tools.tangent185 --kink` with both changes present.
For a replay from #87 before integration, use a disposable checkout of
the reader with the five modules from #112. The output under
`h182.original.writer` and `h182.kink.writer` should match
[`pending_writer.cases`](../state/h185-tangency.json).

```sh
git restore --source=9296338d995243a83b7a6c4be61919e8833cf32b --worktree -- \
  tools/outline182.py tools/graft172.py tools/rows172.py tools/remove183.py tools/sketch178.py
python3 -m tools.tangent185 --kink
python3 -m unittest tools.test_tangent185
```

**Next experiment.** Compare the pending and updated summaries after a
native save with shared points. Record any warning and verify the eight
targets after reopen before changing the operand policy.
For a full generated document, write eight additional type 36 relations on the
H-184 riser while retaining all point ties and radius bindings. Reject
any change of signed Hole centers or loss of a smooth join after R2 →
R2.5. Test the closed kink and stale operand list separately. This
experiment changed no writer. Native Edit, Update, save and fresh-session
reopen remain open for the riser.
