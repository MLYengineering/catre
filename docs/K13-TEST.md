# K13 · One attended CATIA V5 test

The question is whether CATIA can regenerate one blind Hole after a depth edit and retain that change across a fresh session. The files are experimental. A successful viewer import is a separate observation.

Use a CATIA V5 seat you are [allowed to use for this](CATIA-TESTING.md#before-opening-a-file), an empty session, a fresh local copy and a human operator. Keep production data and PLM connections out of the session. Close unrelated documents. Do not repair, overwrite or distribute the original. Stop on a warning, unexpected prompt, hang, crash or incorrect baseline. Record the first failing step and exact error without private identifiers.

## First run

1. **Open only K13.CATPart.** Record the release, service pack, update mode and any automatic update. Look for Pad_Block and Bore_Blind. Verify that the latter opens a Hole definition. Record what you actually see, including a missing or read-only feature.
2. **Update and measure.** The plate is centered on XY and spans Z = 0 to 16 mm. The flat bore opens on the underside at X = −22, Y = +13 mm. Expect Ø14 mm, depth 9 mm and 7 mm of material above it. Measure the volume before changing anything.
3. **Change only the Hole depth from 9 to 11 mm.** Leave the position, limit type and diameter untouched. Update the part and measure again. Stop if the sketch or feature fails. Do not substitute another generated part.
4. **Save As a new name** such as K13_native_11.CATPart. Close the session. Reopen that copy in a fresh session, update, inspect the Hole dialog and repeat the measurements.

| Stage | Depth | Remaining roof | Exact volume |
|---|---:|---:|---:|
| Original | 9 mm | 7 mm | 177814.558 mm³ |
| Edited and reopened | 11 mm | 5 mm | 177506.682 mm³ |

The expected decrease is 307.876 mm³. Record measured values and precision. A tessellated viewer can give a different volume. The independent STEP files only describe target shapes.

## Return a short report

Include the original SHA-256, software release, steps reached, feature type, measured values before and after the edit, and the fresh reopen result. Mark untested items as unknown. Report failures as well as successes. A sanitized text report is enough. Never upload company files, license identifiers, user paths or screenshots with personal information.

Separate control, if available: construct the same stock and one flat blind Hole natively, save at 9 mm, then edit that native feature to 11 mm, update and save a second copy. This pair helps isolate the dependency that changed even if the experimental file cannot open.
