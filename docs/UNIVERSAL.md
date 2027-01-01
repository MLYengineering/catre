# One tool: open, change and create CATParts

`catre.universal` is one interface over everything this repository can do
with a CATIA V5 part. It decodes nothing itself. It joins the readers and
writers and, for every change, takes the strongest route that exists. Each
result says which route it took and how far the evidence for that route
goes.

**No CATIA is involved in writing.** What CATIA has confirmed is stated per
route below. Read that table before relying on a file.

## Try it

From a checkout with Python 3.12 and SciPy:

```sh
python3 -m catre.universal show examples/native/K5_13.CATPart
python3 -m catre.universal set examples/native/K5_13.CATPart Edited.CATPart Radius=18
python3 -m catre.universal set examples/native/K5_13.CATPart Thicker.CATPart 'Pad_Block\FirstLimit\Length=20'
python3 -m catre.universal families
python3 -m catre.universal new K20 New.CATPart pad.height=30 pocket.diameter=40 hole.diameter=8
```

`show` lists every length and angle with its id, the name CATIA shows for
it, its value and the routes by which it can be changed. `set` writes a new
file and prints a report. It never writes over a file.

```python
from catre import universal

part = universal.open('examples/native/K5_13.CATPart')
for p in part.parameters:
    print(p.id, p.name, p.value, p.unit, p.routes)

part.set('Radius', 18)                      # the unique end of a name
part.feature('Pad_Block').length = 20       # by feature and attribute
part['#64'] = 12                            # by id
report = part.save('Edited.CATPart')
print(report['state'], [c['route'] for c in report['changes']])

fresh = universal.new('K5.13', pocket_radius=12, pocket_depth=8)
fresh.save('New.CATPart')
```

## Two routes for a change

| Route | What is written | The file afterwards |
|---|---|---|
| **regenerate** | specification, solid and display rebuilt by [`catre.editor`](EDITOR.md) | checked offline. Native acceptance depends on the design. |
| **pending** | value and pending marks. Solid and display keep their bytes. | requires native regeneration. Whether Update will do so is open for a new input. |

`set` takes `regenerate` where the part is one of the generated families
and the parameter is one of its dimensions. Otherwise it takes `pending`.
Ask for `route='pending'`, or `--pending`, to mark an edit although the
part could be regenerated. Both routes can be mixed in one save.
With the M5 generator installed, a positioned Hole layout can be edited
as one final design. Two blind Holes can exchange positions even when
both single moves collide. Other layouts retry a refused dimension
after another change succeeds. For K5.7 a 17 mm Pocket needs the 19 mm
Pad first, even if requested last. Nothing
is written until all checks pass. An unchanged input cannot be saved
as an edit. A new part can be saved immediately. A graft stays pending.

