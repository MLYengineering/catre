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

**The 7 wrong ones** are the most urgent. Three hold a Shaft with a pattern or a Pocket behind it. The side of a partial turn is on
no record ([H-212](../formats/h212.md)), and the program took one without a note. In another the modeller leaves a broken solid at
the fillets and reports no error. The other three are not explained yet.

## What stops the others

Messages of the program at #137, by designs out of the 823. *Alone* counts the designs in which a message is the only one: what
one form can complete by itself.

| Message | Designs | Alone | Where it stands |
|---|---:|---:|---|
| a solid without features: round or curved faces in the form of R20 and before | 127 | 91 | the reader of older streams is in [#132](https://github.com/MLYengineering/catre/pull/132) (H-233). Joining it to the program is next |
| a solid without features: a shell that is not read, shell bits | 58 | 31 | [#132](https://github.com/MLYengineering/catre/pull/132) |
| a row does not read: link head, a short row | 58 | 22 | R17 and R18, [#139](https://github.com/MLYengineering/catre/pull/139) |
| the part shows a solid that none of its bodies names | 23 | 23 | in work by Corpus |
| its axis is that of no round wall | 33 | 15 | built and checked, comes with the next version |
| no record shows to which side. The stored solid decides | 31 | 12 | the displayed mesh as a second judge comes next, for files whose stored solid does not read |
| one part object is needed | 11 | 11 | being checked |
| the place of what it refers to is not known: face of another feature | 38 | 10 | built and checked, comes with the next version |
| its section does not stand on its point, its position sketch does not hold one point | 28 | 10 | the same |
| MultiPad: the profile is open or branches, a domain does not pick one outline | 23 | 12 | being checked |
| the stored solid: a loop is refused, a curve is not one of its edge, corners apart | 17 | 15 | open, partly [#132](https://github.com/MLYengineering/catre/pull/132) |
| its outline or its path is not one sketch | 8 | 5 | being checked |
| the modeller: the radius does not fit, an edge that was selected is no longer there, nothing of the part is left | 7, 7, 4 | 5, 4, 4 | in part with the next version |
| ThickSurface, StrFunRibSweep, CloseSurface, GSMLoft | 6, 6, 13, 8 | 5, 4, 0, 1 | plain ones being checked |
| its points are not those of the sketch | 8 | 4 | being checked |
| Pad: the sketch holds curves that are not read | 12 | 2 | open |
| its limits leave nothing between them | 7 | 2 | being checked |
| it works on a face of a Pad that is not read, a face that no outline or limit made | 8 to 14 each | 1 | built and checked, comes with the next version |
| none of its features is read, Chamfer, Shaft, EdgeFillet, Thread not read | 22 to 91 each | | mostly follow from another message |

**Where no record shows a side.** The second direction of a pattern, a partial turn, the side of a Split, a Draft, an unequal
chamfer, the two thicknesses of a wall, the way an open outline is closed: the field is read, but no evidence says which value means
which side. The program then builds every reading, at most 64, and takes the one that gives the solid stored in the file. CATIA's own
geometry decides, and nothing is guessed. Without a stored solid, or where no reading gives it, the note stays.

## How it is counted

```sh
node tools/cad/open.mjs PART [PART ...]
```

opens parts the way the program does. For each it prints one line: `completely`, `solid`, `in part`, `not built`, `no feature`,
`refused`, what was not read, and **`same`**: whether the features give the solid CATIA stored, by volume, area, middle, moments
about six axes, and by where every edge lies. A file is named by its place in the list only.

`solid` is a part that holds imported solids and no feature, in CATIA too. It is counted apart. *Completely* with `same: false` is
either a part that waits for an Update, or a feature that is read wrongly. `off` counts features that are switched off.

On the 142 parts of this project (shipped examples and parts made for the native sessions, of which several wait for an Update on
purpose) all 142 open completely, 94 of them with the stored solid.

Nothing on this page was measured in CATIA.
