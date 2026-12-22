# K14 · Does a through Hole follow the stock thickness?

**Experimental file. Native behavior unknown.** Use a CATIA V5 seat you are [allowed to use for this](CATIA-TESTING.md#before-opening-a-file), an empty session, a fresh local copy and a human operator. Keep production and customer data and PLM out of the test. Close unrelated documents. Stop on any warning, hang, crash, geometry mismatch or update error. Do not repair or overwrite the input.

1. Open only K14.CATPart. Record release, service pack, update mode and any automatic update. Inspect Pad_Block and Bore_Through. Does the latter open a Hole dialog? Record the actual bottom limit. A numeric offset or an unavailable dialog is a useful failure. Do not change the mode.
2. Update and measure. The plate is 140 × 80 × 16 mm. Check a smooth Ø14 opening at X = −22, Y = +13 mm, through both faces. Confirm Up To Last in the dialog before proceeding.
3. Edit only Pad_Block from 16 to 20 mm. Leave the Hole untouched. Update and verify that the opening still passes through both faces. Check the diameter, position, bottom limit and volume again.
4. Save As K14_native_20.CATPart. Close the session. Reopen that copy in a fresh session. Update and repeat the checks. Record the first failure if any.

| Stage | Thickness | Through | Exact volume |
|---|---:|---|---:|
| Original | 16 mm | Yes | 176736.991 mm³ |
| Edited and reopened | 20 mm | Yes | 220921.239 mm³ |

A 4 mm roof after the edit indicates a fixed-depth result. Simply opening a separately generated 20 mm model cannot answer the question. The independent STEP files describe target shapes only. The stored display uses a polygonal circle and can give slightly different volumes.

## Optional read-only measurements

The manual test works without Python. On a permitted Windows test station with pycatia and pywin32, review the script first. From the repository root run the following command separately at each stage. Substitute opened, after_first_update, after_edit or after_reopen for STAGE.

```sh
python examples/interop/hole_snapshot.py K14 STAGE
```

The script attaches to an existing CATIA session with one loaded test part, checks names and types, and prints JSON. It never opens, updates, saves or uploads a document. The operator performs all edits. It can also read K13. Only simulated property reads have been tested. An adapter error alone says nothing about native acceptance. Record the actual dialog even if the script fails.

Share only sanitized measurements, the source SHA-256 and the first failing step with redacted error text. Leave unknowns blank. Do not include private file paths, screenshots, company data or license identifiers.
