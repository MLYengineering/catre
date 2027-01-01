// Opens CATParts the way the program does and says for each whether its features give the solid stored in it.
//
//     node tools/cad/open.mjs PART [PART ...]
//
// One line of JSON for each: what was read, what was not, and `same`, which is true where volume, area and middle of the
// rebuilt solid are those of the stored one. The state `solid` is a part that holds imported solids and no feature, in
// CATIA too. Its faces close, and give the volume and the area that the loops of the file give, inside the stored box.
// There `same` says that the shown solid is the one the tree names, no more.
// `tied` counts the constraints of its sketches that the program takes over, `untied` those it does not.
// `driven` and `undriven` say the same of its formulas.
// Files are named by their place in the list only. PYTHON names the interpreter.
import { spawnSync } from 'node:child_process';
import { Kernel, oc, lib } from './load.mjs';

const { settle, imported } = await lib('settle'), { loose } = await lib('planes'), { tied } = await lib('ties'), { driven } = await lib('formulas'), WORD = 'The stored solid decides';
const ask = `import sys, json
from catre import studio
raw = open(sys.argv[1], 'rb').read()
out = dict(plan=None, notes=[], solid=None, unread=None, mesh=None)
try:
    out['plan'], out['notes'] = studio.read(raw)
except ValueError as exc:
    out['refused'] = str(exc)
try:
    out['solid'] = studio.solid(raw)
except ValueError as exc:
    out['unread'] = str(exc)
try:
    out['mesh'] = studio.shown(raw)
except ValueError as exc:
    out['no_mesh'] = str(exc)
print(json.dumps(out))`;

export function opened(file) {
  const r = spawnSync(process.env.PYTHON || 'python3', ['-c', ask, file], { cwd: new URL('../..', import.meta.url).pathname, maxBuffer: 1 << 30, encoding: 'utf8' });
  if (r.status) return { state: 'failed', notes: [r.stderr.trim().split('\n').at(-1)] };
  const { plan, notes, solid: data, unread, refused, mesh } = JSON.parse(r.stdout), K = new Kernel(oc);
  let solid = null, why = unread; if (data) try { solid = K.fromFaces(data); } catch (e) { why = e.message; }
  if (refused) return { state: 'refused', notes: [refused], solid: !!solid, unread: why };
  if (!plan.operations.length) return { state: 'no feature', notes, solid: !!solid, unread: why };
  const made = settle(K, plan, solid, loose, data?.bodies, mesh), left = [...notes.filter(n => !made.same || !n.endsWith(WORD)), ...made.doubts], errors = Object.values(made.errors);
  let ties = {}; const frames = () => Object.fromEntries(Object.entries(K.build({ features: made.features, parameters: [] }).state.sketches).map(([id, s]) => [id, s.frame])), t = plan.sketches ? tied(made.features, frames(), plan) : { features: made.features, places: {} };
  if (plan.sketches) ties = { tied: t.taken, untied: t.left };
  if (plan.relations || plan.formulas) { const d = driven(t.features, plan, t.places); ties = { ...ties, driven: d.taken, undriven: d.left }; }
  return { ...ties, state: left.length ? 'in part' : errors.length ? 'not built' : imported(plan) ? 'solid' : 'completely', same: made.judged ? made.same : null, by: made.by, tried: made.tried, operations: plan.operations.length, off: plan.operations.filter(o => o.off).length, left_out: plan.left_out || [], ...(plan.pending ? { pending: true } : {}), ...(plan.operations.some(o => o.kind === 'solid') ? { solids: plan.operations.filter(o => o.kind === 'solid').length } : {}), notes: left, errors, solid: !!solid, unread: why,
    volume: made.shape && solid ? [K.volume(made.shape), K.volume(solid)].map(v => Math.round(v * 1000) / 1000) : null };
}

if (process.argv[1]?.endsWith('open.mjs')) process.argv.slice(2).forEach((file, i) => { let r; try { r = opened(file); } catch (e) { r = { state: 'failed', notes: [String(e?.message || e)] }; } console.log(JSON.stringify({ part: i + 1, ...r })); });
