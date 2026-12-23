# Contribute to catre

The most useful contribution is a result another person can repeat. English is preferred for issues, pull requests and new research notes. No CATIA installation is needed for the Python tasks.

## First contributions

* **I have CATIA V5.** [Run one macro](docs/TWIN.md) that builds our test plate natively, or follow [one circle edit](docs/CATIA-TESTING.md#circle-test). Leave a [text comment on #1](https://github.com/MLYengineering/catre/issues/1). A failure at the first step is welcome.
* **I have Python.** Try [the offline tour](README.md#inspect-two-catpart-files-without-catia), then [test a four-corner loop in #2](https://github.com/MLYengineering/catre/issues/2). See [open starter issues](https://github.com/MLYengineering/catre/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) for availability.
* **I work on CAD translation.** [Review the three STEP controls](docs/CATPart-to-STEP.md). Can you suggest an independent check for a stale representation? Explain which result would disprove your idea.

### More research tasks

| Task | Start here | A useful result |
|---|---|---|
| Repeat the R21 fragment check | [Walkthrough](docs/METHOD.md#reproduce-one-result) | Python version, commit, byte count, hash and skipped tests |
| Investigate missing links | [H-013 counts](state/h013.csv) and [link rules](catre/links.py) | One minimal synthetic example explaining a rejected target without weakening the type check |
| Challenge the type stride | [H-014 measurements](state/h014.csv) | Explain why two examples differ from the 54-byte assumption and define when to refuse a file |
| Measure native behavior | [CATIA control](docs/CATIA-TESTING.md#native-control) | Release, observed dimension mode and measurements before and after reopening |
| Review circular geometry | [H-044](docs/H044.md) | An alternative hypothesis distinguishing straight tangencies from arcs, with a falsifying prediction |

## Send feedback

[CATIA result](https://github.com/MLYengineering/catre/issues/new?template=catia-test.yml) · [Research finding or bug](https://github.com/MLYengineering/catre/issues/new?template=research.yml) · [Existing discussions in Issues](https://github.com/MLYengineering/catre/issues)

Check for an existing case first. Add a comment for another release of the same test. Label a native control, a generated document and a third-party viewer result separately. If you cannot share an input, describe the construction steps with synthetic dimensions. Text is sufficient. No uploads of private data, CAD originals or crash dumps.

## Propose a change

1. Fork the repository, create a topic branch and keep the change to one prediction. Original code is licensed under [Apache-2.0](LICENSE). Please contribute only material you are authorized to submit under those terms.
2. From the repository root run `python3 -S -m unittest tools.test_tour tools.test_oracle45` and `python3 -m unittest discover -s tools -p 'test_spec_stream.py' -v`. Add a focused regression test for your change. Explain optional dependencies. Do not download a corpus simply to fix a documentation issue.
3. For format work follow [the evidence method](docs/METHOD.md). Report counts before and after, an example that should be refused and any untested releases. Keep original data, solver logs and generated artifacts out of Git.
4. Review the staged diff. Leave the locked evaluation code, held-out inputs and automation untouched. Submit a pull request describing what changed, how to reproduce it and what remains unknown.

An unsuccessful edit with a precise failure step is as useful as a successful one. Report observed behavior separately from your explanation.
