# How to test a CATPart format hypothesis

[Research register](RESEARCH.md) · [Sources](REFERENCES.md) · [Native test](CATIA-TESTING.md)

## Reproduce one result

From the repository root, save the following as `check_stream.py` and run `python3 check_stream.py` with Python 3.11+. It does not fetch a corpus or write a CAD file. The expected hash is read from the committed [H-016 measurement](../state/r21_trial.json). Run without optimization so the assertions execute.

```python
import hashlib
import json
from pathlib import Path

from catre.construct import Block
from catre.spec_stream import generate, parse, validate

expected = json.loads(Path("state/r21_trial.json").read_text())["no_template_fragment"]
data = generate(Block(140, 80, 16))
stream = parse(data)
report = validate(data)
assert len(data) == expected["bytes"] == 11151
assert hashlib.sha256(data).hexdigest() == expected["sha256"]
assert len(stream.types) == 28
assert len(stream.rows) == len(stream.attrs) == 52
assert report["dimensions_mm"] == expected["dimensions"]
assert report["is_catpart"] is False
print("Matched R21 stream", expected["sha256"])
```

The assembly example in the [README](../README.md) emits a different inner fragment. Do not compare its file hash with the OSMX hash above. The [stream tests](../tools/test_spec_stream.py) also exercise changed dimensions, truncation, corrupted headers and concatenated streams. If a test fails, record the observed hash, Python version and commit before changing any expectations.

## Reconstruct a field

1. **Define the prediction.** Give the document release, stream, record type, byte order, width, units and expected relation. Report zero-based half-open intervals `[start,end)`. State whether offsets are file-relative, payload-relative or record-relative.
2. **Select controls first.** Include an untouched file, a save with no design change, a one-dimension variant and a counterexample. Group sibling revisions together. Record SHA-256 for authorized data. Keep original files private unless redistribution is explicitly permitted.
3. **Find anchors.** Try strings and float32/64 in both byte orders. Compare alternative offsets, repeated values and decoys. A matching number is a lead. Require a typed link to establish ownership.
4. **Recover structure.** Test length and pointer hypotheses against shifted boundaries. Check counts, local dictionaries, distinct object IDs, scopes and owners. Preserve unknown bytes. Refuse unsupported layouts before writing.
5. **Check a no-op.** Rebuild unchanged input and compare bytes. For a fixed-size edit, whitelist intended ranges in advance. Compare the specification, exact geometry and display separately.
6. **Try to disprove it.** Break one relation in memory. Test missing links, repeated coordinates, reversed curve directions, near-zero lengths and changed topology. Keep malformed controls away from interactive readers.
7. **Report the denominator.** Count input documents, eligible documents, decoded records, rejected records and independent families separately. Explain exclusions. Publish negative and inconclusive outcomes.

[Anchor search](../tools/anchor_search.py) · [Revision differences](../tools/diff_series.py) · [Container probe](../tools/container_probe.py) · [Table audit](../tools/audit_stream.py)

## Evidence ladder

| Check | Positive observation | Still unresolved |
|---|---|---|
| Byte preservation | Unchanged file survives a round trip | Meaning of copied data |
| Local parse | References and dimensions match the intended record graph | Agreement with another implementation |
| Display | A viewer renders the expected shape | Whether the exact solid or history is valid |
| External geometry | A translator yields a valid solid with matching dimensions and small symmetric volume difference | Whether a sketch can drive a rebuild |
| Native edit | CATIA updates the feature and the saved, reopened solid measures correctly | Behavior on other releases and feature families |

The external geometry check compares both boolean differences. Equal volumes alone cannot detect a displaced pocket. If the boolean operation fails, record a failed comparison. A successful command or a nonempty STEP file alone earns no geometry credit.

## Interpreting the harness

The [gate configuration](../eval/gates.json) sets the corpus threshold at 200 files, round-trip rate at 100%, mean structural coverage at 98%, point and radius recall at 95%, feature and parameter coverage at 90%, patch consistency and reader acceptance at 95%, and native oracle pass rate at 90%. Its configured final gate is G4.5. A reader pass cannot establish G5.

The H-044 run had only 20 development inputs and no held-out confirmation. The 169 local regression tests and the separate model experiments do not meet the corpus requirement. A skipped check is unmeasured. Never use held-out data to tune a detector.

Use **candidate** for an inferred rule, **open** for an unresolved question and **negative** for a failed prediction. Reserve **established** for a measured relation at ≥98% within a named scope or a proven invariant. Record exceptions even above that threshold. A small hand-selected set can establish what happened in a test without supporting a general format law.
