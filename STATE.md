# Research status · 18 December 2026

[Research register](docs/RESEARCH.md) · [Native validation](docs/CATIA-TESTING.md) · [Historical checkpoint notes](https://github.com/MLYengineering/catre/blob/37bdc90a13238f45de8d4d1ed36d3134d76b0e2d/STATE.md)

This checkout contains the H-016 implementation. It generates a bounded R21 specification stream and can exercise selected fixed-layout source documents. The [trial manifest](state/r21_trial.json) distinguishes untouched controls from edited variants. None establishes native regeneration.

H-017 through H-044 are later development results documented in the [English register](docs/RESEARCH.md). The latest evidence concerns shared corners, driving dimensions, circle references and separate display and topology behavior. [H-044](docs/H044.md) describes the samples, failures and remaining uncertainty. Transfer of this source checkpoint and its raw evidence is pending. Do not run commands for missing tools or assume the latest writer is available.

## Next work

1. Import the later writer modules, tests and auditable measurement tables. Keep this documentation, the locked evaluator and data exclusions. Verify the two generated hashes against the [test protocol](docs/CATIA-TESTING.md#identify-a-generated-control) in a clean checkout.
2. Obtain independent, anonymized CATIA reports for native controls and the generated K5.9 and K5.7 cases. Record the first failing step before trying a change.
3. Compare a locally created R5/R10 pair on a single edge against the [edge hypotheses](docs/H044.md). No interactive tests on K8. Keep G0, G3 and G5 open until properly measured.
