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

*Completely* means every feature in the tree of the part became a feature here, with at least one. An *imported solid* has no
steps in CATIA either. It opens as a solid and is counted apart. *Right* means the solid these features give is the one CATIA
stored (79) or, where that does not read, the one it displayed (98), by the judge of [H-234](../formats/h234.md).

**The other 592** at #137: 237 open in part, 32 are read but the modeller reports an error, 274 have no feature that is read, 40 are
refused, 9 gave no answer. 35 of them hold no solid and no feature in CATIA either.

**The 7 wrong ones.** Three hold a Shaft with a pattern or a Pocket behind it. The side of a partial turn is on no record
([H-212](../formats/h212.md)), and the program took one without a note. It builds both now. In another the modeller left a broken
solid at the fillets and reported no error. It does now. The other three are not explained yet.

## What stops the others

Messages of the program at #137, by designs out of the 823. *Alone* counts the designs in which a message is the only one: what
one form can complete by itself. *Done* says that the program reads the form now, a test holds it and a second agent attacked it.
What that brings is known after the next count.

| Message | Designs | Alone | Where it stands |
|---|---:|---:|---|
| a solid without features: round or curved faces in the form of R20 and before | 127 | 91 | **done** with the reader of older streams, [H-233](../formats/h233.md). Corners that such parts state up to 0.01 mm apart are sewn that wide |
| a solid without features: a shell that is not read, shell bits | 58 | 31 | **done**, [H-216](../formats/h216.md) and [H-233](../formats/h233.md) |
| a row does not read: link head, a short row | 58 | 22 | **done**, R17 and R18 in [#139](https://github.com/MLYengineering/catre/pull/139), short rows here |
| the part shows a solid that none of its bodies names | 23 | 23 | **done**: lofts, cables and ship plates open as solids. |
| its axis is that of no round wall | 33 | 15 | **done** |
| no record shows to which side. The stored solid decides | 31 | 12 | **done** where the stored solid does not read but the displayed mesh does |
| one part object is needed | 11 | 11 | **done**, R17 and R18 |
| the place of what it refers to is not known: face of another feature | 38 | 10 | **done** where the part keeps the solid the face was picked on |
| its section does not stand on its point, its position sketch does not hold one point | 28 | 10 | **done**, the section decides |
| MultiPad: the profile is open or branches, a domain does not pick one outline | 23 | 12 | **done** where one region has a piece of every picked element. No MultiPad could open before, by a fault of the reader |
| the stored solid: a loop is refused, a curve is not one of its edge, corners apart | 17 | 15 | **done** in part, [H-216](../formats/h216.md) |
| its outline or its path is not one sketch | 8 | 5 | **done** for lines, circles, helices, splines through points, joins, flat faces of a Pad |
| the modeller: the radius does not fit, an edge that was selected is no longer there, nothing of the part is left | 7, 7, 4 | 5, 4, 4 | **done** in part: faces at the wrong end, fillets that meet in a line |
| ThickSurface, StrFunRibSweep, CloseSurface, GSMLoft | 6, 6, 13, 8 | 5, 4, 0, 1 | **done** for ThickSurface and CloseSurface of flat and extruded outlines. Others open |
| its points are not those of the sketch | 8 | 4 | **done** |
| Pad: the sketch holds curves that are not read | 12 | 2 | open |
| its limits leave nothing between them | 7 | 2 | **done** for lengths below zero |
| it works on a face of a Pad that is not read, a face that no outline or limit made | 8 to 14 each | 1 | **done**, by name or by place |
| none of its features is read, Chamfer, Shaft, EdgeFillet, Thread not read | 22 to 91 each | | mostly follow from another message |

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
