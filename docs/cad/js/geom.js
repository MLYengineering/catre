// Small vector helpers and the frames of planes. A frame is { o, h, v, n }.
export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = a => Math.hypot(...a);
export const unit = a => mul(a, 1 / (len(a) || 1));
export const dist = (a, b) => len(sub(a, b));

// Horizontal and vertical direction of a sketch on each origin plane, as CATIA lays them.
export const PLANES = {
  XY: { o: [0, 0, 0], h: [1, 0, 0], v: [0, 1, 0], n: [0, 0, 1] },
  YZ: { o: [0, 0, 0], h: [0, 1, 0], v: [0, 0, 1], n: [1, 0, 0] },
  ZX: { o: [0, 0, 0], h: [-1, 0, 0], v: [0, 0, 1], n: [0, 1, 0] },
};

// The frame of a sketch on a plane with this normal. It agrees with the three origin planes.
// The origin is the part origin dropped onto the plane. V is z dropped onto the plane, so V looks up and H is level.
// Only on a level plane, within 1e-6, H is x dropped onto the plane. That is where CATIA changes over too.
export function frameFor(point, normal) {
  const n = unit(normal).map(x => Math.abs(x) < 1e-12 ? 0 : x), o = mul(n, dot(point, n));
  if (Math.hypot(n[0], n[1]) < 1e-6) { const h = unit([n[1] ** 2 + n[2] ** 2, -n[0] * n[1], -n[0] * n[2]]); return { o, h, v: cross(n, h), n }; }
  const v = unit([-n[0] * n[2], -n[1] * n[2], n[0] ** 2 + n[1] ** 2]);
  return { o, h: cross(v, n), v, n };
}
export const to3 = (f, x, y, z = 0) => add(add(add(f.o, mul(f.h, x)), mul(f.v, y)), mul(f.n, z));
export const to2 = (f, p) => { const d = sub(p, f.o); return [dot(d, f.h), dot(d, f.v)]; };

// The arc from a through m to b: centre, radius, first angle, signed sweep.
export function arc3(a, m, b) {
  const d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]));
  if (Math.abs(d) < 1e-12) return null;
  const q = p => p[0] * p[0] + p[1] * p[1];
  const c = [(q(a) * (m[1] - b[1]) + q(m) * (b[1] - a[1]) + q(b) * (a[1] - m[1])) / d,
    (q(a) * (b[0] - m[0]) + q(m) * (a[0] - b[0]) + q(b) * (m[0] - a[0])) / d];
  const ang = p => Math.atan2(p[1] - c[1], p[0] - c[0]), T = 2 * Math.PI, pos = x => ((x % T) + T) % T;
  let sweep = pos(ang(b) - ang(a));
  if (pos(ang(m) - ang(a)) > sweep) sweep -= T;
  return { c, r: Math.hypot(a[0] - c[0], a[1] - c[1]), a0: ang(a), sweep };
}
