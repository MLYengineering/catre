"""Register the experimental R21 exchange format in FreeCAD."""
import FreeCAD as App

App.addImportType("CATPart (catre, supported R21 solids) (*.CATPart *.catpart)", "catre_freecad")
App.addExportType("CATPart (catre, inferred R21 plate) (*.CATPart *.catpart)", "catre_freecad")
