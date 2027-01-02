// What each feature asks for, and the tool bar. The dialogs are made from this table.
const limits = first => [
  { key: 'limit1', kind: 'limit', label: first },
  { key: 'limit2', kind: 'limit', label: 'Second limit', unless: f => f.symmetric },
  { key: 'symmetric', kind: 'bool', label: 'Mirrored extent' },
  { key: 'reverse', kind: 'bool', label: 'Reverse direction' },
];
const num = (key, label, unit = 'mm', more = {}) => ({ key, kind: 'num', label, unit, ...more });
// A wall along the outline instead of what the outline fills. The first thickness lies inside a closed outline, or to the left of an open one.
const thin = [{ key: 'thin', kind: 'bool', label: 'Thick' }, num('thin1', 'Thickness 1, inside', 'mm', { when: f => f.thin, start: 1 }), num('thin2', 'Thickness 2, outside', 'mm', { when: f => f.thin, start: 0 })];

const blind = f => !['last', 'next'].includes(f.limit?.mode);
export const FEATURES = {
  pad: { label: 'Pad', make: () => ({ limit1: { mode: 'dim', value: 20 }, limit2: { mode: 'dim', value: 0 } }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, ...limits('First limit'), ...thin] },
  pocket: { label: 'Pocket', make: () => ({ limit1: { mode: 'dim', value: 10 }, limit2: { mode: 'dim', value: 0 } }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, ...limits('Depth'), { key: 'outside', kind: 'bool', label: 'Reverse side: remove what lies outside', unless: f => f.thin }, ...thin] },
  shaft: { label: 'Shaft', make: () => ({ angle1: 360, angle2: 0, axis: '' }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'axis', kind: 'sketchaxis', label: 'Axis' }, num('angle1', 'First angle', '°'), num('angle2', 'Second angle', '°'), ...thin] },
  groove: { label: 'Groove', make: () => ({ angle1: 360, angle2: 0, axis: '' }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'axis', kind: 'sketchaxis', label: 'Axis' }, num('angle1', 'First angle', '°'), num('angle2', 'Second angle', '°'), ...thin] },
  hole: {
    label: 'Hole', make: () => ({ holeType: 'simple', diameter: 10, limit: { mode: 'dim', value: 15 }, bottom: 'flat', bottomAngle: 120, headDiameter: 18, headDepth: 5, headAngle: 90 }),
    fields: [
      { key: 'sketch', kind: 'sketch', label: 'Positions' }, num('diameter', 'Diameter'),
      { key: 'limit', kind: 'limit', label: 'Depth', modes: ['dim', 'last', 'next'] },
      { key: 'holeType', kind: 'choice', label: 'Type', options: [['simple', 'Simple'], ['tapered', 'Tapered'], ['counterbored', 'Counterbored'], ['countersunk', 'Countersunk'], ['counterdrilled', 'Counterdrilled']] },
      num('headDiameter', 'Head diameter', 'mm', { when: f => ['counterbored', 'counterdrilled'].includes(f.holeType) }),
      num('headDepth', 'Head depth', 'mm', { when: f => ['counterbored', 'counterdrilled', 'countersunk'].includes(f.holeType) }),
      num('headAngle', 'Head angle', '°', { when: f => ['tapered', 'countersunk', 'counterdrilled'].includes(f.holeType) }),
      { key: 'bottom', kind: 'choice', label: 'Bottom', options: [['flat', 'Flat'], ['v', 'V-bottom']], when: f => blind(f) },
      num('bottomAngle', 'Bottom angle', '°', { when: f => f.bottom === 'v' && blind(f) }),
      { key: 'thread', kind: 'thread', label: 'Thread' }, { key: 'reverse', kind: 'bool', label: 'Reverse direction' },
    ],
  },
  rib: { label: 'Rib', make: () => ({}), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'path', kind: 'sketch', label: 'Center curve' }, ...thin] },
  slot: { label: 'Slot', make: () => ({}), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'path', kind: 'sketch', label: 'Center curve' }, ...thin] },
  loft: { label: 'Multi-sections solid', make: () => ({ sketches: [] }), fields: [{ key: 'sketches', kind: 'sketches', label: 'Sections in order' }, { key: 'ruled', kind: 'bool', label: 'Ruled' }] },
  removedloft: { label: 'Removed multi-sections', make: () => ({ sketches: [] }), fields: [{ key: 'sketches', kind: 'sketches', label: 'Sections in order' }, { key: 'ruled', kind: 'bool', label: 'Ruled' }] },
  fillet: { label: 'Edge fillet', short: 'EdgeFillet', make: () => ({ edges: [], radius: 3, radius2: 5 }), fields: [{ key: 'edges', kind: 'refs', label: 'Edges or faces', want: { edge: true, face: true } }, num('radius', 'Radius'), { key: 'variable', kind: 'bool', label: 'Variable radius' }, num('radius2', 'Radius at the other end', 'mm', { when: f => f.variable }), { key: 'flip', kind: 'bool', label: 'Swap ends', when: f => f.variable }] },
  tritangent: { label: 'Tritangent fillet', short: 'TritangentFillet', make: () => ({ faces: [], middle: [] }), fields: [{ key: 'faces', kind: 'refs', label: 'Two faces', want: { face: true }, most: 2 }, { key: 'middle', kind: 'refs', label: 'Face to remove', want: { face: true }, one: true }] },
  chamfer: {
    label: 'Chamfer', make: () => ({ edges: [], mode: 'angle', length: 2, angle: 45, length2: 2 }),
    fields: [{ key: 'edges', kind: 'refs', label: 'Edges or faces', want: { edge: true, face: true } }, { key: 'mode', kind: 'choice', label: 'Mode', options: [['angle', 'Length and angle'], ['lengths', 'Two lengths']] },
      num('length', 'Length 1'), num('angle', 'Angle', '°', { when: f => f.mode !== 'lengths' }), num('length2', 'Length 2', 'mm', { when: f => f.mode === 'lengths' }), { key: 'flip', kind: 'bool', label: 'Swap sides' }],
  },
  draft: { label: 'Draft angle', short: 'Draft', make: () => ({ faces: [], neutral: 'XY', angle: 3 }), fields: [{ key: 'faces', kind: 'refs', label: 'Faces to draft', want: { face: true } }, { key: 'neutral', kind: 'plane', label: 'Neutral element' }, num('angle', 'Angle', '°'), { key: 'reverse', kind: 'bool', label: 'Reverse' }] },
  shell: { label: 'Shell', make: () => ({ faces: [], thickness: 2, outside: 0 }), fields: [{ key: 'faces', kind: 'refs', label: 'Faces to remove', want: { face: true } }, num('thickness', 'Inside thickness'), num('outside', 'Outside thickness')] },
  thickness: { label: 'Thickness', make: () => ({ faces: [], thickness: 2 }), fields: [{ key: 'faces', kind: 'refs', label: 'Flat faces', want: { face: true } }, num('thickness', 'Thickness')] },
  mirror: { label: 'Mirror', make: () => ({ plane: 'YZ', features: [] }), fields: [{ key: 'plane', kind: 'plane', label: 'Mirroring element' }, { key: 'features', kind: 'features', label: 'Object', all: 'Whole body' }] },
  rectpattern: {
    label: 'Rectangular pattern', short: 'RectPattern', make: () => ({ features: [], dir1: 'X', count1: 2, step1: 20, at1: 1, dir2: '', count2: 1, step2: 20, at2: 1 }),
    fields: [{ key: 'features', kind: 'features', label: 'Object', all: 'Whole body' }, { key: 'dir1', kind: 'axis', label: 'First direction' }, num('count1', 'Instances', ''), num('step1', 'Spacing'), num('at1', 'Place of the object', ''), { key: 'flip1', kind: 'bool', label: 'Reverse first' },
      { key: 'dir2', kind: 'axis', label: 'Second direction', none: true }, num('count2', 'Instances', '', { when: f => f.dir2 }), num('step2', 'Spacing', 'mm', { when: f => f.dir2 }), num('at2', 'Place of the object', '', { when: f => f.dir2 }), { key: 'flip2', kind: 'bool', label: 'Reverse second', when: f => f.dir2 }, { key: 'specs', kind: 'bool', label: 'Keep specifications' }],
  },
  circpattern: {
    label: 'Circular pattern', short: 'CircPattern', make: () => ({ features: [], axis: 'Z', count: 6, mode: 'full', angle: 360, at1: 1 }),
    fields: [{ key: 'features', kind: 'features', label: 'Object', all: 'Whole body' }, { key: 'axis', kind: 'axis', label: 'Reference axis' }, num('count', 'Instances', ''), num('at1', 'Place of the object', ''), { key: 'mode', kind: 'choice', label: 'Parameters', options: [['full', 'Instances over an angle'], ['step', 'Angular spacing']] }, num('angle', 'Angle', '°'), { key: 'specs', kind: 'bool', label: 'Keep specifications' }],
  },
  body: { label: 'Body', make: () => ({}), fields: [], text: f => f.body ? 'What you build from here on belongs to the body it names.' : 'A new, empty body. What you build from here on belongs to it. It may stay beside the others. To go on in another body, right click that one in the tree. Add, Remove and Intersect lead back to the PartBody.' },
  booladd: { label: 'Add', make: () => ({ body: '' }), fields: [{ key: 'body', kind: 'body', label: 'Body to add' }] },
  boolremove: { label: 'Remove', make: () => ({ body: '' }), fields: [{ key: 'body', kind: 'body', label: 'Body to remove' }] },
  boolintersect: { label: 'Intersect', make: () => ({ body: '' }), fields: [{ key: 'body', kind: 'body', label: 'Body to intersect' }] },
  split: { label: 'Split', make: () => ({ plane: 'XY' }), fields: [{ key: 'plane', kind: 'plane', label: 'Splitting element' }, { key: 'reverse', kind: 'bool', label: 'Keep the other side' }] },
  combine: { label: 'Solid combine', short: 'Combine', make: () => ({ sketches: [] }), fields: [{ key: 'sketches', kind: 'sketches', label: 'Two profiles' }] },
  stiffener: { label: 'Stiffener', make: () => ({ thickness: 4 }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Open profile' }, num('thickness', 'Thickness'), { key: 'reverse', kind: 'bool', label: 'Reverse direction' }] },
  thread: { label: 'Thread/Tap', short: 'Thread', make: () => ({ faces: [], depth: 15, pitch: 1.5 }), fields: [{ key: 'faces', kind: 'refs', label: 'Cylindrical face', want: { face: true }, one: true }, { key: 'pitch', kind: 'pitch', label: 'Pitch' }, num('depth', 'Thread depth'), { key: 'left', kind: 'bool', label: 'Left-hand thread' }, { key: 'reverse', kind: 'bool', label: 'Start at the other end' }] },
  userpattern: { label: 'User pattern', short: 'UserPattern', make: () => ({ features: [] }), fields: [{ key: 'features', kind: 'features', label: 'Object', all: 'choose at least one' }, { key: 'sketch', kind: 'sketch', label: 'Positions' }, { key: 'specs', kind: 'bool', label: 'Keep specifications' }] },
  translate: { label: 'Translation', short: 'Translate', make: () => ({ dx: 10, dy: 0, dz: 0 }), fields: [num('dx', 'X'), num('dy', 'Y'), num('dz', 'Z')] },
  rotate: { label: 'Rotation', short: 'Rotate', make: () => ({ axis: 'Z', angle: 90 }), fields: [{ key: 'axis', kind: 'axis', label: 'Axis' }, num('angle', 'Angle', '°')] },
  symmetry: { label: 'Symmetry', make: () => ({ plane: 'YZ' }), fields: [{ key: 'plane', kind: 'plane', label: 'Reference' }] },
  scaling: { label: 'Scaling', make: () => ({ ratio: 2 }), fields: [num('ratio', 'Ratio about the origin', '')] },
  plane: {
    label: 'Plane', make: () => ({ mode: 'offset', ref: 'XY', offset: 20, axis: 'X', angle: 45, ref2: 'YZ', share: 50, edges: [], round: [], corners: [] }),
    fields: [{ key: 'mode', kind: 'choice', label: 'Plane type', options: [['offset', 'Offset from plane'], ['angle', 'Angle to plane'], ['middle', 'Between two planes'], ['tangent', 'Tangent to a round face'], ['normal', 'Normal to an edge'], ['through', 'Parallel through a corner'], ['points', 'Through three corners'], ['lines', 'Through two lines or a circle'], ['fixed', 'Fixed where it is']] }, { key: 'ref', kind: 'plane', label: 'Reference', when: f => !['fixed', 'normal', 'lines', 'points'].includes(f.mode) }, { key: 'ref2', kind: 'plane', label: 'Second reference', when: f => f.mode === 'middle' },
      { key: 'round', kind: 'refs', label: 'Round face', want: { face: true }, one: true, when: f => f.mode === 'tangent' }, { key: 'edges', kind: 'refs', label: 'Edges', want: { edge: true }, when: f => f.mode === 'normal' || f.mode === 'lines' }, { key: 'corners', kind: 'refs', label: 'Corners', want: { vertex: true }, most: 3, when: f => f.mode === 'points' || f.mode === 'through' }, num('share', 'Place on the edge', '%', { when: f => f.mode === 'normal' }),
      num('offset', 'Offset', 'mm', { when: f => f.mode === 'offset' }), { key: 'axis', kind: 'axis', label: 'Rotation axis', when: f => f.mode === 'angle' }, num('angle', 'Angle', '°', { when: f => f.mode === 'angle' }), { key: 'reverse', kind: 'bool', label: 'Reverse direction', when: f => !['angle', 'fixed', 'through'].includes(f.mode) }],
  },
  solid: { label: 'Imported solid', short: 'Solid', make: () => ({}), fields: [{ key: 'operation', kind: 'choice', label: 'Operation', options: [['add', 'Add'], ['remove', 'Remove'], ['intersect', 'Intersect']] }] },
};
export const PART_BAR = [['sketch'], ['pad', 'pocket', 'shaft', 'groove', 'hole', 'rib', 'slot', 'stiffener', 'loft', 'removedloft', 'combine'], ['fillet', 'tritangent', 'chamfer', 'draft', 'shell', 'thickness', 'thread'], ['mirror', 'rectpattern', 'circpattern', 'userpattern'], ['translate', 'rotate', 'symmetry', 'scaling'], ['body', 'booladd', 'boolremove', 'boolintersect', 'split'], ['plane']];
// What the bar shows side by side. The rest is one click further, under More, and in the Insert menu.
export const MORE = new Set(['tritangent', 'draft', 'removedloft', 'combine', 'stiffener', 'thickness', 'userpattern', 'translate', 'rotate', 'symmetry', 'scaling', 'boolintersect', 'split']);
// Where the work object stands after a step back or forth: behind the same feature, else behind the nearest before it that
// is still there. Another document has none of them, so nothing of it is left out.
export function workAfter(before, upto, now) {
  if (!upto) return upto;
  for (let k = upto; k > 0; k--) { const i = now.findIndex(f => f.id === before[k - 1]?.id); if (i >= 0) return i + 1 === now.length ? null : i + 1; }
  return null;
}
// The body each feature belongs to. A body holds what follows it until an operation takes it or the work goes on elsewhere.
// An operation and what follows it belong to the PartBody, or to the body it works in. `taken` gets the bodies that an operation took.
export function bodiesOf(features, taken = new Set()) {
  const of = new Map(), known = new Set(['main']); let at = 'main';
  for (const f of features) {
    if (f.type === 'body' && !f.body) { of.set(f.id, 'main'); if (!f.suppressed) { known.add(f.id); at = f.id; } continue; }
    if (f.type === 'body' && !f.suppressed && known.has(f.body) && !taken.has(f.body)) at = f.body;
    if (f.type.startsWith('bool')) { at = known.has(f.into) && !taken.has(f.into) ? f.into : 'main'; if (!f.suppressed && f.body) taken.add(f.body); }
    of.set(f.id, at);
  }
  return of;
}
export const SKETCH_BAR = [['exit'], ['select'], ['profile', 'rect', 'crect', 'slot', 'hexagon', 'circle', 'arc', 'spline', 'line', 'axis', 'point'], ['corner', 'trim', 'project'], ['dim']];
export const MATERIALS = { Steel: 7860, Aluminium: 2710, 'Stainless steel': 7900, Titanium: 4460, Brass: 8500, 'Cast iron': 7200, ABS: 1040, PLA: 1240, Nylon: 1150 };
export const THREADS = { M2: [0.4, 1.567], 'M2.5': [0.45, 2.013], M3: [0.5, 2.459], M4: [0.7, 3.242], M5: [0.8, 4.134], M6: [1, 4.917], M8: [1.25, 6.647], M10: [1.5, 8.376], M12: [1.75, 10.106], M14: [2, 11.835], M16: [2, 13.835], M18: [2.5, 15.294], M20: [2.5, 17.294], M22: [2.5, 19.294], M24: [3, 20.752], M27: [3, 23.752], M30: [3.5, 26.211], M36: [4, 31.67] };

// Icons as strokes on a 24 grid. f: filled light, a: accent.
const I = {
  sketch: '<path d="M4 18V5h13"/><path class="a" d="M8 16c1-5 6-8 11-8"/><path d="m14 19 6-6 1.5 1.5-6 6-2.2.7z"/>', exit: '<path d="M4 20V4h10"/><path class="a" d="M20 20H10m0 0 4-4m-4 4 4 4" transform="translate(0 -6)"/>',
  pad: '<path class="f" d="M4 10 12 6l8 4-8 4z"/><path d="M4 10v7l8 4 8-4v-7M12 14v7"/><path class="a" d="M12 10V2m0 0L9.5 4.5M12 2l2.5 2.5"/>', pocket: '<path class="f" d="M3 10 12 5l9 5-9 5z"/><path d="M3 10v6l9 5 9-5v-6"/><path class="a" d="M8 10l4-2.2L16 10l-4 2.2zM12 12v5"/>',
  shaft: '<path class="f" d="M7 5c0-1.5 10-1.5 10 0v14c0 1.5-10 1.5-10 0z"/><path d="M7 5c0 1.5 10 1.5 10 0"/><path class="a" d="M12 1v22" stroke-dasharray="3 2"/>', groove: '<path class="f" d="M6 4c0-1.5 12-1.5 12 0v4l-3 2v4l3 2v4c0 1.5-12 1.5-12 0v-4l3-2v-4L6 8z"/><path class="a" d="M12 1v22" stroke-dasharray="3 2"/>',
  hole: '<path class="f" d="M3 9 12 4l9 5-9 5z"/><path d="M3 9v7l9 5 9-5V9"/><ellipse class="a" cx="12" cy="9" rx="3.6" ry="2"/><path class="a" d="M8.4 9v4.5M15.6 9v4.5"/>', rib: '<path class="a" d="M4 19C4 9 10 6 19 6"/><path d="M2 21h5v-4H2zM17 3h5v6h-5z" class="f"/>', slot: '<path class="f" d="M3 5h18v14H3z"/><path class="a" d="M6 16c0-6 5-8 12-8"/>',
  loft: '<path class="f" d="M9 3h6l5 17H4z"/><path class="a" d="M9 3h6M4 20h16M6.5 11.5h11"/>', removedloft: '<path class="f" d="M3 3h18v18H3z"/><path class="a" d="M10 6h4l3 12H7z"/>',
  tritangent: '<path class="f" d="M5 20v-8a7 7 0 0 1 14 0v8z"/><path class="a" d="M5 12a7 7 0 0 1 14 0M5 4h14"/>', fillet: '<path class="f" d="M4 20V4h6a10 10 0 0 1 10 10v6z"/><path class="a" d="M10 4a10 10 0 0 1 10 10"/>', chamfer: '<path class="f" d="M4 20V4h8l8 8v8z"/><path class="a" d="m12 4 8 8"/>', draft: '<path class="f" d="M5 20 8 5h8l3 15z"/><path class="a" d="M19 20V4"/>', shell: '<path class="f" d="M4 5h16v15H4z"/><path class="a" d="M7 5v12h10V5"/>', thickness: '<path class="f" d="M4 13h16v6H4z"/><path class="a" d="M4 9h16M12 9V3m0 0L9.5 5.5M12 3l2.5 2.5"/>',
  mirror: '<path class="f" d="M3 7h6v10H3z"/><path d="M15 7h6v10h-6z"/><path class="a" d="M12 2v20" stroke-dasharray="3 2"/>', rectpattern: '<path class="f" d="M3 3h5v5H3z"/><path d="M10 3h5v5h-5zM17 3h4v5h-4zM3 10h5v5H3zM10 10h5v5h-5z"/><path class="a" d="M3 20h17m0 0-3-2.5M20 20l-3 2.5"/>', circpattern: '<circle class="f" cx="12" cy="4.5" r="2.6"/><circle cx="18.5" cy="8.3" r="2.6"/><circle cx="18.5" cy="15.7" r="2.6"/><circle cx="12" cy="19.5" r="2.6"/><circle cx="5.5" cy="15.7" r="2.6"/><circle cx="5.5" cy="8.3" r="2.6"/><circle class="a" cx="12" cy="12" r=".8"/>',
  booladd: '<path class="f" d="M3 8h10v12H3z"/><path d="M9 4h12v10h-8"/><path class="a" d="M17 16v6m-3-3h6"/>', boolremove: '<path class="f" d="M3 8h10v12H3z"/><path d="M9 8V4h12v10h-8" stroke-dasharray="2 2"/><path class="a" d="M14 19h6"/>', boolintersect: '<path d="M3 8h11v12H3zM9 4h12v11H9z"/><path class="f a" d="M9 8h5v7H9z"/>',
  split: '<path class="f" d="M4 12h16v8H4z"/><path d="M4 12V5h16v7" stroke-dasharray="2 2"/><path class="a" d="M1 12h22"/>', combine: '<path class="f" d="M7 9h10v10H7z"/><path class="a" d="M12 1v5m0 0L9.8 3.8M12 6l2.2-2.2M1 14h4m0 0-2-2m2 2-2 2"/>', stiffener: '<path class="f" d="M4 3v17h17"/><path class="a" d="M4 7l13 13H4z"/>',
  thread: '<path class="f" d="M8 3h8v18H8z"/><path class="a" d="m6.5 8 11-3M6.5 12l11-3M6.5 16l11-3M6.5 20l11-3"/>', userpattern: '<path class="f" d="M3 4h5v5H3z"/><path d="M14 3h5v5h-5zM8 14h5v5H8zM17 12h5v5h-5z"/>', translate: '<path class="f" d="M3 9h8v8H3z"/><path class="a" d="M13 13h8m0 0-3-3m3 3-3 3"/>', rotate: '<path class="f" d="M8 9h8v8H8z"/><path class="a" d="M4 15A9 9 0 1 1 19 18m0 0 .5-4M19 18l-4-.8"/>', symmetry: '<path d="M3 7h6v10H3z" stroke-dasharray="2 2"/><path class="f" d="M15 7h6v10h-6z"/><path class="a" d="M12 2v20" stroke-dasharray="3 2"/>', scaling: '<path class="f" d="M3 14h7v7H3z"/><path d="M3 14V3h18v18H10"/><path class="a" d="m11 13 6-6m0 0h-4m4 0v4"/>', more: '<circle class="a" cx="5" cy="12" r="1.5"/><circle class="a" cx="12" cy="12" r="1.5"/><circle class="a" cx="19" cy="12" r="1.5"/>',
  plane: '<path class="f" d="m3 15 6-9h12l-6 9z"/><path class="a" d="M12 10V2M12 2 9.8 4.2M12 2l2.2 2.2"/>', solid: '<path class="f" d="M4 8 12 4l8 4v9l-8 4-8-4z"/><path d="m4 8 8 4 8-4M12 12v9"/>',
  select: '<path class="f" d="M6 3v16l4.2-4 2.8 6 2.6-1.2-2.8-5.8H19z"/>', profile: '<path class="a" d="M4 20V9l8-5v8h8"/><circle cx="4" cy="20" r="1.5"/><circle cx="4" cy="9" r="1.5"/><circle cx="12" cy="4" r="1.5"/><circle cx="12" cy="12" r="1.5"/>', line: '<path class="a" d="M5 19 19 5"/><circle cx="5" cy="19" r="1.7"/><circle cx="19" cy="5" r="1.7"/>',
  rect: '<path class="a" d="M4 6h16v12H4z"/><circle cx="4" cy="18" r="1.7"/><circle cx="20" cy="6" r="1.7"/>', crect: '<path class="a" d="M4 6h16v12H4z"/><circle cx="12" cy="12" r="1.7"/><circle cx="20" cy="6" r="1.7"/>', circle: '<circle class="a" cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="1.5"/>', arc: '<path class="a" d="M4 17A9.5 9.5 0 0 1 20 17"/><circle cx="4" cy="17" r="1.6"/><circle cx="20" cy="17" r="1.6"/><circle cx="12" cy="8" r="1.6"/>',
  slotsk: '<path class="a" d="M8 7h8a5 5 0 0 1 0 10H8A5 5 0 0 1 8 7z"/><circle cx="8" cy="12" r="1.3"/><circle cx="16" cy="12" r="1.3"/>', hexagon: '<path class="a" d="m12 3 7.8 4.5v9L12 21l-7.8-4.5v-9z"/><circle cx="12" cy="12" r="1.4"/>', spline: '<path class="a" d="M3 17C7 3 11 21 14 12s5-8 7-7"/><circle cx="3" cy="17" r="1.6"/><circle cx="21" cy="5" r="1.6"/>', axis: '<path class="a" d="M12 2v20" stroke-dasharray="6 2 1.5 2"/><path d="m9 5 3-3 3 3"/>', point: '<path class="a" d="M12 5v14M5 12h14"/>',
  corner: '<path d="M4 20V4M20 4H4" stroke-dasharray="2 2"/><path class="a" d="M4 20v-7a9 9 0 0 1 9-9h7"/>', trim: '<path class="a" d="M3 12h6m6 0h6"/><path d="M12 3v18M9 12h6" stroke-dasharray="2 2"/>', project: '<path class="f" d="m3 20 5-5h13l-5 5z"/><path class="a" d="M7 4h10M12 5v8m0 0-2.3-2.3M12 13l2.3-2.3"/>', dim: '<path d="M4 4v16M20 4v16"/><path class="a" d="M4 12h16M4 12l3-2.2M4 12l3 2.2M20 12l-3-2.2M20 12l-3 2.2"/>',
  body: '<path class="f" d="M4 8 12 4l8 4v8l-8 4-8-4z"/><path d="m4 8 8 4 8-4M12 12v8"/>', part: '<circle class="f" cx="12" cy="12" r="8"/><path class="a" d="M12 7v10M7 12h10"/>',
};
export const icon = (name, sketch) => `<svg viewBox="0 0 24 24" aria-hidden="true">${I[sketch && name === 'slot' ? 'slotsk' : name] || I.solid}</svg>`;
