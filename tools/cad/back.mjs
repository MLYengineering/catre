// Opens CATParts the way the program does, writes each again as a feature tree, and reads that file once more.
//
//     node tools/cad/back.mjs PART [PART ...]          one line of JSON for each
//     node tools/cad/back.mjs --steps FILE.json        the same for plans: {name: {ops: [...]}} or {name: [...]}
//     node tools/cad/back.mjs --sum                    lines of JSON from above on stdin, counted
//
// `way`: `features` where the tree of the part goes into the file as it is, `shape` where it is written as another tree with the same solid, `none`
// where no tree is written. `why` is the first thing that stood against its own tree. `same`: what is read back builds the solid that went in.
// `source` is another question: whether what went in is the solid the part stores. null where none is at hand. A tree that was understood wrongly can go
// back the same and be wrong twice.
// Names and numbers are taken out of the reasons, so that equal ones count together. Nothing here says that CATIA takes such a file.
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { Kernel, oc, lib } from './load.mjs';
const { settle, same } = await lib('settle'), { loose } = await lib('planes'), { planFor } = await lib('plan');
const python = (code, input, ...args) => { const r = spawnSync(process.env.PYTHON || 'python3', ['-c', code, ...args], { cwd: new URL('../..', import.meta.url).pathname, maxBuffer: 1 << 30, encoding: 'utf8', input }); if (r.status) throw new Error(r.stderr.trim().split('\n').at(-1)); return JSON.parse(r.stdout); };
const READ = `import sys, json
from catre import studio
try:
    plan, notes = studio.read(open(sys.argv[1], 'rb').read())
    try: solid = studio.solid(open(sys.argv[1], 'rb').read())
    except ValueError: solid = None
    print(json.dumps(dict(plan=plan, notes=notes, solid=solid)))
except ValueError as exc:
    print(json.dumps(dict(plan=None, notes=[str(exc)], solid=None)))`;
const WRITE = `import sys, json
from catre import studio
try:
    raw, report = studio.write(json.load(sys.stdin))
    plan, notes = studio.read(raw)
    print(json.dumps(dict(route=report['route'], plan=plan, notes=notes)))
except ValueError as exc:
    print(json.dumps(dict(refused=str(exc))))`;
export const plain = why => String(why).replace(/operation \d+: /g, '').replace(/^[^:]{1,60}: (?=[a-z'])/i, '').replace(/'[^']*'/g, m => /^'[a-z]+'$/.test(m) ? m : '…').replace(/[-+]?\d[\d.,]*/g, '#').replace(/\b(?:[A-Za-zÀ-ÿ_]+[._]#|[A-Za-z]+#)\S*/g, '…').trim();
export function back(plan, solid = null, bodies = undefined) {
  const K = new Kernel(oc), made = settle(K, plan, solid && K.fromFaces(solid), loose, bodies); if (!made.shape || Object.keys(made.errors).length) return { way: 'not built' };
  const source = made.judged && made.by ? !!made.same : null, doc = { name: 'T', features: made.features, parameters: [] }, built = K.build(doc), r = planFor(K, doc, built); let why = r.how === 'features' ? null : r.because || r.tried[0]; if (!r.plan) return { way: 'none', source, why: plain(why) };
  const write = (p, how) => { const w = python(WRITE, JSON.stringify(p)); if (w.refused) return { how, refused: w.refused }; const again = settle(new Kernel(oc), w.plan, made.shape, loose, bodies); return { how, route: w.route, same: !w.notes.length && !Object.keys(again.errors).length && !!again.shape && same(K, again.shape, made.shape) }; };
  let w = write(r.plan, r.how); if (w.refused && r.how === 'features') { why = w.refused; const o = planFor(K, doc, built, true); w = o.plan ? write(o.plan, 'solid') : w; }
  return { source, way: w.refused ? 'none' : w.how === 'features' ? 'features' : 'shape', ...(w.route ? { route: w.route, same: w.same } : {}), ...(why ? { why: plain(why) } : {}) };
}
if (process.argv[1]?.endsWith('back.mjs')) {
  const [first, ...rest] = process.argv.slice(2), tell = (part, f) => { let r; try { r = f(); } catch (e) { r = { way: 'failed', why: plain(e?.message || e) }; } console.log(JSON.stringify({ part, ...r })); };
  if (first === '--sum') { const rows = readFileSync(0, 'utf8').trim().split('\n').map(l => JSON.parse(l)), count = (list, f) => Object.entries(list.reduce((o, r) => { const k = f(r); if (k) o[k] = (o[k] || 0) + 1; return o; }, {})).sort((a, b) => b[1] - a[1]); console.log(count(rows, r => r.way + (r.way === 'features' || r.way === 'shape' ? (r.same ? ', the same again' : ', NOT the same again') + (r.source === false ? ', but not the stored solid' : r.source ? ', and the stored solid' : ', no stored solid to compare') : '')).map(([k, n]) => `${n}\t${k}`).join('\n')); console.log('\nwhat stands first against its own tree'); console.log(count(rows, r => r.why).map(([k, n]) => `${n}\t${k}`).join('\n')); }
  else if (first === '--steps') for (const [name, d] of Object.entries(JSON.parse(readFileSync(rest[0], 'utf8')))) tell(name, () => back({ operations: d.ops || d }));
  else [first, ...rest].filter(Boolean).forEach((file, i) => tell(i + 1, () => { const d = python(READ, '', file); if (!d.plan?.operations.length) return { way: 'no feature' }; if (d.notes.some(n => !(d.solid && n.endsWith('The stored solid decides')))) return { way: 'in part' }; return back(d.plan, d.solid, d.solid?.bodies); }));
}