On the default framed route a second reader must reconstruct every
byte of the combined pending edits. Either an unreadable source or a
disagreement blocks the save. Experimental `--follow` can add marks
that this reader cannot predict. It checks the scalar records only and
reports `confirmed_byte_for_byte_by_the_second_reader` as null. Use
one propagation mode for the entire pending batch. See [the controls](../formats/h174.md#delivery-through-the-universal-editor).

## How far the evidence goes

| Operation | Works on | Checked offline | Confirmed by CATIA |
|---|---|---|---|
| regenerate | 12 generated families, 34 dimensions | read again and reversed to the exact input | 31 of 32 such edits on one V5R21 SP0 installation: opened, updated, saved, measured after restart. [Second native run](NATIVE-RUN-2.md) |
| pending, R17 to R32 | framed parts the readers follow | two gap checks plus a byte comparison for the default propagation mode | one generated part rebuilt in the native run. **No part of another origin.** |
| pending, before R18 | parts in the [older form](../formats/h162.md) | every changed byte named, marks complete | **never shown to CATIA.** No header number is changed. |
| new | the 12 families, dimensions free within each family | read again and reversed at every step | parts of these families were opened, edited and saved natively |

A report carries the same statements under `evidence`, and
`catia_tested: false`, because the file it describes has not been seen by
CATIA.

## Names and ids

Every parameter has an **id**, `#` and the number of its object. It is
always there and unique in a part. Use it for parts of another origin.

`p.value` also reports [one-byte numbers](SDK.md#compact-real-values).
For example, K5.13 stores 0 mm for the second Pad limit.
`p.compact` is true for that parameter and `p.routes` is empty. A short
name such as `Length` can still select a unique full-width value among
several limits. Use the complete name or id to read a specific limit.

Where it can, the tool also gives the **name CATIA shows**, such as
`Part1\PartBody\Pad_Block\FirstLimit\Length`. For the parts generated here
and the parts CATIA built in our sessions that name is right in 686 of 699
cases ([H-161](../formats/h161.md)). In public parts of other origins it is
not an address: of 30,406 lengths and angles, 16,216 get a name and 10,962
a name that no other parameter of their part has. `find` refuses a name
that several parameters share and lists their ids.

A literal editor key uses the editor dimension. On K19 and K20,
`part['pocket.diameter'] = 20` sets a diameter of 20 mm. Looking up
that parameter by CATIA name or id gives a radius of 10 mm on reopening.
`part.find('pocket.diameter')` returns the parameter, with the radius
in `.value` and the diameter in `.dimension_value`. Reports preserve the
requested key and value separately from the stored parameter change.
One family can have several layouts. For instance, M5.8 uses
`hole.diameter` for one Hole and `hole1.diameter`, `hole2.diameter`
for a pair. The cached mapping must cover exactly the current keys.

## Creating parts

`new(family, ...)` builds a part of a generated family with its own
identity. `families()` lists them:

| Family | What it is | Dimensions |
|---|---|---|
| K5.7 | plate with a blind rectangular pocket | pad height, pocket depth |
| K5.9, K5.11, K5.12, K5.13 | plate with a blind circular pocket | pocket radius and depth |
| K13 | plate with a blind hole | diameter, depth |
| K14 | plate with a through hole | pad height, diameter |
| K15 | plate with a counterbored hole | diameter, depth, head diameter, head depth |
| K16 | plate with a threaded hole | depth, thread depth |
| K18 | plate with a blind and a through hole | pad height, two diameters, one depth |
| K19 | plate with a circular pocket and a through hole | pad height, pocket diameter and depth, hole diameter |
| K20 | the same with the hole positioned by two distances | those and two offsets |

The outline of the plate is fixed in these families. A pad of any size
with pockets and up to three holes is the work of `catre.generator`, which
is under review in [#87](https://github.com/MLYengineering/catre/pull/87).
`universal.compose(width, length, height)` hands over to it as soon as the
checkout holds it, and refuses until then.

## Adding a feature from another part

```sh
python3 -m catre.universal show Donor.CATPart        # lists its features
python3 -m catre.universal add Host.CATPart Donor.CATPart Pocket_Circle New.CATPart --as Pocket_2
```

```python
part = universal.add('Host.CATPart', 'Donor.CATPart', 'Pocket_Circle', name='Pocket_2')
print(part.features, part.added['state'])
part.raw    # the bytes of the new part
```

The feature comes with its sketch and everything it owns and is appended
behind the last feature of the host. Only the specification changes. The
solid and the display stay those of the host, and the feature is marked
as pending: CATIA has to build it. **No CATIA has been shown such a part.**

From parts CATIA built, 18 of 22 features pass every offline check:
chamfer, fillet, nine kinds of hole, mirror, pocket, rectangular pattern,
shaft and shell ([H-172](../formats/h172.md)). It is refused where a
feature refers to something the host has no counterpart for. Both parts
have to be of the R21 form or later.

## Reading a whole design out

```sh
python3 -m catre.universal tree Part.CATPart > tree.json
```

`tree` gives everything the specification says as plain data: every
object with its kind, name, owner, fields, values and links. Sketches,
limits, references between features, all of it, for use outside CATIA.
It is a faithful dump, not yet a model that another CAD program can
rebuild.

## What it refuses, and why

| Refusal | Meaning |
|---|---|
| compact real has no fixed-width edit slot | the number occupies one byte. Replacing it with a binary64 would require rebuilding the row. |
| driven by a relation | a formula sets it. Changing the number would be undone at Update. |
| nothing depends on it | no object uses it, so no mark would reach the part. |
| does not reach the part | the marks stop before the part object. |
| part is already pending | somebody saved it with an edit open. One pending state at a time. |
| product node not read | the stale bit of the product cannot be placed. |
| checks failed: no reference is left ... | the marks would stop short of an object that uses the changed one ([H-169](../formats/h169.md)). `--follow` goes through such a reference ([H-170](../formats/h170.md)). |
| one pending change at a time in the older form | the older writer marks one edit per save. |

## What it did on public parts

One change per part, the first parameter with a route, addressed by id,
then checked and read back through the same interface.

| Form | Parts opened | Parameters read | Lengths and angles | Parts with a changeable one | Changed, checked, read back |
|---|---:|---:|---:|---:|---:|
| framed, R17 to R32 | 977 | 903 | 30,406 | 394 | **370** |
| older, before R18 | 263 | 229 | 3,091 | 176 | **176** |

All 370 were also confirmed byte for byte by the second reader. 24 were
refused for a reference left at a changed object. Six files did not open.
No edited copy is kept, and none was shown to CATIA.

## Limits

- Lengths and angles only. No strings, booleans, activities or formulas.
- A pending edit changes no geometry. A viewer that reads the stored solid
  or display shows the old shape until CATIA has updated.
- A feature added from a donor has no regenerated solid or display yet.
- One installation and one release stand behind every native statement.
- The research tools behind this module live in `tools/`. Use it from a
  checkout.
