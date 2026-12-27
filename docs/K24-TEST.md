# K24 · Does CATIA rebuild a Pad after catre changed only its length?

catre changes one number in **your own native part** and marks the affected features as out of date. It computes no geometry. CATIA should then show the features as not updated and rebuild them with Update.

Participation is voluntary. You decide where you are allowed to run this, see the [conditions](CATIA-TESTING.md#before-opening-a-file). Use an installation of **CATIA V5R21 SP0** in an empty session outside PLM, with a human operator. The tool refuses files from other releases and service packs and names the one it found. Follow the [safety precautions](CATIA-TESTING.md#before-opening-a-file). Stay outside production and PLM. Work on copies and stop at the first warning. **CATIA has not opened a K24 file yet.**

## Native twin for package E

For the [first R21 twin](NATIVE-RUN-1.md) use this separate read-only trial. **Do not run the writer steps below on this twin.** The existing `twin_pending.CATPart` changes the radius. The missing control changes only the Pad.

1. Keep the original `twin_first.CATPart` intact. Use a copy on an authorized, isolated R21 SP0 installation under the precautions above. Record release and update mode. Select manual Update before opening.
2. Confirm the centered Ø30 pocket, 10 mm depth and 16 mm Pad. Change only the Pad length to 20 mm. Record the update symbols on Pad and Pocket. **Save As before Update** to a separate file such as `pad_pending.CATPart`. If CATIA forces an Update, record that and stop. Never count an updated save as pending.
3. With the pending copy secured, run Update in CATIA. Expect 20 mm thickness, 10 mm roof, unchanged center, Ø30 and depth 10 mm, and 216,931.42 mm³. Save under a third name, close CATIA, restart, reopen and measure again. Stop at any warning or discrepancy.
4. Keep all files private. Compare the original with the pending copy locally. Record the first disagreement. The [prediction](../formats/h125.md) covers the state before Update.

```sh
python3 -m tools.pad125 twin_first.CATPart
python3 -m tools.pad125 twin_first.CATPart --pending pad_pending.CATPart
```

With only the source, `pending_matches` is null. With a pair, exit 0 means the pending comparison passed, 1 means a conflict and 2 means incomplete evidence. If the display changed byte order, install the reader in [requirements.txt](../requirements.txt) for a mesh comparison. The [return review](RETURNED.md) reports this forecast as `pad_prediction` alongside the writer's unchanged `k24: unsupported`. Neither result authorizes a HybridBody write.

## 1. Build and save a part

1. In a new part, center a 140 × 80 mm rectangle on XY. Pad it 16 mm. Use the type Dimension and no formula.
2. Optional: on XY, center a Ø30 circle and pocket it 10 mm from below.
3. Run Update, save the part and close it.

Sketches on a model face, fillets, chamfers, patterns and Boolean operations are not supported. The tool names the reason and writes nothing.

## 2. Change the length without CATIA

Python 3.11+ is enough. No packages are needed. Run this in a clone of the repository.

```sh
python3 -S -m tools.k24 part.CATPart
python3 -S -m tools.k24 part.CATPart part_20.CATPart --pad-length 20
```

The first command lists the Pads and the features that will need Update. The second writes a new file and never overwrites one. With several Pads add `--pad NAME`.

## 3. Open the copy

Set the part update mode to manual first, under Tools, Options, Infrastructure, Part Infrastructure. Otherwise CATIA may update on opening. Record that if it happens.

| Step | Expected |
|---|---|
| Open `part_20.CATPart` | No warning. The solid still measures 16 mm. |
| Look at the tree | Pad and Pocket carry the update symbol. |
| Edit the Pad and look at the length, then cancel | 20 mm |
| Update | No error. The plate measures 20 mm, the Pocket still 10 mm. |
| Save as, close CATIA, restart, reopen, measure | 20 mm, everything up to date |
| Change the length to 24 mm in CATIA and update | 24 mm |

Volumes with the Pocket are 172,131.42 mm³ before Update and 216,931.42 mm³ at 20 mm.

## 4. Native control

Repeat the edit in CATIA on another copy of the first part. In manual mode set 20 mm, do **not** update, save and close. Reopen it. It should look like the catre file at every step.

## What the result means

| Observation | Meaning |
|---|---|
| All steps as expected | The native edit works for this part. Repeat on a second installation. |
| Opens, shows 20 mm, but nothing needs Update | The markers are not sufficient. Compare with the native control. |
| Update leaves 16 mm | CATIA did not use the new value. Compare with the native control. |
| Warning or refusal to open | Record the message. Check that the unchanged part opens. |

Report with the [test form](https://github.com/MLYengineering/catre/issues/new?template=catia-test.yml). Text only. Add the release, the update mode, the tool output without paths and the first unexpected step. Keep your CAD file private.

[Evidence](../formats/h103.md) · [How the state is stored](../formats/h102.md)
