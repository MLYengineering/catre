# Verweise vom Feature zur erzeugten Fläche

Stand 14.12.2026. Nur Entwicklungssatz V5R21. Alle Intervalle sind halboffen. Die ZIP-Dateien für den externen Test blieben unverändert.

## H-019 • Ausgangsdaten

35 verschiedene R21-Dokumente aus der bisherigen Entwicklungsauswahl und zwei weitere, per SHA-256 geprüfte Dev-Dateien. Die beiden Ergänzungen sind im Manifest des [catpart-parser](https://github.com/MadManJohnSmith/catpart-parser) bei 231d154 zu finden. Unter work/h019 liegt je eine lokale Kopie mit SHA-256 als Dateistamm. Die [Testdaten von CAAclean](https://github.com/huanhuan233/CAAclean/tree/main/3DjiexiCAA/tests/caa_completion) beinhalten 540d2d33 (analytische Elemente) und 67b37d06. Die Prozedur BuildNegative im [Generator](https://github.com/huanhuan233/CAAclean/blob/main/3DjiexiCAA/tests/caa_completion/generators/generate_advanced_fixtures.vbs) erzeugt für 67b37d06 zwei Punkte und eine Linie. Die SHA-256 im zugehörigen NEGATIVE-01_A/manifest.json stimmt überein. Im Bereich [14668,15820) finden wir sechs Scopes, darunter die drei Ebenen. Ein echtes neu gespeichertes Leerteil bleibt offen.

## H-020 • Befund und Grenzen

**candidate**. Die CAA-Dokumentation erklärt [die vier Hauptcontainer](https://library.plmcoach.com/caadoc/online/CAAMmrTechArticles/CAAMmrStructurePartDoc.htm) und [Generic Naming](https://www.maruf.ca/files/caadoc/CAAMmrTechArticles/CAAMmrGenericNaming.htm). Das zweite Dokument beschreibt die Herkunft einer Seitenfläche aus einer Skizzenlinie. Die untenstehenden Bytes sind eigene Messungen. Für A/B-Frames und Allokationskennungen verwenden wir die Beschreibung aus [cadmpeg, Abschnitte 3 und 6](https://github.com/cadmpeg/cadmpeg/blob/8990143fc3ebbd44343fde4b3e34f1cc4818b9c2/docs/formats/catia.md), CC BY 4.0, mit eigener Implementierung und engerem Umfang.

- Der catpart-parser liefert die Container-UIDs. Nach dem UTF-16LE-Namen Cont_… im äußeren Katalog enthält das Feld [+84,+85) die Zahl k der Abschnitte. Pro j ab 0 folgen ab +85+20j fünf u32 BE. Geprüft werden Start, zwei übereinstimmende Längen und relativer Beginn. Die Gesamtlänge muss mit [+13,+17) übereinstimmen. 36/37 eindeutige Sätze, davon 19 mit mehreren CGM-Abschnitten. Bei allen 36 stimmt [1,5) LE im CGM mit der logischen Länge minus 5 überein. 8e8500b1 enthält zwei Paare von CGMGeom und CATMFBRP. Der Leser lehnt eine automatische Auswahl ab.
- Die CATMFBRP-Tabelle beginnt bei +7 mit einem u32 LE für die Anzahl der Scopes. Pro Record folgen Typ u16, ID u32, Nutzlänge u32, Nutzdaten. Direkt danach folgt die zweite Gruppe nach demselben Schema. Die erste Gruppe trägt Typ 2 und die zweite Typ 3. Je Datei stehen Start, Länge und relatives Ende in state/h020.csv. 33/37 begrenzte Präfixe. Drei abweichende Body-Verweise bei 09184fd7, 3aa1c5cf und 852f2516 werden abgelehnt. Die Folgetabellen bleiben ungedeutet.
- Im Typ 2 ab Nutzdatenbeginn stehen die administrative Zeitinformation [1,9), Feature-Seriennummer [11,15), Flag [15,16), Knotenzahl n [16,20), anschließend n u32. Bei q=20+4n steht die Body-Kennung in [q+6,q+10). 5.432/5.440 Treffer bei der Seriennummer im Teilstrom, acht Abweichungen bei 17dca565 und dcf614b9. Für 4.735/5.440 erreicht der Decoder eine CGM-Allokation der Klasse 0x5b. Teilweise ausgewertete CGM-Ströme und weitere Ergebnistypen sind möglich. Eine gleiche Nummer ist nur ein struktureller Hinweis.
- Bei Typ 3 stehen der besitzende Scope in [0,4), die Vorgängerzahl in [4,6) und die Vorgänger ab +6. Alle 39.347 erfassten Knoten haben auflösbare Besitzer und Vorgänger. Bei abschließender Markierung 01 00 04 00 in [-9,-5) wird [-5,-1) als Allokation getestet. 3.783 Treffer für 0x5d, 12.786 für 0x5e, 19.908 für 0x5f. Daraus folgt keine allgemeine Geometrieabdeckung.

## Erzeugte Ausschnitte

Drei Entwicklungsdateien aus zwei Modellreihen. 1ffad596 hat einen ersten Block mit 120 × 70 × 12 mm. 99d71f79 und 51298718 enthalten denselben gespeicherten ersten Block mit 180 × 100 × 25 mm. Es handelt sich um Anpassung an bekannte Beispiele, ohne unabhängige Validierung. Die beiden Revisionen haben bytegleiche Ströme für CGMGeom und CATMFBRP. Der erste Pad-Wert beträgt in der zweiten Revision bereits 27 mm.

| Logischer Strom | Bereich | Ergebnis bei den drei Dateien |
|---|---|---|
| CATMFBRP | [11,651) | 10 Scopes bytegleich erzeugt |
| CATMFBRP | [2189,3576) bzw. bei den Revisionen [4755,6142) | 37 Knoten bytegleich erzeugt |
| CGMGeom | [4660,5018) | 4 Seitenebenen und obere Ebene aus den gespeicherten Maßen erzeugt |
| CGMGeom | [7439,7463) | sechs float32-Grenzen stimmen mit ±0,1 mm Zugabe überein |

Die Rekonstruktion benutzt die Seriennummern der Spezifikation, zehn Zeitpaare und die Folge der CGM-Allokationen. Die Zählerlücke vor dem Skizzenträger ist an diese Familie angepasst. Die Knoten 50–53 des Pads zeigen in umgekehrter Reihenfolge auf die Skizzenknoten 43–46. 48 und 49 haben keinen direkten Vorgänger. Die Zuordnung zu oben und unten ist offen. Der Ebenenschreiber hat fünf Flächenbeschreibungen reproduziert. Das vollständige Volumen einschließlich Randkurven und Schleifen, die Fortschreibung der Namen und CATIA-Akzeptanz bleiben offen.

## Wiederholung

```sh
export PYTHONPATH="$PWD/work:$PWD/tools:$PWD/work/upstream/src:$PWD"
python tools/audit_scope.py
python tools/audit_scope.py work/trial9/Testteile/*.CATPart work/probe9/Q1.CATPart
python -m unittest discover -s tools -p 'test_*.py'
```

Der erste Aufruf benötigt die 37 Dev-Dateien. Der Einzeltest ist auf die vorhandene erste Rechteckextrusion ausgelegt. Eine neue CATIA-Version kann denselben Aufbau anders speichern. Die sechs Versuchsdateien sind mit ihren Hashes in state/r21_scope_trials.json erfasst. Der Bericht misst nur den ersten Block, keine Gesamtmaße nach Folgefeatures. Bei Q1 enthält er ausschließlich die Spezifikation und die zwei fehlenden untersuchten Container. Weitere fehlende Container liegen außerhalb des Prüfbereichs.
