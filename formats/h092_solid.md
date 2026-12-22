# H-092 · Comparing the translated STEP solid to the intended plate

[Hypothesis](../hypotheses/H-092.md) · [Code](../tools/solid92.py) · [Measurements](../state/h092_solid.json) · [Tests](../tools/test_solid92.py) · [Direct reader comparison](../state/h092_interop.json)

**Candidate, one V5R21SP0HF0 pair.** Can a separate solid model distinguish
the reconstructed 31 mm plate from the previous 25 mm plate and from a
misplaced bore of equal volume? Reject the geometry claim on an invalid
STEP solid or a Boolean symmetric difference of at least 0.000001 mm³.

cadmpeg 0.7.12 translated the complete source-only reconstruction and each
original sibling to STEP. CadQuery 2.7.0 with OCP 7.8.1.1 read one valid
solid with a closed shell and 23 faces in each file. A separate construction
uses the nominal dimensions from [H-086](h086.md), independently of the
triangles and the translated surfaces. A 150 × 100 × 31 mm box receives a
through bore, three blind circular cuts and a 14 mm deep annular cut with
an 8 mm radius central island. Both differences were computed in 3D.

| Tested solid | Reference | Volume (mm³) | Extra (mm³) | Missing (mm³) |
|---|---|---:|---:|---:|
| Reconstructed STEP | Intended plate | 430304.250734 | 0 | 0 |
| Native v2 STEP | Intended plate | 430304.250734 | 0 | 0 |
| Native v1 STEP | Intended plate | 342189.206326 | 0 | 88115.044408 |
| Reconstructed STEP | Through bore offset by 1 mm | 430304.250734 | 619.741570 | 619.741570 |

The missing v1 material equals six times the rectangle area less the through
opening. The 1 mm displacement preserves volume and gives a symmetric
difference of 1239.48313941 mm³, predicted separately by circle overlap.

All three files remain **ineligible** under the existing strict reader check.
cadmpeg reports 23 face conflicts and one body volume conflict in each file.
Its face sense and loop winding readings have opposite signs. The STEP
measurements agree with the positive face sense reading. Translation may
normalize orientation, so the original conflict remains open. The blocking
loss `history.object-records-unresolved` also remains. No CATIA edit, update
or restart was performed.

## Reproduce

Use the two [SHA-named development inputs](../state/h092_solid.json),
cadmpeg 0.7.12 on PATH, CadQuery, Pillow and the pinned comparison reader.
The temporary STEP and CATPart files stay local. The thumbnail encoder can
affect the generated file digest.

```sh
python -m tools.solid92 DEV
CATRE_DEV48=DEV python -m unittest tools.test_solid92
```
