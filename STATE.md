# catre v3 • Übergabe 14.12.2026

**Ziel** ist eine native Maßänderung, die CATIA nach dem Neuberechnen und nach erneutem Öffnen geometrisch übernimmt. Bisher ist kein nativer Schreibversuch in CATIA bestätigt. Die vorhandene API ist kein parametrischer Modellierer.

**Stand** 147 verschiedene Dev-Dateien in zwei Versuchsreihen (60 + 87). H-002 und H-003 nutzen dieselben 87. G0 bleibt offen. Kein Heldout-Lauf. G2 und G4.5 sind unbelegt. Alte PASS-Anzeigen bei übersprungenen Tests ignorieren. Das alte run_loop.sh bleibt archiviert und ungeeignet für Dauerbetrieb. Kein Hintergrundlauf. eval/ unverändert. Aktuelle Anleitungen in README.md und hypotheses/. Rohmessungen in state/. Der H-003-Leser ist nur über catre.indexed.scan_extended zugänglich, der normale Schreibpfad bleibt unverändert.

## Fortsetzung

1. Wenn Ergebnisse.csv vorliegt, die vier SHA-256 mit state/r21.json vergleichen und H-004 nach Anleitung auswerten. Rohdaten unverändert aufbewahren. Nicht aus bloßem Öffnen auf Erfolg schließen.
2. Ohne CATIA-Ergebnisse H-005 durchführen. Auf dem R21-Paar die 24 Präfix-Treffer mit dem dokumentierten Feature-Baum abgleichen. Fünf Bohrungen, aber nur ein indizierter Durchmesser. Referenzen auswerten und die Zuordnung zu jeder Bohrung gegen das Generatorskript prüfen. Keine positions- oder dateispezifischen Regeln im Produktcode.
3. Neuen Dev-Versuch auf bisher ungenutzten Teilen vorab spezifizieren. Familien nach Quelle trennen, Fehlfälle dokumentieren. Heldout bleibt gesperrt. Je Iteration Hypothese, Test, Ergebnis, Nachteil und nächsten Versuch dokumentieren. Tests ausführen, nummerierten Stand sichern.

Upstream bleibt auf 231d15444908726dcb8db1e288e9b5adbe409f4b fixiert. Nur öffentliche oder explizit freigegebene Daten. Keine Audi-Daten, Lizenzen oder Systeme. Keine CATIA-Binaries. Keine Veröffentlichung oder Weitergabe ohne Auftrag.
