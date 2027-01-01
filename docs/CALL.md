# Help verify editable CATIA V5 parts

[Current evidence](NATIVE-RUN-2.md) · [Combined plan](ROADMAP.md#next-combined-test) · [Conditions](CATIA-TESTING.md#before-opening-a-file) · [Offer a second installation](https://github.com/MLYengineering/catre/issues/1) · [Offline comparison](../examples/interop/README.md#hole-position-before-and-after-conversion)

These drafts replace the December request for a first macro run. The project owner can adapt them to a community’s rules. Keep results together in catre. Wait for the coordinated package before testing.

## English

**Can you help repeat a CATPart edit on a second CATIA V5 installation?**

catre is an open-source Python project that writes CATPart files without a running CATIA installation. On one V5R21 SP0 installation a tester edited a generated pocket from R15 to R18 mm. The new shape survived Update, save and a restart. A second session there confirmed 31 of 32 generated edits. A separate copy problem stopped all six trials on CATIA-created files before they opened.

We need an independent installation and a test of a CATIA-created part changed externally. If you have permission to run such tests, please offer just the release and service pack in [issue #1](https://github.com/MLYengineering/catre/issues/1). Wait for the combined package. Experimental files can cause warnings or a crash. Use an empty session outside PLM and production work, with fresh copies. Stop on the first warning. Share redacted measurements only.

Without CATIA, you can [compare two hole sketches](../examples/interop/README.md#hole-position-before-and-after-conversion). Both holes are in the same place. Can your reader tell which one has positioning dimensions?

## Deutsch

**Wer kann eine CATPart-Änderung auf einer zweiten CATIA-V5-Installation prüfen?**

Das Open-Source-Projekt catre schreibt CATParts mit Python ohne laufendes CATIA. Auf einer V5R21-SP0-Installation änderte ein Tester den Taschenradius eines erzeugten Teils von 15 auf 18 mm. Die Geometrie blieb nach Aktualisieren, Speichern und Neustart erhalten. Ein zweiter Test auf derselben Installation bestätigte 31 von 32 Änderungen an erzeugten Teilen. Bei sechs Versuchen mit ursprünglich in CATIA erstellten Dateien scheiterte das Kopieren schon vor dem Öffnen.

Wir suchen eine zweite Installation und möchten eine extern geänderte CATIA-Datei prüfen. Wer solche Tests durchführen darf, nennt bitte zunächst nur Release und Service Pack in [Issue #1](https://github.com/MLYengineering/catre/issues/1) und wartet auf das gemeinsame Testpaket. Experimentelle Dateien können Warnungen oder Abstürze auslösen. Bitte nur mit frischen Kopien in einer leeren Sitzung außerhalb von PLM und produktiven Projekten testen. Bei der ersten Warnung abbrechen und nur anonymisierte Messwerte teilen.

Auch ohne CATIA könnt ihr [zwei Bohrungsskizzen vergleichen](../examples/interop/README.md#hole-position-before-and-after-conversion). Beide Bohrungen liegen an derselben Stelle. Erkennt euer Reader, welche Skizze Abstandsmaße enthält?
