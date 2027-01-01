// Designs to start from. Written with the same calls a sketch uses.
const P = (id, x, y, more) => ({ id, type: 'point', x, y, ...more }), L = (id, p1, p2, more) => ({ id, type: 'line', p1, p2, ...more });
const C = (type, refs, value, off) => ({ id: `${type}:${refs.join('-')}`, type, refs, ...(value !== undefined ? { value } : {}), ...(off ? { off } : {}) });
const box = (x0, y0, x1, y1, w, h) => ({
  entities: [P('a', x0, y0), P('b', x1, y0), P('c', x1, y1), P('d', x0, y1), L('ab', 'a', 'b'), L('bc', 'b', 'c'), L('cd', 'c', 'd'), L('da', 'd', 'a')],
  constraints: [C('horizontal', ['ab']), C('vertical', ['bc']), C('horizontal', ['cd']), C('vertical', ['da']), C('length', ['ab'], w, [0, -14]), C('length', ['bc'], h, [14, 0])],
});
const centred = (w, h, W = w, H = h) => { const s = box(-w / 2, -h / 2, w / 2, h / 2, W, H); s.constraints.push(C('symmetric', ['a', 'c', 'O'])); return s; };
const ring = (r, v = 2 * r) => ({ entities: [P('m', 0, 0), { id: 'k', type: 'circle', c: 'm', r }], constraints: [C('coincident', ['m', 'O']), C('diameter', ['k'], v)] });
const sketch = (id, name, support, s) => ({ id, type: 'sketch', name, support, constraints: [], ...s });
const top = f => ({ k: 'face', f: `${f}:end` }), dim = v => ({ mode: 'dim', value: v }), last = { mode: 'last' };

