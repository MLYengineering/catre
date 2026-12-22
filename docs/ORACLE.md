# Test K5.9 with pycatia and compare an R21 control

[Manual test and drawing](CATIA-TESTING.md) · [Report a result](https://github.com/MLYengineering/catre/issues/1) · [Experiment H-045](../hypotheses/H-045.md)

**Experimental, attended Windows test.** The offline test suite uses simulated CAD responses. The COM integration still needs an independent CATIA V5 run. A stopped test can indicate a limitation of this adapter. It does not by itself diagnose a bad CATPart.

Use a test machine and a license that you are allowed to use for this, and synthetic data only. See the [conditions](CATIA-TESTING.md#before-opening-a-file). Keep production data, customer material and PLM out of the session. Start one CATIA V5 session with no documents open. Close other CATIA instances. Observe the entire run. Never approve a repair or dismiss a warning to continue. Stop if anything unexpected happens. Do not retry a crash.

## Run one controlled edit

Read [the script](../tools/catia_k59.py) first. Use a short local checkout path, Windows PowerShell, Python 3.12 and an environment where the pycatia automation and SPA workbench are available. The project root contains README.md. These commands do not change the CATIA installation.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pycatia==0.11.1
.\.venv\Scripts\python.exe -m tools.catia_k59 --isolated
```

The flag confirms an empty session outside PLM. The script connects to a running instance only. It restricts its first input to the published [K5_9.CATPart](../examples/native/K5_9.CATPart) by SHA-256. It opens a disposable copy, requires a Pad followed by a Pocket, follows the Pocket to its sketch and expects one Circle2D and one satisfied driving radius constraint. It does not add constraints, force a reference dimension into driving mode or suppress dialogs.

The measured starting dimension must be 15 or 30 mm with a 15 mm circle. The script sets the same dimension to 18 or 36 mm, updates, measures, saves to a new file, closes it, reopens it **in the same session** and measures again. The scale records the numeric API reading, which may differ from the displayed label. The first update can occur during opening depending on the CATIA settings. This experiment does not isolate a stale-cache patch.

Each run creates a new folder under `catia-runs`. Only share redacted text from `k59.catre-report.json`. The two CATParts, other files and console output stay local. The JSON deliberately omits machine names, user names, paths, license details and raw exception messages. Inspect it before posting. Include the release, service pack, update mode and any observed warning. If possible, add the manual result from [a natively built control](CATIA-TESTING.md#native-control).

## Verify after a restart

After a same-session pass, close CATIA completely and restart an empty instance yourself. Substitute the folder printed by the first invocation. Use only a folder from your own unmodified run.

```powershell
.\.venv\Scripts\python.exe -m tools.catia_k59 --isolated --recheck .\catia-runs\k59-EXAMPLE
```

The separate invocation checks the previous result and the saved file hash, then opens a copy and measures it without performing a second edit. Report both JSON records and explicitly state whether CATIA was restarted. The program does not verify process replacement. A second invocation alone cannot prove a fresh CATIA session.

| Result | Interpretation |
|---|---|
| `same_session_pass` | All three measured states passed in one CATIA session. |
| `recheck_pass` | The separate read of the saved artifact matched. Report restart status separately. |
| `stopped` | A prerequisite or measurement check failed. See stage and reason. |
| `inconclusive` or `incomplete` | Setup, COM, a timeout or interruption prevented a decision. |

The default 180-second watchdog limits the Python worker only. It cannot cancel an outstanding CATIA operation. After a stop or timeout the test document may remain open. Inspect the session manually and discard unsaved trial changes. Never send the program a different source file. Do not use any K8 variants.

## Acceptance checks

All checks must hold before editing and after each update. Lengths use mm. SPA volume is converted from m³ to mm³. For the 140 × 80 × 16 plate and a bottom cut of depth 10, set B = 179200 and C = πr² × 10. The expected volume is B − C and the centroid height is (8B − 5C)/(B − C). A cut from the opposite side has the same volume and a different centroid.

| Measurement | Tolerance |
|---|---|
| Constraint value, sketch radius, each center coordinate, cut depth | 0.001 mm |
| Volume at R15 / R18 | 172131.42 / 169021.24 mm³, checked unrounded within 0.1 mm³ |
| Solid centroid height and inferred lateral center of removed material | 0.01 mm |

Lateral centering is inferred from the solid centroid and known stock, in addition to the local sketch center. Direct edge margins still require the manual test. A passing result says nothing about other parts, CAD releases or a general parametric writer.

## Compare a local native control without sharing it

From the same checkout, build the [native control](CATIA-TESTING.md#native-control) and save it at R15 in **R21**. This command uses only the Python standard library. It does not invoke CATIA or send any data.

```powershell
.\.venv\Scripts\python.exe -m tools.diff_k59 .\control.CATPart --out .\control.catre-report.json
```

The [comparator](../tools/diff_k59.py) walks the R21 catalog, reconstructs the specification stream and follows Pad and Pocket through ProfileList into their respective sketches. It compares selected links, sketch membership, endpoint sharing, solver order, circle center and the type-44 radius relation. Object and link intervals use zero-based half-open offsets in the logical specification payload. The raw serial numbers are provided for inspection. Matching uses member kind and occurrence within a sketch. Reordering equivalent objects can cause differences.

The `differences` pairs show the generated observation first. Inspect `unresolved` and `incomplete` before interpreting them. Empty differences do not imply identical files, equal geometry or correct edit behavior. An unsupported layout or input over 16 MiB produces a nonzero exit and no semantic verdict. The output contains structural information about the control and should stay local. Share only selected observations from synthetic data.

For rectangle research, use a matching centered native rectangle control and add `--generated examples/native/K5_7.CATPart`. K5.9 has a circle, so comparing it with a native circle cannot establish the cause of the earlier K5.1 rectangular self-intersection.

## Offline verification

```sh
python3 -m unittest tools.test_oracle45 -v
```

No external corpus or pycatia is needed for this suite. Script and API references are in the [source map](REFERENCES.md#native-test-adapter).
