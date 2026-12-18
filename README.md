# catre · CATIA V5 CATPart file format research in Python

catre writes experimental native **.CATPart** files from dimensions in Python, without running CATIA or copying a template. Can a CATIA V5 user change the sketch, rebuild the solid and reopen it with the intended shape? Help us test that last step.

[Comment on the CATIA test](https://github.com/MLYengineering/catre/issues/1) · [Try the Python experiment](#run-the-r21-experiment) · [Test in CATIA](docs/CATIA-TESTING.md) · [45 investigations](docs/RESEARCH.md) · [Sources](docs/REFERENCES.md) · [Contribute](CONTRIBUTING.md) · [Agent guide](AGENTS.md)

![Engineering drawing of the K5.9 reference plate showing the centered circular pocket from below and a section through its axis](docs/k59.svg)

**Test a generated part** · [K5_9.CATPart](https://github.com/MLYengineering/catre/raw/refs/heads/main/examples/native/K5_9.CATPart) · [K5_7.CATPart](https://github.com/MLYengineering/catre/raw/refs/heads/main/examples/native/K5_7.CATPart) · [SHA-256](examples/native/SHA256SUMS)

**Have CATIA V5 on Windows?** Try the [experimental pycatia test and local control comparison](docs/ORACLE.md). It checks the existing circle dimension, volume and centroid after a save and reopen. A live CATIA result is still needed.

Read the [isolated test procedure](docs/CATIA-TESTING.md) first. Use a fresh copy outside production and PLM. Stop at warnings. [Share a text report in issue #1](https://github.com/MLYengineering/catre/issues/1).

**Current question** · Does the existing circle dimension drive the pocket after a save and restart? On a 140 × 80 × 16 mm plate, changing the diameter from 30 to 36 mm should remove another 3,110.18 mm³. The center and 10 mm depth should stay fixed. [How to measure it](docs/CATIA-TESTING.md#circle-test).

## What you can reproduce

| Path | Available evidence | Limit |
|---|---|---|
| Read and patch | [Python API](catre/api.py), [parser dependency](requirements.txt) and [parameter experiments](hypotheses/H-001.md) | Only recognized slots can be edited. A value can change while stored geometry stays stale. |
| Generate from numbers | [R21 specification writer](catre/spec_stream.py) and [object references](catre/assembly.py) | The example below produces an internal object stream. It has no outer CATPart container. |
| Modify a document | [Fixed-layout experiment](catre/r21_trial.py) and [recorded controls](state/r21_trial.json) | Requires specific external source files. A byte-identical control does not prove regeneration. |
| Generate complete documents | [Rectangle writer](tools/k57.py), [circle writer](tools/k59.py) and [raw results](state/h044.json) | Two reproducible R21 examples. Their design history still needs a native editing test. |
| Edit in CATIA | K5.1 reportedly opened at the expected size, but changing the pocket produced a self-intersection error. | No confirmed edit, save and reopen cycle for K5.7 or K5.9. |

Independent research focused on **CATIA V5 R21**. Treat generated documents as experimental. Keep them outside production and PLM. Never open the K8 family for this test. A viewer crash was reported.

## Write a CATPart from dimensions

From a fresh clone, use Python 3.12 and a virtual environment. The default cases have fixed document identities so their bytes can be checked against the supplied examples. Writers refuse to overwrite files. Use fresh output names on repeat runs.

```sh
git clone https://github.com/MLYengineering/catre.git
cd catre
python3 -m venv .venv
.venv/bin/python -S -m tools.k57 K5_7.CATPart
.venv/bin/python -m pip install scipy==1.17.0
.venv/bin/python -m tools.k59 K5_9.CATPart
.venv/bin/python -m tools.verify_examples
```

On Windows use `.venv\Scripts\python.exe` instead of `.venv/bin/python`. The rectangle uses the standard library. The circle uses SciPy for its display mesh. The verification command regenerates both cases in a temporary directory, compares them to the published files and checks the outputs above if present.

To vary one design, run `.venv/bin/python -m tools.k59 radius18.CATPart --circle 18 10`. Inputs are radius and depth in millimetres. This generates a new document with a new identity. A native edit requires changing the dimension inside CATIA. See [measurements and limitations](docs/H044.md).

## Run the R21 experiment

Use Python 3.11 or later from the repository root. This example needs no CAD file, third-party packages or CATIA installation. Use a fresh output directory.

```sh
python3 -m catre.assembly --width 140 --depth 80 --height 16 --out work/plate
python3 -m unittest discover -s tools -p 'test_spec_stream.py' -v
```

Inspect `work/plate/design.json` alongside `assembly.bin`. The latter holds objects, references and a dictionary. Keep the `.bin` extension. The stream tests include deliberately damaged inputs. The fixture-dependent test can skip on a fresh clone. [Reproduce the separate OSMX stream and hash](docs/METHOD.md#reproduce-one-result).

## Help answer one question

* **CATIA users** — [Test a known case or create your own reference plate](docs/CATIA-TESTING.md). A text report is enough. [Submit a result](https://github.com/MLYengineering/catre/issues/new?template=catia-test.yml).
* **CAD and geometry engineers** — [Explain a curve or topology discrepancy](docs/H044.md). A reader accepted all 48 fillet controls, including the suspect ones.
* **Python developers** — [Start with a bounded task](CONTRIBUTING.md#first-contributions). No CATIA license is needed for the offline work.
* **Researchers and coding agents** — [Review the methods](docs/METHOD.md), [follow a claim to its evidence](docs/RESEARCH.md) or [propose a counterexample](https://github.com/MLYengineering/catre/issues/new?template=research.yml).

## Credits and scope

This project builds on [catpart-parser](https://github.com/MadManJohnSmith/catpart-parser) and uses [cadmpeg](https://github.com/cadmpeg/cadmpeg) for independent translation experiments. [References and attribution](docs/REFERENCES.md) distinguish source material, comparisons and local results. Older lab notes are in German. The English [research register](docs/RESEARCH.md) is the entry point.

Independent project, unaffiliated with Dassault Systèmes. Original catre code is licensed under the [Apache License 2.0](LICENSE). Third-party works and external CAD inputs are excluded. Dependencies retain their own licenses. Feedback, independent measurements and proposed changes are welcome.
