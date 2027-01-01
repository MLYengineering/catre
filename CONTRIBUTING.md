# Contribute to catre

The most useful contribution is a result another person can repeat. English is preferred for issues, pull requests and new research notes. No CATIA installation is needed for the Python tasks.

## First contributions

* **I have CATIA V5.** [Offer an authorized second installation in #1](https://github.com/MLYengineering/catre/issues/1). Share only the release and service pack. We have [two sessions on the same R21 SP0 installation](docs/NATIVE-RUN-2.md) and are preparing [one combined package](docs/ROADMAP.md#next-combined-test). Please wait for it before testing.
* **I have Python.** Try [the offline tour](README.md#inspect-two-catpart-files-without-catia) and the two-file exercise below. A useful contribution is one synthetic case that exposes a wrong target or a missing constraint.
* **I work on CAD translation.** Choose a [question for an independent reader](docs/REFERENCES.md#collaboration-questions). Identify the file revision, unit, expected invariant and first disagreement. A written analysis is welcome.
* **I use FreeCAD or SolidCraft.** Recompute a two-length chamfer or move an off-center hole. Compare the selected side, signed center and remaining editable features. See [exchange controls](docs/REFERENCES.md#what-to-reuse-and-what-to-test).
* **I am joining an active branch or working as an agent.** Read [AGENTS.md](AGENTS.md), [Next work](STATE.md#next-work) and the recent replies in [#18](https://github.com/MLYengineering/catre/issues/18). Check open PRs for the same files. In #18 state the branch, files, prediction and control. For research, reserve an unused ID in the [index](hypotheses/INDEX.md). Keep H-215 (faces) separate from H-215-transfer (back plate).

### Hand off a result

Give the base commit and PR, input family, command, expected change and invariant. Report actual values with units, numerator, denominator and skips. Separate the source dimensions, stored solid, display, STEP, native Update and fresh-session measurements. Link a minimal control and leave the first unresolved question for the next person. Use [the project comparisons](docs/REFERENCES.md#collaboration-questions) to find a second implementation.

### Compare two Hole sketches

[Run the conversion comparison](examples/interop/README.md#hole-position-before-and-after-conversion) with SciPy to check the original and the rewritten plans. For a standard-library inspection of the original files, use the example below.

K19 and K20 have the same through Hole and circular Pocket. Their [200 display vertices and 400 triangles](formats/h079.md) match. Can your reader tell which Hole has two positioning constraints?

From the repository root, save the following as a local Python script in the root and run it with Python 3.11 or later. It reads two bundled synthetic files and writes nothing.

```python
from tools import features123, solver77

for key in ("mixed", "positioned"):
    part = features123.BY_KEY[key]
    raw = (part.folder / part.file).read_bytes()
    sketch, = (s for s in solver77.trace(raw) if s["role"] == "position")
    print(part.file, sketch["xy"], [d["mm"] for d in sketch["dimensions"]])
```

Both centers are at (−55, −25) mm. K19 has no positioning distances. K20 has 55 mm to the vertical axis and 25 mm to the horizontal axis. A list of numbers alone cannot establish the targets. Follow the point and both axis references in your reader. As a control, exchange the two inputs while keeping the expected labels fixed. A geometry-only comparison will miss the swap.

[Report a comparison](https://github.com/MLYengineering/catre/issues/new?template=research.yml) or send a small test. Include your reader and revision, the [input digests](examples/features/SHA256SUMS), actual target mapping and what the control did. Distinguish an unsupported record from a measured absence. Keep the synthetic inputs unchanged. Native driving behavior remains open.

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
