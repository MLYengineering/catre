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
| further forms, [#136](https://github.com/MLYengineering/catre/pull/136) at [e030bcc](https://github.com/MLYengineering/catre/commit/e030bcc) | **169** | **139 right, 25 wrong**, 5 without a verdict |
| switched-off features, moves, imported solids, open Shafts, thin walls | not counted yet | |

*Completely* means every feature in the tree of the part became a feature here, with at least one. *Right* means the solid these
features give is the one CATIA stored (38) or the one it displayed (101), by the judge of H-234. Of the 25 wrong ones 16 hold
features that are switched off in a second way, which the program did not know. That is mended, and so are the two with a moved solid.

**The other 654** at e030bcc: 227 open in part, 27 are read but the modeller reports an error, 296 hold no feature that is read,
58 are empty, 40 are refused, 6 gave no answer. Without the empty ones the base is 765.

## What stops the others

Messages of the program at e030bcc, by designs out of the 823. *Alone* counts the designs in which a message is the only one:
what one form can complete by itself. *Done* says that the program reads the form now, a test holds it and a second agent attacked
it. What that brings is known after the next count.

| Message | Designs | Alone | Where it stands |
|---|---:|---:|---|
| it holds a solid without features, which is not read | 269 | 228 | **done** for R21 and later where the faces read, and for flat bodies of earlier releases. Such a solid is an operation now and features can stand on it. Open: round faces of R20 and before |
| a row does not read: link head | 19 | 19 | in work by Corpus, and R17 and R18 with it ([H-237](https://github.com/MLYengineering/catre/issues/18)) |
| no record shows to which side. The stored solid decides | 30 | 11 | the reader alone cannot settle it. The program does where the stored solid reads |
| its axis is that of no round wall | 29 | 11 | built, being checked |
| one part object is needed | 11 | 11 | open |
| switched off in the part, left out | 19 | 10 | **done**, it stays in the tree, switched off |
| its section does not stand on its point | 15 | 8 | built, being checked |
| the place of what it refers to is not known: face of another feature | 37 | 7 | built, being checked |
| its outline or its path is not one sketch | 8 | 5 | open |
| ThickSurface, StrFunRibSweep, CloseSurface | 6, 6, 13 | 5, 4, 3 | open, they need surfaces |
| its limits leave nothing between them | 11 | 4 | in part: a limit behind the sketch |
| Shaft: the profile is open or branches | 11 | 4 | **done** where it ends on its axis. Beside it the stored solid decides |
| a domain does not pick one outline | 8 | 3 | open |
| the sketch holds curves that are not read, an ellipse | 15 | 4 | **done** for ellipses and their arcs |
| it is a thin wall along its outline | 5 | 2 | **done**, except walls that run on into the material |
| it works inside a further body | 16 | | **done**, at any depth |
| Assemble is not read yet | 6 | | **done** where its body starts with material |
| a face that no outline or limit made, faces of a Shaft, Pad, Mirror | 6 to 20 each | 2 | built, being checked |
| none of its features is read, Chamfer, Shaft, EdgeFillet, Thread not read | 22 to 40 each | | mostly follow from another message |
| a short row at # | 39 | | R17 and R18, in work by Corpus |
| a translation, rotation, symmetry or scaling of the solid | no message | | **done**. It was passed over in silence, which gave wrong solids |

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
