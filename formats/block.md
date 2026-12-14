# R21 • Experimenteller Quader

## Was erzeugt wird

Eingaben sind Breite und Tiefe eines um den Ursprung zentrierten XY-Rechtecks sowie eine positive Höhe in mm. Vier gerichtete Linien, acht Endpunkte, eine Extrusion und begleitende Verwaltungsobjekte entstehen durch Serialisierung. Breite und Tiefe sind Eingaben des Generators. Zwei frei editierbare CATIA-Skizzenmaße sind damit noch nicht nachgewiesen. Die Koordinaten stehen direkt in den Objekten.

Die Funktionen records und specification erhalten weder einen Dateipfad noch ein Referenzobjekt. Für die Vergleichsmessung kommen aus den Originalen die symbolischen Wörterbuchindizes, zwei Aliase, Seriennummer, Zähler, Objekt-ID und Gruppe der ersten Linie sowie Zähler und zweite Gruppe der Skizze. Die zweite Startgruppe und der Skizzenzähler können von denen der Linie abweichen. Die Vergleichsmaße sind im Test angegeben. Beide Erst-Pads verwenden dieselbe Ausgangs-ID. Die volle Regel für neue IDs ist offen. Die Form der Objekte und die Konstanten wurden an diesen Beispielen entwickelt, einschließlich undurchsichtiger Versionsvektoren und Standardwerte.

Der CLI-Einstieg synthesize wählt selbst lokale Nummern, Aliase und ein kurzes Wörterbuch. Es gibt keine Vorlage zur Laufzeit. Das Wörterbuch ist ein lokaler Testaufbau. Es wurde nicht mit einer vollständigen CATIA-Tabelle gleichgesetzt.

## Evidenz auf öffentlichen Entwicklungsdaten

Alle Intervalle sind halboffen und nullbasiert. Die Einzelpositionen samt SHA-256 stehen in state/h010.csv. Quellen für Pad_Base sind state/r21.json und H-004, für Pad_Rectangular und Pad_MultiLevel_4 die Zeile 1ffad596 in state/candidates.csv. Alle drei Dateien stammen aus CAAclean. Keine unabhängige Validierungsstichprobe.

| Fall | Abgleich | Ergebnis | Einstufung |
|---|---|---|---|
| R21 Pad_Base aktuell, 180 × 100 × 25 | [9245,13913) | 38/38, 4.668 Byte | candidate |
| R21 Pad_Rectangular, 120 × 70 × 12 | [8405,13073) | 38/38, 4.668 Byte | candidate |
| R21 Pad_MultiLevel_4, 36 × 24 × 34 | 13 einzelne Intervalle ab 21838 | 13/13, 1.343 Byte | candidate |
| R21 Pad_Base mit ausstehendem Update, 180 × 100 × 27 | [9245,13913) | 31/38 | negative für exakte Reproduktion |

Die 39 Vergleiche aus H-010 enthalten zweimal 13 bereits in H-011 gezählte Objekte. Für den späteren Pad wurden nur die Linien, Punkte und die Länge verglichen. Seine Verkettung mit dem vorherigen Ergebnis liegt außerhalb des Tests. Das abweichende Original mit ausstehendem Update ist eine zweite Revision von Pad_Base. Die sieben Abweichungen liegen im Pad, FirstLimit, LENGTH und vier ConstraintDYS. Der Reader löst EndLimit dort nicht auf. Nur für diese Gegenprobe ordnet das Messwerkzeug das Längenobjekt über die Position in der Folge zu. Keine Übernahme als Parameterbindung.

## Grenzen und Wiederholung

Die Rahmung beginnt mit 7c05, an +2 folgt die Gesamtlänge als u32 LE. Für diese Fälle liegen die Objektköpfe bei +13. Die Teilfolge umfasst 38 Rahmen samt 7c06 und 7c07. Der bestehende Graphleser liefert für das synthetische Beispiel 33 Knoten. Zwei PrismLimitType, zwei kompakt gespeicherte LENGTH-Objekte und RelationSymetric bleiben außerhalb der Dekodierung. Ein erkannter Verweis von SketchSupport über GenerElts führt aus der Folge heraus. In den Referenzen ist ein GSMPlane-Objekt das Ziel. Weitere implizite oder unerkannte Verweise sind möglich.

Der separate Leser prüft die vier Linien gegen die acht Punkte und verfolgt die Kette Pad → EndLimit → Length sowie Pad → Profile → ProfileList. Die Rekonstruktion nimmt XY und +Z an. Sie wertet weder eine native Constraint-Lösung noch das CGM-Ergebnis aus. Der STEP-Test verwendet für Export und Import denselben Open-CASCADE-Kernel über CadQuery. Eine erfolgreiche STEP-Prüfung sagt nichts über das Öffnen in CATIA aus. Der Solid-Datensatz enthält keine vollständige B-Rep.

Mit den lokalen Referenzen unter work/h002 und work/extra reproduziert python3 tools/verify_construct.py die CSV. Das Beispiel in der README und die Tests funktionieren auch ohne diese Dateien. Keine Rückschlüsse auf andere R21-Layouts oder Releases. Offen bleiben Dokumentbaum, Referenzebenen, Namensräume und Referenztabellen, Container, Aktualisierungszustand, B-Rep und die Prüfung in CATIA.
