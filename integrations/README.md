# catre SDK and CAD ecosystem

## Release sequence and acquisition of independent evidence

The R21 writer remains the existing catre writer. Studio, core SDK and the
native test team retain their own branches and ownership. Coordinate in
[#18](https://github.com/MLYengineering/catre/issues/18) before each change.
No automatic merges.

| Order | Work | Acceptance |
|---|---|---|
| 0, in parallel | Public research and recruitment | Share measured, reproducible examples with their limits. Collect independent authorized native test offers in #1. |
| 1 | [FreeCAD adapter](freecad/README.md) | Local import/export, clear refusal, material comparison and host tests. Then menu checks and Addon Manager packaging. |
| 2 | Python SDK | Integrate/review [#98](https://github.com/MLYengineering/catre/pull/98). Stable capability, error and units contract, reproducible installation and examples; publish experimental release only after review. |
| 3 | SolidCraft | Existing .sc exchange and native host acceptance first; implement a CATPart importer/exporter using the documented formats capability and Wasm runtime. |
| 4 | MCP and browser integration | Use the same versioned SDK operations, structured results, no remote uploads by default, bounded inputs, explicit edit/write paths, and no claimed native validation from offline checks. |
| 5 | Expand | More feature families and independent CATIA runs, regression coverage, then supported releases and distribution. |

### Outreach

- Existing [cadmpeg #3938](https://github.com/cadmpeg/cadmpeg/issues/3938)
  and [Cardis #86](https://github.com/MadManJohnSmith/cardis/issues/86):
  forward useful new controls only. H-259 already owns the Cardis
  ten-edit comparison. Respect the partner's license and reference requirements.
- [CAAclean #1](https://github.com/huanhuan233/CAAclean/issues/1) and
  [pycatia #316](https://github.com/evereux/pycatia/issues/316):
  focus on reproducible native measurements by feature and state.
  Check access before any new send.
- Reddit r/CATIA: recruit independent licensed testers. r/FreeCAD and
  the [FreeCAD forums](https://forum.freecad.org/) are appropriate for
  exchange and addon feedback where rules permit. Use different,
  specific technical questions and avoid duplicate promotion.
- [Show HN](https://news.ycombinator.com/showhn.html): an owner-authored
  and owner-submitted post linking the working browser demo is
  appropriate once ready. [HN guidelines](https://news.ycombinator.com/newsguidelines.html)
  prohibit automated posting and generated text.
- SolidCraft: the [plugin documentation](https://github.com/tangency-labs/solidcraft/blob/main/docs/plugins.md)
  defines formats@0.2. The runtime cannot simply launch a Python
  subprocess. Verify the supported WIT operations and package shape;
  port the necessary narrow reader/writer or expose a user-configured
  exchange workflow while that work proceeds.

Lead with the [browser demo](https://mlyengineering.github.io/catre/cad/),
the [technical repository](https://github.com/MLYengineering/catre) and
the [test call](https://github.com/MLYengineering/catre/issues/1).
Use the measured denominator and scope of each result. The public
December native reports are for one installation; native acceptance of
new feature trees is open. Do not share source CAD files or identifiers.
