# What the repository knows and catre CAD does not use yet

On 1 January 2027 every note (H-035 to H-240), the 64 rules of [FOR-CAD.md](FOR-CAD.md), [what native parts show](PATTERNS.md) and the open
pull requests were held against the code of [catre CAD](CAD.md). About 135 of the 170 older notes are used, superseded or say nothing
for such a program, judged mostly by their summaries. This page lists the rest. Update it when a gap closes or a finding comes in.

## Closed by this comparison

| Finding | Before | Now |
|---|---|---|
| plates CATIA opened, edited and saved: counterbored hole (K15), metric hole M8, M10, M12 (K16), rectangular pocket with one to six round ones (K9, K11, K12), [second session](NATIVE-RUN-2.md) | written as a tree without a solid | complete, with solid and display. 31 of the 32 originals of that session, 22 before. The one left is K7, whose Update failed in CATIA |
| slotted, polygonal and notched plates, [#87](https://github.com/MLYengineering/catre/pull/87) | not in main | complete |
| change a number in a foreign file and keep all other bytes, H-149, H-156, H-171 | no way in | **Change the file itself**, also for files whose tree does not read |
| limits to the last face, to the next one, to a plane or face, H-194 (165 and 100 public designs) | a fixed length, which does not follow the part | written as such limits |
| features that are switched off, H-193 | left out without a word | written switched off, or named |
| free and dimensioned holes, H-223 | a free hole came back with two dimensions, and nothing said so | each stays as it is, or the program says what it added |
| constraints of sketches, [H-191](../formats/h191.md), [H-197](../formats/h197.md) | none. An opened sketch was a bare drawing | dimensions and ties come along and drive the sketch. 650 in the 142 parts at hand, and four stay out: their number was changed and their drawing was not |
| writing them, the rows of [H-191](../formats/h191.md) | five kinds, copied from a generated part | 15 kinds, built row by row, with help lines. A sketch is as free or as fixed in the file as it was drawn. Equality is not written, R21 has no such row |
| a further body made of cuts alone, two public designs | only the first cut was taken away, not its copies | all of them |
| a cut up to next in front of which something stands that does not close its outline, [H-199](../formats/h199.md), 4 public designs | that piece was cut | the cut goes the other way, where the stored solid bears it out |
| a limit at a distance from a plane or face | refused | read. What it was measured from is then a fixed place |
| a plane behind the sketch with a second length, two designs | the space between the two ends | the whole feature turns. The other reading is tried too |
| a thread whose stored depth is longer than its wall, 16 public designs | the feature failed | drawn as far as the wall, its number stays |
| a pattern of several features, of one further back, or of the whole solid, [H-196](../formats/h196.md) | separate copies, or refused | patterns with `Item`, or with neither field, as in 205 and 36 public designs |
| thin walls of pads and pockets, rules `pad-thin`, `pad-thin-out` | refused | written along one outline between two lengths. The first thickness lies inside, in 7 public designs. The second rests on one, and thin pockets on two of R21 |
| writing parameters and formulas, H-246 | numbers alone | parameters, and a formula at each dimension it drives: limits, holes, rounds, patterns, angles, planes and the dimensions of sketches. Never built by CATIA |
| counterdrilled and tapered holes | macro only | read and written. Their fields are those of the second session ([H-173](../formats/h173.md)), the numbers of their two types come from one hole of R19 and a design before R18 |
| an imported solid, or any finished shape, written as one solid, [H-247](../formats/h247.md) | STEP only | a CATPart with one solid and no feature, with its display. Planes, cylinders, cones and tori, and since [H-249](../formats/h249.md) balls, free surfaces and edges where two round walls meet. 140 of 140 stored solids of public parts at hand went in and came back. Never opened in CATIA |
| features behind an imported solid, [H-256](../formats/h256.md), 16 public designs stopped only at this | one solid without the features, or STEP | the solid as one row with what it stores, and the features behind it. 14 of the 16 go in and come back the same. The corners of the other two stand too far apart in their files. Never opened in CATIA |
| a feature tree of more than some 25 features | refused, because a new number no longer fitted its two bytes | written, up to 200 operations. Large parts grow in blocks, which gives the same bytes as one by one |
| a union that loses one of its pieces, one public design | the wrong solid, and nothing said so | each union and cut is held against what went in, and taken another way where it does not fit. Without a way it is an error |
| holes on a hollow wall, and holes that meet nothing, by two stored solids | what stands before the start was left, 25.742 mm³ in one part, and a head deeper than the part was refused | taken away within the hole or its head, and such a hole leaves the part as it is |
| what a pattern repeats, `DesignIntent`, [H-196](../formats/h196.md), 267 and 43 public designs | the whole tool at every place | the piece the cut took, as most parts have it, or the whole tool with *Keep specifications*. Read, built and written |
| chamfers between faces that do not stand square, and where three meet, rules `chamfer-side` and `chamfer-corner` | the same on both faces, and a small flat face in the corner | the length on its face and the angle at its end, also at 45 degrees, and a point. 10,335.07 and 946 mm³ as stored and by hand |
| a turned body and a round pad that share a wall, one public design | a slit in the wall, or no union at all | both close along one line, and both unions are right |
| fillets and chamfers on many edges, 21 public designs say that they do not fit | all edges at once or an error | groups of edges that do not touch go one by one, which is the same solid, and a rim all the way round as a ring. A round may also end at a step narrower than its radius. Where an outer and a hollow round meet, the hollow one runs on around the other as a piece of a torus, as CATIA has it, and two hollow ones run on until they cut (rules `fillet-mixed`, `fillet-run-on`). A chamfer ends at the wall beside it, carried on (`chamfer-end`). What the modeller gives is held against the lengths of the edges. Eleven of the eighteen steps that Corpus sent give the stored volume |
| a feature that stands behind the first place of its pattern, two public designs | refused | read and built, *Place of the object* in the dialog. Into a file the copies go one by one |
| unions that came out as a broken solid, and a pad up to a round wall as wide as its profile | an error | the modeller works on copies, and faces are put together only where the solid stays the same |
| tritangent fillets, and planes that follow a round face, an edge, two lines or two planes | missing | in the program. Into a file the fillet goes as one of two edges with the radius it comes to, as CATIA stores design 342. Such a plane goes as the fixed place of its sketch |
| outlines of arcs alone, openings in what is turned or carried along a path, and outlines with openings beside a further body | refused | written. The rows are those of a Pad with openings, and nothing in them is new to public parts |
| a pad or pocket up to the next face, where that face is not flat | written as another tree | written with its limit |
| a part with an empty PartBody, or with one that starts with a body | refused | written. The first body is taken with an Assemble, as in 5 of 5 public parts of this kind. 20 public designs have an empty PartBody |
| an intersection of bodies, and a body inside a further body | refused | written. An intersection has the older form all 59 public ones have. A boolean in a further body has the rows of any other, its owner is that body, 25 public designs |
| the preview picture, [H-099](../formats/h099.md). 197 of 197 public parts have one | none | the part from the corner, 130 by 110, in every file it writes. K5.13 has one too, and CATIA took it |
| a feature of a foreign file that is not wanted | no way in | switched off in the file, in the two bytes CATIA changes itself. A4 and A5 of the second session were made so |
| formulas of an opened part, some 350 public designs | their values, without a word | parameters and formulas of the program. Each is taken only if it gives the number the part stores |

## Writing what was read

`tools/cad/back.mjs` opens a part as the page does, writes its tree into a CATPart, reads that and compares the solids. Of 19 steps of public designs at hand 16
build, and 14 go back as they are. Against the other two stand a face of a body that was taken away and a round that does not fit. Faces that several features share
have all their names, as Corpus counted them in 132 edges of R21. Edges of a Shaft have the earlier side on the left, as 206 of 225 do (Codex). For an edge between two
features no rule was found in 132 picks ([#126](https://github.com/MLYengineering/catre/pull/126), H-250): the older feature is written on the left, and the program says so. The same goes for edges at
holes and grooves. A face of a hole is named by the line of its section that makes it, which is how public parts are read.
One piece of an edge that
is divided is written with the faces at its ends, as 35 edges of R21 hold them (Codex). Beside a round or
a chamfer the other face keeps the side it had in the pick before, in 128 of 128 edges of R21 (Codex).
**Of 366 public designs that open right 298 go back as the tree they had, 81 %**, with the bodies that Corpus writes (2 January 2027, before the edges of holes and grooves and the
pieces of edges). First against the others: an imported solid among features (16, written since [H-256](../formats/h256.md)), a piece of an edge (6), a face without a name (5). No file of this kind was opened in CATIA.

## Open, by what it would bring

| Finding | What the program does today | What it needs |
|---|---|---|
| **A whole tree without a solid**, [H-229](../formats/h229.md), A8 in [H-132](../formats/h132.md) | every feature is on and never built. In A8, which CATIA built, both were off and their sketches solved | a native test of both forms, also of `consistent(raw, stock=True)`. Nothing offline can decide it |
| several features in one list, `ListSpec`, rules `pattern-several`, `mirror-copy` | read. A pattern of several features is written as one pattern for each, a mirror of features as copies | a copy of each row, which names its original. In R21 7 designs of 3 producers hold such a pattern and 37 such a mirror. Only where a pad and a pocket overlap does the solid need it |
| features added to or taken out of a foreign file, H-172, H-183 | switched off and on in the file, so that they do nothing. A new part from what was read | `graft172.transplant` and `remove183.remove` behind the same dialog. R21 only, and CATIA has not seen either |
| checks, rules and programs of an opened part (`Check`, `Program`, `RelationExpPg`), and formulas with text, points or mass | counted and left out | a reader, and something here that could hold them |
| a thin wall along a turn or a path, along an open line, or up to a face | read, refused by the writer | which side is meant there |
| finished solids in several pieces, without a feature | STEP only. Behind them, or beside other bodies, they are written ([H-256](../formats/h256.md)) | the way of `solid256.joined` in `import247` |
| imported solids whose corners are stated more than 0.001 mm apart, mostly of R19 | read, not written | edges and faces that are moved until they meet, or a wider tolerance in the stream |
| the work object before later features, rule `work-object` | read, not written | `CurrentFeature` |
| drafts, fillets with two radii | macro only | a part that decides. A Draft rests on two designs of R21, and for its direction one design speaks for and one against. The rule says not to write it |
| `VPGlobal` in each row that is drawn, H-098, H-101 | none in a tree without a solid | the word of K5.13. Hide and show depend on it |
| use counts of two catalogues, which CATIA's checker calls too high, [STATE.md](../STATE.md) | as the generators count | the true rule is not known |
| a hole through the floor of a pocket, complete, [H-168](../formats/h168.md), and plates that do not stand about the origin | a tree without a solid | `Design.floor_hole`, `step_frame` |

**Not to be written, by the same rules:** part of a turn with `StartAngle`, a Split, a row along an edge of a Pocket, a MultiPad, a UserPattern, a
move, a body that starts with a cut. The rules also say so of a Pocket that takes away what lies outside (`Outer`). The program writes that
one, because eight R21 designs hold the field in one form. It is as untested as every tree without a solid.

**A sketch on the face of a Pad** is the one layout that failed in CATIA (K7). Its likely cause, a missing catalogue, is mended
([H-151](../formats/h151.md)), and no CATIA has seen the mended form.

## On open branches

Nothing there opens clearly more parts, main has caught up. For later: boxes and records of stored solids
([#126](https://github.com/MLYengineering/catre/pull/126)) for a general writer of solids, and the checks of #98, #123 and #84 for edits that change the width of a number.
