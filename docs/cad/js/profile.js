// Closed outlines of a sketch. Works on plain sketch data and needs no kernel.
//
// A sketch holds points { id, type: 'point', x, y }, lines { p1, p2 }, circles { c, r },
// arcs { c, p1, p2 } against the clock from p1 to p2, and splines { pts }. Everything refers to points by id.
const TOL = 1e-5;

export function table(sketch) {
  const at = new Map(sketch.entities.map(e => [e.id, e]));
  return { at, xy: id => { const p = at.get(id); if (!p) throw new Error('a point of the sketch is missing'); return [p.x, p.y]; } };
}

// One curve as { id, a, b, kind, via?, pts?, circle? }, in the direction it is drawn.
export function curve(e, t) {
  if (e.type === 'line') return { id: e.id, kind: 'line', a: t.xy(e.p1), b: t.xy(e.p2) };
  if (e.type === 'circle') return { id: e.id, kind: 'circle', c: t.xy(e.c), r: e.r };
  if (e.type === 'arc') {
    const c = t.xy(e.c), a = t.xy(e.p1), b = t.xy(e.p2), r = Math.hypot(a[0] - c[0], a[1] - c[1]);
    const a0 = Math.atan2(a[1] - c[1], a[0] - c[0]);
    let s = Math.atan2(b[1] - c[1], b[0] - c[0]) - a0;
    while (s <= 1e-9) s += 2 * Math.PI;
    return { id: e.id, kind: 'arc', a, b, c, r, a0, sweep: s, via: [c[0] + r * Math.cos(a0 + s / 2), c[1] + r * Math.sin(a0 + s / 2)] };
  }
  if (e.type === 'spline') { const pts = e.pts.map(t.xy); return { id: e.id, kind: 'spline', pts, a: pts[0], b: pts[pts.length - 1] }; }
  return null;
}
export const reversed = c => c.kind === 'circle' ? c : {
  ...c, a: c.b, b: c.a, ...(c.kind === 'arc' ? { a0: c.a0 + c.sweep, sweep: -c.sweep } : {}), ...(c.pts ? { pts: [...c.pts].reverse() } : {}),
};

// Points along a curve, without its last one.
export function sampled(c, n = 24) {
  if (c.kind === 'line') return [c.a];
  if (c.kind === 'circle') return Array.from({ length: 2 * n }, (_, i) => [c.c[0] + c.r * Math.cos(Math.PI * i / n), c.c[1] + c.r * Math.sin(Math.PI * i / n)]);
  if (c.kind === 'arc') return Array.from({ length: n }, (_, i) => [c.c[0] + c.r * Math.cos(c.a0 + c.sweep * i / n), c.c[1] + c.r * Math.sin(c.a0 + c.sweep * i / n)]);
  return splinePoints(c.pts, n).slice(0, -1);
}
// A smooth curve through points, for display and for telling inside from outside. The kernel builds its own.
export function splinePoints(p, n = 12) {
  const out = [], g = i => p[Math.max(0, Math.min(p.length - 1, i))];
  for (let i = 0; i < p.length - 1; i++) for (let k = 0; k < n; k++) {
    const t = k / n, [a, b, c, d] = [g(i - 1), g(i), g(i + 1), g(i + 2)];
    out.push([0, 1].map(j => 0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3)));
  }
  out.push(p[p.length - 1]);
  return out;
}
export const area = poly => poly.reduce((s, [x, y], i) => { const [u, v] = poly[(i + 1) % poly.length]; return s + (x * v - u * y) / 2; }, 0);
export function inside([x, y], poly) {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [a, b] = poly[i], [p, q] = poly[j];
    if ((b > y) !== (q > y) && x < (p - a) * (y - b) / (q - b) + a) c = !c;
  }
  return c;
}

// Curves chained end to end. Gives closed loops, open chains and the places where more than two curves meet.
export function chains(curves) {
  const loops = curves.filter(c => c.kind === 'circle').map(c => [c]);
  const left = curves.filter(c => c.kind !== 'circle'), open = [], near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < TOL;
  const branch = left.flatMap(c => [c.a, c.b]).filter((p, _, all) => all.filter(q => near(p, q)).length > 2);
  while (left.length) {
    const chain = [left.pop()];
    for (let grown = true; grown;) {
      grown = false;
      const end = chain[chain.length - 1].b, start = chain[0].a;
      if (near(end, start)) break;
      for (let i = 0; i < left.length; i++) {
        const c = left[i];
        if (near(c.a, end)) chain.push(c);
        else if (near(c.b, end)) chain.push(reversed(c));
        else if (near(c.b, start)) chain.unshift(c);
        else if (near(c.a, start)) chain.unshift(reversed(c));
        else continue;
        left.splice(i, 1); grown = true; break;
      }
    }
    (near(chain[chain.length - 1].b, chain[0].a) ? loops : open).push(chain);
  }
  return { loops, open, branch };
}

// The regions of a sketch: [{ outer, holes }], outlines against the clock, holes inside them.
export function regions(sketch, what = 'The sketch') {
  const t = table(sketch);
  const curves = sketch.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, t)).filter(Boolean);
  if (!curves.length) throw new Error(`${what} holds no profile`);
  const { loops, open, branch } = chains(curves);
  if (branch.length) throw new Error(`${what}: more than two curves meet at ${branch[0].map(x => x.toFixed(2)).join(', ')}`);
  if (open.length) throw new Error(`${what}: the profile is open at ${open[0][0].a.map(x => x.toFixed(2)).join(', ')}`);
  return nested(loops);
}
export function nested(loops) {
  const all = loops.map(l => { const poly = l.flatMap(c => sampled(c)); const s = area(poly); return { loop: s < 0 ? l.map(reversed).reverse() : l, poly, size: Math.abs(s) }; })
    .filter(l => l.size > 1e-9).sort((a, b) => b.size - a.size);
  all.forEach((l, i) => { l.up = all.slice(0, i).filter(k => inside(l.poly[0], k.poly)); l.depth = l.up.length; });
  return all.filter(l => l.depth % 2 === 0).map(l => ({
    outer: l.loop, size: l.size, depth: l.depth,
    holes: all.filter(k => k.depth === l.depth + 1 && k.up.includes(l)).map(k => k.loop),
  }));
}
