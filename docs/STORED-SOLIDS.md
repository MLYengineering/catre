# Stored solids · how to use the reader in a program

For catre CAD and anyone who wants the solid that a CATPart holds, without its feature tree. Standard library only.
How it was found and how far it holds: [H-206](../formats/h206.md), [H-216](../formats/h216.md), [H-233](../formats/h233.md), [H-240](../formats/h240.md).

## One call for every release

```python
from tools import brep206

stream, _, history = brep206.extents(raw)       # the CGMGeom stream of a CATPart
book = brep206.read(stream)                     # R6 to R32, always the same kind of Book
for tag in brep206.visible(book):               # the volumes the file shows, often one, sometimes many
    body = brep206.shape(book, brep206.solid(book, tag))
    wrong = brep206.check(body, book, .01)      # [] when it holds together
    size = body.integrate()                     # volume, area, centroid, spread
```

| Call | Gives | Before |
|---|---|---|
| `read(stream)` | the Book of any known form | `walk` reads R21 and later only |
| `visible(book)` | all volumes the file shows, from its preface | needed the history, which does not read in every release |
| `solid(book, tag).inner` | the shells that bound a cavity | they were refused |
| `check(body, book, close)` | findings, with `close` in mm as the allowed distance | fixed at 0.001 |
| `integrate()['spread']` | how uncertain the volume is, in mm³ | not there |

Everything that is not understood raises `brep206.Open` with the reason. Catch nothing else.

Where nothing is listed, in many parts before R12, `visible` raises `Open`: only the history of the results says then what is shown.

## What changes in `tools/solid224.py`

**Nothing has to.** Since #140 it calls `brep206.walk` and then `older233.book`, and both read more now. Measured with the code of
#140 at 1448ef2, `Stored(raw).shown()` on 813 public development parts below 300 kB, only the two readers exchanged:

| | Parts |
|---|---:|
| a solid before | 457 |
| **a solid with this reader** | **586** |
| of the 457, the same volume after | 457 |

81 of the 129 are older parts that gave "round or curved faces in the form of R20 and before", 40 stopped at "station form", "no
allocation run" or "a loop of less than three edges".

**Two changes would bring more.**

1. In 100 of the 813 `unbuilt193.history` gives None, and the program refuses the solid. In 38 of them it stops at a result without
   a body. `built226.results`, by the Corpus study, reads these. 36 of the 38 then give a solid, and all 36 with the row it belongs to:
   **622 of 813**. Keep the first reader in front, it takes 176 parts that the second refuses.

   ```python
   history = unbuilt193.history(past)
   if history is None:
       try:
           history = built226.results(past)[0]
       except (built226.Open, LookupError, struct.error):
           pass
   need(history is not None, 'the history of its results does not read')
   ```
   The other 62 are mostly parts of R10 and before. Their history has no mark for what is shown, and their preface lists nothing.
2. `loosely` can go. `brep206.check(h, book, .01)` is the whole check with 0.01 mm as the allowed distance, closure, poles, limits
   and cavities included.

What is left of the 813: 117 show no volume, 100 are point 1, 10 have other reasons.

## What to know when you build faces from it

* **Side of the material.** `face.member` is +1 when the chart normal dS/du × dS/dv points out of the material, −1 when it
  points in. `face.sign` has no part in this. Nothing has to be tried or guessed from the volume. Measured
  on 1,726 flat faces that have all corners of their body on one side: 1,724 follow `member`, all 408 with a negative `face.sign`
  among them. The other two end bent tubes of four faces, whose corners do not tell where the body lies.
* **Direction of an edge.** `limits[loop, k]` is (from, to, source) in the direction the loop is run. Outer loops run left around
  `face.sign` times the chart normal, inner loops the other way.
* **Cavities.** A shell in `inner` has a negative volume of its own. One outer shell and its cavities belong to one region.
* **Poles.** Where a sphere, a cone or a fillet closes to a point, no edge is stored. `body.jumps[loop]` holds the way in the chart.
* **Charts are in mm**, also around a cylinder: the angle is `u / scale[0]`. Use `scale`, not the radius. They differ on offset
  cylinders.
* **The stored limits of a surface or curve are not the trim.** A face can reach past them.
* **Older parts are less exact.** Of 1,469 shown E5 volumes 278 have a finding at 0.001 mm, 4 at 0.01.
* **An edge can be used four times**, where a body touches itself. `check` reports it. The body is still closed.

**Solids taken over from elsewhere can be as thin as CATIA works.** Electronic
parts of 15 public designs hold bodies of 0.05 mm³ and less, among them layers
0.001 mm thick with two faces and no wall between them.

* What is measured may be off by 0.00001 mm³ and 0.001 mm² whatever the size.
  Five parts in 100,000 of 0.05 mm³ is less than CATIA can tell.
* Where corners are stated up to 0.01 mm apart, do not sew that wide at once if
  0.001 mm closes it. Top and bottom of a layer become one, and edges stay free.
* Such a layer can come out at −0.0000078 mm³. Alone that is no cavity.

**Three more things seven designs of this kind needed:**

* An edge can be stated up to 0.0003 mm beyond the last knot of its curve. Open
  CASCADE refuses such an edge. End it at the knot, the corner is sewn.
* Where corners are stated up to w apart, the volume is known to w times the
  surface. That holds below 0.001 mm too, not only for the older parts.
* One edge of a solid with 213 faces has two curves that lie 0.08 mm apart in
  their middle. It is sewn 0.1 mm wide, but only as the last try, for at most
  four open edges, and with volume and surface as strict as ever.

## For a writer

`body232.write` makes the records of one solid from plain data, `import247.write` a whole part of R21 around it.
Behind a solid, or with several, [solid256](../tools/solid256.py) puts the records into a part with features ([H-256](../formats/h256.md)).
There one solid may have several pieces.

| | |
|---|---|
| faces | planes, cylinders, cones, tori, balls, and spline patches with or without weights |
| edges | lines, arcs, and any other curve as a spline in space. Where two round walls meet is one |
| worked out there | charts, chart curves, parameters, ties, box, display |
| refused | more than one lump, a cavity, a wall or an edge that closes on itself, an edge or a patch with a corner in it, more than half of a ball in one face |

The plain data and how far this was checked: [H-249](../formats/h249.md), [H-247](../formats/h247.md). Nothing of it was opened in CATIA.

Three rules of native bodies, each with what it was counted on:

1. Sense of an edge use × sign of the face × number of the face in its shell: each edge of a shell as often one way as the other.
   In 9,499 of 9,499 volumes of R6 to R32.
2. The curve in space of an edge has the parameter of its **first** chart curve. On 58,854 of 58,854 distinct edges that state
   both numbers ([H-216](../formats/h216.md)). In the short records of later parts one bit says just this.
3. Every result that is shown stands in the preface, and no other. In 954 of 957 parts below 700 kB. The three others are of R11
   and list nothing.

A body that breaks one of them is unlike anything CATIA wrote here. `check` tests the first two.
