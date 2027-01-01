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
| a face that no outline or limit made | 48 | open: names of faces on shafts, holes and fillets |
| a limit that depends on other geometry | 38 | in work: planes and flat faces |
| a name of neither an edge nor a face | 38 | **done**, [#134](https://github.com/MLYengineering/catre/pull/134) |
| its axis is no axis of the sketch | 25 | **done** for full turns about a centre line |
| it mirrors single features, it repeats several features | 23 | in work |
| Shaft, MultiPad, Rib, Thread and others in forms not read | 17 to 24 each | in work |
| it has two directions | not counted alone | open: no record shows where the second one goes |
| a partial turn | not counted alone | open: no record shows to which side it turns |

*Done* says that the program reads the form now and a test holds it. What that brings is known after the next count.

## How it is counted

`catre.studio.read` opens each part. Its notes are the messages above. *In part* is a part with notes, *completely* one without. Whoever holds
parts they may read can count their own:

```python
from catre import studio
plan, notes = studio.read(open('PART.CATPart', 'rb').read())
```

Whether a part that opens completely also has the right shape is a question of its own. The program compares the volume of its
features with the solid stored in the file and says where they differ. A count of that is the next thing to ask for.

Nothing on this page was measured in CATIA.
