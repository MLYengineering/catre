// The modeller of catre CAD in node, with the files the page serves.
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';

const at = p => new URL(`../../docs/cad/${p}`, import.meta.url);
const init = (await import(at('vendor/occt/occt.js'))).default, wasm = gunzipSync(readFileSync(at('vendor/occt/occt.wasm.gz')));
export const oc = await init({ instantiateWasm: (imports, ok) => { WebAssembly.instantiate(wasm, imports).then(r => ok(r.instance, r.module)); return {}; } });
export const { Kernel } = await import(at('js/kernel.js'));
export const lib = name => import(at(`js/${name}.js`));
let n = 0;
export const id = () => `e${++n}`;
export const poly = pts => { const p = pts.map(([x, y]) => ({ id: id(), type: 'point', x, y })); return [...p, ...p.map((q, i) => ({ id: id(), type: 'line', p1: q.id, p2: p[(i + 1) % p.length].id }))]; };
export const rect = (x0, y0, x1, y1) => poly([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]);
export const circle = (x, y, r) => { const c = { id: id(), type: 'point', x, y }; return [c, { id: id(), type: 'circle', c: c.id, r }]; };
export const spot = (x, y) => [{ id: id(), type: 'point', x, y, hole: true }];
export const sketch = (i, entities, support = 'XY') => ({ id: i, type: 'sketch', name: i, support, entities, constraints: [] });
