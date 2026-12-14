# v6 • Objektfolge und Referenztabelle eines Quaders

## Reichweite

Der Generator catre.assembly.build erhält ausschließlich Breite, Tiefe und Höhe in Millimetern. Das Ergebnis ist ein Versuchsfragment. Es enthält einen 7c04-Abschnitt mit 52 Objekten, einen 7c08-Abschnitt mit 52 Zuordnungen und ein lokales 7c02-Wörterbuch. Die Zähler, der Namensraum und die Zeitwerte sind bewusst synthetisch und deterministisch. Sie sind für ein eigenständiges Dokument nicht validiert.

In der engen R21-Ausprägung steht 7c05 für einen Objektrahmen, 7c09 für die zugehörige Zeile, 7c0a für deren Beziehungen. Die Zuordnung von Objekt zu Zeile folgt der Reihenfolge. **Innerhalb** der Zeile verweisen StartPoint und EndPoint auf Seriennummern. Diese können von Positionen und Objekt-IDs abweichen. In einigen Listen kommt zusätzlich die Objekt-ID vor. Der Leser überspringt die undurchsichtige Zeile eines kompakten Objekts mit 03 an Position +6.

## H-012 • R21, candidate

Die drei Ebenen und ihre internen Objekte liegen unmittelbar vor der Skizze. In den beiden Revisionen von Pad_Base umfassen sie [8516,9245), in Pad_Rectangular [7676,8405). Alle sechs Rahmen stimmen in allen drei Vergleichen. Die Revisionen sind verwandt. Als Eingabe der Vergleichsfunktion dienen die Zähler, Gruppen, Start-ID und Zeitwerte des ersten Paares. Ihre Verallgemeinerung auf andere Dokumente ist offen.

| R21-Entwicklungsdatei | 7c05 bytegleich | 7c09 bytegleich |
|---|---:|---:|
| Pad_Rectangular | 52/52 | 52/52 |
| Pad_Base aktuell | 50/52 | 50/52 |
| Pad_Base mit ausstehendem Update | 41/52 | 50/52 |

Jede Zeile umfasst die ersten 52 Objekte und die jeweils ersten 52 Verweiszeilen. Verglichen werden vollständige Einzelrahmen an ihrer jeweiligen Position, ohne die äußeren Abschnittslängen oder den Rest der Datei. Die Referenzen enthalten weitere Features. Für die Vergleichsmessung übernimmt tools/verify_links.py deren Mitgliedschaft aus den gelesenen Objekten, die Aliasnamen, Wörterbuchnummern und Verwaltungswerte der Ankerobjekte. Der synthetische Testentwurf mit nur einem Pad verwendet eigene IDs. Keine der Referenzen belegt die Gültigkeit genau dieses Ein-Pad-Dokuments.

**Negative Befunde.** Die Einstellungen für Bohrungen fehlen im generierten DefaultValuesBag. Bei Pad_Base weichen auch die Anordnung der späteren Pocket-Skizze und CurrentFeature ab. Die Revision mit ausstehendem Update weicht zusätzlich in Body, Eigenschaften und sieben schon in v5 beobachteten Rahmen ab. Die Reihenfolge weiterer Features ist offen. Vollständige Messliste mit SHA-256 und halboffenen Byteintervallen in state/h012.csv. Quellen in state/candidates.csv und state/r21.json.

## H-013 • Verweisprüfung über mehrere Releases, candidate

147 unterschiedliche öffentliche Dev-Dateien aus den drei lokalen Verzeichnissen. 106 enthalten eine untersuchte Tabelle mit 2DLine. Aus den vorhandenen Release-Markierungen ergeben sich 70 Dateien R19, zwei R20, 32 R21, eine R23 und eine R25. Einzelintervalle für 7c04 und 7c08 je Datei in state/h013.csv. Es wurden nur vorhandene lokale Daten untersucht. Alle Angaben gelten für diesen Entwicklungssatz.

| Prüfung | Ergebnis |
|---|---:|
| Beide Enden über eindeutige Seriennummern als 2DPoint oder 2DAxis_Origin aufgelöst | 3.363/3.368 |
| Davon mit Ursprung als Endpunkt | 149 |
| Gegenprobe mit Position als Ziel bei identischem Typkriterium | 144/3.368 |
| Dateien mit allen Linien typgerecht zugeordnet | 103/106 |
| Numerisch prüfbare Linien | 3.217/3.368 |
| Beide Endpunkte unter 0,000001 Abstand in lokalen Koordinaten | 3.216/3.217 |

Die Gegenprobe und die Seriennummernprüfung sind Typprüfungen. Zusätzlich vergleicht der numerische Test für Anfang und Ende jeweils (x + t·dx, y + t·dy) mit dem separat gespeicherten Punkt. Dafür muss ein unterstützter DataBloc vorliegen. Die Reihenfolge der Endpunkte bleibt fest. Vier Zeilen enthalten nur PlanarSupport, eine ist leer. Für weitere 146 typgerecht verknüpfte Linien fehlen unterstützte numerische Daten. Bei a7237029… liegt der maximale Abstand bei 0,00000283515 (Objekt ab 520581, Verweis ab 708564). Die Toleranz wurde beibehalten. Diese Messung prüft keine vollständige Kontur, keine Parametrik und keinen CATIA-Import.

## Was offen bleibt

Im eigenen Beispiel sind von 52 Objekten 42 mit dem bisherigen Graphleser dekodierbar. Dessen sichtbare direkte Verweise sind aufgelöst. Die zusätzliche Prüfung kontrolliert ausgewählte Beziehungen aus 7c08 einschließlich Körper, Profil, Ebene und Linienenden. Zehn Objekte und viele Attribute sind semantisch ungeklärt. Die festen Deskriptoren für die Ecken und die Algorithmuskonfiguration sind beobachtete Konstanten aus den Entwicklungsbeispielen. Die Tabellen 7c0c und 7c0b, Dokumentverwaltung, CATIA-Container, Topologie, gespeicherte Ergebnisgeometrie und Update-Verhalten bleiben offen. STEP verwendet weiterhin die XY- und +Z-Annahmen aus v5. Die externe Prüfung in CATIA ist ausstehend.
