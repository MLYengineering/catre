# catre v3 • CATIA-V5-Versuch

**Erster Versuch auf dem Mac** im entpackten Projektordner mit Python 3.11 oder neuer

```bash
python3 R21_Test.py
```

Der einzeln nutzbare Generator lädt zwei öffentliche CATParts, zwei STEP-Dateien und zwei Exportprotokolle aus einem fixierten Stand von CAAclean und prüft die Hashes. Kein Upload. Nur A, B, C und D sowie Anleitung und Ergebnistabelle entstehen im neuen Ordner R21_Test, ergänzt um die Quellen. Bei Wiederholung ein neues Ziel mit --out wählen. Keine Software von Drittanbietern wird durch das Skript installiert. Für den Öffnungstest ist CATIA V5 erforderlich. Die bisherigen Versuche mit Bohrungen stehen unten separat.

**Fortsetzung** siehe STATE.md. Ergebnisse in state/h002.json, h003.json, r21.txt und den CSVs. Alle neuen Tests liegen außerhalb der gesperrten Bewertung. Das Archiv enthält keine fremden CAD-Dateien.

## Reproduktion H-002 bis H-004

Für die Analyse zuerst Git, Python und den festgelegten Upstream wie unter „Reproduktion des Experiments“ weiter unten vorbereiten. Getestet mit Python 3.12 und NumPy 2.3.5. Die beiden älteren Stichproben müssen dafür nicht erneut geladen werden. Aus der Projektwurzel mit aktiviertem venv ausführen.

```bash
export PYTHONPATH="$PWD/work/upstream/src:$PWD"
python -m unittest discover -s tools -p 'test_*.py'
python tools/cohort.py
python tools/validate_holes.py
python tools/validate_extended.py
python tools/verify_r21.py R21_Test
```

cohort.py lädt die 87 Dev-Teile nach work/h002. Die Auswertungen ersetzen die zugehörigen lokalen h002- und h003-Berichte. Vor Änderungen einen neuen Arbeitsstand anlegen. Die ursprüngliche Schleife nicht starten.

---

# CATIA V5 • Experiment mit indizierten Maßwerten

14.12.2026 · Erste Schritte unter macOS oder Linux mit Python 3.11+. Für den Kurztest ist keine Installation des Parsers nötig.

```bash
cd catia-re
python3 tools/test_indexed.py
bash run_trial.sh
```

Der zweite Befehl für den Versuch lädt drei öffentliche Dev-Dateien herunter, prüft SHA-256 und erzeugt unter `oracle/holes` je Original und Versuchskopie sowie CATIA.csv. Das Ziel muss neu sein. Bei Wiederholung einen anderen Namen mit `python3 tools/hole_trial.py --download --output oracle/holes2` wählen. Quelldateien und Drittcode sind nicht beigelegt. Es gelten die jeweiligen Nutzungsrechte. Keine Produktivdaten verwenden.

## CATIA-Versuch

1. Original und Edit getrennt in frischen Sitzungen öffnen. Version und Warnungen dokumentieren. Im Original Loch im Baum und an der Geometrie identifizieren. Bei einem Gewinde auch die Steuerung des Durchmessers prüfen.
2. In der Kopie zunächst den angezeigten Parameter und die Geometrie vor Update protokollieren. Automatisches Update vermerken. Update ausführen und den realen Durchmesser der zugehörigen Zylinderfläche messen.
3. Unter neuem Namen speichern, schließen, erneut öffnen und nachmessen. Messwerte mit mindestens vier Nachkommastellen in mm dokumentieren. Sollwerte stehen in CATIA.csv unter new. Zielabweichung höchstens 0,001 mm.
4. Eine positive Bestätigung erfordert ein intaktes Original, Öffnung ohne Reparatur, erfolgreichen Update, richtigen Parameter und passende Geometrie auch nach erneutem Öffnen. Abweichungen separat dokumentieren. Bei Misserfolg denselben Wert über CATIA selbst als Positivkontrolle setzen. Die neue CSV ist vom alten G5-Import getrennt.

## Reproduktion des Experiments

```bash
git init work/upstream
git -C work/upstream fetch --depth=1 https://github.com/MadManJohnSmith/catpart-parser 231d15444908726dcb8db1e288e9b5adbe409f4b
git -C work/upstream checkout FETCH_HEAD
python3 -m venv .venv
source .venv/bin/activate
python -m pip install numpy
export PYTHONPATH="$PWD/work/upstream/src"
python tools/sample20.py
python tools/sample40.py
python eval/evaluate.py --limit 20
python tools/verify_candidates.py
```

Nur in einem frischen Verzeichnis reproduzieren. Die ersten 20 Dateien liegen in corpus/dev, die weiteren 40 unter work/extra. Netzwerk für die Beschaffung, anschließend lokale Analyse. Keine Heldout-Dateien. Die CSV in state dokumentiert Quellen und Offsets. Sie enthält eine Zeile je ausgewähltem Maß oder eine Leerzeile je Datei ohne ausgewähltes Maß. Details in hypotheses/H-001.md.

## Grenzen des ursprünglichen Harness

Das ursprüngliche eval/ und run_loop.sh bleiben unverändert. **run_loop.sh hier nicht starten.** Die lokal geprüfte Codex-Version 0.172.0-alpha.2 weist --full-auto zurück. Die Schleife kann nach Fehlern weiterlaufen. Auch ohne Reader wird G4.5 als PASS ausgegeben, ebenso G2 ohne STEP. Ein fehlender Heldout-Satz sperrt den Abschluss nicht. G5 liest dieselbe globale Datei für beide Splits und prüft keine Geometrie. Die 99,82 % Strukturabdeckung zählen übernommene Bytes mit. Alle diese Werte sind als Diagnose zu lesen. Für die neuen Kandidaten gilt nur das gesonderte Experiment. Die reguläre set_param-API bleibt auf dem bisherigen Stand.

---
