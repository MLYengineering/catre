# R21 • Vom Spezifikationsabschnitt zum Versuch im vollständigen Container

## H-014 – Innere Tabellengrenzen

**Candidate.** Das Experiment erzeugt einen OSMX-Abschnitt für ein zentriertes Rechteck und ein Pad. Dazu gehören die beobachtete Kennung des R21-Formats, Typdeskriptoren, Seriennummerngrenze, Objekte, Verweise, Darstellungsattribute und Wörterbuch. Die synthetische Version mit 140 × 80 × 16 mm hat 11.151 Byte. Sie ist kein CATPart. Die Versionszeichenfolge und die undurchsichtigen Signaturen sind beobachtete Konstanten. CATIA hat keinen solchen Abschnitt validiert.

In der untersuchten Ausprägung verweist das u32-LE-Feld unmittelbar vor 7c0c relativ zum Beginn von OSMX auf das Wörterbuch 7c02. Das Ende von 7c0b liegt ein Byte vor dem Wörterbuch. 7c0c enthält eine kompakte Zahl und darauf folgend Typdeskriptoren. Der Typindex in 7c09 ab +8 ordnet sie den Objektarten zu. 7c0b enthält für die drei R21-Beispiele einen Eintrag je Objekt, darunter leere Listen und Attribute mit den Bezeichnungen VPGlobal und FromArtToShape.

**Umfang.** Von 106 bereits untersuchten Dateien mit 2DLine haben 34 einen passenden Marker 7c0c vor der Objektfolge. Alle 34 erfüllen die beiden beobachteten Grenzen. 32/34 folgen dem Raster von 54 Byte pro Typ. Der kompakte Wert unmittelbar vor 7c04 ist bei 28/34 die höchste beobachtete Seriennummer und in sechs Fällen größer. Er ist in nur 1/34 gleich der Objektanzahl. Der enge Versuchsleser weist andere Fälle ab. Einzelintervalle in state/h014.csv, gemeinsamer Versionsumfang wie H-013. Keine Aussage zu den 72 Fällen ohne Marker.

| R21-Beispiel | OSMX, Endposition exklusiv | Typen bytegleich | Objektanzahl / höchste Seriennummer | Aus Objektart reproduzierte Attributzeilen |
|---|---|---:|---:|---:|
| Pad_Rectangular | [5279,33067) | 29/29 | 155 / 155 | 155/155 |
| Pad_Base aktuell | [5279,52784) | 41/41 | 273 / 276 | 236/273 |
| Pad_Base Update offen | [5279,52784) | 41/41 | 273 / 276 | 216/273 |

Die Regeln für Signaturen und Attribute wurden an diesen Dateien entwickelt. Abweichende Darstellungsattribute werden unverändert mitgeführt. Zwei Beispiele sind Revisionen eines Bauteils. Keine Hochrechnung auf neue Dateien.

## H-015 – Vorlagen mit unverändertem Layout

**Candidate.** Alle drei Originale konnten mit dem gepinnten catpart-parser und dem neuen Spezifikationsschreiber ohne Maßänderung vollständig bytegleich rekonstruiert werden. Der Span-Plan von catpart-parser serialisiert die belegten äußeren Strukturen und übernimmt weitere Bereiche bytegleich. Der eigene Schreiber ersetzt genau eine gleich große Katalogregion. Unverstandene Objekte und abweichende Relationen werden unverändert übernommen. Die erste Extrusion wird über die Metadaten der Ausgangsdatei und die Sollmaße neu aufgebaut. Bei der Variante mit ausstehendem Update bleibt die abweichende Kennung des Längenobjekts erhalten. Die reguläre öffentliche API bleibt unverändert.

Der Versuch akzeptiert ausschließlich Änderungen innerhalb der identifizierten float64-Koordinaten und der einen Pad-Länge. Alle Zielwerte müssen sich anschließend aus den vier Linien, acht Punkten und dem Längenobjekt zurücklesen lassen. Jeder Größenunterschied, eine unbelegte Lücke oder ein Fehler beim Nullversuch führt zum Abbruch. Die äußeren Dokument-IDs, Folgefeatures, die B-Rep und die gespeicherte Anzeigegeometrie stammen aus den jeweiligen Vorlagen. Ein vorlagenfreier Writer für Dokumente bleibt offen.

## H-016 – Externer Test am 15.12.2026

**Open.** Die Fallkennungen beziehen sich auf das aktuelle Paket. Nicht mit A–H aus v4 mischen.

| Fall | Basis | Soll am ersten Pad in mm | Geänderte Byte | Interpretation |
|---|---|---|---:|---|
| 01_B | öffentliches Original mit ausstehendem Update | 180 × 100 × 27 | 0 | Kontrolliert, ob CATIA in der Testsitzung neu berechnet |
| 02_H | 01_B | 180 × 100 × 29 | 1 | Isoliert die Pad-Länge |
| 03_Q | 01_B | 190 × 110 × 29 | 57 | Prüft zusätzlich die Kontur |
| 04_O | öffentliches Mehrfach-Pad-Original | 120 × 70 × 12 | 0 | Zweite Kontrolle |
| 05_P | 04_O | 130 × 80 × 14 | 57 | Neu gesetzte Maße ohne zuvor anstehendes Update |

Bei 05_P werden alle ersten 52 Objekte und 52 zugehörigen Verweiszeilen seriell erzeugt. Die weiteren 103 Objekte bleiben aus dem Original erhalten. 03_Q übernimmt elf abweichende Objekte der ersten 52 vollständig oder teilweise. Beide Varianten ändern im Endergebnis genau 13 Rahmen. Die ursprünglichen Container haben 141.139 und 105.065 Byte. Die Dateihashes, abweichenden Bytes und Mesh-Ausdehnungen stehen in state/r21_trial.json. Das Mesh der ersten Gruppe ist vor CATIA weiterhin 25 mm hoch. In der zweiten Gruppe umfasst die Gesamthöhe von 34 mm auch die Aufbauten. Dort das erste Pad gesondert messen.

Ein korrekt angezeigtes Maß bei alter Geometrie ist ein negatives Ergebnis. Warnungen, angezeigter Parameter, körperlich gemessene Form, reguläres Update und Wiederöffnen einer separat gespeicherten Kopie getrennt festhalten. Nur mit freigegebenen unabhängigen Testressourcen. Keine Unternehmensdaten, Firmensysteme oder Unternehmenslizenzen. Keine Testdatei wurde durch den Agenten an Dritte geschickt.

## Wiederholung

Mit installiertem catpart-parser gemäß requirements.txt und den vorhandenen lokalen Referenzen aus tools/verify_construct.py aus dem Projektverzeichnis ausführen.

```bash
python3 -m unittest discover -s tools -p 'test_*.py'
python3 tools/audit_stream.py
python3 tools/build_r21_trial.py --out work/versuch_neu
```

Der letzte Aufruf schreibt Testteile, leere CSV, Hashliste, JSON-Bericht und die separate OSMX-Probe. Die PDF-Anleitung ist nur dem Übergabepaket beigelegt. Es wird kein CATIA-Lauf simuliert. Die Prüfung umfasst Header-Invarianten, Roundtrip und die Ausdehnung des alten Meshs. Kein unabhängiger Industriereader und kein CATIA-Test.
