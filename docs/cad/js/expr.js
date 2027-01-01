// Numbers, parameters and formulas. A value is a number or a text such as "Width/2 + 3".
const FUNCS = {
  sin: a => Math.sin(a * Math.PI / 180), cos: a => Math.cos(a * Math.PI / 180), tan: a => Math.tan(a * Math.PI / 180),
  asin: a => Math.asin(a) * 180 / Math.PI, acos: a => Math.acos(a) * 180 / Math.PI, atan: a => Math.atan(a) * 180 / Math.PI,
  sqrt: Math.sqrt, abs: Math.abs, min: Math.min, max: Math.max, round: Math.round, floor: Math.floor, ceil: Math.ceil,
};
const UNITS = { mm: 1, cm: 10, m: 1000, in: 25.4, deg: 1 };

export function evaluate(text, scope = {}) {
  if (typeof text === 'number') return text;
  const src = String(text).trim().replace(/^=/, '');
  if (!src) throw new Error('a value is missing');
  const tokens = [];
  // A comma in front of a number parts two values, as in min(A,7). Within a number it is a decimal sign, so min(1;5) needs the other one.
  const re = /\s*(?:(\d+(?:[.,]\d+)?(?:e[+-]?\d+)?|\.\d+)|([A-Za-zÄÖÜäöüß_][\wÄÖÜäöüß.]*)|(.))/gy;
  for (let m; re.lastIndex < src.length && (m = re.exec(src));) {
    if (m[1]) tokens.push({ n: parseFloat(m[1].replace(',', '.')) });
    else if (m[2]) tokens.push({ id: m[2] });
    else if (m[3].trim()) tokens.push({ op: m[3] });
  }
  let p = 0;
  const is = op => tokens[p]?.op === op;
  const take = op => is(op) && !!++p;
  const need = op => { if (!take(op)) throw new Error(`"${src}": ${op} expected`); };
  function atom() {
    const t = tokens[p++];
    if (!t) throw new Error(`"${src}" ends too early`);
    if (t.n !== undefined) {
      const u = tokens[p]?.id;
      if (u && Object.hasOwn(UNITS, u) && !Object.hasOwn(scope, u)) { p++; return t.n * UNITS[u]; }
      return t.n;
    }
    if (t.op === '(') { const v = sum(); need(')'); return v; }
    if (t.op === '-') return -power();
    if (t.op === '+') return power();
    if (t.id) {
      if (is('(')) {
        const f = Object.hasOwn(FUNCS, t.id.toLowerCase()) && FUNCS[t.id.toLowerCase()];
        if (!f) throw new Error(`unknown function ${t.id}`);
        p++;
        const args = [sum()];
        while (take(',') || take(';')) args.push(sum());
        need(')');
        return f(...args);
      }
      if (t.id.toLowerCase() === 'pi') return Math.PI;
      if (!Object.hasOwn(scope, t.id)) throw new Error(`unknown parameter ${t.id}`);
      return scope[t.id];
    }
    throw new Error(`"${src}": unexpected ${t.op}`);
  }
  function power() { const a = atom(); return take('^') ? a ** power() : a; }
  function product() {
    let a = power();
    for (;;) {
      if (take('*')) a *= power();
      else if (take('/')) a /= power();
      else return a;
    }
  }
  function sum() {
    let a = product();
    for (;;) {
      if (take('+')) a += product();
      else if (take('-')) a -= product();
      else return a;
    }
  }
  const v = sum();
  if (p < tokens.length) throw new Error(`"${src}" is not a formula`);
  if (!Number.isFinite(v)) throw new Error(`"${src}" gives no number`);
  return v;
}

// All parameters of a document as numbers, in any order of definition.
export function scopeOf(parameters = []) {
  const scope = {}, todo = new Map(parameters.map(q => [q.name, q.value]));
  const errors = {};
  for (let again = true; again && todo.size;) {
    again = false;
    for (const [name, value] of todo) {
      try { scope[name] = evaluate(value, scope); todo.delete(name); delete errors[name]; again = true; }
      catch (e) { errors[name] = e.message; }
    }
  }
  return { scope, errors };
}
