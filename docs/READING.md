# How many real CATParts open

[catre CAD](CAD.md) opens CATParts that CATIA saved. This page holds the count, what stops the others, and what is done about it.
It is updated with every new measurement.

## The count

823 public designs, R17 to R34, the last save of each, up to 300 kB of specification. Measured by the Corpus study, which holds
these parts locally. No file and no name of one is in this repository. Each line is the same 823.

| State of the program, 1 January 2027 | **Opened completely** | of these, right as far as checked |
|---|---:|---|
| noon, [c9f0102](https://github.com/MLYengineering/catre/commit/c9f0102) | **5** | not checked |
| readers that know gaps and R19 to R34, [#130](https://github.com/MLYengineering/catre/pull/130) | **111** | not checked |
| features of one name told apart, [#131](https://github.com/MLYengineering/catre/pull/131) | **122** | not checked |
| fillets and chamfers on whole faces, [#133](https://github.com/MLYengineering/catre/pull/133) | **131** | not checked |
| next faces, splines, any plane, [#134](https://github.com/MLYengineering/catre/pull/134) | **159** | at least 19 were wrong |
| further forms, [#136](https://github.com/MLYengineering/catre/pull/136) at [e030bcc](https://github.com/MLYengineering/catre/commit/e030bcc) | **169** | 139 right, 25 wrong, 5 without a verdict |
| switched-off features, moves, imported solids, open Shafts, thin walls, [#137](https://github.com/MLYengineering/catre/pull/137) | **189**, and **42** imported solids | **177 right**, 7 wrong, 5 without a verdict. Of the solids 41 right, 1 without a verdict |
| readers of older streams, [#132](https://github.com/MLYengineering/catre/pull/132), names and places of faces, rings, MultiPads, wireframe, [#140](https://github.com/MLYengineering/catre/pull/140) at [1448ef2](https://github.com/MLYengineering/catre/commit/1448ef2) | **267**, and **157** imported solids | **250 right**, 11 not the same, 6 without a verdict. Of the solids 156 right, 1 without a verdict |

*Completely* means every feature in the tree of the part became a feature here, with at least one. An *imported solid* has no
steps in CATIA either. It opens as a solid and is counted apart. *Right* means the solid these features give is the one CATIA
stored (209 of the 250) or, where that does not read, the one it displayed, by the judge of [H-234](../formats/h234.md).

So **424 of the 823 open whole now, 406 of them checked right**. At noon it was 5. Of the other 399, 46 hold no solid and no feature
in CATIA either.

**The other 399** at 1448ef2: 180 open in part, 95 are read but the modeller reports an error, 101 have no feature that is read, 7 are
refused, 16 gave no answer within 90 seconds on a busy machine.

**The 11 that are not the same.** Corpus found the cause of the five that are off by more than a rounding:

| Built, stored, mm³ | Cause | Where it stands |
|---|---|---|
| 3,038 / 2,979 | two Pockets take away what lies *outside* their circle (`Outer` 1, in 17 public designs) | **done**, read, built and written |
| 907,183 / 910,816 | two fillets on faces of arcs whose ends the sketch states 0.001 mm apart from its corners | **done**, and a face without a name is a note now where the solid does not agree |
| 3,922 / 7,834 | a second solid, a ThickSurface in a set of the body | a note now. It is not read |
| 15,230 / 15,245 | a Rib along a line, a spline and a line | open |
| 2,443 / 2,411 | | right since #145 |

Of the other six, one is right now and five are off by 1.3 parts in 10,000 or less.

**Done since this count,** by test and not by count: the loops of older solids in [#145](https://github.com/MLYengineering/catre/pull/145).

## What stops the others

Messages of the program at 1448ef2, by designs out of the 823. *Alone* counts the designs in which a message is the only one: what
one form can complete by itself. *Done* says that the program reads the form now and a test holds it. What that brings is known after
the next count.

| Message | Designs | Alone | Where it stands |
|---|---:|---:|---|
| a loop of the stored solid is refused | 66 | 57 | **done** in #145. Two edges of a face state their corner up to 0.01 mm apart in older parts. The modeller closed a loop within 0.0000001 mm only. Now it goes as far as the part itself says |
| it holds a short row, which is not read | 30 | 29 | **done** in #145 with [#146](https://github.com/MLYengineering/catre/pull/146): 2,352 of 2,466 such rows are names of faces in an old form |
| no answer within 90 s, on a busy machine | 16 | 16 | open |
| no record shows to which side. The stored solid decides | 44 | 15 | **done** in part, [#143](https://github.com/MLYengineering/catre/pull/143): rings, uneven chamfers and rows along an edge of one Pad have a counted rule ([H-199](../formats/h199.md)) |
| a solid without features: station form | 11 | 7 | **done** with [#142](https://github.com/MLYengineering/catre/pull/142), [H-240](../formats/h240.md) |
| Pad: the sketch holds curves that are not read | 12 | 6 | open |
| the place of what it refers to is not known: face of another feature | 14 | 5 | open |
| its points are not those of the sketch | 7 | 5 | open |
| its surface is a GSMBiDim | 6 | 5 | open |
| the radius does not fit on these edges | 6 | 5 | open, the modeller |
| StrFunRibSweep | 7 | 4 | open |
| edges of the stored solid do not close | 7 | 4 | sewn up to 0.01 mm now where the whole solid holds together with that distance |
| it does not hold together: an edge is stated further apart than its corners | 3 | 3 | **done** in #145, the same distance |
| a domain names a curve that its sketch does not hold once | 5 | 4 | open |
| nothing of the part is left | 4 | 4 | **done** in part: a Pocket or Hole to the last or next face that meets nothing ahead goes the other way, as in 14 and 11 public designs ([H-199](../formats/h199.md)) |
| no record shows that CATIA builds it as it is built here | 25 | 3 | a body assembled with a cut. One cut in front is known now ([H-199](../formats/h199.md)) |
| it repeats a chamfer | 3 | 3 | **done**: a pattern or mirror takes even chamfers and fillets along, place by place |
| only one piece of an edge or a face is meant | 7 | 6 | open |
| the history of its results does not read | | | 36 of 813 more solids with a second reader, found by Geometry, in #145 |
| no solid and no feature: empty, sketches, wireframe or surfaces | 46 | 46 | nothing to open |
| none of its features is read | 25 | | mostly follows from another message |

**Where a side is known.** Corpus rebuilt public parts from their tree and counted which value means which side
([rules in H-224](../formats/h224.md#senses-known-from-h-199)): the turn of a ring, the faces of an unequal chamfer, the
directions of a pattern, and where a ring about a flat face turns. The program follows these rules first, without a note. The
stored solid is still asked, and the other readings are built where it differs.

**Where no record shows a side.** The part of a turn of a Shaft, the side of a Split, a Draft, the two thicknesses of a wall, the way an open outline is closed: the field is read, but no evidence says which value means
which side. The program then builds every reading, at most 64, and takes the one that gives the solid stored in the file. CATIA's own
geometry decides, and nothing is guessed. Without a stored solid, or where no reading gives it, the note stays.

## How it is counted

```sh
node tools/cad/open.mjs PART [PART ...]
```

opens parts the way the program does. For each it prints one line: `completely`, `solid`, `in part`, `not built`, `no feature`,
`refused`, what was not read, and **`same`**: whether the features give the solid CATIA stored, or `by: mesh` the one it displays, by volume, area, middle, moments
about six axes, and by where every edge lies. A file is named by its place in the list only.

`solid` is a part that holds imported solids and no feature, in CATIA too. It is counted apart. *Completely* with `same: false` is
either a part that waits for an Update, or a feature that is read wrongly. `off` counts features that are switched off.

On the 142 parts of this project (shipped examples and parts made for the native sessions, of which several wait for an Update on
purpose) all 142 open completely, 94 of them with the stored solid.

Nothing on this page was measured in CATIA.
