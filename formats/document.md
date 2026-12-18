# Q1 • Erster vorlagenfreier R21-Öffnungsversuch

Stand 14.12.2026. Ziel ist ein editierbarer Quader mit 140 × 80 × 16 mm. Die Erzeugung verwendet Regeln und Konstanten aus der Untersuchung öffentlicher Dateien. Sie liest keine CATPart-Vorlage ein. Das Verfahren ist auf diese Dokumentfamilie beschränkt. Die reguläre API bleibt unverändert.

## Reproduktion

Vom Repository-Stamm aus mit Python 3.12. Nur die nachgelagerte Prüfung und die Entwicklungstests benötigen den lokalen Upstream 231d154 und die Testumgebung.

```sh
python3 -I -S tools/build_probe.py work/neuer_versuch/Q1.CATPart
export PYTHONPATH="$PWD/work:$PWD/tools:$PWD/work/upstream/src:$PWD"
python3 tools/audit_synthetic.py work/neuer_versuch/Q1.CATPart
python3 -m unittest discover -s tools -p 'test_*.py'
```

Der erste Aufruf erzeugt neue Zeitfelder und eine zufällige Kennung. Er überschreibt keine Datei. Der Python-Audithook beschränkt beobachtete Dateizugriffe während des Imports und der Erzeugung auf Laufzeitcode, catre-Code und die neue Ausgabe. Dies ist keine Betriebssystem-Sandbox. Die versandfertige Probe lässt sich separat bytegenau reproduzieren.

```python
import hashlib, json
from pathlib import Path
from catre.document import create, Block, Identity
meta = json.loads(Path("state/q1.json").read_text())["generation"]
raw = create(Block(140, 80, 16), "Q1.CATPart", Identity(**meta["identity"]))
assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
```

## H-017 • Befunde

Alle Bereiche sind halboffen und ab Dateibeginn gezählt. Q1 ist ein einzelner synthetischer Fall mit der Versionskennung V5R21SP0HF0. Hersteller- und Versionsfelder sind nachgebildete Formatdaten. CATIA hat die Datei weder erzeugt noch geprüft.

| Bereich in Q1 | Bedeutung im Versuch |
|---|---|
| [0,64) | V5_CFV2, Verzeichnisbeginn 21978 aus [8,12) |
| [88,1628), [1628,1804), [1804,2244) | GesToler, Indexe, Data mit AppliCont, CATCompoundCont, CATProdCont und CATPrtCont |
| [2584,3803) | Produktstrom mit Verweisen auf das Teil |
| [4311,15462) | Teilstrom mit Sketch_Block und Pad_Block |
| [16583,20642) | CATDocumentProperty mit Symbolen |
| [21978,26752), [26752,26788) | Katalogbereich und Trailer |

**candidate** • Lokale Strukturprüfung 1/1. catre.check_document prüft 21 Regionen, Verzeichnisse, Objektverweise und Maße. Im Teilstrom liegen 52 Objektblöcke und 28 Typplätze. Zehn Blöcke sind semantisch unvollständig verstanden, siehe state/q1.json. catpart-parser 231d154 erkennt den Typ und die Version, läuft ohne Resynchronisation durch den Katalog und schreibt die Datei bytegleich zurück. Diese Prüfungen teilen Formatannahmen und bestätigen keine Volumengeometrie.

**candidate** • Entwicklungsdaten aus state/h017.csv, gemischte Versionen im Bereich R18 bis R25, keine durchgängige Release-Abdeckung. Für [0,Dateigröße) werden beim Archivvergleich die Nutzdaten der Blätter, Namen und Zeitfelder übernommen. 73/147 vollständige Bytevergleiche stimmen überein. 55 Dateien scheitern an der Sequenz, 17 an Lücken und zwei an der Signatur. Die separate Erzeugung von Indexe und Data aus Containerbeschreibungen trifft 13/73, GesToler aus den erzeugten Tabellen 58/73. Die Bereiche sind jeweils [offset,offset+len(payload)) der benannten Region. Im R21-Referenzfall 1ffad596 ergibt die Rekonstruktion des Produktstroms mit gemessenen Verwaltungswerten 1/1 Treffer auf [3552,4771). Diese Teilprüfungen belegen keine vollständige Neuerzeugung beliebiger Referenzdateien.

## H-018 • Symbolzähler

**candidate** • Im auswertbaren Teil derselben Entwicklungsauswahl gilt für [offset,offset+4) als u32 LE die Schätzung zweimal Instanzzahl der Typfamilie plus Anzahl ConstraintDYS dieser Familie. 190/192 Felder und 23/25 Dateien stimmen. Die beiden Gegenbeispiele stehen in hypotheses/H-018.md. state/h018.csv verzeichnet die absoluten Offsets. Ohne Pfadargument wiederholt tools/audit_synthetic.py beide Entwicklungsauswertungen bei lokal vorhandenem Entwicklungssatz.

## Externer Versuch am 15.12.2026

**open** • Null CATIA-Versuche. Q1 lässt CGM-Geometrie, B-Rep, CGR und Vorschau aus. Offen ist, ob der Lader die Spezifikation akzeptiert und daraus ein Volumen berechnet. Auch bei einer Ablehnung wäre die Ursache erst einzugrenzen.

Erst nach der separaten fünfteiligen R21-Reihe testen. Nur in einer erlaubten, isolierten Sitzung ohne PLM oder Produktionsdokumente und ohne Unternehmensressourcen. Bei Warnung oder Reparaturaufforderung stoppen und den ersten Meldungstext festhalten. Bei Erfolg den Baum prüfen, regulär aktualisieren und die Außenmaße messen. Nur bei korrektem Volumen die Pad-Höhe auf 18 mm ändern, aktualisieren, unter neuem Namen speichern und in neuer Sitzung nachmessen. Erwartet werden 140 × 80 × 18 mm. Keine Produktivfreigabe.
