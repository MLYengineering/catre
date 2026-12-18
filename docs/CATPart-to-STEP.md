# Why a valid STEP solid can hide a CATIA V5 sketch problem

A designer opened our generated K5.1 plate in CATIA V5. The reported volume was exactly **161,200 mm³**. Changing the pocket depth then triggered a sketch self-intersection error. This was an external report on one file. We have no controlled reproduction of the cause.

Could a CATPart to STEP converter have caught the problem before a designer encountered it? We tested a narrower question. If the pocket depth disagrees across three layers of the same file, which depth reaches STEP?

## One plate, three answers

Take a 140 × 80 × 16 mm plate with a 60 × 30 mm rectangular pocket. The starting depth is 10 mm. A second design cuts 12 mm deep. That 2 mm difference removes another **3,600 mm³**.

For each of three offline controls, we copied just one equal-sized byte range from the deeper design into a disposable copy of K5.2. The table gives absolute file offsets, excluding the end byte. Each row represents a separate file. All depths are in millimetres.

| Replaced bytes | Sketch and feature specification | CGM cutter | Display data | Depth inferred from STEP |
|---|---:|---:|---:|---:|
| CATPrtCont [5127, 22450) | 12 | 10 | 10 | **10** |
| CGMGeom [23313, 36356) | 10 | 12 | 10 | **10** |
| Nested display stream [43467, 48774) | 10 | 10 | 12 | **12** |

All three passed the external geometry check. Only the display swap changed the STEP depth. Our local comparison flagged all three disagreements and none of three consistent controls. The converter explicitly flagged unresolved history records as blocking and warned about unread features. A successful geometry conversion answers a different question from whether a sketch will solve.

**Scope** · cadmpeg 0.7.8, one R21 rectangular family, three deliberate mismatches. Other versions, readers and models may take a different path. The historical fixtures are outside this checkout. Keep damaged controls offline. The [H-039 lab record](../formats/h039.md) and [machine-readable results](../state/h039.json) document the test. [H-044](H044.md) reports a separate display experiment.

## Inspect a sketch with Python

The current examples let you inspect a narrower question locally. Follow the links from a Pocket to a sketch and its radius constraint. With Python 3.11+ at the [repository root](../README.md#inspect-two-catpart-files-without-catia), run the following in a Python shell.

```python
from tools.diff_k59 import REFERENCE, inspect

profile = inspect(REFERENCE.read_bytes())["Pocket"]
facts = profile["observed"]
key, = facts["solver"]
print(facts[key])
print(profile["objects"][key]["value_span"])
```

The K5.9 circle and the linked length both encode 15 mm. The dimension occupies [10587, 10596) relative to the specification payload. The [radius study](H044.md) found three disagreements in 215 pairs across other R21 inputs. Those exceptions are still open.

## A test you can contribute

In K5.9 a diameter change from 30 to 36 mm should remove another **3,110.18 mm³** at 10 mm depth. An off-center pocket can have exactly the right volume, so please measure the opposite margins too. A cut from the wrong side can also have the right volume. Check that the 6 mm roof stays on top.

[Try the isolated CATIA V5 test](CATIA-TESTING.md) and [report the first unexpected step](https://github.com/MLYengineering/catre/issues/1). If you develop a reader, [suggest a way to distinguish the three representations](https://github.com/MLYengineering/catre/issues/new?template=research.yml). Include the reader version and the observation that would falsify your prediction. Text is sufficient.
