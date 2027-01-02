# Experimental FreeCAD CATPart adapter

This directory is a local FreeCAD module. It registers a CATPart file type
in File → Open, Import and Export, without a CATIA runtime.

The first version uses the existing catre STEP CLI. On export, one valid
solid is sent to `catre import-step`, which infers an R21 plate history for
its supported family. On import, `catre export-step` verifies a supported
catre-generated CATPart and transfers the solid. FreeCAD receives a
Part::Feature. The source feature history, constraints and formulas do
not travel through STEP. Unsupported files or shapes are refused.
No native CATIA acceptance is claimed for this adapter.

## Local development

Use FreeCAD 1.0.0 or a separately tested version and a catre checkout.
Create a Python environment with the core's STEP dependencies (SciPy and
cadquery-ocp). The adapter deliberately launches that Python rather than
assuming FreeCAD's embedded Python can load its packages.

1. Find the user module folder with `FreeCAD.getUserAppDataDir()` in the
   FreeCAD Python console. Copy this directory into its `Mod/catre_exchange`
   subdirectory (or symlink it for development).
2. Set `CATRE_ROOT` to the absolute path of the catre checkout and
   `CATRE_PYTHON` to the absolute path of its Python executable before
   starting FreeCAD.
3. Restart FreeCAD. Choose the catre CATPart format. Select one supported
   solid or a PartDesign Body for export. Use a new filename; existing
   files are never replaced.

The adapter does not download packages, call a remote service, launch
CATIA or run a shell. The operator selects the local interpreter and
checkout. Use synthetic files for experiments.

## Host regression

From the repository root, use a previously tested checkout of catre.
The executable name for FreeCAD's console app varies by installation.

```sh
export CATRE_ROOT="$PWD"
export CATRE_PYTHON="$(command -v python3)"
export CATRE_TEST_FOLDER="$(mktemp -d)/run"
freecadcmd integrations/freecad/test_host.py
```

Require the line `PASS FreeCAD adapter`. FreeCADCmd can emit an exception
and still return status zero. Tested in FreeCAD 1.0.0 on Linux at
[8db218b](https://github.com/MLYengineering/catre/tree/8db218bed0112a206448d51f376708265183f20b).
The synthetic through-Hole part returned with zero subtractive material
difference in both directions. The mirror has the same volume but
603.185789 mm³ of material difference. Existing files are protected,
and malformed input is refused without creating a document.

The host regression calls the adapter directly. Menu registration,
installation via Addon Manager, Windows/macOS compatibility, arbitrary
CATParts and CATIA regeneration remain open.

Next: package a modern namespaced addon using the
[official FreeCAD layout](https://www.freecad.org/dev/academy/topics/layout/),
after the SDK contract stabilizes. Use the direct feature exchange where
it is demonstrated to preserve intended editing behavior; keep the STEP
route clearly marked as inference.
