# catre • R21-Testreihe vom 15.12.2026

**Der vorlagenfreie Writer ist noch offen.** Für einen Quader erzeugt catre.spec_stream einen zusammenhängenden inneren Spezifikationsabschnitt. Der separate Versuchsschreiber catre.r21_trial übernimmt den äußeren Container und weitere Inhalte aus einer passenden Vorlage. Bisher sind zwei Originale und drei Varianten lokal geprüft. Das gespeicherte Ergebnis ist bei den Varianten unverändert.

[Versuchsaufbau und Auswertung](formats/stream.md) · [Prüfwerte](state/r21_trial.json) · [Forschungsstand](STATE.md)

Die folgenden Abschnitte dokumentieren die früheren Stufen.

# catre v6 • PartBody, Ebenen und Verbindungen erzeugen

Ziel bleibt das Erzeugen neuer, in CATIA editierbarer Bauteile ohne Vorlage und ohne CATIA beim Schreiben. v6 erzeugt für einen Quader 52 Objekte und 52 zugehörige Verweiszeilen. Das Ergebnis ist ein Forschungsfragment. Eine vollständige CATPart-Datei und die Prüfung in CATIA stehen aus.

```bash
python3 -m catre.assembly --width 140 --depth 80 --height 16 --out work/quader6
python3 -m unittest discover -s tools -p 'test_*.py'
```

Der erste Aufruf erzeugt assembly.bin und design.json in einem neuen Verzeichnis. Optional erzeugt --step mit CadQuery eine neutrale Vergleichsgeometrie. Der Generator benötigt keine Eingabedatei. Für die Wiederholung der Entwicklungsmessungen setzt python3 tools/verify_links.py die bereits lokal vorhandenen 147 Dev-Dateien voraus.

[Messungen und Grenzen](formats/assembly.md) · [R21-Vergleich](state/h012.csv) · [Prüfung der Linienenden](state/h013.csv) · [Forschungsplan](STATE.md)

Die folgenden Abschnitte dokumentieren frühere Versionen.

# catre v5 • Neue parametrische Bauteile im nativen CATIA-V5-Format

Das Ziel ist ein ohne CATIA und ohne Vorlage erzeugtes CATPart, dessen Skizzen, Maße und Features nach dem Öffnen editierbar sind. Der erste Prototyp erzeugt einen Abschnitt einer R21-Spezifikation für einen Quader. Eine vollständige CATPart-Datei kann er noch nicht erzeugen.

## Ohne Eingabedatei ausprobieren

Python ab 3.11 genügt für den Generator. Das Ausgabeverzeichnis muss neu sein.

```bash
python3 -m catre.construct --width 140 --depth 80 --height 16 --out work/block
python3 -m unittest discover -s tools -p 'test_*.py'
```

Der Aufruf schreibt specification.bin und design.json. Für eine zusätzliche STEP-Rekonstruktion mit installiertem CadQuery (getestet mit 2.7.0) beim ersten Aufruf --step ergänzen. Das STEP-Modell entsteht aus den zurückgelesenen Linien und der Extrusionslänge. Die Ausrichtung +Z ist vorgegeben.

In zwei R21-Entwicklungsbeispielen ließen sich jeweils 38 aufeinanderfolgende Datensätze bytegenau reproduzieren. In einer verwandten Revision mit ausstehendem Update trafen 31 von 38 zu. [Messmethode und Grenzen](formats/block.md) · [Einzelmessungen](state/h010.csv) · [Stand und nächste Schritte](STATE.md)

Die folgenden Abschnitte dokumentieren frühere Versuche an bestehenden Dateien. Die historische Beschreibung der Lieferarchive bezieht sich auf die damaligen ZIP-Versionen.

# catre v4 • Benannte Maße in CATIA V5

Der experimentelle Leser arbeitet lokal mit Python ab 3.11. Die Git-Historie enthält keine CAD-Dateien. Die normale Schreib-API bleibt unverändert. Testkopien sind ausschließlich für getrennte Versuche bestimmt. Die Versuche E–H sind noch nicht in CATIA geprüft.

## Offline mit bereits erzeugtem R21_Test

```bash
python3 -m unittest discover -s tools -p 'test_*.py'
python3 -m catre.graph R21_Test/A.CATPart
python3 tools/graph_r21.py R21_Test --out R21_Extra
```

Der letzte Befehl erzeugt E–H samt Versuche.csv in einem neuen Verzeichnis. Versuchsanleitung in hypotheses/H-007.md. A–D stehen in hypotheses/H-004.md. Wenn die beiden zugehörigen öffentlichen STEP-Dateien und Export-JSONs schon lokal vorliegen, mit --pair PFAD zusätzlich die Durchmesser an den jeweiligen Positionen prüfen. Die kontrollierten Hashes und Quellen stehen in state/r21.json. Rohbefunde in state/r21_graph.json. Die Dateien stammen aus dem Ordner feature_center/catia_r21_exported des dort genannten Stands.

Mit den bereits vorbereiteten Dev-Daten und dem Python-Pfad aus dem Abschnitt v3 lassen sich die Ergebnisse über python tools/graph_benchmark.py und python tools/verify_existing.py reproduzieren. Die Berechnung überschreibt die entsprechenden Messberichte. Die alten Beschaffungsschritte unten gehören ausschließlich in G0. Die gesperrte Bewertung blieb unverändert. Kein übersprungenes Gate zählt als wissenschaftlicher Nachweis.

Im Lieferarchiv liegt neben dem Quellordner ein Git-Bundle. Zum Wiederherstellen der Historie in einem neuen Ordner genügt folgender Aufruf.

```bash
git clone catre.bundle catre
```

---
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
