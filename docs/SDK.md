# Read a CATPart specification with Python

**Experimental SDK · 0.1.0a1 · Python 3.11+**. A single read-only interface
opens a local CATPart and exposes the objects of its specification, scalar
values, owners and reference fields. It needs no CATIA, CAD kernel,
third-party parser, network or sidecar. The wheel includes the Python
package. Use a checkout for the separate generation and editing experiments.

[Evidence and limits](../formats/h170.md) · [Roadmap](SDK-PLAN.md) ·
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
| `g.dimensions(under=None, include_unset=False)` | Stored LENGTH and ANGLE values. Optional exact ancestor kind. Unknown scalar encodings are omitted. |
| `g.lineage(serial)`, `g.users(serial)` | Recorded ownership from self upward and reference fields naming the serial, respectively. E9 slots are visible via `include_stored=True`. |
| `g.impact(serial)` | Predicted stale objects and affected fields through resolved synchronized links. Conflicts, unresolved links and stored-only pointers do not propagate. |
| `g.summary()` | Counts suitable for local batch processing. The CLI outputs these by default. `--graph` and detailed views may include private design information. |

`Node.start:end` is a half-open object span. A scalar offset addresses
eight little-endian bytes. A reference offset addresses its marker.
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
dependency chain reaches the part. On the [development replay](../formats/h170.md#predicting-change)
33 predictions added sites and 30 omitted sites relative to the current
offline reference. A second source of evidence is required before that
difference can change what we write.
