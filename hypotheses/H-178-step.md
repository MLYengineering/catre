# H-178-step · Can outside STEP solids survive a parametric R21 edit and a return to STEP?

**Prediction.** On a fixed development selection of 24 public STEP files,
keeping exact sketch-axis coincidences and solving for a rigid placement
will recover more editable parts than the H-175 frame convention.
At least one must contain two independently editable bores. Verify
the plate in a second CAD system separately from this selection.

**Control.** Fit a right-handed frame without scaling. Check the original
STEP against reconstructed primitives in source coordinates in both
directions. Reopen the CATPart, edit a driver, measure its stored solid
and display, export STEP and read it again. Reject misplaced holes,
an incorrect predecessor, a coincidence with an offset substituted for
it, unsupported geometry, incomplete coverage or either nonempty
difference. Rebuilding geometry cannot recover the source design intent.

**Scope.** These examples informed development. Count refusals and
sibling designs separately. A native CATIA edit, Update, save and reopen
on the inferred history remain open.

**Result.** [Offline evidence and controls](../formats/h178-step.md).
The fixed group went from one imported and built part at H-175 to
five complete round trips in 24, including an Inventor two-bore plate.
The separate targeted group went from zero to eight in ten, including
two SolidWorks strips. Nine drilled designs passed the independent Rust
reader in both states. A reference marker with the opposite direction
and a wrong owner each fail a different check.

**Exploratory follow-up.** Three refusals yield verified neutral plans
with 4, 20 and 4 Holes. They remain refusals for CATPart generation.
Next compile the entire four-Hole plan and change the last diameter
independently. Reject any truncated tree or displaced sibling.
