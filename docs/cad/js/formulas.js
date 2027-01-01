// The parameters and formulas of a document in the words of CATIA (H-246).
//
// CATIA computes in metres and radians, this program with plain numbers in mm and degrees. So a number beside a length needs its
// unit. Where the kinds fit, a formula stays as it was typed: `Width/2 + 3` becomes `#1_ /2+3mm`. Where they do not, such as a length
// times a length, each length is divided by 1mm first, and what comes out is what this program computes.
import { evaluate } from './expr.js';

const NAMED = { sin: 1, cos: 1, tan: 1, asin: 1, acos: 1, atan: 1, sqrt: 1, abs: 1, min: 2, max: 2 }, UNIT = ['mm', 'deg'], ONE = { LENGTH: [1, 0], ANGLE: [0, 1], Real: [0, 0], Integer: [0, 0] };
const same = (a, b) => a[0] === b[0] && a[1] === b[1];
// A formula as a tree, with everything that names no parameter worked out. Null where it holds what CATIA was not seen to know.
export function parse(text) {
  const src = String(text).trim().replace(/^=/, ''), tokens = [...src.matchAll(/\s*(?:(\d+(?:[.,]\d+)?(?:e[+-]?\d+)?|\.\d+)|([A-Za-zÄÖÜäöüß_][\wÄÖÜäöüß.]*)|(\S))/gy)].map(m => m[1] ? { n: parseFloat(m[1].replace(',', '.')) } : m[2] ? { id: m[2] } : { op: m[3] });
  let p = 0; const take = op => tokens[p]?.op === op && !!++p, no = () => { throw new Error('not for CATIA'); }, need = op => take(op) || no(), fold = q => { const k = [q.a, q.b, ...(q.args || [])].filter(Boolean); return k.every(x => x.n !== undefined) ? { n: evaluate(plain(q), {}) } : q; };
  const atom = () => {
    const t = tokens[p++] || no(); if (t.n !== undefined) { const u = tokens[p]?.id, k = { mm: 1, cm: 10, m: 1000, in: 25.4, deg: 1 }[u]; if (k) p++; return { n: t.n * (k || 1) }; }
    if (t.op === '(') { const v = sum(); need(')'); return v; } if (t.op === '-') return fold({ op: 'neg', a: power() }); if (t.op === '+') return power(); if (!t.id) no();
    if (take('(')) { const f = t.id.toLowerCase(), args = [sum()]; while (take(',') || take(';')) args.push(sum()); need(')'); const q = { f, args }; if (args.every(a => a.n !== undefined)) return { n: evaluate(plain(q), {}) }; if (!NAMED[f] || NAMED[f] === 1 && args.length > 1) no(); return q; }
    return t.id.toLowerCase() === 'pi' ? { n: Math.PI } : { id: t.id };
  };
  const power = () => { const a = atom(); return take('^') ? fold({ op: '^', a, b: power() }) : a; }, product = () => { let a = power(); for (;;) if (take('*')) a = fold({ op: '*', a, b: power() }); else if (take('/')) a = fold({ op: '/', a, b: power() }); else return a; };
  const sum = () => { let a = product(); for (;;) if (take('+')) a = fold({ op: '+', a, b: product() }); else if (take('-')) a = fold({ op: '-', a, b: product() }); else return a; };
  try { const v = sum(); return p < tokens.length ? null : v; } catch { return null; }
}
const plain = q => q.n !== undefined ? `(${q.n})` : q.id ? q.id : q.f ? `${q.f}(${q.args.map(plain).join(',')})` : q.op === 'neg' ? `(-${plain(q.a)})` : `(${plain(q.a)}${q.op}${plain(q.b)})`;
const named = q => q.id ? [q.id] : [q.a, q.b, ...(q.args || [])].filter(Boolean).flatMap(named);

