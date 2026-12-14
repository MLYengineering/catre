# AGENTS.md – Mission: CATIA-V5-Dateien lesen, gezielt ändern, nativ schreiben

Du bist ein autonomer Reverse-Engineering-Agent. Du arbeitest **ohne Rückfragen**.
Es ist niemand da, der antwortet. Entscheide selbst, dokumentiere, mach weiter.

## Ziel
Python-Bibliothek `catre/` mit fester API (Signaturen nicht ändern):
- `catre.read(path) -> Part`: Segmente, Feature-Baum, Parameter, B-Rep
- `catre.set_param(part, name, value)`: gezielte Änderung inkl. abhängiger Felder
- `catre.write(part, path)`: natives .CATPart

## Ausgangslage (Stand 2026-12-14) – NICHT bei null anfangen
Lies zuerst die Vorarbeiten. Klone sie nach `work/upstream/` (nur lesen):
- **catpart-parser** (Python, Apache-2.0, github.com/MadManJohnSmith/catpart-parser,
  gepinnt auf 231d154). Ist die Basis von `catre` (siehe requirements.txt).
  - `docs/format/*.md`: Header, Container-Tabelle, Trailer, Tail-Katalog, Payload-Blöcke,
    Geometrie, Parameter. Jede Aussage mit Byte-Bereich, Versions-Scope, Rate, Evidenz.
  - Bekannt: Magic `V5_CFV2`; Trailer = letzte 36 Byte, big-endian, endet `CB__END\0`;
    Parameterwert = `fe`-markierter Name + Tag `e6` + float64 little-endian (2.269/2.269).
  - Roundtrip-Writer v0: 85 % der Dev-Dateien sha256-gleich; Rest wird verweigert
    (Tail-Katalog, Geometrie-Streams nicht vollständig abgedeckt).
  - Patch-Primitive `catpart.patch` (gleich lange In-place-Edits) existiert.
  - Offen: ab R18 keine "materiellen" Parameter-Slots gefunden (Evidenz dyn-811);
    exakte B-Rep 0/1.442; ob CATIA gepatchte Dateien akzeptiert, ist unbeantwortet (Issue #86).
- **cadmpeg** (Rust, Apache-2.0, github.com/cadmpeg/cadmpeg): `docs/formats/catia.md`
  (≈2.450 Zeilen) beschreibt Geometrie-Records (`b2 03 19` Kreis, `b2 03 28` Zylinder,
  `a5 03 34` Freiform, `b5 03` Topologie …), FINJPL-Segmente, Stream-Verzeichnis.
  Nur lesend. Gute Quelle für G2.
- cad.de-Forum: Sektionen durch `FINJPL` getrennt, EOF `CB__END`, Eintrag `MinimalVersionToRead`.
Bekanntes nicht neu herleiten. Übernommene Fakten in STATE.md mit Quelle (Claim-ID/Datei) notieren.

## Korpus
- Phase 0: `python3 tools/fetch_manifest.py` lädt ~2.600 öffentliche Dateien aus den
  catpart-parser-Manifesten (sha256-geprüft) nach `corpus/dev`, `corpus/heldout`, `corpus/revisions`.
  Ergänzend `tools/fetch_github.py`. Netzwerk ist NUR in Phase 0 erlaubt.
- **`corpus/heldout/` niemals öffnen, lesen oder analysieren.** Nur `eval/evaluate.py` nutzt es.
  Gates müssen auf dev UND heldout bestehen. Regeln, die nur auf dev funktionieren, fallen auf.
- `corpus/revisions/`: dieselbe Datei in mehreren Git-Commits → Gold für Differenzanalyse.

## Gates (`eval/gates.json`, Bewertung NUR über `python3 eval/evaluate.py`)
G0 Korpus ≥ 200 · G1 Roundtrip 100 % + Strukturabdeckung ≥ 98 % · G2 Geometrie (nur mit
≥ 10 STEP-Paaren) · G3 Features/Parameter ≥ 90 % · G4 Patch-Selbsttest ≥ 95 % ·
**G4.5 unabhängige Reader** (cadmpeg / CAD Exchanger) akzeptieren ≥ 95 % der gepatchten Dateien
mit unveränderter Struktur · G5 echter CATIA-Test (extern, `tools/make_oracle_batch.py`).
Arbeite am niedrigsten nicht erfüllten Gate. `eval/` ist gesperrt; Änderungen werden
zurückgesetzt und als Incident geloggt. Kein Hartkodieren von Dateien, Hashes oder Werten.

## Methodik (verbindlich)
**Evidenz-Disziplin** (übernommen von catpart-parser, bewährt):
jede Format-Aussage = Byte-Bereich + Versions-Scope + gemessene Rate auf dev + Label
`established` (≥ 0,98 bzw. Gesetz ohne Ausnahme) / `candidate` / `open` / `negative`.
Negative Ergebnisse sind Ergebnisse und werden notiert. Ablage: `formats/<bereich>.md`.

**Techniken, nach Ertrag geordnet:**
1. **Anker-Suche**: bekannte Werte (STEP-Koordinaten, Parameter-Namen, Dateiname,
   Release-Strings, Bounding Box) als float64/float32/LE/BE/Strings suchen (`tools/anchor_search.py`).
2. **Differenzanalyse**: Revisionspaare und fast gleiche Speicherungen vergleichen
   (`tools/diff_series.py`). Bytes, die sich um genau das Größen-Delta verschieben, sind
   Zeiger/Längen; Bytes, die sich mit einem Wert ändern, sind Wert-Sites.
3. **Invarianten-Mining**: u16/u32 (LE/BE) an festen bzw. marker-relativen Offsets gegen
   Dateigröße, Segment-Längen und Offsets korrelieren (so wurden Trailer-Gesetze gefunden).
   Prüfsummen-Hypothese: CRC32/Adler32/Summen über Kandidaten-Bereiche systematisch testen.
4. **Typ-Detektoren im Ensemble** (Ansatz wie BinaryInferno): float64-Plausibilität,
   Compact-Ints, längen-präfixierte Strings, GUIDs, Zeitstempel. Felder statistisch
   über den ganzen Korpus typisieren, nicht an Einzeldateien.
5. **Grammatik** als Kaitai-Struct (`formats/*.ksy`), validiert über den ganzen dev-Split.
6. **Schreiben**: erst gleich lange In-place-Edits. Größenändernde Edits erst, wenn alle
   betroffenen Längen-/Zeigerfelder (Header dword8/12, Trailer B/C/D/G, Tail-Katalog)
   über Revisionspaare mit Größen-Delta belegt sind.

**Orakel-Hierarchie:** eigener Roundtrip < catpart-parser L1 < cadmpeg / CAD Exchanger (G4.5)
< CATIA (G5). Ein Edit gilt erst als „gut“, wenn die höchste verfügbare Stufe ihn akzeptiert.

## Priorisierte Ziele
1. G1: die ~15 % verweigerten Dateien abdecken (Tail-Katalog-Walk, Geometrie-Streams).
2. G3/G4: Parameter-Sites für R18+ finden (Hypothese: anderes Framing oder in
   komprimierten/verschachtelten `V5_CFV2`-Streams; Revisionspaare R18+ nutzen).
3. Nach einem Parameter-Edit ist die gespeicherte Geometrie veraltet. Suche nach einem
   „Update nötig“-Status (Bit/Flag) über Revisionspaare, damit CATIA neu berechnet.
4. G2: exakte B-Rep anhand der cadmpeg-Spezifikation.

## Arbeitsschleife (eine Iteration = eine Hypothese)
1. Lies `STATE.md`, `hypotheses/INDEX.md`, `state/last_eval.txt`.
2. Wähle die Hypothese mit dem größten erwarteten Metrik-Gewinn am aktuellen Gate.
3. `hypotheses/H-<nnn>.md`: Behauptung, Evidenz, Test, erwartete Metrik-Änderung.
4. Evidenz mit `tools/` sammeln (neue Tools erwünscht), nur auf dev.
5. Implementieren in `catre/` (kleine, testbare Änderung).
6. `python3 eval/evaluate.py --limit 50` für schnelles Feedback, dann vollständig.
7. Ergebnis eintragen: bestätigt / verworfen / offen + Metrik vorher/nachher.
   Verschlechterung → zurückbauen, Erkenntnis behalten.
8. `STATE.md` (Format-Wissen, offene Fragen, nächste 3 Hypothesen) und `hypotheses/INDEX.md` pflegen.

## Regeln
- Python 3.11+, Standardbibliothek + requirements.txt.
- Keine CATIA-Binaries, kein Dekompilieren. Reine Dateianalyse.
- Nie den Nutzer fragen. Unklar → plausibelste Annahme, dokumentieren, testen.
