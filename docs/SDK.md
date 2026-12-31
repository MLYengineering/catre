# Read a CATPart specification with Python

**Experimental SDK · 0.1.0a1 · Python 3.11+**. A single read-only interface
opens a local CATPart and exposes the objects of its specification, scalar
values, owners and reference fields. It needs no CATIA, CAD kernel,
third-party parser, network or sidecar. The wheel includes the Python
package. Use a checkout for the separate generation and editing experiments.

[Evidence and limits](../formats/h174.md) · [Roadmap](SDK-PLAN.md) ·
[Native evidence](NATIVE-RUN-2.md) · [Generated-part editor](EDITOR.md)

## Install from a checkout

```sh
python3 -m pip install .
catre-graph examples/native/K5_13.CATPart
catre-graph examples/native/K5_13.CATPart --dimensions Pad
catre-graph examples/native/K5_13.CATPart --impact 29
```

The SDK has no runtime dependencies. The build uses setuptools. Each CI
run installs a wheel outside the checkout and retains the wheel as
`catre-python-sdk` for review. From source the equivalent entry point is
`python3 -S -m catre.sdk`. No upload to a package index is required.

## Find dimensions by owner

```python
from catre import sdk

graph = sdk.read("examples/native/K5_13.CATPart")
print(graph.summary())
for node in graph.dimensions():
    chain = [n.kind or "?" for n in reversed(graph.lineage(node.serial))]
    print(node.serial, " / ".join(chain), node.role, node.scalar.value)

height, = graph.dimensions(under="Pad")
depth, = graph.dimensions(under="Pocket")
radius, = graph.dimensions(under="PRTSketch")
assert [n.scalar.value for n in (height, depth, radius)] == [16.0, 10.0, 15.0]
```

In this example the three values are millimetres. The SDK exposes the
number as stored. It does not convert arbitrary document units or label
every dimension as editable. Zero or several hits are possible. Unpacking
a single hit above is deliberate for this known part. Never carry the
example serials into another document.

## Compact real values

The Pad in K5.13 has a 16 mm length and a 0 mm second limit. The second
limit occupies **one byte**. It has a value even though the fixed-width
editor has no space for an eight-byte replacement.

```python
from catre import sdk

g = sdk.read("examples/native/K5_13.CATPart")
pad = g.dimensions(under="Pad", include_compact=True)
assert [p.scalar.value for p in pad] == [16.0, 0.0, 1.0, 0.0]
assert [p.scalar.offset is None for p in pad] == [False, True, True, True]
assert (len(g.dimensions()), len(g.dimensions(include_compact=True))) == (3, 9)
```