// How often a length and an angle stand in it. Null for a number, which takes the kind of what stands beside it. Throws where kinds do not fit.
function kindOf(q, types) {
  const k = x => kindOf(x, types), fit = (a, b) => { if (a && b && !same(a, b)) throw new Error('kinds'); return a || b; }, flat = x => { if (x && !same(x, [0, 0])) throw new Error('kinds'); return [0, 0]; };
  if (q.n !== undefined) return null; if (q.id) return ONE[types[q.id]];
  if (q.f) { const a = q.args.map(k); if (['sin', 'cos', 'tan'].includes(q.f)) { fit(a[0], [0, 1]); return [0, 0]; } if (q.f[0] === 'a' && q.f !== 'abs') { flat(a[0]); return [0, 1]; } const d = a.reduce(fit); return q.f === 'sqrt' ? d.map(x => x / 2) : d; }
  if (q.op === 'neg') return k(q.a); if (q.op === '+' || q.op === '-') return fit(k(q.a), k(q.b));
  const a = k(q.a) || [0, 0]; if (q.op === '^') { flat(k(q.b)); if (q.b.n === undefined) return flat(a); return a.map(x => x * q.b.n); }
  const b = k(q.b) || [0, 0]; return a.map((x, i) => q.op === '*' ? x + b[i] : x - b[i]);
}
const digits = n => { const t = String(Math.round(n * 1e9) / 1e9); return t.includes('e') ? n.toFixed(9).replace(/\.?0+$/, '') : t; }, RANK = { '+': 1, '-': 1, '*': 2, '/': 2, neg: 2, '^': 3 }, rank = q => q.op ? RANK[q.op] : q.n < 0 ? 1 : 4;
// The text, for what comes out as `want`. `at` gives the place of a parameter.
function written(q, want, types, at) {
  const sub = (x, w, least) => { const t = written(x, w, types, at); return rank(x) < least ? `(${t})` : t; }, kind = x => kindOf(x, types) || [0, 0];
  if (q.n !== undefined) { const i = want.findIndex(x => x); if (i < 0) return digits(q.n); if (want[i] === 1 && !want[1 - i]) return `${digits(q.n)}${UNIT[i]}`; throw new Error('kinds'); }
  if (q.id) return `#${at(q.id)}_ `;
  if (q.f) { const w = ['sin', 'cos', 'tan'].includes(q.f) ? [0, 1] : q.f[0] === 'a' && q.f !== 'abs' ? [0, 0] : q.f === 'sqrt' ? want.map(x => 2 * x) : want; return `${q.f}(${q.args.map(a => written(a, w, types, at)).join(',')})`; }
  if (q.op === 'neg') return `-${sub(q.a, want, 3)}`; if (q.op === '+' || q.op === '-') return `${sub(q.a, want, 1)}${q.op}${sub(q.b, want, 2)}`;
  if (q.op === '^') return `${sub(q.a, kind(q.a), 4)}**${sub(q.b, [0, 0], 4)}`;
  return `${sub(q.a, kind(q.a), 2)}${q.op}${sub(q.b, kind(q.b), 3)}`;
}
// The same with every length and angle made a plain number first, as this program computes.
function bare(q, types, at) {
  const sub = (x, least) => { const t = bare(x, types, at); return rank(x) < least ? `(${t})` : t; };
  if (q.n !== undefined) return digits(q.n); if (q.id) { const u = ONE[types[q.id]].findIndex(x => x); return u < 0 ? `#${at(q.id)}_ ` : `(#${at(q.id)}_ /1${UNIT[u]})`; }
  if (q.f) { const a = q.args.map(x => bare(x, types, at)); return ['sin', 'cos', 'tan'].includes(q.f) ? `${q.f}((${a[0]})*1deg)` : q.f[0] === 'a' && q.f !== 'abs' ? `(${q.f}(${a[0]})/1deg)` : `${q.f}(${a.join(',')})`; }
  if (q.op === 'neg') return `-${sub(q.a, 3)}`; if (q.op === '+' || q.op === '-') return `${sub(q.a, 1)}${q.op}${sub(q.b, 2)}`; return q.op === '^' ? `${sub(q.a, 4)}**${sub(q.b, 4)}` : `${sub(q.a, 2)}${q.op}${sub(q.b, 3)}`;
}
const fits = (q, kind, types) => { try { const k = kindOf(q, types); return !k || same(k, ONE[kind]); } catch { return false; } };
export function body(q, kind, types) {
  const on = [], at = id => { if (!on.includes(id)) on.push(id); return on.indexOf(id) + 1; };
  if (fits(q, kind, types)) try { return { body: written(q, ONE[kind], types, at), on }; } catch { on.length = 0; }
  // 360/n is an angle and 100/n a length, because the number in front is one.
  if ((q.op === '/' || q.op === '*') && q.a.n !== undefined && ONE[kind].some(Boolean) && fits(q, 'Real', types)) try { return { body: `${written(q.a, ONE[kind], types, at)}${q.op}${rank(q.b) < 3 ? `(${written(q.b, [0, 0], types, at)})` : written(q.b, [0, 0], types, at)}`, on }; } catch { on.length = 0; }
  const t = bare(q, types, at), u = ONE[kind].findIndex(x => x); return { body: u < 0 ? t : `(${t})*1${UNIT[u]}`, on };
}

// wanted: [{ text, kind, put }]. Gives each text that names a parameter its formula through `put`, and returns the parameters.
// A parameter is a length unless more of the formulas stay as they were typed with another kind.
export function formulated(parameters, scope, wanted) {
  const own = parameters.filter(p => Number.isFinite(scope[p.name])), known = new Set(own.map(p => p.name)), read = (text, kind, put) => { const q = typeof text === 'string' ? parse(text) : null; return q && q.n === undefined && named(q).every(n => known.has(n)) ? { q, kind, put } : null; };
  const list = wanted.map(w => read(w.text, w.kind, w.put)).filter(Boolean), defined = new Map(own.map(p => [p.name, read(p.value)]).filter(([, v]) => v)), types = Object.fromEntries(own.map(p => [p.name, 'LENGTH']));
  const score = () => list.filter(w => fits(w.q, w.kind, types)).length + [...defined].filter(([n, d]) => fits(d.q, types[n], types)).length;
  for (let pass = 0; pass < 2; pass++) for (const { name } of own) { let best = score(); for (const t of ['Real', 'ANGLE']) { const was = types[name]; types[name] = t; const s = score(); if (s > best) best = s; else types[name] = was; } }
  for (const w of list) if (w.kind === 'Integer' && w.q.id && types[w.q.id] === 'Real' && Number.isInteger(scope[w.q.id])) types[w.q.id] = 'Integer';
  for (const w of list) w.put(body(w.q, w.kind, types));
  return own.map(p => ({ name: p.name, kind: types[p.name], value: scope[p.name], ...(defined.has(p.name) ? { formula: body(defined.get(p.name).q, types[p.name], types) } : {}) }));
}
