// node --test tools/cad/solver.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';

const at = n => new URL(`../../docs/cad/js/${n}.js`, import.meta.url);
const { settle } = await import(at('solver')), { evaluate, scopeOf } = await import(at('expr')), { regions } = await import(at('profile'));
const P = (id, x, y) => ({ id, type: 'point', x, y }), L = (id, p1, p2) => ({ id, type: 'line', p1, p2 }), C = (type, refs, value) => ({ id: type + refs, type, refs, value });
const box = () => ({ entities: [P('a', 1, 2), P('b', 48, -1), P('c', 52, 33), P('d', -2, 29), L('ab', 'a', 'b'), L('bc', 'b', 'c'), L('cd', 'c', 'd'), L('da', 'd', 'a')], constraints: [C('horizontal', ['ab']), C('horizontal', ['cd']), C('vertical', ['bc']), C('vertical', ['da']), C('length', ['ab'], 60), C('length', ['bc'], 40)] });
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-5, `${a} ${b}`);

test('a crooked outline becomes the rectangle its constraints ask for', () => {
  const s = box(); let r = settle(s, Number); assert.ok(r.ok); assert.equal(r.free, 2);
  s.constraints.push(C('symmetric', ['a', 'c', 'O'])); r = settle(s, Number); assert.equal(r.free, 0);
  const c = s.entities[2]; near(c.x, 30); near(c.y, 20); assert.ok(r.settled.has('c'));
});
test('a constraint too many is named, a contradiction leaves the drawing alone', () => {
  const s = box(); s.constraints.push(C('length', ['cd'], 60)); assert.deepEqual([...settle(s, Number).redundant], ['lengthcd']);
  const before = JSON.stringify(s.entities); s.constraints.push(C('length', ['da'], 55)); const r = settle(s, Number); assert.equal(r.ok, false); assert.equal(JSON.stringify(s.entities), before);
});
test('tangent lines and arcs', () => {
  const s = { entities: [P('m', 0, 0), { id: 'k', type: 'circle', c: 'm', r: 9 }, P('a', -20, 12), P('b', 20, 11), L('ab', 'a', 'b')], constraints: [C('tangent', ['ab', 'k']), C('radius', ['k'], 10), C('coincident', ['m', 'O']), C('horizontal', ['ab'])] };
  assert.ok(settle(s, Number).ok); near(s.entities[2].y, 10); near(s.entities[3].y, 10);
});
test('an elongated hole counts its freedom right although lines and arcs share points', () => {
  const s = { entities: [P('m', -10, 0), P('n', 10, 0), P('a', -10, -5), P('b', 10, -6), P('c', 11, 5), P('d', -10, 5), L('ab', 'a', 'b'), L('cd', 'c', 'd'), { id: 'x', type: 'arc', c: 'n', p1: 'b', p2: 'c' }, { id: 'y', type: 'arc', c: 'm', p1: 'd', p2: 'a' }],
    constraints: [C('tangent', ['ab', 'x']), C('tangent', ['cd', 'x']), C('tangent', ['ab', 'y']), C('tangent', ['cd', 'y']), C('equal', ['x', 'y'])] };
  const r = settle(s, Number); assert.ok(r.ok); assert.equal(r.free, 5); assert.equal(r.redundant.size, 0);
});
test('formulas with parameters in any order, and errors that say what is wrong', () => {
  const { scope, errors } = scopeOf([{ name: 'B', value: 'A/2 + 1' }, { name: 'A', value: '2*(3+4)' }, { name: 'X', value: 'Y' }, { name: 'Y', value: 'X' }]);
  assert.deepEqual(scope, { B: 8, A: 14 }); assert.ok(errors.X && errors.Y); near(evaluate('sin(30) * 1 in', {}), 12.7); near(evaluate('-2^2 + 1,5', {}), -2.5);
  assert.throws(() => evaluate('constructor', {}), /unknown parameter/); assert.throws(() => evaluate('1 +', {})); assert.throws(() => evaluate('1/0', {}));
});
test('islands and holes of a profile', () => {
  const ring = (i, r) => [P(`m${i}`, 0, 0), { id: `c${i}`, type: 'circle', c: `m${i}`, r }], r = regions({ entities: [...ring(1, 30), ...ring(2, 20), ...ring(3, 10)] });
  assert.equal(r.length, 2); assert.equal(r[0].holes.length, 1); assert.equal(r[1].holes.length, 0);
});
