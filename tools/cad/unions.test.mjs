// node --test tools/cad/unions.test.mjs
// What the modeller gives back is held against what went in, and holes do what CATIA's do on a hollow wall and where nothing is in their way.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Kernel, oc, lib } from './load.mjs';
const { toFeatures } = await lib('plan'), PI = Math.PI, rect = (x, y, w, h) => ({ points: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], edges: [['line'], ['line'], ['line'], ['line']] });
const block = (to = 20, more) => ({ kind: 'pad', name: 'A', plane: 'XY', from: 0, to, profile: rect(-30, -20, 60, 40), ...more }), BESIDE = { ...block(50), name: 'C', from: 10, profile: rect(0, 0, 60, 40) };
const built = (ops, K = new Kernel(oc)) => { const b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); return { errors: Object.values(b.errors), v: b.state.body ? K.volume(b.state.body.shape) : 0 }; }, near = (got, want) => { assert.deepEqual(got.errors, []); assert.ok(Math.abs(got.v - want) < 1e-6 * want, `${got.v} against ${want}`); };
const faulty = give => { const K = new Kernel(oc), real = K.combined.bind(K); K.combined = (kind, body, tools, prefix, how = {}) => give(kind, body, tools, how) ?? real(kind, body, tools, prefix, how); return K; };
test('a union that gives back one of the two is taken another way', () => {
  const want = 48000 + 96000 - 30 * 20 * 10; near(built([block(), BESIDE]), want);
  for (const lost of [(b, t) => t[0], b => b]) near(built([block(), BESIDE], faulty((kind, b, t, how) => kind === 'Fuse' && !Object.keys(how).length ? { ...lost(b, t) } : null)), want);
  assert.match(built([block(), BESIDE], faulty((kind, b, t) => kind === 'Fuse' ? { ...t[0] } : null)).errors[0], /loses a piece/);
});
test('a union the quick measure finds too large or too small is measured finely before it counts as wrong', () => {
  // By the quick measure two right unions of public designs lay 1.1e-6 and 3.2e-5 above the sum of their parts. Here the parts touch and do not overlap.
  const touching = { ...block(50), name: 'C', from: 20 }, inside = { ...block(15), name: 'C', from: 5, profile: rect(-5, -5, 10, 10) };
  for (const off of [3.2e-5, -3.2e-5]) for (const [second, want] of [[touching, 120000], [inside, 48000]]) {
    const K = new Kernel(oc), made = new Set(), combined = K.combined.bind(K), volume = K.volume.bind(K); let ways = 0; K.combined = (...a) => { const r = combined(...a); if (a[0] === 'Fuse') { ways++; made.add(r.shape); } return r; }; K.volume = (s, fine) => volume(s, fine) * (made.has(s) && !fine ? 1 + off : 1);
    const b = K.build({ features: toFeatures({ name: 'T', operations: [block(), second] }), parameters: [] }); assert.deepEqual(Object.values(b.errors), []); assert.ok(Math.abs(volume(b.state.body.shape) - want) < 1e-3); assert.equal(ways, 1);
  }
});
test('a small piece that is lost shows all the same', () => assert.match(built([block(), { ...block(20.5), name: 'C', from: 20, profile: rect(0, 0, 1, 1) }], faulty((kind, b) => kind === 'Fuse' ? b : null)).errors[0], /loses a piece/));
test('a piece that lies inside the other one adds nothing, and that is right', () => near(built([block(), { ...block(15), name: 'C', from: 5, profile: rect(-5, -5, 10, 10) }]), 48000));
test('on a hollow wall a hole takes what stands in front of its start, within its head', () => {
  const front = r => { let s = 0; const n = 20000; for (let i = 0; i < n; i++) { const y = -r + (i + .5) * 2 * r / n; s += (20 - Math.sqrt(400 - y * y)) * 2 * Math.sqrt(r * r - y * y) * 2 * r / n; } return s; };
  assert.ok(Math.abs(front(6) - 25.742) < 1e-3);                  // what CATIA takes more in a public part with a head of 12 in a hollow of 20
  const ring = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 60, profile: { circle: [0, 0, 40] }, inner: [{ circle: [0, 0, 20] }] }, hole = { kind: 'hole', name: 'H', plane: 'frame', frame: [[20, 0, 30], [0, 1, 0], [0, 0, 1]], x: 0, y: 0, diameter: 6.647, depth: 12, down: false }, full = PI * 1200 * 60, r = 6.647 / 2;
  near(built([ring, hole]), full - PI * r * r * 12 - front(r)); near(built([ring, { ...hole, counterbore: [12, 5] }]), full - PI * (36 * 5 + r * r * 7) - front(6));
});
test('a hole that meets nothing leaves the part, and a head can be deeper than the part', () => {
  const hole = { kind: 'hole', name: 'H', x: 0, y: 0, diameter: 6, depth: null, counterbore: [15, 5] };
  near(built([block(), { ...hole, plane: 'frame', frame: [[0, 0, 25], [1, 0, 0], [0, 1, 0]], down: false }]), 48000); near(built([block(4), hole]), 9600 - PI * 56.25 * 4);
});
test('a turned body and a round pad with one wall in common leave no slit in it', () => {
  // The numbers of a public design, by Corpus. The disc lies in the turned body but for 10 mm³ at its bore. The wall of 40 had a slit from one line where it closes to the other.
  const ops = [{ kind: 'pad', name: 'pad0', plane: 'XY', from: 0, to: 4, profile: { circle: [0, 0, 40] }, inner: [{ circle: [0, 0, 12] }] }, { kind: 'shaft', name: 'shaft1', axis: 'V', angles: [360, 0], plane: 'YZ', profile: { points: [[-12.769230769, -1.846153846], [-15.333333333, -8], [-18, -8], [-16.026169004, -3.262805609], [-18.201372743, 0], [-30.75, 0], [-32, -3], [-40, -3], [-40, 4], [-12, 4], [-12, 2]], edges: [['line'], ['line'], ['line'], ['arc', -16.240670589, -1.049335948], ['line'], ['line'], ['line'], ['line'], ['line'], ['line'], ['arc', -12.194193243, 0.038838649]] } },
    { kind: 'plane', name: 'plane2', of: 'YZ', offset: 40 }, { kind: 'hole', name: 'hole3', x: 0, y: 0, diameter: 2.459, depth: 6, plane: 'plane2', down: true }, { kind: 'circpattern', name: 'circpattern4', count: 4, axis: 'Z' }];
  const K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); assert.deepEqual(b.errors, {}); assert.ok(Math.abs(K.volume(b.state.body.shape, true) - 26270.1587) < 1e-3);
  for (const a of [30, 45, 60, 135, 225, 315]) for (const z of [-2, 1.5, 3.5]) { const p = [40 * Math.cos(a * PI / 180), 40 * Math.sin(a * PI / 180), z]; assert.ok(K.gap(new oc.BRepBuilderAPI_MakeVertex(K.pnt(p)).Vertex(), b.state.body.shape) < 1e-6, `at ${a} degrees and ${z}`); }
});
test('rounds and chamfers that do not go all at once', () => {
  const side = (f, a, b) => ({ feature: f, face: 'side', at: [a, b] }), end = f => ({ feature: f, face: 'end' }), made = ops => { const K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); return { K, b, errors: Object.values(b.errors), v: K.volume(b.state.body.shape, true) }; };
  // Two thin walls on a plate. Their feet have a round of 0.5 on the long sides, and get one of 1.2 on the short ones: four groups of three edges. CATIA stores 3.350 mm³ more (Corpus, design 442).
  const plate = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 7.4, profile: rect(-31, -13, 62, 26) }, wall = (n, x) => ({ kind: 'pad', name: n, plane: 'XY', from: 7.4, to: 51.4, profile: rect(x, -11.785, 2.45, 23.57) }), x = { B: -3.3175, C: 0.8675 }, feet = [], toes = [];
  for (const n of ['B', 'C']) { const [l, r, y] = [x[n], x[n] + 2.45, 11.785]; feet.push([end('A'), side(n, [r, -y], [r, y])], [end('A'), side(n, [l, y], [l, -y])]); toes.push([end('A'), side(n, [l, -y], [r, -y])], [end('A'), side(n, [r, y], [l, y])]); }
  const before = [plate, wall('B', x.B), wall('C', x.C), { kind: 'fillet', name: 'F', radius: 0.5, edges: feet }], a = made(before), b = made([...before, { kind: 'fillet', name: 'G', radius: 1.2, edges: toes }]); assert.deepEqual(b.errors, []); assert.ok(Math.abs(b.v - a.v - 3.350) < 1e-3, `${b.v - a.v}`);
  assert.ok(b.b.state.body.names.every(n => !/joined|piece/.test(n)));
  // A disc on a tube with a bore 0.4 beside its rim, and a chamfer of 0.5 (design 667, 20.798 less as stored).
  const disc = [{ kind: 'shaft', name: 'S', axis: 'V', angles: [360, 0], plane: 'XY', profile: { points: [[16, 0], [16, 43], [14, 43], [14, 28], [10, 28], [10, 16], [14, 16], [14, 0]], edges: Array(8).fill(['line']) } }, { kind: 'pad', name: 'D', plane: 'ZX', from: 0, to: 5, profile: { circle: [0, 0, 21.5] }, inner: [{ circle: [0, 0, 16] }] }, { kind: 'pocket', name: 'P', plane: 'ZX', from: -50, to: 50, profile: { circle: [-2.315517525, 18.858376881, 2.1] } }];
  const rim = { feature: 'D', face: 'side', circle: [0, 0, 21.5] }, c = made(disc), d = made([...disc, { kind: 'chamfer', name: 'C', length: 0.5, edges: [[end('D'), side('S', [16, 0], [16, 43])], [end('D'), rim], [rim, { feature: 'D', face: 'start', also: [side('S', [16, 0], [14, 0])] }]] }]); assert.deepEqual(d.errors, []); assert.ok(Math.abs(d.v - c.v + 20.798) < 0.03, `${d.v - c.v}`);
});
test('the ring of a rim is what the modeller makes of it', () => {
  const A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-30, -30, 60, 60) };
  for (const more of [{ kind: 'pad', name: 'B', plane: 'XY', from: 20, to: 35, profile: { circle: [0, 0, 12] } }, { kind: 'pocket', name: 'B', plane: 'XY', from: 5, to: 20, profile: { circle: [0, 0, 9] } }]) {
    const K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: [A, more] }), parameters: [] }).state.body, t = K.topology(b), rims = t.edgeInfo.map((e, i) => i).filter(i => t.edgeInfo[i].full); assert.equal(rims.length, 2);
    for (const k of rims) for (const round of [true, false]) { const op = round ? new oc.BRepFilletAPI_MakeFillet(b.shape, oc.ChFi3d_FilletShape.ChFi3d_Rational) : new oc.BRepFilletAPI_MakeChamfer(b.shape), flat = t.sides[k].find(i => t.faceInfo[i].kind === 'plane'); if (round) op.Add(2, t.edges[k]); else op.Add(2, 3, t.edges[k], t.faces[flat]); op.Build(); const m = K.rim(b, k, 2, round ? 2 : 3, round, 'x'); assert.ok(m); assert.ok(Math.abs(K.volume(m.shape, true) - K.volume(op.Shape(), true)) < 1e-4); }
  }
});
test('putting faces together leaves the solid and what went into it as they are', () => {
  // A tube, a rod of the same diameter across it, and a bore in the rod that leaves through the wall of the tube. CATIA stores 19.026 mm³ less (Corpus, design 492).
  const ops = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 42, profile: { circle: [0, 0, 12] }, inner: [{ circle: [0, 0, 10] }] }, { kind: 'body', name: 'B' }, { kind: 'pad', name: 'C', plane: 'YZ', from: -12, to: 12, profile: { circle: [0, 0, 12] } }, { kind: 'add', name: 'D', body: 'B' }];
  const K = new Kernel(oc), run = list => { const b = K.build({ features: toFeatures({ name: 'T', operations: list }), parameters: [] }); assert.deepEqual(b.errors, {}); return b.state.body; }, body = run(ops), v = K.volume(body.shape, true), names = [...body.names];
  const bored = run([...ops, { kind: 'hole', name: 'H', x: 0, y: -4.860742569, diameter: 2.459, depth: 24, plane: 'frame', frame: [[-12, 0, 31.860742569], [0, 1, 0], [0, 0, 1]] }]);
  assert.ok(K.sound(bored)); assert.ok(Math.abs(K.volume(bored.shape, true) - v + 19.026) < 1e-3); assert.equal(K.volume(body.shape, true), v); assert.deepEqual(body.names, names);
  // A ring on four plates whose seams meet below it: with the walls put together it came out 5 mm³ too large and broken (design 58, 47.124 more as stored).
  const copy = K.copied(body); assert.deepEqual(copy.names, body.names); assert.ok(Math.abs(K.volume(copy.shape, true) - v) < 1e-9 * v); assert.ok(!copy.shape.IsSame(body.shape));
});
test('a round ends at a step that is narrower than its radius', () => {
  // A channel, and a window in its wall that stands 0.5 over the floor of the channel. The modeller finds no end for a round of 1 there (designs 269 and 752).
  const ops = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: rect(-20, -15, 40, 30) }, { kind: 'pocket', name: 'B', plane: 'XY', from: 0, to: 8.5, profile: rect(-12, -15, 24, 30) }, { kind: 'pocket', name: 'C', plane: 'YZ', from: 12, to: 20, profile: rect(-15, 1, 10, 8) }];
  const side = (a, b) => ({ feature: 'C', face: 'side', at: [a, b] }), up = [[-5, 1], [-5, 9]], edges = [[side(...up), side([-5, 9], [-15, 9])], [side(...up), side([-15, 1], [-5, 1])]], a = built(ops), K = new Kernel(oc); let used = 0; const real = K.shelf.bind(K); K.shelf = (...x) => { const r = real(...x); if (r) used++; return r; };
  near(built([...ops, { kind: 'fillet', name: 'F', radius: 1, edges }], K), a.v + 2 * 8 * (1 - PI / 4)); assert.equal(used, 1);
});
test('a pad up to a round wall as wide as its profile', () => {
  // It touches the wall in a line on either side, so what lies before and behind hangs together there (design 394).
  const plate = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 5, profile: rect(-50, -40, 100, 80) }, rod = { kind: 'pad', name: 'B', plane: 'YZ', from: -30, to: 40, profile: { circle: [0, 45, 25] } }, foot = w => ({ kind: 'pad', name: 'C', plane: 'frame', frame: [[0, 0, 5], [1, 0, 0], [0, 1, 0]], from: 0, to: 10000, through: true, next: 'to', profile: rect(10, -w, 5, 2 * w) });
  const v = built([plate, rod]).v; near(built([plate, rod, foot(25)]), v + 5 * (50 * 40 - PI * 625 / 2)); assert.match(built([plate, rod, foot(26)]).errors[0], /closes the whole profile/);
});
test('two rounds that meet in one line leave no face as narrow as a hair', () => {
  // A plate with a half round end, made by two rounds of half its width, and a slant across it whose rim runs once around (design 342).
  const K = new Kernel(oc), run = ops => { const b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }); return { errors: Object.values(b.errors), body: b.state.body, v: K.volume(b.state.body.shape, true) }; }, side = (a, b) => ({ feature: 'A', face: 'side', at: [a, b] }), left = [[-30, -20], [-30, 20]];
  const A = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-30, -20, 60, 40) }, F = { kind: 'fillet', name: 'F', radius: 20, edges: [[side(...left), side([-30, 20], [30, 20])], [side(...left), side([30, -20], [-30, -20])]] }, a = run([A, F]);
  assert.deepEqual(a.errors, []); near(a, 20 * (60 * 40 - 2 * 400 * (1 - PI / 4))); const t = K.topology(a.body); assert.ok(t.faceInfo.every(f => f.area > 1)); assert.ok(t.edgeInfo.every(e => e.length > 1e-3));
  const b = run([A, F, { kind: 'fillet', name: 'G', radius: 2, edges: [[{ feature: 'A', face: 'end' }, side([-30, 20], [30, 20])]] }]); assert.deepEqual(b.errors, []); assert.ok(b.v < a.v);
  // A little more than half runs into the other one.
  assert.match(run([A, { ...F, radius: 20.02 }]).errors[0], /does not fit/);
});
test('a union goes on where putting its faces together fails', () => {
  // The upper layer of a frame on the lower one, beside a ring. The modeller gives up when it joins both edges and faces. CATIA stores 496.098 mm³ more (Corpus, design 583).
  const ops = [{"kind": "pad", "name": "pad2", "plane": "XY", "from": 0, "to": 15, "profile": {"circle": [-10, 0, 5]}, "inner": [{"circle": [-10, 0, 3]}]}, {"kind": "pad", "name": "pad3", "plane": "XY", "from": 0, "to": 6, "profile": {"points": [[12.5, -4.330127019], [12.5, -37.2], [0, -37.2], [-12.5, -37.2], [-12.5, -4.330127019], [-5, 0], [0, 0], [5, 0]], "edges": [["line"], ["line"], ["line"], ["line"], ["arc", -7.5, -4.330127019], ["line"], ["line"], ["arc", 7.5, -4.330127019]]}, "inner": [{"points": [[0, -9], [8.5, -9], [8.5, -33.2], [0, -33.2], [-8.5, -33.2], [-8.5, -9]], "edges": [["line"], ["line"], ["line"], ["line"], ["line"], ["line"]]}]}, {"kind": "pad", "name": "pad7", "from": 0, "to": 1.2, "profile": {"points": [[-8.5, -19.1], [-4.5, -19.1], [-4.5, -23.1], [-8.5, -23.1], [-8.5, -33.2], [-3, -33.2], [-3, -29.2], [0, -29.2], [3, -29.2], [3, -33.2], [8.5, -33.2], [8.5, -23.1], [4.5, -23.1], [4.5, -19.1], [8.5, -19.1], [8.5, -5], [3, -5], [3, 0], [5, 0], [12.5, -4.330127019], [12.5, -37.2], [0, -37.2], [-12.5, -37.2], [-12.5, -4.330127019], [-5, 0], [-3, 0], [-3, -5], [-8.5, -5]], "edges": [["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["arc", 7.5, -4.330127019], ["line"], ["line"], ["line"], ["line"], ["arc", -7.5, -4.330127019], ["line"], ["line"], ["line"], ["line"]]}, "plane": "face", "on": {"feature": "pad3", "face": "end"}}];
  const a = built(ops.slice(0, 2)), K = new Kernel(oc), b = built(ops, K); assert.deepEqual(a.errors, []); assert.deepEqual(b.errors, []); assert.ok(Math.abs(b.v - a.v - 496.098) < 1e-3, `${b.v - a.v}`);
  assert.ok(K.faces(K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }).state.body.shape).length < 40);
});
test('a chamfer ends at the wall beside it, carried on as a plane', () => {
  // An arc with a smaller one at each end, and there a wall that rises at a slant. The modeller runs on past the wall and adds 50.539 mm³ where CATIA takes 59.391 (Corpus, design 277).
  const ops = [{"kind": "shaft", "name": "shaft1", "axis": "V", "angles": [360, 0], "plane": "YZ", "profile": {"points": [[13, 0], [13, -6.5], [14.5, -6.5], [24.5, -46.5], [34.5, -66.5], [42, -66.5], [42, 0]], "edges": [["line"], ["line"], ["line"], ["line"], ["line"], ["line"], ["line"]]}, "inner": [{"points": [[34.5, -66.5]], "edges": [["line"]]}]}, {"kind": "pocket", "name": "pocket5", "plane": "frame", "frame": [[0, 0, -66.5], [1, 0, 0], [0, -1, 0]], "from": -30, "to": 0, "profile": {"points": [[-12.699535412, 40.034008047], [-13.967091131, 37.431537545], [-12.498801766, 33.496550081], [12.498801766, 33.496550081], [13.967091131, 37.431537545], [12.699535412, 40.034008047]], "edges": [["arc", -12.81326726, 38.479479898], ["arc", -15.20044018, 34.72989913], ["arc", 0, 35.752467228], ["arc", 15.20044018, 34.72989913], ["arc", 12.81326726, 38.479479898], ["arc", 0, 42]]}}, {"kind": "pocket", "name": "pocket6", "plane": "frame", "frame": [[0, 0, -66.5], [1, 0, 0], [0, -1, 0]], "from": -15, "to": 0, "profile": {"points": [[10.025806081, 22.901598469], [-10.025806081, 22.901598469], [-15.15668072, 34.621876102], [15.15668072, 34.621876102]], "edges": [["arc", 0, 25], ["line"], ["arc", 0, 37.794169858], ["line"]]}}, {"kind": "chamfer", "length": 2, "name": "chamfer7", "edges": [[{"feature": "pocket5", "face": "side", "at": [[-12.498801766, 33.496550081], [12.498801766, 33.496550081]]}, {"feature": "pocket6", "face": "start"}]], "first": [0]}];
  const a = built(ops.slice(0, 3)), b = built(ops), K = new Kernel(oc), body = n => K.build({ features: toFeatures({ name: 'T', operations: ops.slice(0, n) }), parameters: [] }).state.body, fine = n => K.volume(body(n).shape, true); assert.deepEqual([a.errors, b.errors], [[], []]); assert.ok(Math.abs(fine(4) - fine(3) + 59.391) < 1e-3, `${fine(4) - fine(3)}`);
});
test('an outer round and a hollow one meet as a piece of a torus', () => {
  // A block on a wall. Its upright edge is rounded, and so is the foot beside it. CATIA makes the outer round first. The hollow one runs on around it as far as the face beside both,
  // which is 0.04707 r³ more than both strips (Corpus, design 269: 52.175 as stored, with more such places).
  const r = 3, top = { feature: 'A', face: 'end' }, side = (a, b) => ({ feature: 'B', face: 'side', at: [a, b] }), ops = [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: rect(0, 0, 60, 50) }, { kind: 'pad', name: 'B', plane: 'XY', from: 10, to: 40, profile: rect(20, 0, 40, 20) }];
  const front = side([20, 20], [20, 0]), foot = [top, front], rise = [front, side([20, 0], [60, 0])], K = new Kernel(oc), v = list => { const b = K.build({ features: toFeatures({ name: 'T', operations: list }), parameters: [] }); assert.deepEqual(b.errors, {}); return K.volume(b.state.body.shape, true); };
  const a = v(ops), b = v([...ops, { kind: 'fillet', name: 'F', radius: r, edges: [foot, rise] }]), strip = r * r * (1 - PI / 4); assert.ok(Math.abs(b - a - (20 - 30) * strip - 0.047069 * r ** 3) < 2e-3, `${(b - a + 10 * strip) / r ** 3}`);
});
test('a section made by hand gives what the modeller gives', () => {
  const plate = { kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 20, profile: rect(-30, -20, 60, 40) }, hole = { kind: 'hole', name: 'H', x: 5, y: 3, diameter: 12, depth: null };
  const K2 = new Kernel(oc), base = K2.build({ features: toFeatures({ name: 'T', operations: [plate, hole] }), parameters: [] }).state.body, t = K2.topology(base), v = K2.volume(base.shape, true), rims = t.edgeInfo.map((_, k) => k).filter(k => Math.abs(t.edgeInfo[k].at[2] - 20) < 1e-9); assert.equal(rims.length, 5);
  for (const round of [true, false]) for (const ks of [[rims.find(k => t.edgeInfo[k].full)], [rims.find(k => !t.edgeInfo[k].full)], ...(round ? [] : [rims])]) { const op = round ? new oc.BRepFilletAPI_MakeFillet(base.shape, oc.ChFi3d_FilletShape.ChFi3d_Rational) : new oc.BRepFilletAPI_MakeChamfer(base.shape); for (const k of ks) if (round) op.Add(2, t.edges[k]); else op.Add(2, 2, t.edges[k], t.faces[t.sides[k][0]]); op.Build(); const own = K2.drawnAlong(base, ks, 2, 2, round, 'x'); assert.ok(own); assert.ok(Math.abs(K2.volume(own.shape, true) - K2.volume(op.Shape(), true)) < 1e-4, `${round} ${ks.length}: ${K2.volume(own.shape, true) - v} against ${K2.volume(op.Shape(), true) - v}`); const w = K2.worth(base, ks, 2, 2, round); assert.ok(Math.abs(w.sum - K2.volume(own.shape, true) + v) <= w.play); }
 });
test('a chamfer as large as the round beside it leaves a tip', () => {
  const C = [[-20, -10], [20, -10], [20, 10], [-20, 10]], w = i => ({ feature: 'A', face: 'side', at: [C[i % 4], C[(i + 1) % 4]] }), ops = r => [{ kind: 'pad', name: 'A', plane: 'XY', from: 0, to: 10, profile: rect(-20, -10, 40, 20) }, { kind: 'fillet', name: 'F', radius: r, edges: [0, 1, 2, 3].map(i => [w(i), w(i + 1)]) }, { kind: 'chamfer', name: 'K', length: 1, edges: [[{ feature: 'A', face: 'end' }, w(0)]] }];
  for (const r of [1, 2]) { const K = new Kernel(oc), run = n => K.build({ features: toFeatures({ name: 'T', operations: ops(r).slice(0, n) }), parameters: [] }).state.body, a = run(2), v = K.volume(a.shape, true), want = -((120 - 8 * r) / 2 + PI * (r - 1 / 3)); assert.ok(Math.abs(K.volume(run(3).shape, true) - v - want) < 1e-6);
    // By hand the same, and the chain of eight edges is found from one of them.
    const t = K.topology(a), k = t.edgeInfo.findIndex(e => e.kind === 'line' && Math.abs(e.at[2] - 10) < 1e-9); assert.equal(K.chained(a, [k]).length, 8); assert.ok(Math.abs(K.volume(K.drawnAlong(a, [k], 1, 1, false, 'x').shape, true) - v - want) < 1e-6); }
});
test('no face is left standing inside a union', () => {
  // A rib that ends on a pad. Volume and the check of the modeller are right with a face of 160 mm² between both, but three faces meet at its rim (design 183).
  const ops = [{"kind":"rib","name":"rib3","plane":"frame","frame":[[0,0,-9],[1,0,0],[0,-1,0]],"profile":{"points":[[-9,11],[-11,9],[-11,-9],[-9,-11],[9,-11],[11,-9],[11,9],[9,11]],"edges":[["arc",-10.4142136,10.4142136],["line"],["arc",-10.4142136,-10.4142136],["line"],["arc",10.4142136,-10.4142136],["line"],["arc",10.4142136,10.4142136],["line"]]},"inner":[{"points":[[-7,9],[-9,7],[-9,-7],[-7,-9],[7,-9],[9,-7],[9,7],[7,9]],"edges":[["arc",-8.4142136,8.4142136],["line"],["arc",-8.4142136,-8.4142136],["line"],["arc",8.4142136,-8.4142136],["line"],["arc",8.4142136,8.4142136],["line"]]}],"path":{"plane":"YZ","points":[[11,-9],[21,-19],[33.3223305,-19],[40.3933983,-16.0710678],[58.0710678,1.6066017],[61,8.6776695],[61,21]],"edges":[["arc",13.9289322,-16.0710678],["line"],["arc",37.1491648,-18.2387953],["line"],["arc",60.2387953,4.8508352],["line"]],"open":true}},{"kind":"pad","name":"pad6","plane":"ZX","from":61,"to":83,"profile":{"points":[[-11,21],[11,21],[18.1152146,42.6550009],[-18.1152146,42.6550009]],"edges":[["line"],["arc",12.8243843,32.396988],["arc",0,78.5],["arc",-12.8243843,32.396988]]}}], K = new Kernel(oc), b = K.build({ features: toFeatures({ name: 'T', operations: ops }), parameters: [] }), t = K.topology(b.state.body); assert.deepEqual(b.errors, {}); assert.ok(t.sides.every(s => s.length < 3));
  const one = n => { const q = new Kernel(oc); return q.props(q.build({ features: toFeatures({ name: 'T', operations: [ops[n]] }), parameters: [] }).state.body.shape, true).area; }; assert.ok(Math.abs(one(0) + one(1) - K.props(b.state.body.shape, true).area - 320) < 1e-3);          // both sides of it are gone
});
test('two hollow rounds run on until they cut, but not past an earlier round', () => {
  // A floor and a block beside a wall, 0.7 and 0.65 apart. Both rounds of 1 along the wall end where the other one still runs (design 269). With the rim of
  // the block rounded before, the end lies at a round face and CATIA stops there (design 246).
  const pad = (name, x, y, w, h, from, to) => ({ kind: 'pad', name, plane: 'XY', from, to, profile: rect(x, y, w, h) }), side = (feature, a, b) => ({ feature, face: 'side', at: [a, b] }), wall = side('W', [0, -20], [0, 20]), face = side('B', [0, -.7], [20, -.7]);
  const ops = [pad('W', -10, -20, 10, 40, -10, 20), pad('F', 0, 0, 20, 20, -10, 0), pad('B', 0, -20, 20, 19.3, .65, 20)], rim = { kind: 'fillet', name: 'R', radius: .05, edges: [[face, { feature: 'B', face: 'start' }]] }, both = { kind: 'fillet', name: 'H', radius: 1, edges: [[{ feature: 'F', face: 'end' }, wall], [face, wall]] };
  const added = list => { const K = new Kernel(oc), real = K.runOn.bind(K); let more = 0; K.runOn = (b, k, made, r, id) => { const out = real(b, k, made, r, id); if (id === last) more = K.volume(out.shape, true) - K.volume(made.shape, true); return out; }; const features = toFeatures({ name: 'T', operations: list }), last = features.at(-1).id; assert.deepEqual(K.build({ features, parameters: [] }).errors, {}); return more; };
  const f = t => 1 - Math.sqrt(1 - (1 - t) ** 2), n = 400, h = 1 / n; let want = 0; for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) want += Math.min(f((i + .5) * h * .7), f((j + .5) * h * .65)) * h * h * .7 * .65;
  assert.ok(Math.abs(added([...ops, both]) - want) < 1e-4, `${added([...ops, both])} against ${want}`); assert.equal(added([...ops, rim, both]), 0);
});
