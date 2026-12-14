# catre • Stand 14.12.2026, Vorbereitung des externen Versuchs

Ziel bleibt das vorlagenfreie Erzeugen eines nativen, in CATIA editierbaren Bauteils. H-014 erzeugt die inneren R21-Tabellen für einen Quader. H-015 schreibt gleich lange Bereiche in einen vorhandenen Container. v9 im Sinne eines vollständigen neuen Dokuments ist noch offen. H-016 prüft zuerst die Aktualisierbarkeit vorhandener Teile. Keine Audi-Daten, -Lizenzen oder -Rechner.

29 Tests bestanden mit lokalem Upstream und den öffentlichen Beispielen. Das unveränderte Bewertungstool sah bei --limit 50 nur 20 Dev-Dateien. G0 bleibt offen. Kein Heldout-Lauf oder externes Leserorakel. Die fünf R21-Testdateien haben bisher ausschließlich lokale Prüfungen bestanden. Siehe formats/stream.md.

## Nächste Schritte

1. H-016 anhand des Prüfblatts auswerten. Zuerst 01_B, dann 02_H und 03_Q. 04_O und 05_P sind eine zweite, separate Vergleichsgruppe.
2. Wenn freigegebene Referenzen verfügbar sind, das leere Part R0 und die Ein-Pad-Teile R1 bis R3 vergleichen. Dokumentidentität, Folgeobjekte, Verzeichnis, B-Rep und Aktualisierungsstatus getrennt betrachten. Bei einer anderen CATIA-Version zunächst das Layout prüfen.
3. Den ersten vorlagenfreien Dokumentversuch nur bei belegten Längen, Verweisen und Ergebnisanforderungen erzeugen. Das Öffnen und der Editiertest dieses Dokuments bleiben das Ziel von v10.

# catre v6 • 14.12.2026

**Gesamtziel** bleibt ein neues parametrisches CATPart ohne Vorlage und ohne CATIA zur Erzeugung. Maßstab ist ein in CATIA editierbares, aktualisierbares und nach dem Speichern erneut öffnendes Bauteil. Der Quader ist der erste Testfall.

H-012 und H-013 verbinden im experimentellen Fragment den PartBody mit Skizze und Pad sowie die Skizze mit der XY-Ebene. Objektabschnitt 7c04 und Referenzabschnitt 7c08 mit lokalem Wörterbuch. 24 Tests bestanden. Gegenproben und Geltungsbereich siehe formats/assembly.md. Kein vollständiger Container oder CATIA-Test. Die reguläre API und eval/ bleiben unverändert. Der Basistest mit --limit 50 erfasste 20 Dev-Dateien, 20 unveränderte Roundtrips, kein externes Orakel. G0 bleibt offen. Der Basistest bewertet den neuen Generator nicht.

## Nächste Etappen

1. **H-014** soll den Abschnitt 7c0c vor den Objekten und 7c0b nach den Verweisen erklären. Zuerst Anzahl und Reihenfolge mit Typen und Objekten vergleichen. Konstruktion der gesamten Spezifikationsfolge eines Ein-Pad-Teils prüfen.
2. **H-015** soll dann Dokument-IDs, Abschnittsverzeichnis, Größen und Trailer verbinden. Zunächst einen Minimalcontainer gegen öffentliche Leer- und Ein-Pad-Beispiele prüfen. Die Längen erst bei nachgewiesenen Regeln verändern.
3. **H-016** soll den Bedarf an gespeicherter Ergebnisgeometrie klären. Der aussagekräftigste externe Versuch ist ein neuer Quader mit genau einer Skizze und einem Pad. Öffnen, Höhe ändern, aktualisieren, messen, speichern und erneut öffnen. Keine Audi-Ressourcen.

# catre v5 • 14.12.2026

