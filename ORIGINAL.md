# catia-re: CATIA-V5-Dateien lesen, gezielt ändern, nativ schreiben (autonomer Codex-Agent)

Baut auf den offenen Vorarbeiten **catpart-parser** (Python, Apache-2.0) und **cadmpeg**
(Rust, Apache-2.0) auf. Ein Codex-Agent schließt die Lücken Hypothese für Hypothese und misst
sich gegen ein gesperrtes Bewertungstool.

## Start
```bash
npm i -g @openai/codex                 # Codex CLI
codex login                            # ChatGPT-Konto, keine API-Keys
# optional, unabhängiger Reader für G4.5:
cargo install --git https://github.com/cadmpeg/cadmpeg cadmpeg
cd catia-re
MODEL=<modell> MAX_ITER=500 nohup ./run_loop.sh &   # legt .venv an, installiert requirements.txt
tail -f logs/loop.log state/scoreboard.csv
```

## Gates (eval/gates.json), gelten auf dev UND heldout
| Gate | Kriterium |
|------|-----------|
| G0 Korpus | ≥ 200 Dateien (tools/fetch_manifest.py, ~2.600 öffentliche Dateien) |
| G1 Container | 100 % byte-identischer Roundtrip, ≥ 98 % Strukturabdeckung |
| G2 Geometrie | ≥ 95 % STEP-Punkte/Radien (übersprungen bei < 10 STEP-Paaren) |
| G3 Features | ≥ 90 % Dateien mit Features und Parametern |
| G4 Patch | ≥ 95 % set_param → write → read konsistent |
| G4.5 Reader-Orakel (Ziel) | cadmpeg / CAD Exchanger akzeptieren ≥ 95 % der gepatchten Dateien (übersprungen ohne Orakel) |
| G5 CATIA | echter Öffnungstest durch Partner: `tools/make_oracle_batch.py build` → CHECKLIST.csv → `import` |

## Struktur
- `AGENTS.md`: Mission, Vorarbeiten, Methodik, Regeln (Codex liest sie automatisch)
- `STATE.md`, `hypotheses/`, `formats/`: Wissen des Agenten mit Evidenz
- `tools/`: fetch_manifest, fetch_github, container_probe, step_anchors, anchor_search, diff_series, make_oracle_batch
- `catre/`: Zielbibliothek, Grundzustand = catpart-parser (Spanplan, Parameter-Slots, Patch)
- `eval/`: gesperrtes Bewertungstool + Reader-Orakel
- `state/scoreboard.csv`: Metrikverlauf je Iteration

## Ergebnis nutzen
```bash
python -m catre params teil.CATPart
python -m catre set    teil.CATPart Prism_EndLimit_Length 42 neu.CATPart
```
