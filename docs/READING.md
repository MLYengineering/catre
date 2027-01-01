# How many real CATParts open

[catre CAD](CAD.md) opens CATParts that CATIA saved. This page holds the count, what stops the others, and what is done about it.
It is updated with every new measurement.

## The count

823 public designs, R17 to R34, the last save of each, up to 300 kB of specification. Measured by the Corpus study, which holds
these parts locally. No file and no name of one is in this repository. Each line is the same 823.

| State of the program | Refused | Opened in part | **Opened completely** | Opened, no feature in it |
|---|---:|---:|---:|---:|
| 1 January, noon, [c9f0102](https://github.com/MLYengineering/catre/commit/c9f0102) | 715 | 26 | **5** | 77 |
| readers that know gaps and R19 to R34, [#130](https://github.com/MLYengineering/catre/pull/130) | 82 | 256 | **111** | 374 |
| features of one name told apart, [#131](https://github.com/MLYengineering/catre/pull/131) | 52 | 275 | **122** | 374 |
| fillets and chamfers on whole faces, [#133](https://github.com/MLYengineering/catre/pull/133) | 52 | 266 | **131** | 374 |
| the same with the row reader of [#135](https://github.com/MLYengineering/catre/pull/135) | 40 | 271 | **131** | 381 |

*Completely* means every feature in the tree of the part became a feature here, with at least one. It is not a comparison of
geometry. *No feature in it* are mostly imported solids, which hold no history: 271 designs. They open by the solid stored in the file, where its faces can be built.

So of the 397 designs at [#133](https://github.com/MLYengineering/catre/pull/133) that read and hold features, 131 open completely, one in three.

## What stops the others

Messages of the program, by designs out of the 823. A design can have several, so one line alone rarely completes one.

| Message | Designs | Where it stands |
|---|---:|---|
| it rounds more than single edges | 72 | **done**, [#133](https://github.com/MLYengineering/catre/pull/133) |
| it ends up through next. Here it cuts through everything | 56 | **done**, [#134](https://github.com/MLYengineering/catre/pull/134) |
| it stands on no plane of the origin | 55 | **done**, mirrors at any plane, rings about a round wall |
| the sketch holds curves that are not read | 46 | **done** for splines, elements taken from the solid and copies. An ellipse is open |
| a face that no outline or limit made | 48 | **done** for walls and heads of holes, and for faces a fillet or chamfer made. Faces of a pattern are open. The message now names the kind of feature |
| a limit that depends on other geometry | 38 | **done** for planes and flat faces. Another surface is open |
| a name of neither an edge nor a face | 38 | **done**, [#134](https://github.com/MLYengineering/catre/pull/134) |
| its axis is no axis of the sketch | 25 | **done** for full turns about a centre line |
| it mirrors single features, it repeats several features | 23 | **done**, except lists with a fillet or chamfer |
| Shaft, MultiPad, Rib, Thread and others in forms not read | 17 to 24 each | **done** for MultiPad, Rib, Slot, Draft, Thickness, UserPattern, Split at a plane, every head of a hole but the tapered one, every chamfer. Open: Thread in the other sense, thin walls |
| it has two directions | not counted alone | **done**, the stored solid decides |
| a partial turn | not counted alone | **done**, the stored solid decides |

*Done* says that the program reads the form now and a test holds it. What that brings is known after the next count.

**Where no record shows a side.** The second direction of a pattern, a partial turn, the side of a Split, a Draft, an unequal
chamfer: the field is read, but no evidence says which value means which side. The program then builds every reading, at most 64,
and takes the one that gives the solid stored in the file. CATIA's own geometry decides, and nothing is guessed. Without a stored
solid, or where no reading gives it, the note stays.

## How it is counted

```sh
node tools/cad/open.mjs PART [PART ...]
```

opens parts the way the program does. For each it prints one line: `completely`, `in part`, `no feature`, `refused`, what was not
read, and **`same`**: whether the features give the solid CATIA stored, by volume, area, middle and moments about six axes. A file is
named by its place in the list only. This is the count to use from now on. *Completely* with `same: false` is either a part that
waits for an Update, or a feature that is read wrongly.

On the 142 parts of this project (shipped examples and parts made for the native sessions, of which several wait for an Update on
purpose) 136 open completely, 94 of them with the stored solid. The change to this reader moved none of the 142.

The figures above were counted with the reader alone. `catre.studio.read` opens each part. Its notes are the messages above. *In part* is a part with notes, *completely* one without. Whoever holds
parts they may read can count their own:

```python
from catre import studio
plan, notes = studio.read(open('PART.CATPart', 'rb').read())
```

Nothing on this page was measured in CATIA.
