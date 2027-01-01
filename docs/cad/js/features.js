// What each feature asks for, and the tool bar. The dialogs are made from this table.
const limits = first => [
  { key: 'limit1', kind: 'limit', label: first },
  { key: 'limit2', kind: 'limit', label: 'Second limit', unless: f => f.symmetric },
  { key: 'symmetric', kind: 'bool', label: 'Mirrored extent' },
  { key: 'reverse', kind: 'bool', label: 'Reverse direction' },
];
const num = (key, label, unit = 'mm', more = {}) => ({ key, kind: 'num', label, unit, ...more });

export const FEATURES = {
  pad: { label: 'Pad', make: () => ({ limit1: { mode: 'dim', value: 20 }, limit2: { mode: 'dim', value: 0 } }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, ...limits('First limit')] },
  pocket: { label: 'Pocket', make: () => ({ limit1: { mode: 'dim', value: 10 }, limit2: { mode: 'dim', value: 0 } }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, ...limits('Depth')] },
  shaft: { label: 'Shaft', make: () => ({ angle1: 360, angle2: 0, axis: '' }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'axis', kind: 'sketchaxis', label: 'Axis' }, num('angle1', 'First angle', '°'), num('angle2', 'Second angle', '°')] },
  groove: { label: 'Groove', make: () => ({ angle1: 360, angle2: 0, axis: '' }), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'axis', kind: 'sketchaxis', label: 'Axis' }, num('angle1', 'First angle', '°'), num('angle2', 'Second angle', '°')] },
  hole: {
    label: 'Hole', make: () => ({ holeType: 'simple', diameter: 10, limit: { mode: 'dim', value: 15 }, bottom: 'flat', bottomAngle: 120, headDiameter: 18, headDepth: 5, headAngle: 90 }),
    fields: [
      { key: 'sketch', kind: 'sketch', label: 'Positions' }, num('diameter', 'Diameter'),
      { key: 'limit', kind: 'limit', label: 'Depth', modes: ['dim', 'last'] },
      { key: 'holeType', kind: 'choice', label: 'Type', options: [['simple', 'Simple'], ['tapered', 'Tapered'], ['counterbored', 'Counterbored'], ['countersunk', 'Countersunk'], ['counterdrilled', 'Counterdrilled']] },
      num('headDiameter', 'Head diameter', 'mm', { when: f => ['counterbored', 'counterdrilled'].includes(f.holeType) }),
      num('headDepth', 'Head depth', 'mm', { when: f => ['counterbored', 'counterdrilled', 'countersunk'].includes(f.holeType) }),
      num('headAngle', 'Head angle', '°', { when: f => ['tapered', 'countersunk', 'counterdrilled'].includes(f.holeType) }),
      { key: 'bottom', kind: 'choice', label: 'Bottom', options: [['flat', 'Flat'], ['v', 'V-bottom']], when: f => f.limit?.mode !== 'last' },
      num('bottomAngle', 'Bottom angle', '°', { when: f => f.bottom === 'v' && f.limit?.mode !== 'last' }),
      { key: 'thread', kind: 'thread', label: 'Thread' }, { key: 'reverse', kind: 'bool', label: 'Reverse direction' },
    ],
  },
  rib: { label: 'Rib', make: () => ({}), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'path', kind: 'sketch', label: 'Center curve' }] },
  slot: { label: 'Slot', make: () => ({}), fields: [{ key: 'sketch', kind: 'sketch', label: 'Profile' }, { key: 'path', kind: 'sketch', label: 'Center curve' }] },
  loft: { label: 'Multi-sections solid', make: () => ({ sketches: [] }), fields: [{ key: 'sketches', kind: 'sketches', label: 'Sections in order' }, { key: 'ruled', kind: 'bool', label: 'Ruled' }] },
  removedloft: { label: 'Removed multi-sections', make: () => ({ sketches: [] }), fields: [{ key: 'sketches', kind: 'sketches', label: 'Sections in order' }, { key: 'ruled', kind: 'bool', label: 'Ruled' }] },
  fillet: { label: 'Edge fillet', short: 'EdgeFillet', make: () => ({ edges: [], radius: 3 }), fields: [{ key: 'edges', kind: 'refs', label: 'Edges or faces', want: { edge: true, face: true } }, num('radius', 'Radius')] },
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
    label: 'Rectangular pattern', short: 'RectPattern', make: () => ({ features: [], dir1: 'X', count1: 2, step1: 20, dir2: '', count2: 1, step2: 20 }),
    fields: [{ key: 'features', kind: 'features', label: 'Object', all: 'Whole body' }, { key: 'dir1', kind: 'axis', label: 'First direction' }, num('count1', 'Instances', ''), num('step1', 'Spacing'), { key: 'flip1', kind: 'bool', label: 'Reverse first' },
      { key: 'dir2', kind: 'axis', label: 'Second direction', none: true }, num('count2', 'Instances', '', { when: f => f.dir2 }), num('step2', 'Spacing', 'mm', { when: f => f.dir2 }), { key: 'flip2', kind: 'bool', label: 'Reverse second', when: f => f.dir2 }],
  },
  circpattern: {
    label: 'Circular pattern', short: 'CircPattern', make: () => ({ features: [], axis: 'Z', count: 6, mode: 'full', angle: 360 }),
    fields: [{ key: 'features', kind: 'features', label: 'Object', all: 'Whole body' }, { key: 'axis', kind: 'axis', label: 'Reference axis' }, num('count', 'Instances', ''), { key: 'mode', kind: 'choice', label: 'Parameters', options: [['full', 'Instances over an angle'], ['step', 'Angular spacing']] }, num('angle', 'Angle', '°')],
  },
  plane: {
    label: 'Plane', make: () => ({ mode: 'offset', ref: 'XY', offset: 20, axis: 'X', angle: 45 }),
    fields: [{ key: 'mode', kind: 'choice', label: 'Plane type', options: [['offset', 'Offset from plane'], ['angle', 'Angle to plane'], ['fixed', 'Fixed']] }, { key: 'ref', kind: 'plane', label: 'Reference', when: f => f.mode !== 'fixed' },
      num('offset', 'Offset', 'mm', { when: f => f.mode === 'offset' }), { key: 'axis', kind: 'axis', label: 'Rotation axis', when: f => f.mode === 'angle' }, num('angle', 'Angle', '°', { when: f => f.mode === 'angle' }), { key: 'reverse', kind: 'bool', label: 'Reverse direction', when: f => f.mode === 'offset' }],
  },
  solid: { label: 'Imported solid', short: 'Solid', make: () => ({}), fields: [{ key: 'operation', kind: 'choice', label: 'Operation', options: [['add', 'Add'], ['remove', 'Remove'], ['intersect', 'Intersect']] }] },
};
export const PART_BAR = [['sketch'], ['pad', 'pocket', 'shaft', 'groove', 'hole', 'rib', 'slot', 'loft', 'removedloft'], ['fillet', 'chamfer', 'draft', 'shell', 'thickness'], ['mirror', 'rectpattern', 'circpattern'], ['plane']];
export const SKETCH_BAR = [['exit'], ['select'], ['profile', 'rect', 'crect', 'slot', 'hexagon', 'circle', 'arc', 'spline', 'line', 'axis', 'point'], ['corner', 'trim', 'project'], ['dim']];
export const MATERIALS = { Steel: 7860, Aluminium: 2710, 'Stainless steel': 7900, Titanium: 4460, Brass: 8500, 'Cast iron': 7200, ABS: 1040, PLA: 1240, Nylon: 1150 };
export const THREADS = { M3: [0.5, 2.459], M4: [0.7, 3.242], M5: [0.8, 4.134], M6: [1, 4.917], M8: [1.25, 6.647], M10: [1.5, 8.376], M12: [1.75, 10.106], M16: [2, 13.835], M20: [2.5, 17.294], M24: [3, 20.752] };

