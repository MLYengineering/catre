// node tools/cad/cases.mjs FOLDER
// Designs for a native session: each is one kind of feature alone, the last one is a whole part. Of every design this
// writes the document of the program, the plan for the CATPart writer, the macro with which CATIA builds the same
// design itself, and what CATIA should measure, before and after one edit. tools/cad_cases.py adds the CATParts.
import { mkdirSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { oc, Kernel, lib } from './load.mjs';

const { planFor } = await lib('plan'), { macroFor } = await lib('macro');
const P = (id, x, y, more) => ({ id, type: 'point', x, y, ...more }), L = (id, p1, p2) => ({ id, type: 'line', p1, p2 });
const sketch = (id, name, entities, support = 'XY') => ({ id, type: 'sketch', name, support, constraints: [], entities });
const ring = pts => [...pts.map(([x, y], i) => P(`p${i}`, x, y)), ...pts.map((_, i) => L(`l${i}`, `p${i}`, `p${(i + 1) % pts.length}`))];
const box = (x, y, w, h) => ring([[x, y], [x + w, y], [x + w, y + h], [x, y + h]]), disc = (x, y, r) => [P('m', x, y), { id: 'k', type: 'circle', c: 'm', r }], spot = (x, y) => [P('m', x, y, { hole: true })];
const pad = (id, name, s, value) => ({ id, type: 'pad', name, sketch: s, limit1: { mode: 'dim', value } }), side = (f, i) => ({ k: 'face', f: `${f}:side:l${i}` }), edge = (...at) => ({ k: 'edge', at }), PI = Math.PI;
// A block with a corner in the origin, 60 x 40 x 20. Nothing about it is symmetric to a plane of the origin, so a wrong side shows in the centroid.
const block = [sketch('s1', 'Sketch.1', box(0, 0, 60, 40)), pad('p1', 'Pad.1', 's1', 20)], V = 48000;
// The volume and the centroid of parts that are put together and taken away: [volume, x, y, z], a negative volume takes away.
const sum = list => { const v = list.reduce((a, q) => a + q[0], 0); return { volume: v, centroid: [1, 2, 3].map(i => list.reduce((a, q) => a + q[0] * q[i], 0) / v) }; };
const whole = h => [2400 * h, 30, 20, h / 2];
// What a fillet of radius r takes from a square corner, and how far its centroid is from both sides: the square less a quarter of a disc.
const gap = r => { const a = r * r * (1 - PI / 4), m = r ** 3 / 2 - PI / 4 * r * r * (r - 4 * r / (3 * PI)); return [a, m / a]; };
const turned = (a, b, z, h) => [PI * (b * b - a * a) * h, 0, 0, z + h / 2];

export const CASES = [
  { name: 'C1_shaft', asks: 'Shaft alone', features: [sketch('s1', 'Sketch.1', ring([[5, 0], [30, 0], [30, 10], [15, 10], [15, 40], [5, 40]]), 'YZ'), { id: 'f', type: 'shaft', name: 'Shaft.1', sketch: 's1', axis: 'V', angle1: 360, angle2: 0 }],
    want: sum([turned(5, 30, 0, 10), turned(5, 15, 10, 30)]), edit: { feature: 'Shaft.1', what: 'first angle 360 to 180 degrees', set: d => { d[1].angle1 = 180; }, want: { volume: sum([turned(5, 30, 0, 10), turned(5, 15, 10, 30)]).volume / 2 } } },
  { name: 'C2_fillet', asks: 'EdgeFillet on one vertical edge', features: [...block, { id: 'f', type: 'fillet', name: 'EdgeFillet.1', radius: 5, edges: [edge(60, 40, 10)] }],
    want: (r => { const [a, c] = gap(r); return sum([whole(20), [-a * 20, 60 - c, 40 - c, 10]]); })(5), edit: { feature: 'EdgeFillet.1', what: 'radius 5 to 8 mm', set: d => { d[2].radius = 8; }, want: (r => { const [a, c] = gap(r); return sum([whole(20), [-a * 20, 60 - c, 40 - c, 10]]); })(8) } },
  { name: 'C3_chamfer', asks: 'Chamfer on one top edge', features: [...block, { id: 'f', type: 'chamfer', name: 'Chamfer.1', mode: 'angle', length: 6, angle: 45, edges: [edge(30, 0, 20)] }],
    want: sum([whole(20), [-18 * 60, 30, 2, 18]]), edit: { feature: 'Chamfer.1', what: 'length 6 to 9 mm', set: d => { d[2].length = 9; }, want: sum([whole(20), [-40.5 * 60, 30, 3, 17]]) } },
  { name: 'C4_ring', asks: 'CircPattern of a Hole about Z', features: [sketch('s1', 'Sketch.1', box(-40, -30, 90, 70)), pad('p1', 'Pad.1', 's1', 12), sketch('s2', 'Sketch.2', spot(20, 5)), { id: 'h', type: 'hole', name: 'Hole.1', sketch: 's2', diameter: 8, limit: { mode: 'last' }, reverse: true, bottom: 'flat' }, { id: 'f', type: 'circpattern', name: 'CircPattern.1', features: ['h'], axis: 'Z', count: 4, mode: 'full', angle: 360 }],
    want: sum([[75600, 5, 5, 6], [-4 * 16 * PI * 12, 0, 0, 6]]), edit: { feature: 'Hole.1', what: 'diameter 8 to 10 mm', set: d => { d[3].diameter = 10; }, want: sum([[75600, 5, 5, 6], [-4 * 25 * PI * 12, 0, 0, 6]]) } },
  { name: 'C5_mirror', asks: 'Mirror of the part at the yz plane', features: [sketch('s1', 'Sketch.1', ring([[0, 0], [40, 0], [40, 15], [10, 15], [10, 30], [0, 30]])), pad('p1', 'Pad.1', 's1', 20), { id: 'f', type: 'mirror', name: 'Mirror.1', plane: 'YZ', features: [] }],
    want: sum([[80 * 15 * 20, 0, 7.5, 10], [20 * 15 * 20, 0, 22.5, 10]]), edit: { feature: 'Pad.1', what: 'length 20 to 25 mm', set: d => { d[1].limit1.value = 25; }, want: sum([[80 * 15 * 25, 0, 7.5, 12.5], [20 * 15 * 25, 0, 22.5, 12.5]]) } },
  { name: 'C6_remove', asks: 'A second body, taken away', features: [...block, { id: 'b', type: 'body', name: 'Body.2' }, sketch('s2', 'Sketch.2', disc(15, 12, 6)), pad('p2', 'Pad.2', 's2', 30), { id: 'f', type: 'boolremove', name: 'Remove.1', body: 'b' }],
    want: sum([whole(20), [-36 * PI * 20, 15, 12, 10]]), edit: { feature: 'Pad.2', what: 'length 30 to 8 mm', set: d => { d[4].limit1.value = 8; }, want: sum([whole(20), [-36 * PI * 8, 15, 12, 4]]) } },
  // Eight features of six kinds. Each of them stands where no other one reaches, so that the sum is exact.
  { name: 'G1_bracket', asks: 'A whole part, if each kind alone was built', features: [sketch('s1', 'Sketch.1', box(0, 0, 120, 70)), pad('p1', 'Pad.1', 's1', 15),
    sketch('s2', 'Sketch.2', box(0, 0, 15, 70)), pad('p2', 'Pad.2', 's2', 60), sketch('s3', 'Sketch.3', box(45, 15, 40, 40)), { id: 'k', type: 'pocket', name: 'Pocket.1', sketch: 's3', reverse: true, limit1: { mode: 'dim', value: 6 } },
    sketch('s4', 'Sketch.4', spot(100, 12)), { id: 'h', type: 'hole', name: 'Hole.1', sketch: 's4', diameter: 9, limit: { mode: 'last' }, reverse: true, bottom: 'flat' }, { id: 'u', type: 'fillet', name: 'EdgeFillet.1', radius: 10, edges: [edge(120, 70, 7.5)] }, { id: 'c', type: 'chamfer', name: 'Chamfer.1', mode: 'angle', length: 5, angle: 45, edges: [edge(15, 35, 60)] },
    { id: 'b', type: 'body', name: 'Body.2' }, sketch('s5', 'Sketch.5', disc(35, 40, 10), 'YZ'), pad('p3', 'Pad.3', 's5', 30), { id: 'x', type: 'boolremove', name: 'Remove.1', body: 'b' }],
    want: (() => { const [a, c] = gap(10); return sum([[126000, 60, 35, 7.5], [47250, 7.5, 35, 37.5], [-9600, 65, 35, 3], [-20.25 * PI * 15, 100, 12, 7.5], [-a * 15, 120 - c, 70 - c, 7.5], [-12.5 * 70, 15 - 5 / 3, 35, 60 - 5 / 3], [-100 * PI * 15, 7.5, 35, 40]]); })(),
    edit: { feature: 'Pocket.1', what: 'depth 6 to 9 mm', set: d => { d[5].limit1.value = 9; }, want: (() => { const [a, c] = gap(10); return sum([[126000, 60, 35, 7.5], [47250, 7.5, 35, 37.5], [-14400, 65, 35, 4.5], [-20.25 * PI * 15, 100, 12, 7.5], [-a * 15, 120 - c, 70 - c, 7.5], [-12.5 * 70, 15 - 5 / 3, 35, 60 - 5 / 3], [-100 * PI * 15, 7.5, 35, 40]]); })() } },
];

// A design built here: its document, plan, macro, and what the kernel measures.
export function make(c, changed = false) {
  const features = structuredClone(c.features); if (changed) c.edit.set(features);
  const doc = { schema: 'catre.cad/1', name: c.name, parameters: [], features }, K = new Kernel(oc), built = K.build(doc), bad = Object.entries(built.errors)[0]; if (bad) throw new Error(`${c.name}: ${bad.join(' ')}`);
  const p = K.props(built.state.body.shape), plan = planFor(K, doc, built);
  return { doc, plan, macro: macroFor(K, doc, built), measured: { volume: p.volume, centroid: p.cog } };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const folder = process.argv[2]; if (!folder) { console.error('node tools/cad/cases.mjs FOLDER'); process.exit(2); } mkdirSync(folder, { recursive: true });
  const list = CASES.map(c => {
    const one = make(c), two = make(c, true), at = n => `${folder}/${c.name}.${n}`; if (one.plan.how !== 'features') throw new Error(`${c.name}: ${one.plan.tried}`);
    writeFileSync(at('catre.json'), JSON.stringify(one.doc, null, 1)); writeFileSync(at('plan.json'), JSON.stringify(one.plan.plan, null, 1)); writeFileSync(at('CATScript'), one.macro.replace(/\r?\n/g, '\r\n'));
    return { name: c.name, asks: c.asks, features: one.plan.plan.operations.map(o => o.name), by_hand: c.want, by_kernel: one.measured, edit: { feature: c.edit.feature, what: c.edit.what, by_hand: c.edit.want, by_kernel: two.measured } };
  });
  writeFileSync(`${folder}/cases.json`, JSON.stringify({ schema: 'catre.cases/1', units: 'mm', catia_tested: false, cases: list }, null, 1)); console.log(list.map(c => `${c.name} ${c.by_hand.volume.toFixed(3)} ${c.by_kernel.volume.toFixed(3)} -> ${c.edit.by_hand.volume.toFixed(3)} ${c.edit.by_kernel.volume.toFixed(3)}`).join('\n'));
}