In a typed real slot, `E7`, `E8` and `E9` mean 1, 0 and −1.
[H-178](../formats/h178.md#three-codes) reports 356 ones and 514 zeros
in CATIA's parameter lists across 227 saved states. The evidence for −1
comes from sketch geometry and synthetic parameter controls. The same
bytes in reference fields retain their own meanings. A malformed real
never supplies a default zero. The reader can leave the scalar unknown
or reject the stream.

For a reproducible check against CATIA's own measurements, run
`python -S -m unittest tools.test_editor156.NameTests`. The shipped
session 2 report lists 469 lengths and angles on opening the 32 pair
inputs. We could match 456 by unambiguous name. All 456 agree within
0.0005 of the reported mm or degrees, including **118 compact zeros
and 85 compact ones**. The remaining 13 names are unresolved. These
measurements reuse session 2 and overlap H-178's evidence.

The CLI includes compact numbers in `--dimensions Pad`. In Python the
default query still selects binary64 slots. The old `include_unset=True`
also includes compact numbers. The summary counts both widths in
`values` and gives the one-byte subset in `compact_values`. The original
[H-174 survey](../formats/h174.md) counted full-width values only.

The [Modulathe head plate](https://github.com/MLYengineering/catre/blob/02e11ed324bf5c4d2e5987eeeb3cdaea15d53871/formats/h180.md)
and its two edited reconstructions each have 210 objects, 39 binary64
values and seven compact values (five ones and two zeros). A second row
walk checked all 138 values across the three R21 documents without a
disagreement. These are three states of one generated part with 13
exposed dimensions. The two readers share some parsing primitives.

### A combined part with overlapping cuts

Run `python -m unittest -v tools.test_compact_reals tools.test_joint178`
from the checkout. The optional Open CASCADE test uses
`cadquery-ocp==7.8.1.1.post1`. The [combined example](../tools/test_joint178.py)
recreates [#108](https://github.com/MLYengineering/catre/pull/108) in memory
from three shipped parts. The SDK follows the references to three start
limits of 0 mm and end limits of 16, 10 and 10 mm. The second walk
checks 13 full-width and ten compact values in 162 rows.

| Intended geometry from the specification | Predicted volume (mm³) |
|---|---:|
| L-shaped Pad with through Hole | 131,936.991360 |
| After the round Pocket | 124,868.407889 |
| After the rectangular Pocket | 112,959.646542 |

Both blind cuts start at Z = 0 and extend 10 mm into the plate in this
model. Of the rectangle's 1,800 mm², 450 lie outside the L, 104.583261
overlap the Hole and 54.540604 overlap the round Pocket. The last cut
removes 11,908.761347 mm³. Subtracting its full volume would predict
106,868.407889 mm³. An analytic area calculation and successive OCCT
cuts using the decoded profiles agree within 0.000001 mm³ at each step.

**Offline prediction.** The stored CGM and display payloads still match
the original K14 byte for byte. CATIA still has to resolve the supports,
regenerate the intended solid, accept a dimension change and preserve it
through save and reopen. A matching volume alone cannot locate a cut.

## Distinguish ownership from use

```python
from catre import sdk

g = sdk.read("examples/native/K5_13.CATPart")
radius, = g.dimensions(under="PRTSketch")
for ref in g.users(radius.serial):
    print(g.node(ref.source).kind, ref.field, ref.resolution, ref.conflict)
impact = g.impact(radius.serial)
assert "Pocket" in {g.node(i).kind for i in impact.objects}
assert radius not in g.dimensions(under="Pocket")
```

The sketch owns the radius through a constraint. The Pocket consumes
the sketch. A tool that lists only children of the Pocket misses this
dependency. The example changes no data.

## Contract

| Call | Evidence |
|---|---|
| `sdk.read(path)`, `sdk.decode(raw)` | One CATPart from a file or bytes. The SDK selects one typed CATPrtCont body and refuses ambiguous candidates. |
| `sdk.decode_spec(spec)` | A logical CATPrtCont payload beginning with SPEC, OSMN, OSMB or OSMX. No product stream is required. |
| `g.nodes`, `g.node(serial)` | Immutable nodes in stream order. Kind, role, owner, stale flag and scalar are separate. A missing serial raises `KeyError`. |
| `g.dimensions(under=None, include_compact=False)` | Stored LENGTH and ANGLE values with an optional exact ancestor kind. Opt into one-byte values. Unknown scalar encodings are omitted. |
| `g.lineage(serial)`, `g.users(serial)` | Recorded ownership from self upward and reference fields naming the serial, respectively. E9 slots are visible via `include_stored=True`. |
| `g.impact(serial)` | Predicted stale objects and affected fields through resolved synchronized links. Conflicts, unresolved links and stored-only pointers do not propagate. |
| `g.summary()` | Counts suitable for local batch processing. The CLI outputs these by default. `--graph` and detailed views may include private design information. |

`Node.start:end` is a half-open object span. A scalar offset, when present,
addresses eight little-endian bytes. A reference offset addresses its marker.
**All offsets are relative to the logical specification stream.** File
offsets may be discontinuous across extents. A missing value is distinct
from zero. A missing kind or owner is unknown. A stored pointer can exist
on an empty field. A conflicting synchronized operand and target are
retained as evidence and excluded from propagation. The SDK checks this
only where corroborating IDs exist. Unknown links, zero operands without
a recorded target and explicit empty lists have distinct statuses.

Limits are 40,000,000 bytes for the file and 24 MiB for an unframed
specification. Unsupported or malformed layouts can raise `ValueError`.
File operations can raise `OSError`. A partial graph cannot certify a
valid file. Keep input and diagnostic output local. Do not use any
measured offset as an instruction to patch a file.

## What this does not establish

The graph covers specification records. Sketch solving, CGM, display,
pending marks, byte-preserving writes and native Update are separate
capabilities. The alpha exposes no write method. The existing
`catre.read`, `catre.set_param` and `catre.write` API is unchanged.
The read-only SDK does not authorize an edit, even when the predicted
dependency chain reaches the part. On the [development replay](../formats/h174.md#predicting-change)
33 predictions added sites and 30 omitted sites relative to the current
offline reference. A second source of evidence is required before that
difference can change what we write.
