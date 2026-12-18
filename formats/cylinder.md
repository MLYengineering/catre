# Z1 • Aus einer Kreisskizze zum Zylinder

**Stand 14.12.2026 · R21 SP0 · experimentell.** Das Prüfteil hat Ø 60 mm und 40 mm Höhe. Die Maße wurden für den Versuch gewählt. Python erzeugt das Dokument ohne Vorlage. Ob CATIA die Datei öffnet, die Skizze bearbeitbar anzeigt und das Pad neu berechnet, ist offen. Der Kreis enthält den Radius direkt in der Skizzengeometrie. Ein bemaßender Radius-Constraint fehlt. Es gibt keine Vorschau und keine Produktionsfreigabe.

## Was aus Q2 übernommen werden konnte

Beide Profile verwenden dieselben Bezugsebenen, Achsen, Verweisregeln, Pad-Grenzen, Profileinbindung, Ergebnisverknüpfungen und denselben Containerbau. Bei identischer Dokumentkennung reproduziert der gemeinsame Code die bereits ausgelieferte Q2-Datei bytegleich. Die Kreisvariante lässt drei weitere Linienplätze, acht Punkte und vier Eckbedingungen weg. Aus 52 Objekten werden 37. Die Seriennummern der nachfolgenden Objekte sowie die zugehörigen Verweise ändern sich. Ein Kreis im Skizzenbaum ergibt zwei Kanten mit derselben Skizzenbezeichnung. Zwei Mantelflächen teilen sich einen analytischen Träger. Die Kreisbögen sind mit zwei Stirnflächen verbunden.

Die Zuordnung der beiden Mantelflächen zu den Skizzenhälften im ersten Pad wird aus den bisherigen Beobachtungen abgeleitet. Es fehlt ein Original mit genau diesem einzelnen ersten Feature. Die Orientierung, einzelne Verwaltungsfelder, Namensbildung, Aktualisierungszustand und das Zusammenwirken der Teilströme bleiben Hypothesen.

## H-023 · Referenzvergleich

