# Research status · 18 December 2026

[Research register](docs/RESEARCH.md) · [Native validation](docs/CATIA-TESTING.md) · [Historical checkpoint notes](https://github.com/MLYengineering/catre/blob/37bdc90a13238f45de8d4d1ed36d3134d76b0e2d/STATE.md)

The H-044 checkpoint includes template-free R21 document generators for [K5.7](tools/k57.py) and [K5.9](tools/k59.py), the [two generated test cases](examples/native/) and [measurements](state/h044.json).

[H-044](docs/H044.md) describes the observations and exceptions. Geometry checks passed on separately generated variants. Native CATIA editing, regeneration and persistence remain open.

## Next work

1. Verify both generated hashes with `python3 -m tools.verify_examples` using the [setup instructions](README.md#write-a-catpart-from-dimensions). Check that failures on a fresh checkout are distinguished from missing research fixtures.
2. Obtain independent, anonymized CATIA reports for native controls and the generated K5.9 and K5.7 cases. Record the first failing step before trying a change.
3. Compare a locally created R5/R10 pair on a single edge against the [edge hypotheses](docs/H044.md). No interactive tests on K8. Keep G0, G3 and G5 open until properly measured.
