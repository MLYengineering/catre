// Runs the modeller beside the page.
import init from '../vendor/occt/occt.js';
import { neutral } from './neutral.js';
import { Kernel } from './kernel.js';
import { settle, imported } from './settle.js';
import { tied } from './ties.js';
import { driven } from './formulas.js';
import { planFor, recognise, verify, toFeatures } from './plan.js';
import { loose } from './planes.js';
import * as freecad from './freecad.js';
import * as solidcraft from './solidcraft.js';
import { macroFor } from './macro.js';
import { views } from './drawing.js';
import { unpacked } from './load.js';

let K, doc = null, built = null;
const ready = (async () => {
  const wasm = await unpacked(new URL('../vendor/occt/occt.wasm.gz', import.meta.url), p => postMessage({ progress: p }));
  const at = URL.createObjectURL(new Blob([wasm], { type: 'application/wasm' }));
  K = new Kernel(await init({ locateFile: () => at }));
  URL.revokeObjectURL(at);
})();

const solids = (b = built) => { const all = b ? K.solids(b.state) : []; if (!all.length) throw new Error('There is no solid yet.'); return all; };
// For a file that holds the PartBody only.
const apartFrom = (what, b) => solids(b).every(([id]) => id === 'main') ? null : `${what} holds the PartBody only, and this design has other bodies that no operation took. Add, remove or intersect them first. STEP, FreeCAD and the CATIA macro keep the bodies apart.`;
const calls = {
  async ping() { return true; },
  build({ document, upto }) {
    doc = document;
    built = K.build(doc, upto ?? doc.features.length);
    const { state, errors, parameterErrors, scope } = built, all = K.solids(state), frames = {};
    for (const [id, s] of Object.entries(state.sketches)) frames[id] = s.frame;
    // All bodies are shown and measured together. `cog` is the middle of the one that is worked on.
    return { errors, parameterErrors, scope, frames, planes: state.planes, threads: state.threads, at: state.at, bodies: all.map(([id]) => id), cog: state.body ? K.props(state.body.shape).cog : null, mesh: K.meshes(all), props: all.length ? K.props(K.together(all.map(([, b]) => b)), true) : null };
  },
  step({ name }) { return K.step(K.together(solids().map(([, b]) => b)), name); },
  mesh({ tol }) { const m = K.meshes(solids(), tol); return { positions: m.positions, indices: m.indices }; },
  // `upto` features are shown, because the work object stands there. All are written, and the file says which one it is.
  plan({ simple, upto } = {}) {
    const b = K.build(doc), bad = Object.values(b.errors)[0];
    built = b; solids(b);
    if (bad) throw new Error(`A feature is not built: ${bad}`);
    return planFor(K, upto ? { ...doc, current: doc.features[upto - 1]?.id } : doc, b, simple);
  },
  // The finished shape as plain data, for a CATPart with one solid and no feature.
  neutral() {
    const all = solids(K.build(doc)).flatMap(([, b]) => K.explore(b.shape, 'SOLID')); if (all.length !== 1) throw new Error(all.length ? `the part has ${all.length} separate pieces, and a file of this kind holds one` : 'there is no solid yet');
    const { volume, area, cog } = K.props(all[0], true); return { ...neutral(K, all[0]), volume, area, centre: cog };
  },
  // The part as a drawing sees it, all bodies together. A thread has the name it got in its hole.
  drawing(how) {
    built = K.build(doc); const all = solids(); if (!all.length) throw new Error('there is no solid yet'); const shape = all.length > 1 ? K.together(all.map(([, b]) => b)) : null, body = shape ? { shape, names: K.faces(shape).map((_, i) => `${i}`) } : all[0][1];
    return views(K, body, { ...how, threads: built.state.threads.map(q => ({ ...q, designation: doc.features.find(f => f.id === q.id)?.thread?.designation })) });
  },
  macro() { built = K.build(doc); solids(); return macroFor(K, doc, built); },
  // The solid a CATPart stores: as features where it is a stack of layers, else as one solid.
  importSolid({ data, name }) {
    const shape = K.fromFaces(data);
    try { const plan = recognise(K, shape, name), proof = verify(K, plan, shape); if (proof.ok) return { features: toFeatures(plan), how: 'features', count: plan.operations.length, volume: data.volume }; } catch { /* keep the solid */ }
    return { features: [{ id: `f${Date.now().toString(36)}`, type: 'solid', name: 'Solid.1', brep: K.brep(shape) }], how: 'solid', count: 1, volume: data.volume };
  },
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
  freecad() { solids(K.build(doc)); return freecad.write(K, doc, n => K.build(doc, n)); },
  importSolidcraft({ bytes }) { return solidcraft.read(new Kernel(K.oc), bytes); },
  solidcraft() { const more = apartFrom('A SolidCraft file from here', K.build(doc)); if (more) throw new Error(more); return solidcraft.write(K, doc, n => K.build(doc, n)); },
  importPlan({ plan, data, mesh }) {
    const k = new Kernel(K.oc); let solid = null; k.stored = K.stored;
    if (data) try { solid = k.fromFaces(data); } catch { /* it was said where it was opened */ }
    const r = settle(k, plan, solid, loose, data?.bodies, mesh);
    const t = plan.sketches ? tied(r.features, Object.fromEntries(Object.entries(k.build({ features: r.features, parameters: [] }).state.sketches).map(([id, s]) => [id, s.frame])), plan) : { features: r.features, taken: 0, left: 0, places: {} };
    const d = plan.parameters || plan.relations ? driven(t.features, plan, t.places) : { features: t.features, parameters: [], taken: 0, left: plan.formulas || 0 };
    return { features: d.features, parameters: d.parameters, driven: d.taken, undriven: d.left, tied: t.taken, untied: t.left, imported: imported(plan), why: Object.values(r.errors), volume: r.shape ? k.volume(r.shape, true) : 0, same: r.same, by: r.by, judged: r.judged, tried: r.tried, upto: r.upto ?? null, doubts: r.doubts, errors: Object.keys(r.errors).length };
  },
};

onmessage = async ({ data: { id, call, args } }) => {
  try { await ready; postMessage({ id, result: await calls[call](args || {}) }); }
  catch (e) { postMessage({ id, error: K ? K.why(e) : `The modeller did not start: ${e.message}` }); }
};
