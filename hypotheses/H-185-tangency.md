# H-185 · Does a line–arc tangent have a distinct pair of operands?

**Prediction.** For a direct local tangent relation, the specification
will identify a line and a circle in one sketch and a descriptor distinct
from the type 34 point pairs. Independently decoded geometry must put the
center one radius from the supporting line. A tangent at a profile join
also needs an endpoint on each trimmed curve at the foot of the normal.

**Falsification.** Reject a universal interpretation on the first
well-resolved contradictory pair. Report unsupported records separately.
Do not infer a relation from perfect geometry, a shared point or a
matching radius. Use the H-184 riser as a geometrically tangent control
without a direct tangent relation and the H-181 closed kink as a negative
control. Compare with independent geometry or a second reader. No native
solver or persistence claim follows from this check.

**Result.** [H-185](../formats/h185-tangency.md) finds 39 direct type 36
line–arc pairs in 12 readable R21 files. All satisfy the supporting
line distance check. Only 26 form smooth endpoint joins. Five use the
same outgoing ray, five fall outside a trim, one has interior contact
and two lines are degenerate. The kink retains eight point ties and
loses two smooth joins. The relation is a candidate for the writer.

**H-183 cross-check.** Fourteen additional specifications read with
the relaxed serial bound. The original cases agree exactly. Including
seven further files with direct declarations gives 51 smooth joins
among 67 pairs, with 67 ordered matches against the Rust reader.
