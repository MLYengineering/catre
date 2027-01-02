# Third native session: the draft

**A draft for us, not a request to anybody. No part of it was opened in CATIA.
The owner decides whether and when it goes to a tester.**
[Question](../hypotheses/H-225.md) · [Parts and targets](../tools/session225.py)

```sh
python3 -m tools.session225 build FOLDER     # writes the 33 parts and checks them offline
python3 -m tools.session225 expect           # the targets, in the order of the session
```

The first two sessions showed that CATIA takes an edited number, a pending
mark and a tree without a solid that CATIA itself had built before. This one
asks for what catre CAD writes: whole trees that never had a solid, bodies
and files of ours, and formulas.

## Order, and when to stop

One new thing at a time. Each part is opened alone and closed before the next.

| | Part | New in it | If it fails |
|---|---|---|---|
| 1 | A0 | nothing, plain L1, taken before | stop, the setting is another one |
| 2 | A1, A2 | the stored body, planes, then a bore | A1: go on with step 4. A2 alone: leave out R2 and I2, whose round walls are written the same way |
| 3 | R1, R2 | the whole file. Solid in native order, then in ours | if R1 holds and R2 not, it is the order of records |
| 3a | I1, I2 | one solid without a feature, planes, then cylinders and tori. Measure and save only | as R1 and R2. I2 alone: the round surfaces |
| 4 | B1, B2, B3 | a tree never built, in three forms of one file | if all three fail, skip steps 5 to 7 |
| 5 | R4, R3 | the ring as a tree alone, switched off, then waiting | |
| 6 | C4, C2, C3, C1, C5, C6 | one kind of feature each | each stands alone |
| 6a | H1, H2 | a counterdrilled and a tapered Hole. Three such Holes were seen in all public parts | each stands alone |
| 6b | D4, D1, D3, D7, D5, D2, D6 | what catre CAD learned since: a limit, a thin wall, patterns, a plane, constraints, a feature that is off | each stands alone |
| 6c | P1, P2 | one pattern with `DesignIntent` 0 and 1. [The rule](../formats/h196.md) comes from five public designs | read both together |
| 6d | M1 | 41 features, blocks and bores in a row | the numbers that take five bytes |
| 7 | F1, F3, F2 | a formula, settled. Its units. Left open | F2 means nothing if F1 fails |

## For each part

1. Open. **Measure volume and centroid before any Update.** A, I and
   R1, R2 hold a solid, the rest holds none.
2. Update. Write down each message. Read `__UpdateError` later from the save.
   B3 and R4: switch the feature on first.
3. Measure. Then the edit of the list, Update, measure.
4. Save under a new name, also where CATIA warns. Close, open, measure.
5. At the end restart CATIA and measure each save once more.

## Numbers that tell two failures apart

| Part | Right | Another number, and what it says |
|---|---:|---|
| P1 after Update | 35,434.5 | 35,293.1: with 0 the whole tool is repeated |
| P2 after Update | 35,293.1 | 35,434.5: with 1 only the piece is repeated |
| H2 after Update | 46,782.0 | 45,748.9: the angle was read as that between wall and axis |
| F1 after Width 60 to 66 | 79,200 | 72,000: the edit did not reach the Pad |
| F2 after Update | 79,200 | 72,000: the Pad was built and the formula was not run |
| F3 after Width 60 to 66 | 86,400 | 79,207: a bare number is read in mm and not in metres |
| R1, R2 height 30 to 35 | 28,148.67 | 43,982.30: a full disc, the inner outline is lost |
| B1, B2, B3 | 116,380.9 | 120,000: the Pocket was not built |

All in mm³. Centroids are in `expect`. A mirrored cut has the right volume and
another centroid, so both count.

## Held against parts CATIA wrote

The first 19 parts, without I and D. `schema173 conform`, learned from 156
public designs of R21 by 17 producers.
Nothing was found in the four rings. In all others, 3 to 9 rows each, and
nearly all say one thing: a set or order of fields that was not among those
learned. Plain L1 has 3 of them, and CATIA took it. Two more were looked up in
all public parts of R21 up to 400 kB and occur there: the head `14` of a
RelationSet, in the form of F1 to F3, in 32 designs, and a name on a
CircPattern or a Remove, in 14 and 10. So nothing here speaks against a part,
and nothing says that CATIA takes it.

P1, P2 and M1 were held against 581 public designs of R21. Only the set or
order of fields is new, as in L1. `profile98` names the same 32 places as for
H1, a part with a Hole.

D3 leaves one rule of `recipes194`: its second pattern names a feature that
stands further back. 15 public designs of 9 producers do that too ([H-196](../formats/h196.md)).

## Not in it yet

* The [macro](MACRO-3.md) is written. It ran against the stand-in only, never in CATIA.
* K7. Its catalogue lacks two places, which may be what E29 warned about.
* A plate kept as the older result of its first Pad. `studio.write` settles
  its parts itself now, so this form has to be made before that step.
