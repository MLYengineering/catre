# What catre CAD loads

The page loads nothing from other servers. These files are copies of published
packages. They keep their own licenses and are not covered by the license of catre.
`.wasm.gz` is the file of the package, compressed with `gzip -9n`. Unpacked it is
the original, byte for byte.

| File | Source | License | SHA-256 |
|---|---|---|---|
| `occt/LICENSE` | the same package |  | `20c17d8b8c48a600800dfd14f95d5cb9ff47066a9641ddeab48dc54aec96e331` |
| `occt/occt.js` | replicad-opencascadejs 1.2.1, dist/replicad_single.js | LGPL-2.1 with the Open CASCADE exception | `465b68c209b416396857fad30a6e33e7f5407907373cfe240c194af6d80c4a1d` |
| `occt/occt.wasm.gz` | the same package, dist/replicad_single.wasm, gzipped | LGPL-2.1 with the Open CASCADE exception | `3f1c80c7cb3968b12dd22f9eaa5c89a5c04c417dbf06a126fc04ce726bc38597` |
| `pyodide/numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl` | NumPy 2.4.6 wheel of Pyodide 314.0.8 | BSD-3-Clause | `a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf` |
| `pyodide/pyodide-lock.json` | Pyodide 314.0.8, cut down to numpy | MPL-2.0 | `90d8eb74afc0b259c11a08475f0b6fede4814a2d7e7660321a01418b02e9c6d1` |
| `pyodide/pyodide.asm.mjs` | pyodide 314.0.8 (npm) | MPL-2.0 | `22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972` |
| `pyodide/pyodide.asm.wasm.gz` | the same package, pyodide.asm.wasm, gzipped | MPL-2.0 | `8abc9cb4f3d978a73676a7fd367b21659d10364e399f36b49eda267ffe852680` |
| `pyodide/pyodide.mjs` | pyodide 314.0.8 (npm) | MPL-2.0 | `1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70` |
| `pyodide/python_stdlib.zip` | the same package | PSF-2.0 | `2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28` |
| `pyodide/scipy-delaunay.zip` | SciPy 1.18.0 wheel of Pyodide 314.0.8, cut down to `scipy.spatial.Delaunay`, with Qhull. Two small stand-in modules replace LAPACK lookups that Delaunay does not use | BSD-3-Clause, Qhull | `3eb33d72f79761f80b3b9ce18a71dad01cbf04170e9f09ee84b241b4638eba6d` |
| `three/LICENSE` | three 0.180.0 |  | `bfe119ea4fd413f5f7ca3fcd63adb0c4a073ed39daa2fe7d3e6b769e21272601` |
| `three/three.core.min.js` | three 0.180.0, build | MIT | `61ba0df005b05991361d040d8ff670e1aadfd0ce7aeebd1fdb0725957a8957de` |
| `three/three.module.min.js` | three 0.180.0, build | MIT | `e2b5ee6bccd38fd6d8a2428546b83c5f2426d84b152ef82be8055556e3b40eb6` |

Sources: [replicad-opencascadejs](https://www.npmjs.com/package/replicad-opencascadejs),
[Open CASCADE](https://github.com/Open-Cascade-SAS/OCCT), [three](https://github.com/mrdoob/three.js),
[Pyodide](https://github.com/pyodide/pyodide), [NumPy](https://github.com/numpy/numpy),
[SciPy](https://github.com/scipy/scipy), [Qhull](http://www.qhull.org/). The modeller is a separate file, so it
can be replaced by another build of the same interface.
