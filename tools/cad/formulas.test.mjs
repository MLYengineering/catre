// node --test tools/cad/formulas.test.mjs
// What a formula is in CATIA's words, held against a reader of public formulas that shares nothing with it (tools/formulas246.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { lib } from './load.mjs';
const { formulated, parse } = await lib('formulas'), { scopeOf, evaluate } = await lib('expr');
const run = (parameters, wanted) => { const { scope } = scopeOf(parameters), out = wanted.map(() => null), made = formulated(parameters, scope, wanted.map(([text, kind], i) => ({ text, kind, put: f => { out[i] = f; } }))); return { made, out, scope }; };
// CATIA's number for each, by the reader of H-246.
const native = list => { const r = spawnSync(process.env.PYTHON || 'python3', ['-c', 'import json,sys\nfrom tools.formulas246 import value\nprint(json.dumps([value(b,[tuple(i) for i in x],k) for b,x,k in json.load(sys.stdin)]))'], { cwd: new URL('../..', import.meta.url).pathname, input: JSON.stringify(list), encoding: 'utf8' }); assert.equal(r.status, 0, r.stderr); return JSON.parse(r.stdout); };

test('a formula stays as it was typed where the kinds fit, and every number beside a length has its unit', () => {
  const P = [{ name: 'Width', value: 80 }, { name: 'Wall', value: 'Width/10' }], { made, out } = run(P, [['Width', 'LENGTH'], ['Width/2 + 3', 'LENGTH'], ['2*(Width - Wall)', 'LENGTH'], ['max(Wall, 5)', 'LENGTH'], ['-Wall+1cm', 'LENGTH'], ['12', 'LENGTH'], [7, 'LENGTH'], ['Width - (Wall - 2)', 'LENGTH']]);
  assert.deepEqual(out.map(f => f?.body), ['#1_ ', '#1_ /2+3mm', '2*(#1_ -#2_ )', 'max(#1_ ,5mm)', '-#1_ +10mm', undefined, undefined, '#1_ -(#2_ -2mm)']); assert.deepEqual(out[2].on, ['Width', 'Wall']);
  assert.deepEqual(made, [{ name: 'Width', kind: 'LENGTH', value: 80 }, { name: 'Wall', kind: 'LENGTH', value: 8, formula: { body: '#1_ /10', on: ['Width'] } }]);
});
test('the kind of a parameter follows from what it is used for', () => {
  const { made } = run([{ name: 'L', value: 50 }, { name: 'Ratio', value: 0.5 }, { name: 'Tilt', value: 30 }, { name: 'N', value: 6 }], [['L*Ratio', 'LENGTH'], ['L', 'LENGTH'], ['Tilt', 'ANGLE'], ['L*sin(Tilt)', 'LENGTH'], ['N', 'Integer'], ['L/N', 'LENGTH']]);
  assert.deepEqual(made.map(p => p.kind), ['LENGTH', 'Real', 'ANGLE', 'Integer']);
});
test('CATIA gets the number this program has, whatever the kinds', () => {
  const P = [{ name: 'A', value: 12 }, { name: 'B', value: 5 }, { name: 'C', value: 30 }, { name: 'D', value: 'A*B/10 + 2' }], texts = ['A*B/10', 'A+B*2-1', 'sqrt(A^2+B^2)', 'A^2/B', '(A+3)*(B-1)/A', 'A*cos(C)', 'B*tan(C/2)+A', '100/A', 'min(A,B,7)+abs(B-A)', 'A-B-C', 'A/B/2', 'A/(B/2)', '-A^2+200', 'atan(B/A)+A', '2^3*A', 'D/3', '(A-B)*-2+40', 'A*1.5e1/B'];
  const { made, out, scope } = run(P, texts.map(t => [t, 'LENGTH'])), kind = Object.fromEntries(made.map(p => [p.name, p.kind])), want = texts.map(t => evaluate(t, scope)); assert.ok(out.every(Boolean));
  native(out.map(f => [f.body, f.on.map(n => [kind[n], scope[n]]), 'LENGTH'])).forEach((v, i) => assert.ok(Math.abs(v - want[i]) < 1e-6 * Math.max(1, Math.abs(want[i])), `${texts[i]}: ${out[i].body} gives ${v}, not ${want[i]}`));
  const d = made[3]; assert.ok(Math.abs(native([[d.formula.body, d.formula.on.map(n => [kind[n], scope[n]]), d.kind]])[0] - d.value) < 1e-6);
  const angle = run([{ name: 'n', value: 7 }], [['360/n', 'ANGLE'], ['n', 'Integer']]); assert.deepEqual(angle.out.map(f => f.body), ['360deg/#1_ ', '#1_ ']);
});
test('what CATIA was not seen to know stays a number', () => { for (const t of ['round(A)', 'floor(A/2)', 'A +', 'X+1', 'log(A)']) assert.equal(run([{ name: 'A', value: 3 }], [[t, 'LENGTH']]).out[0], null, t); assert.equal(parse('2*3+1').n, 7); });
// ------------------------------------------------------------ from a document into a plan
const { Kernel, oc } = await import('./load.mjs'), { planFor } = await lib('plan');
const P = (id, x, y, more) => ({ id, type: 'point', x, y, ...more }), L = (id, p1, p2) => ({ id, type: 'line', p1, p2 }), dim = value => ({ mode: 'dim', value });
const rect = (id, x, y, w, h, support, constraints = []) => ({ id, type: 'sketch', name: id, support, constraints, entities: [P('a', x, y), P('b', x + w, y), P('c', x + w, y + h), P('d', x, y + h), L('ab', 'a', 'b'), L('bc', 'b', 'c'), L('cd', 'c', 'd'), L('da', 'd', 'a')] });
test('each dimension that was typed as a formula has it in the plan, under the name the writer knows', () => {
  const doc = { name: 'F', parameters: [{ name: 'W', value: 80 }, { name: 'T', value: 'W/8' }, { name: 'N', value: 4 }, { name: 'Free', value: 3 }], features: [
    rect('s', -40, -20, 80, 40, 'XY', [{ id: 'c', type: 'length', refs: ['ab'], value: 'W' }, { id: 'h', type: 'horizontal', refs: ['ab'] }]), { id: 'p', type: 'pad', name: 'Pad.1', sketch: 's', limit1: dim('T'), limit2: dim('2') },
    { id: 't', type: 'sketch', name: 't', support: 'XY', constraints: [], entities: [P('o', -25, 0, { hole: true })] }, { id: 'h', type: 'hole', name: 'Hole.1', sketch: 't', holeType: 'simple', diameter: 'T/2', limit: { mode: 'last' }, reverse: true, bottom: 'flat' },
    { id: 'r', type: 'rectpattern', name: 'Row', features: ['h'], dir1: 'X', count1: 'N', step1: 'W/(N+1)', count2: 1 }, { id: 'e', type: 'fillet', name: 'Round', radius: 'T/4', edges: [{ k: 'face', f: 'p:end' }] }] };
  const K = new Kernel(oc), b = K.build(doc); assert.deepEqual(b.errors, {}); const r = planFor(K, doc, b), [pad, hole, row, round] = r.plan.operations; assert.equal(r.how, 'features', JSON.stringify(r.tried));
  assert.deepEqual(r.plan.parameters.map(p => [p.name, p.kind, p.value]), [['W', 'LENGTH', 80], ['T', 'LENGTH', 10], ['N', 'Integer', 4], ['Free', 'LENGTH', 3]]);
  assert.deepEqual(pad.formulas, { to: { body: '#1_ ', on: ['T'] }, tie0: { body: '#1_ ', on: ['W'] } }); assert.deepEqual(hole.formulas, { diameter: { body: '#1_ /2', on: ['T'] } });
  assert.deepEqual(row.formulas, { step: { body: '#1_ /(#2_ +1)', on: ['W', 'N'] }, count: { body: '#1_ ', on: ['N'] } }); assert.deepEqual(round.formulas, { radius: { body: '#1_ /4', on: ['T'] } });
  // And the writer puts every one of them into the part.
  const w = spawnSync(process.env.PYTHON || 'python3', ['-c', 'import json,sys\nfrom catre import studio\nfrom tools.formulas246 import relations\nraw,r=studio.write(json.load(sys.stdin),"specification")\nprint(json.dumps([r["parameters"],r["formulas"],r.get("formulas_left"),[x["findings"] for x in relations(raw) if x["findings"]]]))'], { cwd: new URL('../..', import.meta.url).pathname, input: JSON.stringify(r.plan), encoding: 'utf8' });
  if (/No module named .scipy/.test(w.stderr)) return; assert.equal(w.status, 0, w.stderr.slice(-400)); assert.deepEqual(JSON.parse(w.stdout), [4, 7, null, []]);
});
