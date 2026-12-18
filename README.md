# catre · CATIA V5 CATPart file format research in Python

Can you create a native **.CATPart** without running CATIA, change a sketch dimension in CATIA V5 and reopen the rebuilt solid? That last step is the test we care about.

[Comment on the CATIA test](https://github.com/MLYengineering/catre/issues/1) · [Try the Python experiment](#run-the-r21-experiment) · [Test in CATIA](docs/CATIA-TESTING.md) · [44 experiments](docs/RESEARCH.md) · [Sources](docs/REFERENCES.md) · [Contribute](CONTRIBUTING.md) · [Agent guide](AGENTS.md)

![Engineering drawing of the K5.9 reference plate showing the centered circular pocket from below and a section through its axis](docs/k59.svg)

**New here?** [Join the circle test in issue #1](https://github.com/MLYengineering/catre/issues/1). You can build a native control in CATIA today. The downloadable code currently covers H-016. Later results are documented separately.

**Current question** · Does the existing circle dimension drive the pocket after a save and restart? On a 140 × 80 × 16 mm plate, changing the diameter from 30 to 36 mm should remove another 3,110.18 mm³. The center and 10 mm depth should stay fixed. [How to measure it](docs/CATIA-TESTING.md#circle-test).

## What you can reproduce

| Path | Available evidence | Limit |
|---|---|---|
| Read and patch | [Python API](catre/api.py), [parser dependency](requirements.txt) and [parameter experiments](hypotheses/H-001.md) | Only recognized slots can be edited. A value can change while stored geometry stays stale. |
| Generate from numbers | [R21 specification writer](catre/spec_stream.py) and [object references](catre/assembly.py) | The example below produces an internal object stream. It has no outer CATPart container. |
| Modify a document | [Fixed-layout experiment](catre/r21_trial.py) and [recorded controls](state/r21_trial.json) | Requires specific external source files. A byte-identical control does not prove regeneration. |
| Generate complete documents | [Later experiments H-017 to H-044](docs/RESEARCH.md#document-and-solid-construction) | Research results are documented here. This checkout contains the earlier H-016 implementation. The later writers and K5.7/K5.9 binaries are not bundled. |
| Edit in CATIA | K5.1 reportedly opened at the expected size, but changing the pocket produced a self-intersection error. | No confirmed edit, save and reopen cycle for K5.7 or K5.9. |

Independent research focused on **CATIA V5 R21**. Treat generated documents as experimental. Keep them outside production and PLM. Never open the K8 family for this test. A viewer crash was reported.

## Run the R21 experiment

Use Python 3.11 or later from the repository root. This example needs no CAD file, third-party packages or CATIA installation. Use a fresh output directory.

```sh
git clone https://github.com/MLYengineering/catre.git
cd catre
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

Independent project, unaffiliated with Dassault Systèmes. No project-wide software license has been selected. Dependencies retain their own licenses. Feedback, independent measurements and proposed changes are welcome.
