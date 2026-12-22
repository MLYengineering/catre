# K15 · Move only the shoulder of one counterbore

[Build and inspect K15](../formats/h064.md) · [Report a result](https://github.com/MLYengineering/catre/issues/new?template=catia-test.yml)

**Experimental CATPart. Native behavior unknown.** Use a fresh copy on a CATIA V5 seat you are [allowed to use for this](CATIA-TESTING.md#before-opening-a-file), in an empty session with a human operator. Keep production and PLM out of the test. Close unrelated documents. Stop at the first warning, hang, update failure or discrepancy. Do not repair or overwrite the input.

1. Generate the base case and record its SHA-256. Note release, service pack, update mode and any automatic update. Open only the base file. Look for Pad_Block and **one** Bore_Counterbored. Does its dialog show a smooth counterbored Hole with an Offset limit and a flat bottom?
2. Update. Measure from the XY entry face along +Z. The stock is 180 × 100 × 25 mm and the hole axis is at (5, −25) mm. Check both wall diameters, the shoulder, and the bottom plane. A rendered recess alone cannot establish the feature type.
3. Edit only **Head Depth from 5 to 7 mm** in the existing Hole. Update. Measure all four dimensions and the volume. The small wall shortens by 2 mm. The bottom stays at 15 mm, leaving 10 mm of material.
4. Save As a new name. Close the session. Reopen the saved copy in a fresh session, update and repeat the measurements. Confirm that the same Hole dialog still allows editing.

| Stage | Head Ø × depth | Pilot Ø × total depth | Small wall span | Analytic volume |
|---|---|---|---|---:|
| Original | 18 × 5 mm | 10 × 15 mm | Z = 5…15 mm | 447942.257 mm³ |
| Edited and reopened | 18 × 7 mm | 10 × 15 mm | Z = 7…15 mm | 447590.398 mm³ |

The generated deeper_head sibling is an offline reference. Opening it cannot demonstrate a successful edit. If the test stops, report the first failing step and redacted message. Share only synthetic measurements and the original digest. Leave paths, screenshots, CAD files, licenses and personal information out of public reports.

## Optional read-only measurements

On an authorized Windows test system with pycatia and pywin32, review [the adapter](../examples/interop/hole_snapshot.py) first. Run separately at opened, after_first_update, after_edit and after_reopen, replacing STAGE with the stage name.

```sh
python examples/interop/hole_snapshot.py K15 STAGE
```

The operator performs each edit, update and save. The adapter attaches to an existing session, reads properties and prints JSON. The origin getter uses pycatia's script evaluation wrapper. Only simulated property reads have been tested. If the adapter fails, keep the manual observations separate.
