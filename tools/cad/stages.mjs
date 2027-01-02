// After which operation does the program have another solid than CATIA? One line for each operation of the plan: its kind,
// the volume of the program, and the stored volume next to it, with a mark where none is within 1e-5. Stored are the results of
// the main body. Where these do not read, every solid of the part counts, and a hit can be chance.
//
//     node tools/cad/stages.mjs PART
//
// Inside a further body nothing is compared, its solid does not show until a boolean takes it. PYTHON names the interpreter.
import { spawnSync } from 'node:child_process';
import { Kernel, oc, lib } from './load.mjs';

const ask = `import sys, json
from catre import studio
from tools import stored_steps
raw = open(sys.argv[1], 'rb').read()
chain = stored_steps.chain(raw)
print(json.dumps([studio.read(raw)[0], chain if any(chain) else stored_steps.volumes(raw)]))`;

// [[kind, volume or null, nearest stored volume or null, whether they agree]]
export async function stages(plan, stored) {
  const { settle } = await lib('settle'), { loose } = await lib('planes'), known = stored.filter(v => v > 0), out = [];
  for (let n = 1; n <= plan.operations.length; n++) {
    let v = null;
    try { const K = new Kernel(oc), made = settle(K, { ...plan, operations: plan.operations.slice(0, n) }, null, loose); if (made.shape) v = K.volume(made.shape); } catch { /* no solid at this step */ }
    const near = v === null || !known.length ? null : known.reduce((a, b) => Math.abs(b - v) < Math.abs(a - v) ? b : a);
    out.push([plan.operations[n - 1].kind, v, near, near !== null && Math.abs(near - v) < 1e-5 * Math.max(v, 1)]);
  }
  return out;
}

if (process.argv[1]?.endsWith('stages.mjs')) {
  const r = spawnSync(process.env.PYTHON || 'python3', ['-c', ask, process.argv[2]], { cwd: new URL('../..', import.meta.url).pathname, maxBuffer: 1 << 30, encoding: 'utf8' });
  if (r.status) { console.error(r.stderr.trim().split('\n').at(-1)); process.exit(1); }
  for (const [kind, v, near, ok] of await stages(...JSON.parse(r.stdout))) console.log(kind.padEnd(14), v === null ? '-' : v.toFixed(3), near === null ? '' : ok ? '' : `<- nearest stored ${near.toFixed(3)}`);
}
