# K17 · Does the depth reach the cone tip?

[Predictions and evidence](../formats/h069.md) · [Measurement classifier](../tools/k17.py)

Use a CATIA V5 seat you are [allowed to use for this](CATIA-TESTING.md#before-opening-a-file), in an empty session with a human operator. Create a fresh native control. The four exported STEP files are comparison targets only. Record release, service pack, update mode and any option that controls depth measurement. Stop on a warning or failed update.

1. Make a 180 × 100 × 25 mm rectangular Pad centered on XY, extruded along +Z. Create a single smooth, simple Ø12 blind Hole entering at (40, −25, 0) along +Z. Select a V bottom, Offset 15 mm and **120° included angle**.
2. Update. Measure the circular junction between the wall and cone, the tip and total body volume. Both Z distances start at the entry face.
3. Edit only the included angle to **90°**. Record any automatic change to the limit before updating. Update and repeat the measurements. If the limit or diameter changed, report that first discrepancy.
4. Save As a new name, close CATIA, restart, reopen and update. Check that the Hole stays editable. Repeat the 90° measurements. If the dialog supports both depth modes, run the other mode on a separate control.

| Limit interpretation | Angle | Junction mm | Tip mm | Body mm³ |
|---|---:|---:|---:|---:|
| Junction fixed | 120° | 15 | 18.464102 | 448172.946413 |
| Junction fixed | 90° | 15 | 21 | 448077.345296 |
| Tip fixed | 120° | 11.535898 | 15 | 448564.727076 |
| Tip fixed | 90° | 9 | 15 | 448755.929309 |

The volume decreases by 95.601117 mm³ for a fixed junction and increases by 191.202234 mm³ for a fixed tip. A flat bottom with an unused angle parameter is a separate negative control.

## Record the measured pair

Create a JSON array with the two objects below and replace each null with the measured number. Use the actual readings, including volume. A missing measurement or a mixed pair fails classification. The screening tolerances are 0.01 mm for each level and 0.1 mm³ for volume.

```json
[
  {"angle_deg":120, "junction_mm":null, "tip_mm":null, "volume_mm3":null},
  {"angle_deg":90, "junction_mm":null, "tip_mm":null, "volume_mm3":null}
]
```

Run `python -m tools.k17 --classify measurements.json`. Optionally use [the attended adapter](../examples/interop/hole_snapshot.py) with Pad_Block and Bore_VBottom as the two feature names. Run `python examples/interop/hole_snapshot.py K17 after_first_update` and repeat for after_edit and after_reopen. The helper records a raw angle only for the V-bottom enum. Verify units and measure both levels manually. Live COM behavior is untested.

Report redacted text only. Include the first missing observation and distinguish the original, edit and restart. Keep source files, screenshots, paths and personal data private.