Alle Bereiche sind halboffen und relativ zum jeweiligen logischen Strom. Entwicklungssatz aus state/h020.csv, Zuordnung der SHA-256-Werte und Messungen in state/h023.json. Allokationen und Kantenorientierung folgen dem für Q2 dokumentierten Ansatz nach [cadmpeg §§3 und 6](https://github.com/cadmpeg/cadmpeg/blob/8990143fc3ebbd44343fde4b3e34f1cc4818b9c2/docs/formats/catia.md). Der Vergleich übernimmt Positionen und Trägerkennungen sowie Maße als Eingaben. Er verwendet weder Originalblöcke als Ausgabe noch einen getrennten Blindtest.

| R21-Beispiel | Skizzengeometrie, 13 Records | Zylinder, Kurven und Inzidenzen, 23 Records |
|---|---|---|
| 1ffad596, zweites Pad, R 28, H 20 | [8725,9008) 283/283 Byte | [9068,9994) 916/926 Byte |
| 51298718, Pocket, R 10, H 7 | [33549,33832) 283/283 Byte | [33892,34818) 926/926 Byte |
| 99d71f79, Revision derselben Tasche | [33549,33832) 283/283 Byte | [33892,34818) 926/926 Byte |

**candidate.** Die Periodenlänge im Kreisrecord 0x19 beträgt 2πr. Nach dem Trägerverweis folgen fünf float64 LE für x, y, Radius, Beginn und Ende, ein Richtungsbyte und ein weiteres float64. Der getestete Zylinderrecord 0x28 trägt relativ zur Nutzlast bei [0,24) den Ursprung auf halber Höhe, bei [41,49) den Radius, bei [49,65) das Bogenlängenintervall und bei [65,81) das axiale Intervall. Das Modell stimmt für diese Felder in den drei genannten Fällen. Die zwei Pocket-Dateien sind eng verwandt.

**negative.** Beim Pad bleiben in CGMGeom zehn unterschiedliche Bytes in [9324,9329) und [9348,9353). Zwei float64 in der Abbildung der Mantelnaht weichen im Bereich von 10⁻¹⁹ mm voneinander ab. Die Interpretation als numerischer Fehlerterm ist offen. Die Formeln für Toleranzen und die Reihenfolge der Allokationen sind an die Beispiele angepasst.

**candidate.** Im CATPrtCont von 1ffad596 enthält [8642,8762) einen 2DCircle mit Radius 28 und dem Winkelbereich 0 bis 2π. Das zugehörige Längenobjekt [9396,9459) enthält 20. Die Skizze [7794,7950) hat drei Mitglieder. Das ist ein einzelner direkt untersuchter Pad-Fall. Das Pad überschneidet sich mit dem zuvor erzeugten Quader. Seine vollständige Topologie lässt sich deshalb nicht als Referenz für einen freistehenden Zylinder verwenden.

**Übertragung auf andere R21-Modelle.** In 36/37 Entwicklungsdateien konnte das Werkzeug die Daten für die Suche lesen. Eine Datei hatte mehrdeutige Container. Die Suche erfasst nur den vom Allokationsleser erreichten Bereich. Von 161 erkannten Schalen mit vier unterschiedlichen Flächen verwenden 138 zwei Ebenen und einen gemeinsamen Zylinderträger. Bei 72/138 erkennt der Leser je eine geschlossene Schleife pro Fläche mit 2, 2, 4 und 4 Kanten. Bei 10/72 in sechs Dateien bestätigt die enge Prüfung zusätzlich die unterstützte Orientierung, vollständige Kreisintervalle, Trägerebenen und übereinstimmende Radien. Andere Darstellungen bleiben offen. Die Auswertung zählt Vorkommen, keine unabhängigen Modelle. Eine allgemeine Abdeckung aller Zylinder lässt sich daraus nicht ableiten.

## Z1 prüfen

Der Hash in state/z1.json bezeichnet genau die ausgelieferte Datei mit 39.001 Byte. Die absoluten Bereiche sind [4999,13031) für CATPrtCont, [13894,19036) für CGMGeom und [19418,21319) für CATMFBRP. Die Skizze liegt relativ zu CATPrtCont bei [2963,3119), der Kreis bei [3811,3931), das Pad bei [3931,4295) und seine Höhe bei [4562,4625). In CGMGeom liegen der Skizzenkreis bei [3520,3575), der Zylinderträger bei [4088,4175), die beiden Stirnkreise bei [4464,4575) und das Ergebnis bei [5013,5051).

1. Der isolierte Generator verwendet nur Programmcode und die Python-Laufzeit. Der Dateizugriff wird im Versuch per Python-Audithook protokolliert. Die Identität wird beim Neuerzeugen frisch vergeben.
2. Die eigene Prüfung verfolgt ausgewählte ID- und Serienverweise, 10 Scopes, 33 Zellen, die beiden Skizzenhälften sowie das Solid mit 4 Flächen, 6 Kanten und 4 Eckpunkten. Die 56 synthetischen Maßpaare bestanden. Gegenproben mit veralteter Geometrie, falschem Radius, veränderter Orientierung und vertauschter Abstammung wurden abgewiesen.
3. catpart-parser 231d154 erkennt V5R21SP0HF0 und schreibt den Container bytegleich zurück. Diese Prüfung bewertet die äußere Struktur.
4. Open CASCADE baut aus den mit eigenem Code gelesenen Kreisbögen über zwei geschlossene Drähte einen Körper auf. STEP-Export und Rückimport liefern einen gültigen Körper mit zwei ebenen und zwei zylindrischen Flächen. Das Volumen beträgt 113.097,34 mm³. Open CASCADE hat die CATPart-Datei selbst nicht geöffnet.
5. In einer isolierten, lizenzierten CATIA-Testsitzung ohne Unternehmensressourcen zuerst Q2 und anschließend separat Z1 prüfen. Baum und Körper vor und nach Update erfassen. Bei korrekten Maßen die Höhe auf 45 mm ändern, separat speichern und erneut öffnen. Bei Warnung oder Reparaturaufforderung stoppen. Das Ergebnis des Tests ist noch offen.

### Reproduktion im Projektverzeichnis

Mit Python ab 3.11, eingerichtetem catpart-parser und für die STEP-Kontrolle CadQuery 2.7.0 ausführen. Die Zielpfade müssen neu sein. Die Referenzsuche ohne Argumente benötigt die lokalen Entwicklungsdateien aus H-020.

```sh
python -I -S tools/build_probe.py work/newZ1/Z1.CATPart
python tools/audit_z1.py work/newZ1/Z1.CATPart work/newZ1/Z1-Kontrolle.step
python -m unittest discover -s tools -p 'test_*.py'
python tools/audit_z1.py
```

Der nächste aussagekräftige Vergleich wäre ein in CATIA konstruiertes einzelnes Kreis-Pad mit identischer Lage und identischen Maßen, ergänzt um eine nur in der Höhe geänderte Kopie. Damit lassen sich die noch geschätzten Verweise und Verwaltungsfelder getrennt vom Einfluss eines vorhergehenden Körpers prüfen.
