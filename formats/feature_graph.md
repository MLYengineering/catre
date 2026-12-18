# Vom Konstruktionsplan zum CATPart

15.12.2026 · R21 · Graph 1 · H-025 und H-026

Eine Folgeoperation braucht den vorherigen Volumenkörper. Eine Verrundung braucht zusätzlich die richtigen Kanten, selbst wenn deren interne Nummern beim Update wechseln. Für den ersten Zusammenhang haben wir eine prüfbare Regel. Für den zweiten fehlt die allgemeine Übersetzung zwischen Flächenherkunft und gespeicherten Namen.

## Was die Quellen beitragen

| Quelle | Erkenntnis und Konsequenz für catre |
|---|---|
| [CAA Mechanical Modeler, Specification/Result, Abb. 9](https://www.maruf.ca/files/caadoc/CAAMmrTechArticles/CAAMmrSpecResultForMechFeat.htm) | Bei der linearen Volumenfolge referenziert ResultIN das ResultOUT des Vorgängers. Solid ist ein eigenes aggregiertes Ergebnis. Deshalb lesen wir Verweise und sortieren nach Abhängigkeiten. Die letzte gespeicherte Zeile sagt bei einem fehlgeschlagenen Update wenig über das letzte gültige Ergebnis aus. |
| [CAA Generic Naming Overview](https://www.maruf.ca/files/caadoc/CAAMmrTechArticles/CAAMmrGenericNaming.htm) | Scopes, Knoten und topologische Zellen bilden die Entstehungsgeschichte ab. Eine Seitenfläche kann auf eine Profilkante zurückgehen. Stirnflächen erfordern zusätzliche Unterscheidungen. Derzeit prüfen wir die Eingänge der Scopes. Die allgemeine Herkunft jeder Fläche bleibt offen. |
| [CAA Feature Modeler, Build/Update](https://www.maruf.ca/files/caadoc/CAAOsmUseCases/CAAOsmBuildUpdate.htm) | Eine geänderte Eingabe kann abhängige Ergebnisse ungültig machen. Design.affected liefert vorsichtshalber alle Nachfolger der geänderten Operation. Die tatsächliche CATIA-Aktualisierung steht aus. |
| [CATDUA V5, interaktive Prüfung](https://www.maruf.ca/files/catiahelp/cfyugcatdua_C2/cfyugcatdua01.htm) | Zusätzliche Diagnose an einer erfolgreich in CATIA gespeicherten Testkopie. Nur Check ausführen, sofern verfügbar. Clean verändert die Testgrundlage. |
| [kVeyra/catia-ai](https://github.com/kVeyra/catia-ai) | Trennt semantischen Bauplan und CATIA-Automation. Die Idee hilft beim Vergleich verschiedener Ausgaben desselben Plans. Das Projekt verwendet CATIA über Automation. |
| [0ut5ider/Catia_writer, Findings vom 07.09.2026](https://github.com/0ut5ider/Catia_writer/blob/main/FINDINGS.md) | Empfiehlt ein parametrisches Quellmodell mit neutralem Geometrietransfer, kommerziellem Konverter und gegebenenfalls Nachbau in CATIA. Dieser Gegenentwurf motiviert die separate Geometriekontrolle. Eine Transformation in CATProduct belegt keine editierbaren CATPart-Features. |
| [catpart-parser, Stand 231d154](https://github.com/MadManJohnSmith/catpart-parser/tree/231d15444908726dcb8db1e288e9b5adbe409f4b) und [cadmpeg, Formatbeschreibung](https://github.com/cadmpeg/cadmpeg/blob/8990143fc3ebbd44343fde4b3e34f1cc4818b9c2/docs/formats/catia.md) | Vorarbeiten für Container und Geometrie. catpart-parser prüfte den K2-Container im Roundtrip. Ein separater Test mit cadmpeg steht aus. |

Die CAA-Texte und die Hilfe liegen auf einem Dokumentationsspiegel. Sie erläutern Begriffe und Funktionsweisen. Die folgenden Bytezuordnungen sind eigene Hypothesen. Die GitHub-Projekte liefern Architekturideen, keine unabhängige Bestätigung unserer Dateien.

## H-025 · Wie die Reihenfolge geprüft wird

**candidate · R21 · 290/340**. Alle Intervalle sind halboffen. Datei-Digests, lokale CATPrtCont-Intervalle je Operation (record) und Referenzblock (links), Ablehnungen sowie Scope-Ergebnisse stehen in [state/h025.json](../state/h025.json). Kandidaten sind Pad, Pocket, Hole und weitere als Eltern eines Solid erkennbare Objekte außer Solid, MechanicalShapeFeature und HybridBody. Diese Auswahl hängt vom Decoder ab.

1. Im begrenzten OSMX-Abschnitt trägt der 7c06-Kopf des Solid häufig drei mit 80 markierte LE32-Werte vor dem Endmarker. Die erste ID liegt dann in [Ende−16, Ende−12). Andernfalls wird der bisherige Kopfdecoder versucht. Die benannten Attribute in 7c07 verweisen per 80 + ID + e8 + Typmarker + 17 + 36/37 darauf. Der Start benötigt die eigene Leercodierung. Eindeutige Zuordnung in 334/340 Operationen.
2. In 7c09/7c0a müssen die Seriennummer des Ergebnisses, dessen aggregierendes Elternobjekt und der indirekte Verweis auf ResultOUT des Vorgängers zusammenpassen. 309/340 einschließlich erfolgreicher ID-Zuordnung. Ein ResultOUT innerhalb eines indirekten Verweises darf nicht als eigenes Feld zählen.
3. Im CATMFBRP-Strom werden die Eingänge der zugehörigen Scopes auf Feature-Seriennummern abgebildet. Für Pad und Pocket erwarten wir beim Ergebnis die Operation und gegebenenfalls das vorherige Solid. Bei Kontextoperationen wie EdgeFillet kann nur das vorherige Solid verzeichnet sein. Für Muster gelten zusätzliche Prüfungen zum wiederholten Element. 308/340 einschließlich erfolgreicher ID-Zuordnung. Die Tests teilen sich Decoder und Eingaben, insbesondere bei Mustern. Es sind drei Konsistenzprüfungen innerhalb derselben Datei.

| R21-Entwicklungsdaten | Ergebnis |
|---|---|
| 37 Dateien | 29 für die Analyse lesbar, 28 mit Kandidaten |
| 8 Ausschlüsse | 4 ohne begrenzten Solid-Abschnitt, 3 mit unbekannter Körperverknüpfung, 1 mit doppeltem Container |
| 340 Kandidaten | 6 scheitern an IDs, 44 weitere an mindestens einem Quervergleich |
| Kette aller erkannten Kandidaten | 17/37 linear anhand IDs, 14/37 zusätzlich durch beide Quervergleiche gestützt |
| Längste übereinstimmende Kette | 22 Schritte in e3e2c140, u. a. Pad, Pocket, Hole, Mirror und EdgeFillet |
| Ausgewählte Typen | Pad 70/79, Hole 68/77, Pocket 54/64, EdgeFillet 36/38, Chamfer 16/16, Mirror 18/28, RectPattern 8/9 |

**negative · R21**. Add 0/6 und Trim 0/1 bestehen die drei Prüfungen gemeinsam. Verzweigungen, widersprüchliche Versionen, fehlende Erzeuger und Zyklen dürfen nicht still nach Datensatzposition sortiert werden. Die Auswahl enthält verwandte Dateien und wurde zur Entwicklung benutzt. Keine Schätzung der Trefferquote an unbekannten Modellen. Die erkannten Ketten bilden nur einen Ausschnitt der Spezifikationen ab.

## H-026 · Schreiben und Gegenprobe

Die Beispiele in [examples/graph](../examples/graph) verwenden mm, XY und Extrusion ab z=0 in +Z. Ein Kreis erhält den Radius. Der logische Name einer Operation bildet zusammen mit .ResultOUT den Schlüssel für previous. Namen sind interne Schlüssel. Der native Code verwendet derzeit eigene Objektnamen. Bei einer geänderten Kontur von K2 sind base und recess betroffen, bei einer geänderten Tasche nur recess.

**candidate · R21 SP0 · synthetisch**. Die vier veröffentlichten Dateien lassen sich mit den jeweiligen Identitäten bytegleich aus den Plänen erzeugen. Q2 und Z1 haben je ein Pad, K1 und K2 zusätzlich eine mittige Kreistasche auf einem rechteckigen Pad. Die Serializer verwenden spezialisierte Objektschemata. Unterstützt sind genau diese Folgen mit zentrierten Profilen. Das dritte Feature in three.json, eine weitere Tasche mit 30 mm Versatz, ist nur als Plan und OCCT-Vergleichskörper möglich. Die native Ausgabe lehnt es ab.

K2 umfasst 52.282 Byte. Absolute Bereiche sind CATPrtCont [4999,19525), CGMGeom [20388,30818) und CATMFBRP [31200,34440). Im logischen CATPrtCont liegen Pad [4622,4986) und Pocket [8815,9182). Die Datensätze 25 und 60 verbinden die Ergebnisse 26 und 61. Die feste Tiefe 12 mm endet unter der Oberseite. K1 verwendet feste 16 mm bei gleicher Pad-Höhe. Weder Variante verwendet Durch alles.

| Prüfung | K1 | K2 |
|---|---:|---:|
| Material über dem Taschenende | 0 mm | 4 mm |
| Flächen / Schleifen / Kanten / Ecken | 8 / 10 / 18 / 12 | 9 / 10 / 18 / 12 |
| Euler-Charakteristik inkl. Innenränder | 0 | 2 |
| Volumen in mm³ | 167.890,27 | 170.717,70 |
| Symmetrische Volumendifferenz zum booleschen Vergleich in OCCT | 0 mm³ | 0 mm³ |

32/32 synthetische K2-Maßvarianten bestehen die interne Rückleseprüfung. Für die ausgegebene K2-Datei wurde der Container bytegleich durch catpart-parser geschrieben. Aus den selbst dekodierten Flächen entstand in OCCT ein geschlossener Körper. Je 28/28 Materialproben am Körper und nach STEP-Rückimport stimmen. Ein zweiter Rechenweg verwendet direkt die Profile des Bauplans. Beide Geometriewege nutzen OCCT. Prüfwerte in [state/k2.json](../state/k2.json) und [state/graph_examples.json](../state/graph_examples.json).

**open · CATIA**. Die Anzeigegeometrie fehlt. Öffnen, Aktualisieren, Ändern und Wiederöffnen sind ungeprüft. Nur in freigegebener getrennter Testsitzung ohne Unternehmensressourcen testen. Bei Warnung oder Reparaturaufforderung stoppen. K1 auf 12 mm verkürzen und K2 separat auf 16 mm verlängern. Vor und nach dem Speichern als Kopie jeweils den Schnitt prüfen. Unterschiedliche Ergebnisse trotz gleicher Zielmaße wären ein Hinweis auf Fehler in der Aktualisierung, Richtung oder Flächenzuordnung.

## Reproduktion

Python ab 3.11 in der eingerichteten Projektumgebung. Für die externen Kontrollen werden catpart-parser und CadQuery 2.7 benötigt, für den Scan die öffentlichen R21-Entwicklungsdaten aus H-020. Die zwei Generatoraufrufe verwenden getrennte neue Verzeichnisse und neue Identitäten. --blind bezeichnet die Sacktasche.

```sh
export PYTHONPATH="$PWD:$PWD/tools:$PWD/work/upstream/src"
python -m catre.design examples/graph/K2.json work/planK2
python -I -S tools/build_probe.py work/freshK2/K2.CATPart
python tools/audit_k1.py --blind work/freshK2/K2.CATPart work/freshK2/control.step
python tools/audit_lineage.py > work/survey.json
python -m unittest discover -s tools -p 'test_*.py'
```
