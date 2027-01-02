// Opens CATParts the way the program does, writes each again as a feature tree, and reads that file once more.
//
//     node tools/cad/back.mjs PART [PART ...]          one line of JSON for each
//     node tools/cad/back.mjs --steps FILE.json        the same for plans: {name: {ops: [...]}} or {name: [...]}
//     node tools/cad/back.mjs --sum                    lines of JSON from above on stdin, counted
//
// `way`: `features` where the tree of the part goes into the file as it is, `shape` where it is written as another tree with the same solid, `none`
// where no tree is written. `why` is the first thing that stood against its own tree. `same`: what is read back builds the same solid as the first build.
// inputMatchesStored and outputMatchesStored compare each build directly to the original stored body, where available.
// dimensioned and not_dimensioned count Holes whose position changed between free and dimensioned according to Studio.
// Names and numbers are taken out of the reasons, so that equal ones count together. Nothing here says that CATIA takes such a file.
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { Kernel, oc, lib } from './load.mjs';
const { settle, same } = await lib('settle'), { loose } = await lib('planes'), { planFor } = await lib('plan');
const python = (code, input, ...args) => { const r = spawnSync(process.env.PYTHON || 'python3', ['-c', code, ...args], { cwd: new URL('../..', import.meta.url).pathname, maxBuffer: 1 << 30, encoding: 'utf8', input }); if (r.status) throw new Error(r.stderr.trim().split('\n').at(-1)); return JSON.parse(r.stdout); };
const READ = `import sys, json
from catre import studio
try:
    with open(sys.argv[1], 'rb') as src: raw = src.read()
    plan, notes = studio.read(raw)
    try: solid = studio.solid(raw)
    except ValueError: solid = None
    print(json.dumps(dict(plan=plan, notes=notes, solid=solid)))
except ValueError as exc:
    print(json.dumps(dict(plan=None, notes=[str(exc)], solid=None)))`;
const WRITE = `import sys, json
from catre import studio
try:
    raw, report = studio.write(json.loads(sys.stdin.readline()))
    plan, notes = studio.read(raw)
    changes = {k: len(report[k]) for k in ('dimensioned', 'not_dimensioned') if report.get(k)}
    print(json.dumps(dict(route=report['route'], plan=plan, notes=notes, changes=changes)))
except ValueError as exc:
    print(json.dumps(dict(refused=str(exc))))`;
export const plain = why => String(why).replace(/operation \d+: /g, '').replace(/^[^:]{1,60}: (?=[a-z'])/i, '').replace(/'[^']*'/g, m => /^'[a-z]+'$/.test(m) ? m : '…').replace(/[-+]?\d[\d.,]*/g, '#').replace(/\b(?:[A-Za-zÀ-ÿ_]+[._]#|[A-Za-z]+#)\S*/g, '…').trim();
export function readPart(file) {
  return python(READ, '', file);
}

export function back(plan, solid = null, bodies = solid?.bodies) {
  const K = new Kernel(oc), stored = solid && K.fromFaces(solid);
  const made = settle(K, plan, stored, loose, bodies);
  if (!made.shape || Object.keys(made.errors).length) return { way: 'not built' };
  const input = stored ? { inputMatchesStored: made.same } : {};
  const doc = { name: 'T', features: made.features, parameters: [] }, built = K.build(doc), r = planFor(K, doc, built);
  let why = r.how === 'features' ? null : r.because || r.tried[0];
  if (!r.plan) return { way: 'none', ...input, why: plain(why) };

  const write = (p, how) => {
    const w = python(WRITE, JSON.stringify(p) + '\n');
    if (w.refused) return { refused: w.refused };
    const again = settle(new Kernel(oc), w.plan, made.shape, loose, bodies);
    const complete = !w.notes.length && !Object.keys(again.errors).length && !!again.shape;
    // The first build can be wrong and still reproduce perfectly. Keep the chosen reading
    // fixed when checking it against the original. Do not select another to make it fit.
    const output = stored && complete ? { outputMatchesStored: same(K, again.shape, stored) } : {};
    return { way: how === 'features' ? 'features' : 'shape', route: w.route, same: complete && again.same,
      ...output, ...w.changes };
  };
  let w = write(r.plan, r.how);
  if (w.refused && r.how === 'features') {
    why = w.refused;
    const o = planFor(K, doc, built, true);
    if (o.plan) w = write(o.plan, 'solid');
  }
  return { ...(w.refused ? { way: 'none' } : w), ...input, ...(why ? { why: plain(why) } : {}) };
}

export function summary(rows) {
  const count = key => {
    const counts = new Map();
    for (const row of rows) {
      const k = key(row);
      if (k) counts.set(k, (counts.get(k) || 0) + 1);
    }
    return [...counts].sort((a, b) => b[1] - a[1]).map(([k, n]) => `${n}\t${k}`).join('\n');
  };
  const verdict = value => value == null ? 'unverified' : value ? 'match' : 'mismatch';
  const builds = count(r => {
    if (!['features', 'shape'].includes(r.way)) return r.way;
    return `${r.way}, round trip ${verdict(r.same)}, input vs stored ${verdict(r.inputMatchesStored)}, output vs stored ${verdict(r.outputMatchesStored)}`;
  });
  const changes = ['dimensioned', 'not_dimensioned'].map(key =>
    `${rows.reduce((n, r) => n + (r[key] || 0), 0)}\tHoles reported as ${key}`);
  return [builds, ...changes, '', 'what stands first against its own tree', count(r => r.why)].join('\n');
}
if (process.argv[1]?.endsWith('back.mjs')) {
  const [first, ...rest] = process.argv.slice(2), tell = (part, f) => { let r; try { r = f(); } catch (e) { r = { way: 'failed', why: plain(e?.message || e) }; } console.log(JSON.stringify({ part, ...r })); };
  if (first === '--sum') console.log(summary(readFileSync(0, 'utf8').split('\n').filter(l => l.trim()).map(l => JSON.parse(l))));
  else if (first === '--steps') for (const [name, d] of Object.entries(JSON.parse(readFileSync(rest[0], 'utf8')))) tell(name, () => back({ operations: d.ops || d }));
  else [first, ...rest].filter(Boolean).forEach((file, i) => tell(i + 1, () => { const d = readPart(file); if (!d.plan?.operations.length) return { way: 'no feature' }; if (d.notes.length) return { way: 'in part' }; return back(d.plan, d.solid); }));
}