export const EXAMPLES = {
  'Flange with bolt circle': {
    parameters: [{ name: 'Outer', value: 120 }, { name: 'Bore', value: 40 }, { name: 'Bolts', value: 6 }],
    features: [
      sketch('s1', 'Sketch.1', 'XY', ring(60, 'Outer')), { id: 'p1', type: 'pad', name: 'Pad.1', sketch: 's1', limit1: dim(14), limit2: dim(0) },
      sketch('s2', 'Sketch.2', top('p1'), ring(32, 'Bore + 24')), { id: 'p2', type: 'pad', name: 'Pad.2', sketch: 's2', limit1: dim(28), limit2: dim(0) },
      sketch('s3', 'Sketch.3', top('p2'), ring(20, 'Bore')), { id: 'k1', type: 'pocket', name: 'Pocket.1', sketch: 's3', limit1: last, limit2: dim(0) },
      sketch('s4', 'Sketch.4', top('p1'), { entities: [P('q', 46, 0, { hole: true })], constraints: [C('coincident', ['q', 'H']), C('distanceX', ['O', 'q'], '(Outer + Bore + 24)/4', [0, 12])] }),
      { id: 'h1', type: 'hole', name: 'Hole.1', sketch: 's4', holeType: 'simple', diameter: 11, limit: last, bottom: 'flat', bottomAngle: 120, headDiameter: 18, headDepth: 6, headAngle: 90 },
      { id: 'c1', type: 'circpattern', name: 'CircPattern.1', features: ['h1'], axis: 'Z', count: 'Bolts', mode: 'full', angle: 360 },
    ],
  },
  'Mounting bracket': {
    parameters: [{ name: 'Wall', value: 10 }],
    features: [
      sketch('s1', 'Sketch.1', 'XY', centred(120, 80)), { id: 'p1', type: 'pad', name: 'Pad.1', sketch: 's1', limit1: dim('Wall'), limit2: dim(0) },
      sketch('s2', 'Sketch.2', 'XY', (() => { const s = box(-60, 30, 60, 40, 120, 'Wall'); s.constraints.push(C('distance', ['cd', 'H'], 40, [-20, 0]), C('distance', ['da', 'V'], 60, [0, 20])); return s; })()),
      { id: 'p2', type: 'pad', name: 'Pad.2', sketch: 's2', limit1: dim(70), limit2: dim(0) },
      sketch('s3', 'Sketch.3', top('p1'), {
        entities: [P('m', -40, -10), P('n', -15, -10), P('a', -40, -16), P('b', -15, -16), P('c', -15, -4), P('d', -40, -4), L('ab', 'a', 'b'), L('cd', 'c', 'd'), { id: 'x', type: 'arc', c: 'n', p1: 'b', p2: 'c' }, { id: 'y', type: 'arc', c: 'm', p1: 'd', p2: 'a' }],
        constraints: [C('tangent', ['ab', 'x']), C('tangent', ['cd', 'x']), C('tangent', ['ab', 'y']), C('tangent', ['cd', 'y']), C('equal', ['x', 'y']), C('horizontal', ['ab']), C('radius', ['x'], 6), C('distanceX', ['m', 'n'], 25, [0, -16]), C('distanceX', ['n', 'O'], 15, [0, 14]), C('distanceY', ['m', 'O'], 10, [-22, 0])],
      }),
      { id: 'k1', type: 'pocket', name: 'Pocket.1', sketch: 's3', limit1: last, limit2: dim(0) },
      { id: 'r1', type: 'mirror', name: 'Mirror.1', plane: 'YZ', features: ['k1'] },
      sketch('s4', 'Sketch.4', 'ZX', { entities: [P('m', 0, 45), { id: 'k', type: 'circle', c: 'm', r: 14 }], constraints: [C('coincident', ['m', 'V']), C('distanceY', ['O', 'm'], 45, [-26, 0]), C('diameter', ['k'], 28)] }),
      { id: 'k2', type: 'pocket', name: 'Pocket.2', sketch: 's4', limit1: dim(40), limit2: dim(0), reverse: true },
    ],
  },
  'Milled housing': {
    parameters: [{ name: 'Length', value: 140 }, { name: 'Width', value: 90 }, { name: 'Wall', value: 8 }],
    features: [
      sketch('s1', 'Sketch.1', 'XY', centred(140, 90, 'Length', 'Width')), { id: 'p1', type: 'pad', name: 'Pad.1', sketch: 's1', limit1: dim(40), limit2: dim(0) },
      { id: 'f1', type: 'fillet', name: 'EdgeFillet.1', radius: 12, edges: [['ab', 'bc'], ['bc', 'cd'], ['cd', 'da'], ['ab', 'da']].map((q, i) => ({ k: 'edge', f: q.map(x => `p1:side:${x}`).sort(), at: [[70, -45, 20], [70, 45, 20], [-70, 45, 20], [-70, -45, 20]][i] })) },
      sketch('s2', 'Sketch.2', top('p1'), centred(124, 74, 'Length - 2*Wall', 'Width - 2*Wall')), { id: 'k1', type: 'pocket', name: 'Pocket.1', sketch: 's2', limit1: dim(32), limit2: dim(0) },
      sketch('s3', 'Sketch.3', 'XY', { entities: [P('q', 40, 20, { hole: true })], constraints: [C('distanceX', ['O', 'q'], 40, [0, 12]), C('distanceY', ['O', 'q'], 20, [12, 0])] }),
      { id: 'h1', type: 'hole', name: 'Hole.1', sketch: 's3', holeType: 'simple', diameter: 9, limit: last, reverse: true, bottom: 'flat', bottomAngle: 120, headDiameter: 15, headDepth: 4, headAngle: 90 },
      { id: 'r1', type: 'rectpattern', name: 'RectPattern.1', features: ['h1'], dir1: 'X', flip1: true, count1: 2, step1: 80, dir2: 'Y', flip2: true, count2: 2, step2: 40 },
    ],
  },
  'Turned shaft with fillets': {
    parameters: [],
    features: [
      sketch('s1', 'Sketch.1', 'ZX', {
        entities: [P('a', 0, 0), P('b', 20, 0), P('c', 20, 35), P('d', 32, 35), P('e', 32, 47), P('f', 15, 47), P('g', 15, 100), P('h', 0, 100), L('ab', 'a', 'b'), L('bc', 'b', 'c'), L('cd', 'c', 'd'), L('de', 'd', 'e'), L('ef', 'e', 'f'), L('fg', 'f', 'g'), L('gh', 'g', 'h'), L('ha', 'h', 'a')],
        constraints: [C('coincident', ['a', 'O']), C('horizontal', ['ab']), C('vertical', ['bc']), C('horizontal', ['cd']), C('vertical', ['de']), C('horizontal', ['ef']), C('vertical', ['fg']), C('horizontal', ['gh']), C('vertical', ['ha']), C('length', ['ab'], 20, [0, -10]), C('length', ['bc'], 35, [24, 0]), C('distance', ['d', 'V'], 32, [0, 30]), C('length', ['de'], 12, [10, 0]), C('distance', ['g', 'V'], 15, [0, 12]), C('length', ['ha'], 100, [-16, 0])],
      }),
      { id: 'r1', type: 'shaft', name: 'Shaft.1', sketch: 's1', axis: 'V', angle1: 360, angle2: 0 },
      { id: 'f1', type: 'fillet', name: 'EdgeFillet.1', radius: 3, edges: [{ k: 'edge', f: ['r1:side:cd', 'r1:side:bc'].sort() }, { k: 'edge', f: ['r1:side:ef', 'r1:side:fg'].sort() }] },
      { id: 'c1', type: 'chamfer', name: 'Chamfer.1', mode: 'angle', length: 2, angle: 45, length2: 2, edges: [{ k: 'edge', f: ['r1:side:ab', 'r1:side:bc'].sort() }, { k: 'edge', f: ['r1:side:fg', 'r1:side:gh'].sort() }] },
    ],
  },
};
