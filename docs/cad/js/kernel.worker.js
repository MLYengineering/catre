// Runs the modeller beside the page.
import init from '../vendor/occt/occt.js';
import { Kernel } from './kernel.js';
import { planFor, recognise, verify, toFeatures } from './plan.js';
import * as freecad from './freecad.js';
import * as solidcraft from './solidcraft.js';
import { macroFor } from './macro.js';
import { unpacked } from './load.js';

let K, doc = null, built = null;
const ready = (async () => {
  const wasm = await unpacked(new URL('../vendor/occt/occt.wasm.gz', import.meta.url), p => postMessage({ progress: p }));
  const at = URL.createObjectURL(new Blob([wasm], { type: 'application/wasm' }));
  K = new Kernel(await init({ locateFile: () => at }));
  URL.revokeObjectURL(at);
})();

const need = () => {
  if (!built?.state.body) throw new Error('There is no solid yet.');
  if (built.state.at !== 'main' || Object.values(built.state.bodies).some(Boolean)) throw new Error('There is a second body that is not combined with the part. Add, remove or intersect it first, so that the part is one solid.');
  return built.state.body;
};
const calls = {
  async ping() { return true; },
  build({ document, upto }) {
    doc = document;
    built = K.build(doc, upto ?? doc.features.length);
    const { state, errors, parameterErrors, scope } = built, body = state.body, frames = {};
    for (const [id, s] of Object.entries(state.sketches)) frames[id] = s.frame;
    const m = K.mesh(body), others = [...Object.entries(state.bodies)].filter(([, b]) => b).map(([id, b]) => { const g = K.mesh(b); return { id, positions: g.positions, normals: g.normals, indices: g.indices, edges: g.edges, points: g.points }; });
    return { errors, parameterErrors, scope, frames, planes: state.planes, threads: state.threads, others, at: state.at, mesh: m && { ...m }, props: body ? K.props(body.shape) : null };
  },
  step({ name }) { return K.step(need().shape, name); },
  mesh({ tol }) { const m = K.mesh(need(), tol); return { positions: m.positions, indices: m.indices }; },
  plan({ simple } = {}) {
    const b = K.build(doc), bad = Object.values(b.errors)[0];
    built = b; need();
    if (bad) throw new Error(`A feature is not built: ${bad}`);
    return planFor(K, doc, b, simple);
  },
  macro() { built = K.build(doc); need(); return macroFor(K, doc, built); },
  // A STEP file as features where its solid is a stack of layers, else as one solid.
  importStep({ bytes, name }) {
    const shape = K.fromStep(bytes);
    try {
      const plan = recognise(K, shape, name), proof = verify(K, plan, shape);
      if (proof.ok) return { features: toFeatures(plan), how: 'features', count: plan.operations.length };
    } catch { /* keep the solid */ }
    return { features: [{ id: `f${Date.now().toString(36)}`, type: 'solid', name: 'Solid.1', brep: K.brep(shape) }], how: 'solid', count: 1 };
  },
  importFreecad({ bytes, name }) { return freecad.read(new Kernel(K.oc), bytes, name); },
  freecad() { if (!need()) return null; return freecad.write(K, doc, n => K.build(doc, n)); },
  importSolidcraft({ bytes }) { return solidcraft.read(new Kernel(K.oc), bytes); },
  solidcraft() { if (!need()) return null; return solidcraft.write(K, doc, n => K.build(doc, n)); },
  importPlan({ plan }) { return { features: toFeatures(plan) }; },
};

onmessage = async ({ data: { id, call, args } }) => {
  try { await ready; postMessage({ id, result: await calls[call](args || {}) }); }
  catch (e) { postMessage({ id, error: K ? K.why(e) : `The modeller did not start: ${e.message}` }); }
};
