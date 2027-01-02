# catre CAD

[**Open the program**](https://mlyengineering.github.io/catre/cad/) · [Evidence](../formats/h201.md) · [Writer](../catre/studio.py) · [Other people's code in it](cad/vendor/README.md)

How many real CATParts open, and what stops the others: [READING.md](READING.md).

Guides: [create a CATPart without CATIA](https://mlyengineering.github.io/catre/create-catpart-without-catia.html) · [from FreeCAD](https://mlyengineering.github.io/catre/freecad-to-catpart.html) · [from STEP](https://mlyengineering.github.io/catre/step-to-catpart.html) · [a CATScript example](https://mlyengineering.github.io/catre/catscript-sketch-pad-hole.html)

catre CAD is a parametric CAD program that runs in a browser tab. Sketch an
outline, give it constraints, build features, and save the part as a native CATIA
V5R21 CATPart, as STEP or as STL. Nothing is installed and nothing is uploaded: the
modeller and the CATPart writer of this repository both run in the page.

**No CATIA has opened a part from the general route below.** Keep these files out
of production and PLM. Follow the [precautions](CATIA-TESTING.md#before-opening-a-file).

## First part

1. Choose **Sketch**, then the xy plane.
2. Choose **Centered**, click the origin and a corner. Choose **Constraint**, click
   a side, click beside it and type its length.
3. **Exit sketch**, then **Pad**.
4. Click the top face, choose **Sketch**, set points, exit, and choose **Hole**.
5. **Save CATPart**.

Right button turns the view, middle button moves it, the wheel zooms. Holding the
middle and then another button turns as in CATIA. The File menu holds examples.

## What it does

| | |
|---|---|
| Sketcher | profile with smooth arcs, rectangle, centered rectangle, elongated hole, hexagon, circle, three point arc, spline, line, axis, point, corner, quick trim, projected edges |
| Constraints | coincidence, horizontal, vertical, parallel, perpendicular, tangency, equal, concentricity, midpoint, symmetry about a line (points or lines) or a point, equal distance from a point, fix, length, distance, distance to the edge of a circle, radius, diameter, angle. The sketch shows how much can still move and which constraint is one too many |
| From sketches | pad, pocket, shaft, groove, rib, slot, stiffener, solid combine, multi-sections solid and its removal. Limits by dimension, up to last, up to next, up to a plane, also a slanted one. Holes by depth, up to last or up to next |
| Holes | simple, tapered, counterbored, countersunk, counterdrilled, flat or V-bottom, thread data, several positions in one sketch |
| Dress-up | edge fillet with one radius or two, tritangent fillet between flat faces, chamfer, draft angle, shell, thickness, thread on any cylindrical face |
| Transformation | mirror, rectangular, circular and user pattern, translation, rotation, symmetry, scaling |
| Bodies | further bodies, side by side or combined by add, remove and intersect, split at a plane. A right click on a body in the tree goes on working in it |
| Reference | planes at an offset or an angle, between two planes, tangent to a round face, normal to an edge, through two lines or a circle, through three corners, parallel through a corner, origin planes and axes |
| Design | parameters and formulas in every value, feature tree with edit, rename, deactivate, reorder and work object, undo, mass and inertia, measuring, sections |
| Opens | its own designs, CATPart (pads, pockets, holes and the features it writes, otherwise [its stored solid](../formats/h206.md)), FreeCAD, SolidCraft, STEP |
| Saves | its own designs, CATPart, CATIA macro, FreeCAD, SolidCraft, STEP, STL, picture, [drawing](#drawings) as PDF, DXF and SVG |

## Two routes to a CATPart

The program first turns the design into a **plan**: pads, pockets, holes, shafts and
grooves with outlines of lines and arcs on any plane, the fillets, chamfers, mirrors, rings and
threads on them, and [further bodies](../formats/h224.md#bodies) that are added, taken away or stand beside the part. It builds the
plan again and compares the solids in both directions, body by body. Only equal solids go on.

| Route | When | What the file holds | What CATIA has confirmed |
|---|---|---|---|
| complete | a centered rectangular plate with at most one centered pocket and plain holes, all cut from xy. Also one with a counterbored or metric blind hole, with a centered rectangular pocket and one to six round ones, with rounded corners, with five to eight sides, or with straight slots ([plates](../catre/plates.py)) | features, solid and display that agree | plates with a round pocket, with one or two holes, with a round pocket and one hole, with one counterbored or metric blind hole, or with a rectangular pocket and round ones were opened, edited and saved on [one installation](NATIVE-RUN-2.md). Other combinations, rounded corners, more sides and slots were not |
| specification | any other plan, also with [shafts, fillets, chamfers, shells, mirrors, rings and threads](../formats/h212.md), [ribs, slots, splines and ellipses](../formats/h224.md#curves-and-sides-in-the-writer), [rows](../formats/h224.md#patterns) and [several bodies](../formats/h224.md#bodies) | the whole feature tree, every feature marked as not built. It stores and shows no solid, and no stream names anything else ([H-229](../formats/h229.md)). CATIA has to choose Update | nothing yet |
| specification with what was imported | the same, where a solid from a STEP file or an imported part stands first in a body ([H-256](../formats/h256.md)). Features may stand on its faces and round its edges. One that is added or taken away later gets a body of its own | the imported solid as CATIA keeps it, stored and shown, and the features behind it, which wait for an Update | nothing yet |
| one solid | **File, Save CATPart as one solid**, and where features cannot be written. One closed piece of planes, cylinders, cones, rings, balls and free surfaces with edges of any shape ([neutral.js](cad/js/neutral.js), [tools.import247](../tools/import247.py)) | the finished solid and its display, no feature, as CATIA keeps an imported part ([H-247](../formats/h247.md)). It is read back and compared before it is offered | nothing yet |

Two native results stand behind the second route, neither of them on such a part. CATIA built a part [without a stored
solid](NATIVE-RUN-2.md#ablation-which-stream-catia-trusts) when its features were
switched on, and a plain Update took a marked pending edit. Whether it builds a whole tree that was never built is open.

If a feature has no counterpart, such as a chamfer with two sizes, the plan is read
from the solid instead: layers along an axis, each with its outlines. A slanted or
rounded top cannot be expressed that way. The program then says so and offers STEP. The same
simpler tree of pads, pockets and holes can be chosen for any part that allows it.

Either file carries a small picture of the part for the file dialog, as all 197 public parts of R21 do ([H-099](../formats/h099.md)).
K5.13, which CATIA confirmed, has one too. CATIA draws its own at the next save.

## Sketches of an opened part

An opened sketch keeps its constraints and dimensions, as [tools.sketch197](../tools/sketch197.py) reads them. Each element is found again by its
place, construction geometry included, and a constraint is taken only if the drawing fulfils it. So a sketch that is fully constrained in
CATIA is so here. The dialog says how many came along and how many did not. Ellipses and splines come without theirs. The same kinds go back into a CATPart by
[tools.held224](../tools/held224.py), with the help lines they need, and what only repeats others stays out. An independent count gives each written sketch the same
freedom as the drawing. Equal lengths and radii are not written, and a complete plate keeps the constraints of its generator. The dialog after saving
says where the file holds fewer. No CATIA has solved a sketch made this way.

[Free Hole positions on complete plates](../formats/h255.md) follow the plan's `free` flag for a plain blind Hole,
a blind Hole followed by a through Hole when both are free, and a single through Hole on plain stock or after a round Pocket.
[Numbered groups](../formats/h257.md) on centred XY plates now keep that choice per Hole. For a blind/through pair you can move a free centre and resize its held neighbour without changing which centre has distances. Check `dimensioned` and `not_dimensioned` in the write report.

## Parameters and formulas

A dimension that was typed as a formula, such as `Width/2 + 3`, drives its dimension in the CATPart too. [tools.params224](../tools/params224.py) writes the
parameters and one relation for each formula, in the form of 12,005 public ones. CATIA computes in metres, so every number beside a length gets
its unit. Where the kinds do not fit, as in a length times a length, the text makes plain numbers first and gives what the program gives. Each
formula is worked out again by a reader made from public parts ([tools.formulas246](../tools/formulas246.py)), and one that gives another number is left out
and named. `round`, `floor` and `ceil` stay numbers. A complete plate holds the numbers alone. Its dialog offers the tree with formulas as a second file. No
CATIA has built a part with formulas made this way.

An opened part brings its parameters and formulas along. What CATIA adds in metres gets its factor, and a dimension that other dimensions
follow becomes a parameter here, because a formula of this program can name nothing else. A formula counts only if it gives the number
the part stores. The dialog says how many came along. Rules and programs do not.

## Change the file itself and keep the rest

An opened CATPart can keep everything it holds. **File, Change the opened CATPart itself** lists its lengths and angles by
their names in CATIA and writes the same file with other numbers, by [catre.universal](UNIVERSAL.md). Features this program does not
read stay untouched. Plates of this project get a new solid and display at once: CATIA confirmed 31 of 32 such edits. In any other part the number is
set and marked, and CATIA builds the shape at Update. One edit of that kind was taken by CATIA, on one installation. Of 995 in 372 public parts all were checked
offline ([H-156](../formats/h156.md)).

Features can be switched off and on there too, as with Deactivate in CATIA ([tools.active224](../tools/active224.py)). The two bytes it changes are
those of the parts A4 and A5, which CATIA read as inactive and built again when they were switched on
([second session](NATIVE-RUN-2.md)). Here the feature is marked for an Update besides, and that has not been seen by CATIA.

## Every other feature, by a macro

**File, Save CATIA macro** writes the design as a CATScript. CATIA runs it and builds the
tree itself: sketches with their constraints, shafts, grooves, ribs, sections, all five kinds
of hole, threads, fillets, chamfers, drafts, shells, mirrors and patterns. At the end the
macro compares the volume with the program. Edges and faces are found by their place.

Many of its calls ran in CATIA V5R21 in the [harvest macro](HARVEST.md). The macro as a
whole has not run there. The tests check its structure and that every member it calls exists in
the automation interfaces as listed by pycatia 0.11.1. Patterns of a whole body and of holes
with several positions, fillets with two radii and limits that are not flat are refused.

## Drawings

**File, Drawing** makes a sheet of the part ([drawing.js](cad/js/drawing.js)): front, top and side in first or third angle, a picture from the corner, hidden
edges, centre lines, a section at any place, a frame and a title block. Sheet and scale follow the size of the part or are chosen. The dimensions come from the
faces: overall sizes, steps and the places of holes from one edge, diameters, radii and threads, each once. A turned part has its diameters side by side and
its holes on their circle. What finds no room is counted below the preview. It saves PDF, SVG and DXF (R12, lengths on the paper). Two other readers, ezdxf and MuPDF,
open the files without a complaint. CATIA imports DXF as a drawing, and no such file was tried there. **Add dimension** takes two places or a circle, and where the number stands decides
whether it runs level, upright or along both. A click on a number adds a tolerance such as ±0.1 or H7, or takes the dimension away. All of it is kept with the
design. A dimension whose place is gone after a change is left out and counted. Surface marks, welds and tolerances of form are missing.

## FreeCAD

A Part Design body is read with its sketches, constraints and features, and each feature is
compared with the shape FreeCAD stored for it. Where one is unknown or comes out
differently, the stored shape is taken over as a solid and the later features stay editable.
The program lists what happened. Writing gives a body in the same way.

Checked with FreeCAD 26.3: four files made there by a script open with the volume FreeCAD reports.
Eight designs written here were opened there and recomputed from scratch. Seven came to the
same volume. The eighth has a chamfer with two lengths, where FreeCAD chooses the side.
Sketches arrive at their place but do not follow a face. Threads and formulas are not written.

## SolidCraft

Designs of [SolidCraft](https://github.com/tangency-labs/solidcraft) (`.sc`, `.solidcraft`) are
read with their parameters, sketches and features: extrude, revolve, box, cylinder, hole, fillet, chamfer,
shell, mirror and patterns. Reading stops at the first feature it does not know and says
which one. Further bodies join the part. Writing gives the same kinds of feature. A tapered hole, a
draft, a rib or a partial turn is refused.

The format was read from the public source at `6ee5891`. Of about 300 test designs there that
use only these features, 123 open completely. Most of the others are made to be difficult for a modeller.
The four examples go out and back with the same volume. SolidCraft itself has not opened a file
written here yet.

## Check what survives a conversion

The [two-hole comparison](../examples/interop/README.md#hole-position-before-and-after-conversion) checks the source, the Studio plan and the new CATPart. Compare authored sketch dimensions separately from the coordinates of the hole. For [FreeCAD and SolidCraft comparisons](REFERENCES.md#what-to-reuse-and-what-to-test), record the feature that first becomes a solid or loses a reference.

## Limits

[What the repository knows and the program does not use yet](CAD-GAPS.md) is a page of its own.

- CATPart: no drafts yet. Counterdrilled and tapered holes are written by the record of one and of two holes of older releases, and no
  CATIA has seen one of ours. A tapered hole needs a depth, since its diameter is that at the bottom. A rib or slot needs a sketch as its path.
  Shells open faces of pads and pockets.
  Fillets and chamfers need an edge between faces of pads, pockets, shafts, grooves, holes, and of fillets and chamfers before them. Between two features, and in a hole or groove, no public part tells which face
  CATIA calls the left one. The writer takes the older and says so. Outlines can hold
  [splines and ellipses](../formats/h224.md#curves-and-sides-in-the-writer). Threads have their sizes but no
  designation from a table of standards.
- CATPart: a pattern of a feature, of several or of the whole body stays a pattern if it is a row along X or Y,
  also with a second direction along Y or Z, or a full or partial turn about an axis of the origin
  ([H-224](../formats/h224.md)). Several features get a pattern each. A row along Z alone
  arrives as separate features, and so do a pad and a pocket that overlap from place to place, all of one place and then the next.
- CATPart: a pad, pocket or hole that ends at the last or next face, at a plane or at a flat face says so in the file, as far as
  public parts show that form. What is switched off goes along switched off. A hole that no dimension holds stays free.
- Offset and angled planes are [features of the CATPart](../formats/h224.md#planes), and sketches on them follow.
  So does a sketch on a flat face of a pad or pocket, unless another face lies in the same plane or the face
  was divided. Any other sketch stands there by its position.
- In sketches of pads and pockets, horizontal, vertical, length, radius and distances to the axes
  arrive as driving constraints. Other constraints, and sketches of shafts and grooves, hold by the numbers of the geometry.
- A CATPart from elsewhere opens from R19 on, and only as far as its features are
  understood, and is compared with the volume of the solid stored in the file. If a feature is
  not understood, that solid is opened instead, where it has only planes, cylinders, cones,
  spheres and rings and is stored as in R21. What stopped the tree is listed. A solid is the shape before a pending update.
- CATPart: a body that is added or taken away stays a body with its own features, and bodies that no operation
  took stay side by side. So do an intersection, a body inside a further body, a PartBody that is empty and one that
  starts with a body. A part where a fillet works on a face of a removed body arrives as the features of the finished
  shape, where that shape can be rebuilt from pads and pockets. A thread goes along on a round pad or pocket,
  elsewhere only in the macro. Threads are drawn as a line, the solid stays smooth.
- Bodies that no operation took stay apart in STEP, FreeCAD and the macro. A SolidCraft
  file from here holds one body, so they are refused there.
- A spline is the curve public CATIA parts hold for the same points: degree 5 over the chord lengths,
  [measured on stored solids](https://github.com/MLYengineering/catre/blob/bbbb39763db0e4255a801c4ccd53d85e84d907c3/formats/h197.md#the-spline).
  One that is closed has a corner at its first point.
- A pattern of several features goes place by place, as the copies in public parts are chained. FreeCAD and
  SolidCraft go feature by feature. Where that gives another solid, the FreeCAD file gets separate features
  and SolidCraft refuses.
- No assemblies.

## From the command line

```sh
python3 -m catre.studio write plan.json New.CATPart
python3 -m catre.studio read New.CATPart
```

Python 3.11 or later with SciPy. The same module runs in the page.

## For developers

What public CATParts showed, by operation and ready to call: [for the CAD program](FOR-CAD.md).

The page is plain JavaScript in [docs/cad/js](cad/js), without a build step. After a
change in `catre/` or `tools/` renew its copy of the Python code.

```sh
python3 -m tools.cad_bundle
python3 -m unittest tools.test_studio
node --test tools/cad/*.test.mjs
python3 -m http.server --directory docs     # then open /cad/
```

`docs/cad/py/catre.zip` is a built file. Only a pull request of the program renews it, else every merge puts all others in conflict.
Leave it out of other changes, and in a merge take the one of main. Before a pull request of the program run
`CATRE_ARCHIVE=1 python3 -m unittest tools.test_studio`.
