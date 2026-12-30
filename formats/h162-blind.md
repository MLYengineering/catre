# H-162 companion · Edit a blind Hole between two through Holes

[Prediction](../hypotheses/H-162-blind.md) · [Walkthrough](../docs/M5.md#edit-a-blind-middle-hole) · [Measurements](../state/h162-blind.json) · [Runner](../tools/blind162.py)

**Offline result.** A generated R21 plate can retain two through Holes
while a third cut ends inside the stock. In all six trials we inserted
Hole 2 into a reopened pair numbered 1 and 3, changed its depth and
removed it. The original pair and all 18 tracked local IDs came back.
Both the restoration and the reverse depth edit reproduced their
respective starting bytes at fixed document identity. Ordinary CLI saves
use fresh identities. No CATIA verdict is available for this layout.

## Reproduce

```sh
python3 -S -m unittest tools.test_blind_groups tools.test_blind_history tools.test_blind162.Selection
python3 -m unittest tools.test_blind_measure tools.test_blind162
python3 -m tools.blind162 --kernel --cadmpeg "$CATRE_CADMPEG141"
```

The sweep used Python 3.12, SciPy 1.17.0, OCP 7.8.1.1 and
[cadmpeg 1fed334](https://github.com/cadmpeg/cadmpeg/commit/1fed3346eac4a45d8a6cb8d328f78701f07c82ae).
Set the variable to the Rust executable. Omit an optional flag to skip
that comparison. Its counter stays at zero. Add `--case 1` to run only
the first example. To compare a pair of existing revisions, follow
the walkthrough. The requested depth must differ from the original.

Each of the [three previous designs](../tools/ordered162.py) was built
with and without its centered Pocket. Count the sparse pair and two
blind depths once per trial. These 18 generated states reuse earlier
dimensions. They are neither new native inputs nor new sequences of
operation kinds. A negative removal means material was restored.

| Case | Stock in mm | Hole 2 diameter | Depth edit in mm | Volume removed in mm³ |
|---|---|---:|---|---:|
| 1 | 180 × 110 × 20 | 10 | 8 → 13 | 392.699082 |
| 2 | 160 × 92 × 22 | 8 | 15 → 9 | −301.592895 |
| 3 | 132.5 × 85 × 17.5 | 9 | 6.25 → 12.5 | 397.607820 |

- **Specification.** The independent Rust reader reported the expected
  signed positions, diameter owners, two offset constraints and extents
  for 48/48 Hole occurrences. The 12 blind cuts use `amount` referring
  to the Hole's own Depth parameter. The other 36 use `last`.
- **Solid.** Open CASCADE cut separately defined cylinders from each
  requested block. All 18 comparisons passed for volume, signed centroid,
  bounds and circular rims. The editor and a fresh build of each target
  agreed at fixed identity. The kernel comparison tests the dimensions,
  independently of that replay.
- **Display.** The file checker follows each wall to its own rim and
  floor and checks the corresponding mesh. The case 1 plate with Pocket
  has 16 faces, 232 display points and 468 triangles. This check uses
  catre's readers. Open CASCADE does not validate the native display.

## Two equal lengths, one driver

In case 1 with the Pocket all three holes are Ø10. Hole 2 starts
at (12, −32, 0). Its `StartLimit` links to a `HoleLimit` whose `Length`
selects row 136, ID 4264. An equal default on row 130 is detached.
The bare plate uses rows 109 and 103 respectively. These are local
observations for the full triples. Resolve links on every revision.

A through group has 39 records. The blind section adds a radial line
and a point. The longer group shifts Hole 3's diameter to row 181,
compared with 179 for the through triple and 140 after removal with
the Pocket. Its ID stays 4328. With stock alone the complete mixed
triple has 173 objects. With the Pocket it has 200.

In a separate 8 → 12 mm specification check, six record bodies changed.
Both Depth values and four section entities changed together, with
identical link records. In the history the radial edge generates the
floor. The axial edge generates both half walls. Only the entry cap
is replaced at the blind step. The final through cut must carry the
earlier floor forward. The corresponding K13 and K18 controls reproduce
the existing CGM journal and history bytes.

## What a volume check misses

1. **Wrong driving dimension.** On the case 1 plate with Pocket,
   changing the Ø10 Hole from 8 to 12.5 mm removes 112.5π mm³.
   Deepening the Ø30 Pocket from 10 to 10.5 mm removes the same amount.
   The signed X and Y centroid distinguishes the two. The depth
   comparison rejects the wrong operation even though both files pass
   their own geometry checks.
2. **Equal floor shapes.** Use a centered Ø10 Pocket and an offset Ø10
   Hole, both 8 mm deep. Exchanging the two floor circles preserves the
   set of rims. Swapping only the display face references preserves
   every triangle. Both changes fail the corresponding ownership check.
3. **Old representations.** Restoring only the old CGM, only the old
   display or only the old floor plane fails separately. For the 8 → 13
   edit exactly one rim moves. Seven remain fixed with a Pocket and five
   without it. A through conversion fails even if the new file is valid.

See the [specification](../tools/test_blind_groups.py),
[history](../tools/test_blind_history.py), [geometry](../tools/test_blind_measure.py)
and [edit](../tools/test_blind162.py) controls. The latter also refuses a
stale source digest before creating an output file.

## Pending versus rebuilt

With the [full-name editor from #92](https://github.com/MLYengineering/catre/pull/92),
four synthetic comparisons covered both plates in case 1, each before
and after removing Hole 1. The predicted name
`Part1\PartBody\Bore_Blind_2\HoleLimit.2\Depth` selects the same live
length as the Hole alias and link traversal. After removing Hole 1,
`HoleLimit.1` replaces `HoleLimit.2`. The obsolete name is refused.
Selecting by name or by current serial yields identical pending bytes.

The pending file retains the source geometry and agrees with the
projected markers and length suffixes. The full generator correctly
refuses that pending state as a rebuilt document. The M5 edit instead
moves the floor immediately. The name comparison requires the M4
editor and skips in a checkout without it. No native parameter list
or native regeneration for M5.7 was measured.

## Limits and next decision

The offline profile check (`python3 -m tools.profile98 check FILE`)
still reports 36 deviations on the case 1 mixed triple with a Pocket
and 31 without. Both lack `CATIA1/CATPreview`. The remaining flags are
conditional. These counts do not predict whether CATIA accepts a file.

One positioned flat-bottom Hole is supported at number 2, with either
outer Hole optional. The usual separation, stock and mesh limits apply.
Next remove the dependency on number 2. Run the same design with the
blind cut first, in the middle and last. Require just the intended rim
to move, and refuse a crossed floor or changed owner in every order.
Keep native Edit, Update, Save and Reopen as a separate test.
