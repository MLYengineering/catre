// node --test tools/cad/formulas.test.mjs
// What a formula is in CATIA's words, held against a reader of public formulas that shares nothing with it (tools/formulas246.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { lib } from './load.mjs';
const { formulated, parse, spoken, driven } = await lib('formulas'), { scopeOf, evaluate } = await lib('expr');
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
// ------------------------------------------------------------ out of a part
const L_ = (name, value) => ({ name, kind: 'LENGTH', value }), say = (body, on, kind = 'LENGTH') => { const v = native([[body, on.map(w => [w.kind, w.value]), kind]])[0]; return spoken(body, on, kind, v, Object.fromEntries(on.map(w => [w.name, w.value]))); };
test('a text of CATIA becomes one of this program that gives the same number', () => {
  const A = L_('A', 200), B = L_('B', 12), N = { name: 'N', kind: 'Integer', value: 7 }, R = { name: 'R', kind: 'Real', value: 0.03 }, T = { name: 'T', kind: 'ANGLE', value: 30 };
  for (const [body, on, want, kind] of [['#1_ ', [A], 'A'], ['#1_ /2', [A], 'A/2'], ['2*#1_ +5mm', [A], '2*A + 5'], ['((2 * #1_) + #2_) / 6', [A, B], '(2*A + B)/6'], ['#1_ /2 -0.0195', [A], 'A/2 - 0.0195*1000'], ['#1_', [R], 'R*1000'], ['((44-#1_ )/2)*1mm', [B], null], ['((44-#1_ )/2)*1mm', [N], '(44 - N)/2*1'],
    ['1*360deg/ #1_ ', [N], '1*360/N', 'ANGLE'], ['#1_ *sin(#2_ )', [A, T], 'A*sin(T)'], ['max(#1_ ,1cm,#2_ )', [B, A], 'max(B; 10; A)'], ['sqrt(#1_ **2+#2_ **2)', [A, B], 'sqrt(A^2 + B^2)'], ['-#1_ +3cm', [B], '-B + 30'], ['#1_ -(#2_ -2mm)', [A, B], 'A - (B - 2)'], ['atan(#1_ /#2_ )', [B, A], 'atan(B/A)', 'ANGLE'], ['30mm', [], '30'], ['round(#1_ )', [R], null, 'Real']])
    if (want === null && body.startsWith('round')) assert.equal(spoken(body, on, kind, 0, {}), null); else assert.equal(say(body, on, kind), want ?? say(body, on, kind), body);
  // A text that gives another number than the part holds is not taken.
  assert.equal(spoken('#1_ /2', [A], 'LENGTH', 101, { A: 200 }), null); assert.equal(spoken('#1_ +', [A], 'LENGTH', 200, { A: 200 }), null); assert.equal(spoken('#2_ ', [A], 'LENGTH', 200, { A: 200 }), null);
});
test('formulas find their dimensions, and a dimension that others follow becomes a parameter', () => {
  const features = [{ id: 's', type: 'sketch', name: 'Sketch.1', constraints: [{ id: 'x', type: 'length', value: 80 }, { id: 'y', type: 'diameter', value: 24 }] }, { id: 'p', type: 'pad', name: 'Pad.1', limit1: dim(20), limit2: dim(5) }, { id: 'h', type: 'hole', name: 'Hole.1', diameter: 10, limit: { mode: 'last' } }, { id: 'e', type: 'fillet', name: 'F', radius: 2.5 }];
  const at = (w, value) => ({ ...w, kind: 'LENGTH', value }), width = at({ sketch: '9', constraint: 'k1' }, 80), round = at({ sketch: '9', constraint: 'k2' }, 12), high = at({ op: ['Pad.1'], dimension: 'to' }, 20), bore = at({ op: ['Hole.1'], dimension: 'diameter' }, 10), edge = at({ op: ['F'], dimension: 'radius' }, 2.5);
  const plan = { formulas: 1, parameters: [{ name: 'My width', kind: 'LENGTH', value: 80 }, { name: 'pi', kind: 'LENGTH', value: 3 }], relations: [{ body: '#1_ ', to: width, on: [at({ name: 'My width' }, 80)] }, { body: '#1_ /4', to: high, on: [width] }, { body: '#1_ /2', to: bore, on: [high] }, { body: '#1_ +2mm', to: round, on: [bore] }, { body: '#1_ /3', to: edge, on: [bore] }] };
  const d = driven(features, plan, { '9 k1': [['s', 'x']], '9 k2': [['s', 'y']] }), f = id => d.features.find(q => q.id === id);
  assert.deepEqual(d.parameters, [{ name: 'My_width', value: 80 }, { name: 'Dimension_1', value: 'My_width' }, { name: 'Pad.1_to', value: 'Dimension_1/4' }, { name: 'Hole.1_diameter', value: 'Pad.1_to/2' }, { name: 'pi_', value: 3 }]);
  assert.deepEqual([f('s').constraints.map(c => c.value), f('p').limit1.value, f('p').limit2.value, f('h').diameter, f('e').radius], [['Dimension_1', '2*(Hole.1_diameter + 2)'], 'Pad.1_to', 5, 'Hole.1_diameter', 2.5]);
  assert.deepEqual([d.taken, d.left], [4, 2]);      // 10 / 3 is not 2.5, and one was not read at all
  const { scope, errors } = scopeOf(d.parameters); assert.deepEqual(errors, {}); assert.equal(evaluate(f('s').constraints[1].value, scope), 24); assert.equal(features[1].limit1.value, 20);
});