**Gesamtziel** ist die Konstruktion neuer Bauteile direkt im nativen CATIA-V5-Format, ohne CATIA zur Erzeugung und ohne Eingabeteil. Ein Bauteil gilt als erfolgreich, wenn CATIA es ohne Reparatur öffnet, die Skizze samt Features editierbar ist und ein geändertes Maß nach Update, Speichern und Wiederöffnen die erwartete Geometrie ergibt. Bestehende Teile zu ändern ist ein Forschungswerkzeug auf diesem Weg.

H-010 und H-011 liefern einen ersten experimentellen Generator für 38 R21-Objekte. Eingrenzung und negative Kontrolle in formats/block.md. Ein vollständiger Dokumentcontainer fehlt. 16 Tests bestanden, darunter 100 synthetische Parametersätze und drei STEP-Prüfungen. Der unveränderte Evaluator sah mit --limit 50 nur 20 Dev-Dateien, kein externes Orakel und keine STEP-Paare. G0 bleibt offen. Der Evaluator bewertet keine Neuerzeugung. Keine Hochrechnung aus den vorherigen Gates.

## Nächste Etappen

1. H-012 soll den Verweis SketchSupport → GenerElts bis zur erzeugten XY-Ebene schließen. Referenzebenen, PartBody und Zuordnung der Skizze untersuchen. Nicht dekodierte Objekte und implizite Verweise getrennt erfassen.
2. H-013 soll die Verwaltung der IDs und Tabellen für einen einzigen Body mit einem Pad rekonstruieren. Unterschiede zwischen aktuellen und ausstehenden Ergebnissen getrennt testen.
3. H-014 soll die Spezifikation in einen vollständigen neu erzeugten Container integrieren. Ergebnisdaten und Update-Verhalten bleiben offene Forschungsfragen. Erste externe Prüfung mit einem leeren Teil und einem einzelnen Quader. Erst danach weitere Features wie Bohrungen.

H-008 und H-009 bleiben nachgeordnet. Kein Eingriff in die reguläre Schreib-API oder in eval/. Keine Audi-Ressourcen. Keine CAD-Originale im Repository.

# catre v4 • Übergabe 14.12.2026

Ziel ist eine maßgenaue, in CATIA neu berechnete und wieder speicherbare native Änderung. Kein eigener CATIA-Lauf. H-005 und H-007 liefern Indizien. Die Testkopien enthalten das bisherige geometrische Ergebnis. Nur öffentliche Dev-Dateien wurden untersucht. Keine Audi-Daten oder -Systeme.

147 Teile aus früheren Versuchen. Keine 149 zusätzlichen Downloads für H-006. Kein Heldout-Lauf. G0 bleibt offen. Übersprungene G2 und G4.5 sind unbelegt. Die ursprüngliche Schleife bleibt deaktiviert. eval/ unverändert. Kein Dauerbetrieb. Git-Tags v3 und v4. Rohdaten sind getrennt und nicht Teil des Git-Verlaufs.

## Nächste Schritte

1. H-008 offline. Die 21 fehlenden Durchmesser und die drei verlorenen Trefferdateien analysieren. Verweiscodes c4/d4, fehlende IDs und doppelte Ziele getrennt zählen. Keine Zuordnung nur nach Wert, Offset oder Reihenfolge. Skripte und Tests siehe README.md.
2. H-009 offline. Auf dem R21-Paar die indirekten Beziehungen zwischen Skizze und Punkt überprüfen. Die bisherige XY-Zuordnung benötigt die lokale Reihenfolge. Gleiche Durchmesser an verschiedenen Positionen als Kontrolle nutzen.
3. Sobald die CATIA-Ergebnisse vorliegen, H-004 und H-007 kontrolliert prüfen. Zuerst A/B, dann C/D, E/F und G/H. Ohne CATIA keine Aussage über erfolgreiche Updates.
4. Eine neue Stichprobe nur in einer eigenständigen G0-Beschaffungsphase. Pro Iteration Einzelergebnisse, Tests und negative Befunde versionieren. Den alten Reader erhalten, solange Fälle verloren gehen.

Upstream 231d15444908726dcb8db1e288e9b5adbe409f4b bleibt fixiert.
