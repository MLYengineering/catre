# catre v4 • Übergabe 14.12.2026

Ziel ist eine maßgenaue, in CATIA neu berechnete und wieder speicherbare native Änderung. Kein eigener CATIA-Lauf. H-005 und H-007 liefern Indizien. Die Testkopien enthalten das bisherige geometrische Ergebnis. Nur öffentliche Dev-Dateien wurden untersucht. Keine Audi-Daten oder -Systeme.

147 Teile aus früheren Versuchen. Keine 149 zusätzlichen Downloads für H-006. Kein Heldout-Lauf. G0 bleibt offen. Übersprungene G2 und G4.5 sind unbelegt. Die ursprüngliche Schleife bleibt deaktiviert. eval/ unverändert. Kein Dauerbetrieb. Git-Tags v3 und v4. Rohdaten sind getrennt und nicht Teil des Git-Verlaufs.

## Nächste Schritte

1. H-008 offline. Die 21 fehlenden Durchmesser und die drei verlorenen Trefferdateien analysieren. Verweiscodes c4/d4, fehlende IDs und doppelte Ziele getrennt zählen. Keine Zuordnung nur nach Wert, Offset oder Reihenfolge. Skripte und Tests siehe README.md.
2. H-009 offline. Auf dem R21-Paar die indirekten Beziehungen zwischen Skizze und Punkt überprüfen. Die bisherige XY-Zuordnung benötigt die lokale Reihenfolge. Gleiche Durchmesser an verschiedenen Positionen als Kontrolle nutzen.
3. Sobald die CATIA-Ergebnisse vorliegen, H-004 und H-007 kontrolliert prüfen. Zuerst A/B, dann C/D, E/F und G/H. Ohne CATIA keine Aussage über erfolgreiche Updates.
4. Eine neue Stichprobe nur in einer eigenständigen G0-Beschaffungsphase. Pro Iteration Einzelergebnisse, Tests und negative Befunde versionieren. Den alten Reader erhalten, solange Fälle verloren gehen.

Upstream 231d15444908726dcb8db1e288e9b5adbe409f4b bleibt fixiert.
