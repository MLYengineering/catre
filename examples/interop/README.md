# CATPart reader comparison kit · R21

Can your reader identify the sketch that drives a Pad, or tell when a radius disagrees with the stored circle? Pick one field and one file. A single observation is useful. No CATIA seat is needed.

[Expected observations](expected.json) · [Standalone check](check.py) · [Reader comparison](../../state/h051_parser.json) · [Method and limitations](../../formats/h051.md)

## Two small contributions

* **Profile relationships** · [cadmpeg discussion](https://github.com/cadmpeg/cadmpeg/issues/3938#issuecomment-7893561209). For the [public four-Pad development example](https://github.com/huanhuan233/CAAclean/blob/main/3DjiexiCAA/tests/caa_completion/fixtures_manual/pd_pad_primitives.CATPart), can you recover these four ordered triples using an independent implementation? Each triple contains the feature, Profile and PRTSketch **serials** in construction order. [Detailed record offsets and object IDs](../../state/h049_dev.json) are available for diagnosis. Check the digest first. The external CAD file is not bundled.
* **Typed radii** · [catpart-parser discussion](https://github.com/MadManJohnSmith/catpart-parser/issues/86#issuecomment-7893557753). Start with [K5.9](../native/K5_9.CATPart). Can you read the typed Radius LENGTH and the 2DCircle radius independently? Report their agreement even if another representation is stale. No repair or write support is needed. The 18 mm revision is writer-generated. A native revision is still missing.

A complete four-Pad response looks like this.

```json
{
  "sha256": "1ffad5964894f1ff041f5862903798feaf04519a05ad25d4228cb0787e5e02fc",
  "profiles": [[25,33,15],[60,68,53],[87,95,76],[128,136,118]]
}
```

For `radii`, supply an ordered list of observations in constraint record order. Serial fields are `constraint`, `length` and `circle`. Report `length_mm`, `circle_mm`, a boolean `agree`, `xy_mm` in sketch coordinates, and two absolute file spans `length_span` and `circle_span`. Both spans are zero-based, end-exclusive and include the e6 tag. See [the fixture](expected.json) for all seven digests. The external Pad case has no radius expectation. An empty list in a generated case means zero observed type-44 dimensions.

## Run in a clone

Python 3.11+ with the standard library is sufficient for this first check.

```sh
python -S examples/interop/check.py replay examples/native/K5_9.CATPart
python -S -m tools.reader51 --read examples/native/K5_9.CATPart > observation.json
python -S examples/interop/check.py profiles observation.json
python -S examples/interop/check.py radii observation.json
```

For a separate project, copy just check.py and expected.json to the same folder and substitute your reader's JSON. Replay checks tagged values at known offsets for an exact hash. It cannot discover a field or establish ownership. The observation command uses catre's relationship decoder and accepts only its bounded layout. Neither check demonstrates native solving.

A match exits 0. A missing or different requested field exits 1. An unknown input, invalid response or explicit abstention exits 2. To abstain, supply only the actual `sha256` and an `abstain` string explaining the ambiguity. Reuse, selectors and unresolved links warrant investigation. For the other four [development inputs](../../state/h049_dev.json) catre abstains. That is a limit of our reader.

## Extend the comparison

With SciPy 1.17.0, generate six synthetic controls in a new directory. Fixed test identities reproduce the expected hashes in our environment. Keep siblings separate. A regenerated hash may differ on another triangulation stack.

```sh
python -m tools.reader51 --export work/controls
python -m tools.reader51 > work/actual.json
python examples/interop/check.py replay work/controls/K11.CATPart
```

For the additional parser comparison use [the second environment](../../formats/h051.md#reproduce). The output keeps original parser observations separate from catre measurements.

```sh
python -m tools.reader51 --compare work/controls/K11.CATPart work/controls/K11_A_x.CATPart
```

[Report one result](https://github.com/MLYengineering/catre/issues/new) with reader revision, file digest, command, observed fields and first discrepancy. Identify whether the result came from your own reader, a known-offset replay or a native CATIA session. Use public synthetic measurements only. Omit local paths, private files and personal information. No CATIA license is available to the project maintainer.
