# H-162-holes · Can an ordered set of three Holes lose its middle member?

**Prediction.** Build three positioned through Holes on a rectangular
Pad, with and without a centered Pocket. Remove 2, reopen the saved
document alone and widen 3. Its predecessor must now be 1. Its alias,
two sketches, offsets and diameter ID must survive compaction. Editing
before removal and after it must commute at fixed identity. Restore
the missing member from its dimensions, then undo the edit. Expect
byte recovery on every accepted case.

**Controls.** Compare a dense pair at exactly the same locations to the
sparse pair. A match in volume or mesh alone is insufficient. Reject
misassigned group identities, the old predecessor, ambiguous selections,
overlapping cuts and unsupported counts. Preserve prior output bytes.

**Independent checks.** Compare requested geometry with separate Open
CASCADE solids, signed centroid, bounds and rim sets. Check the stored
display separately and compare the selected diameter, owner and position
through a pinned Rust reader. Record any limits separately. No native
Edit, Update, Save or Reopen is implied.

**Result.** [Established within the stated offline bounds](../formats/h162-holes.md).
All six pairs of edit orders agreed. All six renumbered controls failed
owner verification. [Measurements](../state/h162-holes.json).
