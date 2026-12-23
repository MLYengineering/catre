# K20 · Can two sketch distances drive one Hole?

Participation is voluntary. Use a CATIA V5 seat you are allowed to use for this, in an empty session with a human operator. Follow the [conditions](CATIA-TESTING.md#before-opening-a-file). Stay outside production and PLM. Stop at the first warning, repair or external file prompt, hang, failed update or discrepancy. Never retry a crash.

## Build a native pair in CATIA

1. Center a 180 × 100 mm rectangle on XY and Pad it 25 mm along +Z. Cut a centered Ø30 Pocket from Z = 0 to Z = 10 mm.
2. On XY create a sketch with one free point at (−55, −25) mm. Use it for a smooth Ø10 Hole along +Z, Up To Last. Record any automatic constraints. Update, measure and save this **free-point control**.
3. On a copy add driving point distances to the vertical axis (55 mm) and horizontal axis (25 mm). Keep both coordinates negative. Update, measure and save this **dimensioned control**.
4. Start each trial on a fresh copy. Measure the signed point coordinates and both opening centers after updating. Save As, close CATIA, restart, reopen and update. Repeat the measurements and check editability.

| Trial | Starting XY (mm) | Single edit (mm) | Expected XY (mm) |
|---|---|---|---|
| X | −55, −25 | Distance to vertical axis 55 → 50 | −50, −25 |
| Y | −55, −25 | Distance to horizontal axis 25 → 20 | −55, −20 |
| Equal distances | −35, −35 | Distance to vertical axis 35 → 30 | −30, −35 |

Prepare the equal-distance trial on a separate native copy with both magnitudes at 35 mm. Verify each axis before editing. Identical numbers can conceal exchanged references. Throughout, check the centered Ø30 × 10 mm Pocket, the Ø10 through Hole and the 25 mm plate thickness.

## Test a generated copy separately

Only proceed with your consent to test experimental files. Build a clean base with a fresh output name.

```sh
python3 -m tools.k20 build out.CATPart --case base
```

Record the original SHA-256. Open only a fresh copy of the clean output. Never open negative controls. Before updating inspect the tree and the Hole positioning sketch. Record both references, values and modes. Stop if either dimension is missing, read-only or reference-only. Do not add constraints. Update and verify the baseline. Repeat the X and Y trials on separate fresh copies through restart. Generated `move` and `move_y` cases are offline comparison targets.

## Evidence and reporting

The [CAAclean R21 plate](https://github.com/huanhuan233/CAAclean/blob/1df402e3dcf057fb11d3d3be1602a12e19f9b88b/3DjiexiCAA/docs/CATIA_R21_NATIVE_HOLE_FIXTURES.md#L42-L49) uses a [single point](https://github.com/huanhuan233/CAAclean/blob/1df402e3dcf057fb11d3d3be1602a12e19f9b88b/3DjiexiCAA/tools/generate_partdesign_hole_fixtures.vbs#L276-L290). Both related saves have no indexed position constraints on any of the five Hole sketches. The API describes [one point defining the Hole axis](https://github.com/SSadayuki/B31CAADoc/blob/c016a76bb7d2491b490ad0fee467b31e87c7d5fe/API/PartInterfaces/PublicInterfaces/CATIAShapeFactory.idl#L349-L360), [distance to a curve](https://github.com/SSadayuki/B31CAADoc/blob/c016a76bb7d2491b490ad0fee467b31e87c7d5fe/API/MecModInterfaces/PublicInterfaces/CATConstraintType.idl#L172-L178) and [driving versus measured dimensions](https://github.com/SSadayuki/B31CAADoc/blob/c016a76bb7d2491b490ad0fee467b31e87c7d5fe/API/MecModInterfaces/PublicInterfaces/CATConstraintMode.idl#L22-L37). Native acceptance of the generated bindings remains open.

Share only redacted text you have permission to publish. Keep CAD files, screenshots, paths, personal and license identifiers private. Mark missing stages as untested.

```text
Origin and trial | generated input SHA-256 if applicable | release, SP, update mode
Axis references and driving modes | single edit | update status
Signed XY before, after update and after restart | openings and Pocket checks
First missing step, discrepancy or redacted warning
```
