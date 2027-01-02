// node --test tools/cad/drawing.test.mjs
// Drawings: what each view shows, which dimensions it gets, and that the three files hold the same sheet.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { views, sheet, toSVG, toPDF, toDXF, SHEETS, VIEWS } = await lib('drawing'), { toFeatures } = await lib('plan');
const rect = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] }), B = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-40, -25, 80, 50) };
const hole = (name, x, y, diameter, more) => ({ kind: 'hole', name, x, y, diameter, depth: null, ...more }), body = ops => { const K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); assert.deepEqual(b.errors, {}); return [K, b.state.body, b.state.threads]; };
const seen = (ops, how) => { const [K, b, threads] = body(ops); return views(K, b, { threads, ...how }); }, view = (d, n) => d.views.find(v => v.name === n), texts = s => s.items.filter(i => i.t === 'text' && i.w === 'dimension' || i.t === 'text' && /^(\d+x )?[ØRM]?[\d.]+(x[\d.]+)?$/.test(i.text)).map(i => i.text);
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) < e * (1 + Math.abs(b)), `${a} is not ${b}`), size = v => [v.box[1][0] - v.box[0][0], v.box[1][1] - v.box[0][1]], length = (v, w) => v.curves.filter(c => c.w === w).reduce((s, c) => s + (c.t === 'line' ? Math.hypot(c.a[0] - c.b[0], c.a[1] - c.b[1]) : c.r * (c.to - c.from)), 0);
test('the views of a block with a bore', () => {
  const d = seen([B, hole('H', 10, 5, 12)]), [f, l, t] = ['front', 'left', 'top'].map(n => view(d, n)); assert.equal(d.views.length, 4);
  [[f, [80, 20]], [l, [50, 20]], [t, [80, 50]]].forEach(([v, s]) => size(v).forEach((x, i) => near(x, s[i])));
  // Outside the outline alone is visible, and the bore is two hidden lines over the whole height. From above its circle is one whole arc.
  near(length(f, 'edge'), 200); near(length(f, 'hidden'), 40); near(length(l, 'hidden'), 40); const arcs = t.curves.filter(c => c.t === 'arc'); assert.equal(arcs.length, 1); near(arcs[0].r, 6); near(arcs[0].to - arcs[0].from, 2 * Math.PI); near(length(t, 'hidden'), 0); arcs[0].c.forEach((x, i) => near(x, [10, 5][i]));
  // Seen from the left the front of the part lies on the right.
  const at = l.curves.filter(c => c.w === 'hidden').map(c => c.a[0]).sort((a, b) => a - b); near(at[0], -11); near(at[1], 1); assert.ok(VIEWS.left.X[1] === -1);
});
test('the third angle has the view from the right, and the top view above', () => {
  const d = seen([B, hole('H', 10, 5, 12)], { third: true }), s = sheet(d); assert.ok(view(d, 'right') && !view(d, 'left')); const y = n => view(d, n).P(view(d, n).box[0])[1]; assert.ok(y('top') > y('front')); const e = seen([B]); sheet(e); assert.ok(view(e, 'top').P([0, 0])[1] < view(e, 'front').P([0, 0])[1]); assert.ok(s.items.some(i => i.text === 'Third angle'));
});
test('a section shows what is cut, with lines at the given distance', () => {
  const d = seen([B, hole('H', 10, 5, 12)], { section: { across: 'Y', at: 5 } }), v = view(d, 'section'), s = sheet(d, { format: 'A3', scale: 1 }), h = s.items.filter(i => i.w === 'hatch'); near(v.at, 5);
  // The lines stand 3 mm apart on the paper, so their length times 3 is the area: 80 x 20 less the bore.
  near(h.reduce((q, i) => q + Math.hypot(i.a[0] - i.b[0], i.a[1] - i.b[1]), 0) * 3, (80 - 12) * 20, .02); assert.equal(s.items.filter(i => i.text === 'A').length, 2); assert.ok(s.items.some(i => /^A-A/.test(i.text)));
});
test('each length stands once: sizes, steps, places of holes, diameters, radii and threads', () => {
  const step = { kind: 'pocket', name: 'P', plane: 'XY', from: 12, to: 20, profile: rect(20, -25, 20, 50) }, round = { kind: 'fillet', name: 'F', radius: 6, edges: [[{ feature: 'A', face: 'side', at: [[-40, 25], [-40, -25]] }, { feature: 'A', face: 'side', at: [[-40, -25], [40, -25]] }]] };
  const d = seen([B, step, hole('H', -20, 5, 9), hole('I', 0, 5, 9), hole('T', 30, -10, 6.8, { thread: { designation: 'M8', diameter: 8, depth: 12, pitch: 1.25 } }), round]), s = texts(sheet(d)).sort();
  assert.deepEqual(s, ['12', '15', '20', '20', '2x Ø9', '30', '40', '50', '60', '70', '80', 'M8x1.25', 'R6'].sort());
});
test('a turned part has its diameters side by side and its holes on a circle', () => {
  const rod = (n, r, a, b) => ({ kind: 'pad', name: n, plane: 'XY', from: a, to: b, profile: { circle: [0, 0, r] } }), around = [0, 1, 2, 3].map(i => hole(`H${i}`, 30 * Math.cos(i * Math.PI / 2), 30 * Math.sin(i * Math.PI / 2), 7)), d = seen([rod('A', 40, 0, 10), rod('C', 15, 10, 40), ...around]), s = sheet(d);
  assert.deepEqual(texts(s).sort(), ['Ø30', 'Ø80', 'Ø60', '4x Ø7', '10', '40'].sort());
});
test('the sheet is as large as it has to be and nothing leaves its frame', () => {
  for (const [k, want] of [[.2, 'A4'], [1, null], [12, null]]) for (const how of [{}, { section: { across: 'X' } }, { iso: false, section: { across: 'Z' } }]) {
    const d = seen([{ ...B, to: 20 * k, profile: rect(-40 * k, -25 * k, 80 * k, 50 * k) }, hole('H', 10 * k, 5 * k, 12 * k)], how), s = sheet(d); if (want && !how.section) assert.equal(s.form, want); assert.deepEqual([s.w, s.h], SHEETS[s.form]);
    const p = s.items.flatMap(i => i.t === 'line' ? [i.a, i.b] : i.t === 'arc' ? [[i.c[0] - i.r, i.c[1] - i.r], [i.c[0] + i.r, i.c[1] + i.r]] : i.t === 'text' ? [i.at] : i.p); assert.ok(p.every(([x, y]) => x >= 19.99 && x <= s.w - 9.99 && y >= 9.99 && y <= s.h - 9.99), `${s.form} ${s.scale} ${JSON.stringify(how)}`);
  }
});
test('the three files hold the sheet', () => {
  const s = sheet(seen([B, hole('H', 10, 5, 12)], { section: { across: 'Y' } }), { title: { name: 'A & B <1>', by: 'x (y)' } }), svg = toSVG(s), pdf = toPDF(s), dxf = toDXF(s).split('\n'), count = t => s.items.filter(i => i.t === t).length;
  assert.ok(svg.includes('A &amp; B &lt;1&gt;') && svg.includes('Ø12') && !/NaN|undefined/.test(svg)); assert.ok(pdf.includes('(x \\(y\\)) Tj') && pdf.includes('\\33012') && !/NaN|undefined/.test(pdf));
  // Every object of the PDF stands where its table says.
  const start = +pdf.match(/startxref\n(\d+)/)[1]; assert.equal(pdf.slice(start, start + 4), 'xref'); [...pdf.matchAll(/^(\d{10}) 00000 n/gm)].forEach((m, i) => assert.ok(pdf.slice(+m[1]).startsWith(`${i + 1} 0 obj`))); const stream = pdf.match(/<< \/Length (\d+) >>\nstream\n([\s\S]*?)\nendstream/); assert.equal(stream[2].length, +stream[1]);
  const pairs = []; for (let i = 0; i + 1 < dxf.length; i += 2) pairs.push([+dxf[i], dxf[i + 1]]); const kinds = pairs.filter(p => p[0] === 0).map(p => p[1]), n = k => kinds.filter(x => x === k).length; assert.ok(pairs.every(p => Number.isInteger(p[0]))); assert.equal(kinds.at(-1), 'EOF'); assert.equal(n('LINE'), count('line')); assert.equal(n('TEXT'), count('text')); assert.equal(n('ARC') + n('CIRCLE'), count('arc')); assert.equal(n('SOLID'), count('fill')); assert.ok(pairs.some(p => p[1] === '%%c12'));
});
test('what finds no room for a dimension is counted', () => {
  const comb = n => Array.from({ length: n }, (_, i) => ({ kind: 'pocket', name: `P${i}`, plane: 'XY', from: 12, to: 20, profile: rect(-35 + 10 * i, -25, 4, 50) })); assert.equal(sheet(seen([B, ...comb(2)])).left, 0); assert.equal(sheet(seen([B, ...comb(4)])).left, 3); assert.equal(sheet(seen([B, ...comb(4)]), { dimensions: false }).left, 0);
});
const { runs } = await lib('drawing');
test('dimensions by hand, their tolerances, and those that are put away', () => {
  const d = seen([B, hole('H', 10, 5, 12)]), P = [[-40, -25], [40, 25]], own = [{ id: 'a', view: 'top', kind: 'free', a: P[0], b: P[1], off: [5, 20] }, { id: 'b', view: 'top', kind: 'h', a: P[1], b: P[0], off: [0, 9] }, { id: 'c', view: 'top', kind: 'round', c: [10, 5], r: 6, full: true, off: [20, 20] }];
  const s = sheet(d, { own, after: { a: '±0.1', c: ' H7', 'front:h:-40:40': '±0.2' }, hide: ['front:v:0:20', 'top:o:Ø12'] }), by = id => s.items.find(i => i.id === id); assert.equal(s.lost, 0);
  assert.equal(by('a').text, `${Math.round(Math.hypot(80, 50) * 1000) / 1000}±0.1`); near(by('a').turn, Math.atan2(50, 80) * 180 / Math.PI, 1e-4); assert.equal(by('b').text, '80'); assert.equal(by('c').text, 'Ø12 H7'); assert.equal(by('front:h:-40:40').text, '80±0.2');
  assert.ok(!by('front:v:0:20') && !by('top:o:Ø12')); assert.ok(toDXF(s).includes('%%p0.1') && toPDF(s).includes('\\2610.1') && toSVG(s).includes('rotate(-32.'));
  // Each tip of an arrow lies on the place it measures, moved square to the line.
  const q = s.P.top(P[0]), line = s.items.filter(i => i.w === 'dimension' && i.t === 'line'); assert.ok(line.some(l => Math.abs(l.a[1] - l.b[1]) < 1e-9 && Math.abs(Math.min(l.a[0], l.b[0]) - q[0]) < 1e-6 && Math.abs(l.a[1] - s.P.top(P[1])[1] - 9) < 1e-6));
});
test('a dimension whose place is gone is left out and counted', () => {
  const own = [{ id: 'a', view: 'top', kind: 'h', a: [-40, -25], b: [40, -25], off: [0, -40] }, { id: 'b', view: 'top', kind: 'round', c: [10, 5], r: 6, full: true, off: [20, 20] }, { id: 'c', view: 'right', kind: 'h', a: [0, 0], b: [1, 0], off: [0, 0] }];
  const s = sheet(seen([{ ...B, profile: rect(-40, -25, 90, 50) }, hole('H', 10, 5, 12)]), { own }); assert.equal(s.lost, 2); assert.ok(!s.items.some(i => i.id === 'a') && s.items.some(i => i.id === 'b'));
});
test('where the number stands says which way a dimension runs', () => { const p = [0, 0], q = [10, 6]; assert.deepEqual([runs(p, q, [5, 20]), runs(p, q, [5, -3]), runs(p, q, [30, 3]), runs(p, q, [5, 3]), runs(p, [10, 0], [30, 2]), runs(p, [0, 10], [2, 30])], ['h', 'h', 'v', 'free', 'h', 'v']); });
