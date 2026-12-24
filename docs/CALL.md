# Call for CATIA V5 testers

[Run the macro](TWIN.md) · [Test the generated part with a macro](ACCEPT.md) · [Seven parts in one run, from a plain block](LADDER.md) · [The same test by hand](CATIA-TESTING.md#circle-test) · [Conditions](CATIA-TESTING.md#before-opening-a-file) · [Shared test thread](https://github.com/MLYengineering/catre/issues/1)

Drafts for a forum or community post. The project owner posts them. Adapt the length to the rules of each community and answer replies yourself. Post each text once per community.

## English, for example r/CATIA, r/cad, Eng-Tips or the COE forum

**Title.** Open-source CATPart writer needs one macro run in CATIA V5. About five minutes, and no file from us is opened.

catre is an open-source Python project that writes native CATIA V5 parts without CATIA. An early generated plate reportedly opened with the right feature tree and volume, and failed at the first edit. For the current files we have no CATIA result yet. Whether a designer can keep editing them is a question only CATIA can answer, and we need independent runs.

**The small ask.** Run one readable macro in an empty CATIA V5 session. It builds a 140 × 80 × 16 mm plate with an R15 pocket, saves nine small parts into an empty folder you choose, and writes a text report with volumes and update flags. It opens no file from us, changes no setting and deletes nothing. Paste the report into our test thread. R21 is ideal. Any V5 release helps.

**The bigger ask.** Let a second macro open our generated part. It changes the pocket radius from 15 to 18, updates, saves a copy, reopens it and measures, and writes each step into a text report. This file was not written by CATIA, so CATIA may refuse it or crash. A failure at the first step is as useful as a success.

**Honest status.** The macro has not run in CATIA yet. You may be the first, and it may stop at the first call. Use a seat you are allowed to use for this, with no other document open and outside PLM. Text reports only, no company data.

Macro and steps: https://github.com/MLYengineering/catre/blob/main/docs/TWIN.md
Edit test: https://github.com/MLYengineering/catre/blob/main/docs/CATIA-TESTING.md
Results: https://github.com/MLYengineering/catre/issues/1

## Deutsch, zum Beispiel cad.de oder eine CATIA-Gruppe

**Titel.** Open-Source-Projekt schreibt CATParts ohne CATIA. Wer lässt einmal ein Makro in CATIA V5 laufen? Etwa fünf Minuten, es wird keine fremde Datei geöffnet.

catre ist ein quelloffenes Python-Projekt, das native CATIA-V5-Teile ohne CATIA erzeugt. Eine frühe erzeugte Platte öffnete laut Rückmeldung mit richtigem Strukturbaum und Volumen und scheiterte bei der ersten Änderung. Für die aktuellen Dateien liegt noch kein CATIA-Ergebnis vor. Ob ein Konstrukteur sie weiterbearbeiten kann, lässt sich nur in CATIA klären, und dafür brauchen wir unabhängige Läufe.

**Die kleine Bitte.** Ein lesbares Makro in einer leeren CATIA-V5-Sitzung ausführen. Es baut eine Platte 140 × 80 × 16 mm mit einer Tasche R15, speichert neun kleine Teile in einen leeren Ordner eurer Wahl und schreibt einen Textbericht mit Volumen und Aktualisierungsstatus. Es öffnet keine Datei von uns, ändert keine Einstellung und löscht nichts. Den Bericht bitte in unseren Test-Thread kopieren. R21 ist ideal, jedes V5-Release hilft.

**Die größere Bitte.** Ein zweites Makro unser erzeugtes Teil öffnen lassen. Es ändert den Taschenradius von 15 auf 18, aktualisiert, speichert eine Kopie, öffnet sie wieder, misst nach und schreibt jeden Schritt in einen Textbericht. Diese Datei hat nicht CATIA geschrieben, CATIA kann sie also ablehnen oder abstürzen. Ein Abbruch beim ersten Schritt ist genauso wertvoll wie ein Erfolg.

**Ehrlicher Stand.** Das Makro ist noch nie in CATIA gelaufen. Ihr seid womöglich die Ersten, und es kann beim ersten Aufruf stehen bleiben. Bitte nur auf einem Platz, den ihr dafür nutzen dürft, ohne andere geöffnete Dokumente und außerhalb von PLM. Nur Textberichte, keine Firmendaten.

Makro und Schritte: https://github.com/MLYengineering/catre/blob/main/docs/TWIN.md
Änderungstest: https://github.com/MLYengineering/catre/blob/main/docs/CATIA-TESTING.md
Ergebnisse: https://github.com/MLYengineering/catre/issues/1