// Icons as strokes on a 24 grid. f: filled light, a: accent.
const I = {
  sketch: '<path d="M4 18V5h13"/><path class="a" d="M8 16c1-5 6-8 11-8"/><path d="m14 19 6-6 1.5 1.5-6 6-2.2.7z"/>', exit: '<path d="M4 20V4h10"/><path class="a" d="M20 20H10m0 0 4-4m-4 4 4 4" transform="translate(0 -6)"/>',
  pad: '<path class="f" d="M4 10 12 6l8 4-8 4z"/><path d="M4 10v7l8 4 8-4v-7M12 14v7"/><path class="a" d="M12 10V2m0 0L9.5 4.5M12 2l2.5 2.5"/>', pocket: '<path class="f" d="M3 10 12 5l9 5-9 5z"/><path d="M3 10v6l9 5 9-5v-6"/><path class="a" d="M8 10l4-2.2L16 10l-4 2.2zM12 12v5"/>',
  shaft: '<path class="f" d="M7 5c0-1.5 10-1.5 10 0v14c0 1.5-10 1.5-10 0z"/><path d="M7 5c0 1.5 10 1.5 10 0"/><path class="a" d="M12 1v22" stroke-dasharray="3 2"/>', groove: '<path class="f" d="M6 4c0-1.5 12-1.5 12 0v4l-3 2v4l3 2v4c0 1.5-12 1.5-12 0v-4l3-2v-4L6 8z"/><path class="a" d="M12 1v22" stroke-dasharray="3 2"/>',
  hole: '<path class="f" d="M3 9 12 4l9 5-9 5z"/><path d="M3 9v7l9 5 9-5V9"/><ellipse class="a" cx="12" cy="9" rx="3.6" ry="2"/><path class="a" d="M8.4 9v4.5M15.6 9v4.5"/>', rib: '<path class="a" d="M4 19C4 9 10 6 19 6"/><path d="M2 21h5v-4H2zM17 3h5v6h-5z" class="f"/>', slot: '<path class="f" d="M3 5h18v14H3z"/><path class="a" d="M6 16c0-6 5-8 12-8"/>',
  loft: '<path class="f" d="M9 3h6l5 17H4z"/><path class="a" d="M9 3h6M4 20h16M6.5 11.5h11"/>', removedloft: '<path class="f" d="M3 3h18v18H3z"/><path class="a" d="M10 6h4l3 12H7z"/>',
  fillet: '<path class="f" d="M4 20V4h6a10 10 0 0 1 10 10v6z"/><path class="a" d="M10 4a10 10 0 0 1 10 10"/>', chamfer: '<path class="f" d="M4 20V4h8l8 8v8z"/><path class="a" d="m12 4 8 8"/>', draft: '<path class="f" d="M5 20 8 5h8l3 15z"/><path class="a" d="M19 20V4"/>', shell: '<path class="f" d="M4 5h16v15H4z"/><path class="a" d="M7 5v12h10V5"/>', thickness: '<path class="f" d="M4 13h16v6H4z"/><path class="a" d="M4 9h16M12 9V3m0 0L9.5 5.5M12 3l2.5 2.5"/>',
  mirror: '<path class="f" d="M3 7h6v10H3z"/><path d="M15 7h6v10h-6z"/><path class="a" d="M12 2v20" stroke-dasharray="3 2"/>', rectpattern: '<path class="f" d="M3 3h5v5H3z"/><path d="M10 3h5v5h-5zM17 3h4v5h-4zM3 10h5v5H3zM10 10h5v5h-5z"/><path class="a" d="M3 20h17m0 0-3-2.5M20 20l-3 2.5"/>', circpattern: '<circle class="f" cx="12" cy="4.5" r="2.6"/><circle cx="18.5" cy="8.3" r="2.6"/><circle cx="18.5" cy="15.7" r="2.6"/><circle cx="12" cy="19.5" r="2.6"/><circle cx="5.5" cy="15.7" r="2.6"/><circle cx="5.5" cy="8.3" r="2.6"/><circle class="a" cx="12" cy="12" r=".8"/>',
  plane: '<path class="f" d="m3 15 6-9h12l-6 9z"/><path class="a" d="M12 10V2M12 2 9.8 4.2M12 2l2.2 2.2"/>', solid: '<path class="f" d="M4 8 12 4l8 4v9l-8 4-8-4z"/><path d="m4 8 8 4 8-4M12 12v9"/>',
  select: '<path class="f" d="M6 3v16l4.2-4 2.8 6 2.6-1.2-2.8-5.8H19z"/>', profile: '<path class="a" d="M4 20V9l8-5v8h8"/><circle cx="4" cy="20" r="1.5"/><circle cx="4" cy="9" r="1.5"/><circle cx="12" cy="4" r="1.5"/><circle cx="12" cy="12" r="1.5"/>', line: '<path class="a" d="M5 19 19 5"/><circle cx="5" cy="19" r="1.7"/><circle cx="19" cy="5" r="1.7"/>',
  rect: '<path class="a" d="M4 6h16v12H4z"/><circle cx="4" cy="18" r="1.7"/><circle cx="20" cy="6" r="1.7"/>', crect: '<path class="a" d="M4 6h16v12H4z"/><circle cx="12" cy="12" r="1.7"/><circle cx="20" cy="6" r="1.7"/>', circle: '<circle class="a" cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="1.5"/>', arc: '<path class="a" d="M4 17A9.5 9.5 0 0 1 20 17"/><circle cx="4" cy="17" r="1.6"/><circle cx="20" cy="17" r="1.6"/><circle cx="12" cy="8" r="1.6"/>',
  slotsk: '<path class="a" d="M8 7h8a5 5 0 0 1 0 10H8A5 5 0 0 1 8 7z"/><circle cx="8" cy="12" r="1.3"/><circle cx="16" cy="12" r="1.3"/>', hexagon: '<path class="a" d="m12 3 7.8 4.5v9L12 21l-7.8-4.5v-9z"/><circle cx="12" cy="12" r="1.4"/>', spline: '<path class="a" d="M3 17C7 3 11 21 14 12s5-8 7-7"/><circle cx="3" cy="17" r="1.6"/><circle cx="21" cy="5" r="1.6"/>', axis: '<path class="a" d="M12 2v20" stroke-dasharray="6 2 1.5 2"/><path d="m9 5 3-3 3 3"/>', point: '<path class="a" d="M12 5v14M5 12h14"/>',
  corner: '<path d="M4 20V4M20 4H4" stroke-dasharray="2 2"/><path class="a" d="M4 20v-7a9 9 0 0 1 9-9h7"/>', trim: '<path class="a" d="M3 12h6m6 0h6"/><path d="M12 3v18M9 12h6" stroke-dasharray="2 2"/>', project: '<path class="f" d="m3 20 5-5h13l-5 5z"/><path class="a" d="M7 4h10M12 5v8m0 0-2.3-2.3M12 13l2.3-2.3"/>', dim: '<path d="M4 4v16M20 4v16"/><path class="a" d="M4 12h16M4 12l3-2.2M4 12l3 2.2M20 12l-3-2.2M20 12l-3 2.2"/>',
  body: '<path class="f" d="M4 8 12 4l8 4v8l-8 4-8-4z"/><path d="m4 8 8 4 8-4M12 12v8"/>', part: '<circle class="f" cx="12" cy="12" r="8"/><path class="a" d="M12 7v10M7 12h10"/>',
};
export const icon = (name, sketch) => `<svg viewBox="0 0 24 24" aria-hidden="true">${I[sketch && name === 'slot' ? 'slotsk' : name] || I.solid}</svg>`;
