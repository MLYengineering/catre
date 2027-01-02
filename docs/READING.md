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
| old names of faces, loops closed as far as the part says, station form, rules of [H-199](../formats/h199.md), [#145](https://github.com/MLYengineering/catre/pull/145) at [fcd3bad](https://github.com/MLYengineering/catre/commit/fcd3bad) | **295**, and **214** imported solids | **278 right**, 9 not the same, 8 without a verdict. Of the solids 213 right |

*Completely* means every feature in the tree of the part became a feature here, with at least one. An *imported solid* has no
steps in CATIA either. It opens as a solid and is counted apart. *Right* means the solid these features give is the one CATIA
stored (209 of the 250 at 1448ef2) or, where that does not read, the one it displayed, by the judge of [H-234](../formats/h234.md).

So **509 of the 823 open whole now, 491 of them checked right**. At noon it was 5. Three that counted as complete before are in part now,
and all three were wrong.

**The other 314** at fcd3bad: 145 open in part, 68 are read but the modeller reports an error, 84 have no feature that is read,
empty parts and bare wireframe included, 17 are refused or gave no answer on a busy machine.

**Counted since:** at 92de8f0 ([#148](https://github.com/MLYengineering/catre/pull/148)) 280 of the 295 are right and 7 are not the same. **At 98b9527
([#150](https://github.com/MLYengineering/catre/pull/150)): 312 completely, 297 right, 7 not the same, 8 without a verdict, and 213 imported solids. Together 525 of 823.** 16,581
constraints of sketches are taken over and 99 left out, in 423 designs. 
**At 0fc1b2a ([#152](https://github.com/MLYengineering/catre/pull/152)): 312 completely, 298 right, 6 not the same, 8 without a verdict, and 220 imported solids, 219 right. Together 532 of 823 open
to the end, and 517 of them are shown to be right.** In part 142, the modeller reports an error in 47, no feature is read in 84, and 18 are refused or gave no answer.
Eleven gave none within 90 seconds. They hold 1 to 6 MB. Given 400 seconds, five of them still did not end. No part fell back.

**At 81b4ae6 ([#159](https://github.com/MLYengineering/catre/pull/159)): 320 completely, 305 right, 7 not the same, 8 without a verdict, and 220 imported solids, 219 right. Together 540 of 823 open
to the end, and 524 of them are shown to be right.** In part 129, the modeller reports an error in 49, no feature is read in 81, 17 are refused or gave no answer. Seven stopped
with an error of the program, formulas that lead into another document. They open again since [#163](https://github.com/MLYengineering/catre/pull/163), which this count does not hold.

**At a2e4974 ([#164](https://github.com/MLYengineering/catre/pull/164)) the sums are the same:** 320, 305 right, 524 right in all. Two wrong ones were mended, and the check of unions that mended one of them
refused two that had been right. The cause is the measure: the modeller's quick volume is off by up to 3e-5 where round walls cross. So were two parts counted as wrong
that are built right. What counts is measured finely now. Nine more should be right with [#165](https://github.com/MLYengineering/catre/pull/165) and [#166](https://github.com/MLYengineering/catre/pull/166), which read formulas into another document and the parts of
R17 and the first R18. 1,331 formulas are taken over and 1,061 left out.

**At c09a64f ([#166](https://github.com/MLYengineering/catre/pull/166)): 329 completely, 314 right, 7 not the same, 8 without a verdict, and 220 imported solids, 219 right. Together 549 of 823 open
to the end, and 533 of them are shown to be right.** In part 128, the modeller reports an error in 48, no feature is read in 85, 13 are refused or gave no answer. Not in it are the
fine measure of volumes and what a pattern repeats.

**At 6eb3ed6 ([#167](https://github.com/MLYengineering/catre/pull/167)): 334 completely, 321 right, 5 not the same, 8 without a verdict, and 220 imported solids, 219 right. Together 554 of 823 open
to the end, and 540 of them are shown to be right.** In part 125, the modeller reports an error in 46. Of the five that differ one is a pattern and two are chamfers, all three
mended since. One is equal but for a single point of an edge, and one is right by hand and not by its displayed mesh.

**At 87a5ed0 ([#175](https://github.com/MLYengineering/catre/pull/175)): 360 completely, 349 right, and 235 imported solids, 234 right. Together 595 of 823 open to the end, and 583 of them are
shown to be right.** Three are not the same and nine have no verdict. In part 91, the modeller reports an error in 36, no feature is read in 85, 16 are refused or gave no answer. 42 more than at
28b6781 and none lost: imported solids as thin as CATIA works, the finished sketch that CATIA keeps ([H-248](../formats/h248.md)), and names of faces. What was right at e863867 was not
asked again after the last two changes.

**2 January 2027, [#179](https://github.com/MLYengineering/catre/pull/179) to [#186](https://github.com/MLYengineering/catre/pull/186), all 823 asked again from the start: 610 are shown to be right, 27 more than before and
none lost.** 368 with every feature and 242 imported solids. 608 came from one run, and two more with #186, which mended them.

| | 87a5ed0 | Now |
|---|---:|---:|
| **right** | 583 | **610** |
| every feature, but not the same | 3 | 4 |
| no verdict, nothing readable to compare | 9 | 9 |
| in part | 91 | 89 |
| the modeller reports an error | 36 | 14 |
| no feature is read | 85 | 83 |
| refused, or no answer in 90 seconds | 16 | 14 |

**At least 40 of the 213 that are left hold no solid at all**, only wireframe, surfaces or a sketch. What alone stands in the way of the others, by the number of designs:

| Only reason | Designs |
|---|---:|
| a cut by a surface that is not read | 17 |
| a fillet or chamfer that does not fit on its edges | 9 |
| a face or an edge without a name that is known | 5 |
| a sketch with a curve that its outline does not name once | 4 |
| a move or scaling about something that is no point, a row that does not read | 2 and 2 |

**Since then 627 of the 823**, each design checked alone: picked corners and axes, circles through points, rows and stored solids of newer releases, and rounds that run on until they cut.

## Parts the program had never seen

The rules were found while mending those 823, so their count does not say how well a part of somebody else opens. Corpus asked **822 other public designs, none of which had been opened in the program
before**, once each, at [c085eb1](https://github.com/MLYengineering/catre/commit/c085eb1), and wrote down beforehand that perhaps half would be right.

| | The 823 worked on | The 822 never seen |
|---|---:|---:|
| **right** | 608, 73.9 % | **576, 70.1 %** |
| with every feature, and as an imported solid | 366 and 242 | 341 and 235 |
| every feature, but not the same | 4 | 4 |
| no verdict | 9 | 6 |
| in part | 89 | 88 |
| the modeller reports an error | 16 | 15 |
| no feature is read | 83 | 89 |
| refused or failed, and no answer in 90 seconds | 3 and 11 | 5 and 39 |
| right, of those that hold a solid at all | 78.4 % | 74.1 % |

* **One producer stands for a quarter of each list.** With every producer of the same weight it is 59 % of the unseen ones and 62 % of the others.
* The rules of the format were counted over all public parts, these among them. Only how the program does on them was new.
* All of them are public. Parts that companies keep to themselves can be different.
* 411 of the 822 are open now and become work like the others. **The other 411 stay closed**, 274 of them are right, and nobody is told a number or a cause of one of them. So the question can be asked again.

**What came with the count at 81b4ae6:** a UserPattern takes the points it names itself, so a sketch may hold more of them. A Hole without a section drills as `Rev`
says, and one with a RefPlane starts where its section does. Those were 7 and 8 designs, by the rules Corpus counted, and the stored solid is still asked.

**What came after the count at fcd3bad:** the cause of three of the nine wrong ones, of 16 parts that only a thread stopped, and the
constraints of sketches, [#148](https://github.com/MLYengineering/catre/pull/148) and [#150](https://github.com/MLYengineering/catre/pull/150).

**The nine that are not the same,** by the step at which they part from the solids CATIA keeps behind each feature:

| Built, stored, mm³ | Cause | Where it stands |
|---|---|---|
| 4,896.9 / 4,851.4 and 17,310.7 / 17,143.4 | a body of a Hole and its copies is taken away, and only the first was | **done** in #148 |
| 94,464.2 / 94,214.1 | four circles cut up to next. A rib stands in front of two of them, and CATIA turns the whole profile | **done**: where one outline of a sketch turns, all of them do. In #150 each was still decided alone |
| 7,049.6 / 7,050.5 | an imported solid beside the same shape drawn again | **done**: the import is built from its own faces, so the other body is held against what is shown |
| 62,601.8 / 62,647.7 | a CircPattern of a threaded Hole | **done**: it repeats the piece the Hole took, and not its whole tool |
| 15,229.8 / 15,244.7 | a Rib along CATIA's spline | **done**: it was built right and measured wrong |
| 7,417.50 / 7,417.58 | a corner where three chamfers meet | **done**: they run on into a point |
| 26,270.09 / 26,270.16 and 10,335.3 / 10,335.1 | a CircPattern, a second chamfer | **done**: the first was right and had a slit in a wall, the second lies on another face |

## What goes back into a CATPart

A part that opens with every feature can be changed and written again. Of the **366 public designs of the 823 that open so and right**, Corpus wrote each into a new CATPart,
read that and built it once more.

| 2 January 2027 | Morning | Shared faces | Shafts and bodies | Pieces of edges | Features on an imported solid |
|---|---:|---:|---:|---:|---:|
| **its own tree, and the same solid** | 249, 68 % | 258, 70 % | 298, 81 % | 307, 84 % | **321, 88 %** |

In the last count each of the 366 was asked alone, and none that was right before is wrong now. **What stands first against the other 45:** an edge that its two faces do not tell from
another (5), another volume after the rebuild (5), a face that is no side of an outline (3), a pattern of a pattern (3), a move of the whole solid (3), then two or one each. Two of them,
where CATIA works on a feature before the last one, are written since then and not counted yet.

**Nearly all of these files hold a feature tree that CATIA has to build with Update, and no CATIA has opened one.** Some of them name the two faces of an edge in an order that is a
convention of this program, because public parts show no rule. [What is written and what is not](CAD-GAPS.md#writing-what-was-read).

## What stops the others

Messages of the program at 1448ef2, by designs out of the 823. *Alone* counts the designs in which a message is the only one: what
one form can complete by itself. *Done* says that the program reads the form now and a test holds it. What that brings is known after
the next count.

**At fcd3bad**, alone in at least four designs, by [Corpus](https://github.com/MLYengineering/catre/issues/18):

| Message | Designs | Alone | Where it stands |
|---|---:|---:|---|
| no solid and no feature, only wireframe or surfaces | 17 | 17 | nothing to open as a solid |
| the face is only so many mm long | 16 | 16 | **done** in #150. A thread states up to 3 mm more than its wall is long. In all 16 the solid is the stored one |
| no solid and no feature, empty | 15 | 15 | nothing to open |
| edges of the stored solid do not close | 16 | 12 | **done** for six: gaps of up to 0.0055 mm that the part does not state are sewn at a second try, and volume and area are checked as before. Five with spline edges under 1 mm close at no width, one needs 0.1 mm |
| no answer: time or crash, on a busy machine | 10 | 10 | open |
| the radius does not fit on these edges | 9 | 8 | open, the modeller. In 14 designs no order of the edges gave the stored volume. The message stays |
| no record shows to which side. The stored solid decides | 25 | 7 | in part, by rules of H-199 |
| no solid and no feature, only sketches | 7 | 7 | nothing to open |
| the place of what it refers to is not known: face of another feature | 14 | 6 | open |
| Pad: the sketch holds curves that are not read | 12 | 6 | open |
| its points are not those of the sketch | 7 | 5 | open |
| its surface is a GSMBiDim | 6 | 5 | open |
| a face or edge it works on has no name that is known here | 16 | 4 | open |
| StrFunRibSweep | 8 | 4 | open |
| a domain names a curve that its sketch does not hold once | 5 | 4 | open |

**Before**, for comparison:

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
