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

// ------------------------------------------------------------ out of a part
// A text of CATIA as a tree. A bare number there is no length, or it is one in metres.
function theirs(text, on) {
  const tokens = [...text.replace(/\s+/g, ' ').matchAll(/\s*(?:#(\d+)_?|((?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|([A-Za-z]+)|(\*\*|\S))/gy)].map(m => m[1] ? { at: +m[1] } : m[2] ? { n: +m[2] } : m[3] ? { id: m[3] } : { op: m[4] });
  let p = 0; const take = op => tokens[p]?.op === op && !!++p, no = () => { throw new Error('not read'); }, need = op => take(op) || no(), SIZE = { mm: [1, 0], cm: [10, 0], m: [1000, 0], in: [25.4, 0], deg: [1, 1], rad: [180 / Math.PI, 1] };
  const atom = () => {
    const t = tokens[p++] || no(); if (t.at) return { id: on[t.at - 1]?.name || no(), kind: ONE[on[t.at - 1].kind] };
    if (t.n !== undefined) { const u = Object.hasOwn(SIZE, tokens[p]?.id || '') && SIZE[tokens[p].id]; if (!u) return { n: t.n, kind: [0, 0] }; p++; return { n: t.n * u[0], kind: u[1] ? [0, 1] : [1, 0] }; }
    if (t.id && take('(')) { const args = [sum()]; while (take(',')) args.push(sum()); need(')'); return Object.hasOwn(NAMED, t.id) ? { f: t.id, args } : no(); }
    if (t.op === '(') { const v = sum(); need(')'); return v; } return t.id === 'PI' ? { n: Math.PI, kind: [0, 0] } : no();
  };
  const signed = () => { if (take('-')) return { op: 'neg', a: signed() }; if (take('+')) return signed(); const a = atom(); return take('**') ? { op: '^', a, b: signed() } : a; };
  const product = () => { let a = signed(); for (;;) if (take('*')) a = { op: '*', a, b: signed() }; else if (take('/')) a = { op: '/', a, b: signed() }; else return a; }, sum = () => { let a = product(); for (;;) if (take('+')) a = { op: '+', a, b: product() }; else if (take('-')) a = { op: '-', a, b: product() }; else return a; };
  const v = sum(); return p < tokens.length ? no() : v;
}
// { text, kind } in the words of this program, where lengths are in mm and angles in degrees. What CATIA adds in metres gets its factor.
function ours(q) {
  const wrap = (r, least) => r.rank < least ? `(${r.text})` : r.text, scaled = (r, kind) => same(r.kind, kind) ? r : same(r.kind, [0, 0]) && (kind[0] === 1 || kind[1] === 1) && kind[0] + kind[1] === 1 ? { text: `${wrap(r, 2)}*${kind[0] ? 1000 : '180/pi'}`, rank: 2, kind } : (() => { throw new Error('kinds'); })();
  if (q.n !== undefined) return { text: digits(q.n), rank: 4, kind: q.kind, n: q.n }; if (q.id) return { text: q.id, rank: 4, kind: q.kind };
  const level = (a, b) => { const k = same(a.kind, [0, 0]) ? b.kind : a.kind; return [scaled(a, k), scaled(b, k), k]; };
  if (q.f) {
    let a = q.args.map(ours); if (['sin', 'cos', 'tan'].includes(q.f)) return { text: `${q.f}(${scaled(a[0], [0, 1]).text})`, rank: 4, kind: [0, 0] }; if (q.f[0] === 'a' && q.f !== 'abs') return { text: `${q.f}(${scaled(a[0], [0, 0]).text})`, rank: 4, kind: [0, 1] };
    const k = a.reduce((k, x) => same(k, [0, 0]) ? x.kind : k, [0, 0]); a = a.map(x => scaled(x, k)); return { text: `${q.f}(${a.map(x => x.text).join('; ')})`, rank: 4, kind: q.f === 'sqrt' ? k.map(x => x / 2) : k };
  }
  const a = ours(q.a); if (q.op === 'neg') return { text: `-${wrap(a, 3)}`, rank: 1, kind: a.kind }; const b = ours(q.b);
  if (q.op === '+' || q.op === '-') { const [x, y, kind] = level(a, b); return { text: `${wrap(x, 1)} ${q.op} ${wrap(y, 2)}`, rank: 1, kind }; }
  if (q.op === '^') { if (!same(b.kind, [0, 0]) || b.n === undefined && !same(a.kind, [0, 0])) throw new Error('kinds'); return { text: `${wrap(a, 4)}^${wrap(b, 4)}`, rank: 3, kind: a.kind.map(x => x * (b.n ?? 0)) }; }
  return { text: `${wrap(a, 2)}${q.op}${wrap(b, 3)}`, rank: 2, kind: a.kind.map((x, i) => q.op === '*' ? x + b.kind[i] : x - b.kind[i]), scaled };
}
// The text of this program for a formula of a part, or null. `value` is the number the part stores: only a text that gives it counts.
export function spoken(body, on, kind, value, scope) {
  try {
    let r = ours(theirs(body, on)); const k = ONE[kind]; if (!same(r.kind, k)) { if (!same(r.kind, [0, 0]) || kind === 'Real' || kind === 'Integer') return null; r = { text: `${r.rank < 2 ? `(${r.text})` : r.text}*${k[0] ? 1000 : '180/pi'}` }; }
    const v = evaluate(r.text, scope); return Math.abs(v - value) < 1e-6 * Math.max(1, Math.abs(value)) ? r.text : null;
  } catch { return null; }
}

const FIELDS = { pad: ['limit1', 'limit2'], pocket: ['limit1', 'limit2'] }, PLACES = {
  diameter: ['diameter'], depth: ['limit'], head0: ['headDiameter'], head1: ['headDepth'], radius: ['radius'], length: ['length'], step: ['step1', 'step2', 'angle'], step2: ['step2', 'step1'], count: ['count1', 'count', 'count2'], count2: ['count2', 'count1'], angle0: ['angle1', 'angle2'], angle1: ['angle2', 'angle1'], offset: ['offset'], thin0: ['thin1', 'thin2'], thin1: ['thin2', 'thin1'] };
// Parameters and formulas of an opened part in its features. `places` leads from a constraint of the part to the one made from it:
// { 'sketch kN': [[feature id, constraint id]] }. Gives { features, parameters, taken, left }. No number changes: a dimension gets a
// text only where that gives the number it has.
export function driven(features, plan, places) {
  const out = structuredClone(features), names = new Map(), used = new Set(), parameters = [], scope = {}; let taken = 0, left = plan.formulas || 0;
  const fresh = name => { let n = String(name).replace(/[^\wÄÖÜäöüß.]/g, '_').replace(/^(?![A-Za-zÄÖÜäöüß_])/, 'P_'); if (/^(pi|mm|cm|m|in|deg)$/i.test(n)) n += '_'; const base = n; for (let k = 2; used.has(n); k++) n = `${base}_${k}`; used.add(n); return n; }, key = w => w.name !== undefined ? `p ${w.name}` : w.op ? `o ${w.op[0]} ${w.dimension}` : `c ${w.sketch} ${w.constraint}`;
  const add = (w, label) => { const k = key(w); if (!names.has(k)) { const name = fresh(label); names.set(k, name); parameters.push({ name, value: w.value }); scope[name] = w.value; } return names.get(k); };
  // Where a dimension stands here: [[object, field, the factor from the stored number]].
  const near = (a, b) => Math.abs(a - b) < 1e-6 * Math.max(1, Math.abs(b));
  const spots = w => {
    if (w.sketch) return (places[`${w.sketch} ${w.constraint}`] || []).flatMap(([f, c]) => { const q = out.find(g => g.id === f)?.constraints.find(x => x.id === c); return !q || typeof q.value !== 'number' ? [] : near(q.value, w.value) ? [[q, 'value', 1]] : q.type === 'diameter' && near(q.value, 2 * w.value) ? [[q, 'value', 2]] : []; });
    return out.filter(f => w.op.includes(f.name) && f.type !== 'sketch').flatMap(f => { for (const n of w.dimension === 'to' ? FIELDS[f.type] || [] : w.dimension === 'from' ? [...FIELDS[f.type] || []].reverse() : PLACES[w.dimension] || []) { const o = f[n] && typeof f[n] === 'object' ? f[n] : f, k = o === f ? n : 'value'; if (o !== f && (o.mode || 'dim') !== 'dim') continue; if (typeof o[k] === 'number' && near(o[k], w.value)) return [[o, k, 1]]; } return []; });
  };
  for (const p of plan.parameters || []) add(p, p.name);
  const list = (plan.relations || []).map(r => ({ r, at: r.to.name === undefined ? spots(r.to) : null })), followed = new Set((plan.relations || []).flatMap(r => r.on.map(key)));
  for (const { r, at } of list) {
    if (at && !at.length) { left++; continue; }
    const kept = parameters.length, need = r.on.filter(w => w.name === undefined && !names.has(key(w))), from = need.map(spots); if (from.some(s => !s.length)) { left++; continue; }
    // A dimension that others follow becomes a parameter, because a formula here can name nothing else.
    const on = r.on.map(w => ({ name: add(w, w.name ?? (w.op ? `${w.op[0]}_${w.dimension}` : `Dimension_${w.constraint.slice(1)}`)), kind: w.kind })), text = spoken(r.body, on, r.to.kind, r.to.value, scope);
    if (!text) { for (const p of parameters.splice(kept)) { used.delete(p.name); delete scope[p.name]; for (const [k, n] of names) if (n === p.name) names.delete(k); } left++; continue; }
    from.forEach((s, i) => { for (const [o, k, by] of s) o[k] = by === 1 ? names.get(key(need[i])) : `${by}*${names.get(key(need[i]))}`; });
    // One that is driven and is followed by others stands between them as a parameter as well.
    if (at && followed.has(key(r.to)) && !names.has(key(r.to))) { const n = add(r.to, r.to.op ? `${r.to.op[0]}_${r.to.dimension}` : `Dimension_${r.to.constraint.slice(1)}`); for (const [o, k, by] of at) o[k] = by === 1 ? n : `${by}*${n}`; }
    const self = names.get(key(r.to)); if (self) parameters.find(p => p.name === self).value = text; else for (const [o, k, by] of at) o[k] = by === 1 ? text : `${by}*(${text})`; taken++;
  }
  // Parameters that drive nothing here come along too, as far as a list of them can be read.
  const said = JSON.stringify([out, parameters.map(p => p.value)]), busy = parameters.filter(p => said.includes(p.name)), idle = parameters.filter(p => !busy.includes(p));
  return { features: out, parameters: [...busy, ...idle.slice(0, Math.max(0, 200 - busy.length))], taken, left };
}
