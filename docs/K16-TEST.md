# K16 · Does a thread depth edit persist?

[Build and inspect the base](../formats/h065.md) · [Text report](https://github.com/MLYengineering/catre/issues/new?template=catia-test.yml)

Experimental file. Use a fresh copy on a CATIA V5 seat you are [allowed to use for this](CATIA-TESTING.md#before-opening-a-file), in an empty session with a human operator. Keep production and PLM out of the test. Stop at the first warning, external file prompt, hang, failed update or discrepancy. Leave the input unchanged. The embedded three-row table is experimental. Never redirect a missing table to a local production standard.

1. Record SHA-256, release, service pack and update mode. Start with a separate native control if possible. Open the generated base alone. Look for Pad_Block and a single Bore_Metric. Check that the Hole dialog shows a tapped M10 × 1.5, flat blind bottom and the expected dimensions below. Record the displayed standard and hand.
2. Update and measure. The plate is 180 × 100 × 25 mm. The pilot runs along +Z from (40, −25, 0) mm. Its floor leaves 10 mm of material.
3. Edit only **thread depth from 10 to 12 mm**. In manual update mode, record the accepted value and update status before updating. In automatic mode record that the intermediate state was unavailable.
4. Update. Record the same dimensions, designation, table status, hand and body volume. A smooth Hole with retained numbers fails this test.
5. Save As a new name. Close CATIA. Reopen the saved copy in a fresh session, update, remeasure and verify the same dimension can still be edited. The generated longer_thread sibling is an offline comparison only.

| Stage | Thread depth | Nominal and pitch | Pilot Ø and depth | Analytic volume |
|---|---:|---|---|---:|
| Initial update | 10 mm | M10 × 1.5 | 8.376 × 15 mm | 449173.477886 mm³ |
| Edited and reopened | 12 mm | M10 × 1.5 | 8.376 × 15 mm | 449173.477886 mm³ |

Optional measurements on the attended Windows installation use [hole_snapshot.py](../examples/interop/hole_snapshot.py) with pycatia and pywin32. Run once per available stage. The adapter only attaches to the active application. It has been tested with stand-ins only. Use the dialog to check table availability.

```sh
python examples/interop/hole_snapshot.py K16 opened
python examples/interop/hole_snapshot.py K16 after_first_update
python examples/interop/hole_snapshot.py K16 before_update
python examples/interop/hole_snapshot.py K16 after_edit
python examples/interop/hole_snapshot.py K16 after_reopen
```

Share redacted text and measurements only. Identify the first failed or missing observation. Omit private paths, screenshots, CAD files, licenses and personal information.
