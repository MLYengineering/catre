// node --test tools/cad/macro.test.mjs
// The macro is text. CATIA is not here, so this checks what can be checked without it: its structure, that it uses only
// members that exist in the automation interfaces (read from pycatia 0.11.1), and the numbers it hands over.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { oc, Kernel, lib, rect, circle, spot, sketch } from './load.mjs';

const { macroFor } = await lib('macro'), { EXAMPLES } = await lib('examples');
const KNOWN = new Set(`AddBiEltCst AddElementToChamfer AddFaceToDraft AddFaceToRemove AddFaceToThicken AddMonoEltCst AddNewChamfer AddNewCircPattern AddNewDraft AddNewGroove AddNewHoleFromPoint AddNewLinePtPt
AddNewLoft AddNewMirror AddNewPad AddNewPlaneEquation AddNewPlaneOffset AddNewPocket AddNewPointCoord AddNewRectPattern AddNewRemovedLoft AddNewRib AddNewShaft AddNewShell AddNewSlot AddNewSolidEdgeFilletWithConstantRadius
AddNewThickness AddObjectToFillet AddSectionToLoft AddTriEltCst AbsoluteAxis BottomAngle BottomLimit BottomType CenterLine CenterPoint CloseEdition Construction Constraints CreateCircle CreateClosedCircle CreateControlPoint CreateLine CreatePoint
CreateReferenceFromName CreateReferenceFromObject CreateSpline Diameter Dimension DirectionOrientation DraftDomains EndPoint FirstAngle FirstLimit GetCOG GetMeasurable GetPointsOnCurve GetWorkbench HeadAngle HeadDepth HeadDiameter HorizontalReference
HybridShape HybridShapeFactory InWorkObject InsertHybridShape LimitMode MainBody Mode Name OpenEdition Origin OriginElements Part PlaneXY PlaneYZ PlaneZX Reference Reverse Search SecondAngle SecondLimit Selection SetAbsoluteAxisData ShapeFactory
Sketches StartPoint ThreadDepth ThreadDiameter ThreadPitch ThreadingMode Type Update Value VerticalReference Volume Documents Add Count Item Clear Number Description Raise AddNewStiffener AddNewSolidCombine AddNewAdd AddNewRemove AddNewIntersect AddNewSplit AddNewThreadWithRef AddNewTranslate2 AddNewRotate2 AddNewSymmetry2 AddNewScaling AddNewDirectionByCoord
IsSymmetric Thickness ReverseDepth Bodies SplittingSide Side Depth Pitch VectorType Direction DistanceValue ThreadSide Remove`.split(/\s+/));
const make = (name, features, parameters = []) => { const K = new Kernel(oc), doc = { name, features, parameters }, b = K.build(doc); assert.deepEqual(b.errors, {}); return macroFor(K, doc, b); };
const block = [sketch('S1', rect(-50, -30, 50, 30)), { id: 'P1', type: 'pad', name: 'Pad.1', sketch: 'S1', limit1: { value: 20 } }], top = { k: 'face', f: 'P1:end' };
const all = {
  dress: make('dress', [...block, { id: 'F', type: 'fillet', name: 'EdgeFillet.1', radius: 3, edges: [top] }, { id: 'S', type: 'shell', name: 'Shell.1', thickness: 2, faces: [{ k: 'face', f: 'P1:start' }] }]),
  cut: make('cut', [...block, { id: 'C', type: 'chamfer', name: 'Chamfer.1', mode: 'lengths', length: 2, length2: 3, edges: [{ k: 'edge', at: [50, 30, 10] }] }, { id: 'D', type: 'draft', name: 'Draft.1', neutral: 'XY', angle: 5, faces: [{ k: 'face', f: block[1].id + ':side:' + block[0].entities[4].id }] }, { id: 'T', type: 'thickness', name: 'Thickness.1', thickness: 2, faces: [top] }]),
  holes: make('holes', [...block, sketch('S2', spot(10, 5), top), { id: 'H', type: 'hole', name: 'Hole.1', sketch: 'S2', holeType: 'countersunk', headAngle: 90, headDepth: 3, diameter: 8, limit: { value: 12 }, bottom: 'v', bottomAngle: 120, thread: { designation: 'M10', pitch: 1.5, depth: 9 } }, { id: 'R', type: 'rectpattern', name: 'RectPattern.1', features: ['H'], dir1: 'X', count1: 3, step1: 12, dir2: 'Y', count2: 2, step2: 11 }, { id: 'M', type: 'mirror', name: 'Mirror.1', plane: 'YZ', features: ['H'] }]),
  slant: make('slant', [...block, { id: 'Q', type: 'plane', name: 'Plane.1', mode: 'angle', ref: 'XY', axis: 'X', angle: 30 }, sketch('S3', circle(0, 10, 6), 'Q'), { id: 'K', type: 'pocket', name: 'Pocket.1', sketch: 'S3', symmetric: true, limit1: { value: 30 } }]),
  bodies: make('bodies', [...block, { id: 'B', type: 'body', name: 'Body.2' }, sketch('S2', circle(0, 0, 8)), { id: 'P2', type: 'pad', name: 'Pad.2', sketch: 'S2', limit1: { value: 60 } }, { id: 'T', type: 'thread', name: 'Thread.1', faces: [{ k: 'face', f: 'P2:side:c0' , at: [0, 0, 30], kind: 'cylinder' }], depth: 20, pitch: 2 }, { id: 'A', type: 'booladd', name: 'Add.1', body: 'B' },
    { id: 'W', type: 'split', name: 'Split.1', plane: 'YZ' }, { id: 'M1', type: 'translate', name: 'Translate.1', dx: 5, dz: 2 }, { id: 'M2', type: 'rotate', name: 'Rotate.1', axis: 'Z', angle: 30 }, { id: 'M3', type: 'symmetry', name: 'Symmetry.1', plane: 'ZX' }, { id: 'M4', type: 'scaling', name: 'Scaling.1', ratio: 1.5 }]),
  ...Object.fromEntries(Object.entries(EXAMPLES).map(([n, d]) => [n, make(n, structuredClone(d.features), d.parameters)])),
};
if (process.env.CATRE_MACROS) for (const [n, t] of Object.entries(all)) writeFileSync(`${process.env.CATRE_MACROS}/${n.replace(/\W+/g, '_')}.CATScript`, t, 'latin1');

for (const [name, macro] of Object.entries(all)) test(`macro of "${name}"`, () => {
  const code = macro.split('\r\n').map(l => l.replace(/"[^"]*"/g, '""').replace(/'.*$/, '')), body = code.join('\n');
  assert.ok(!/undefined|NaN|Infinity|\[object|\n/.test(macro.replace(/\r\n/g, '')), 'a number or name is missing');
  const count = re => (body.match(re) || []).length;
  assert.equal(count(/^\s*(Sub|Function) /gm), count(/^\s*End (Sub|Function)/gm)); assert.equal(count(/^\s*For /gm), count(/^\s*Next\b/gm)); assert.equal(count(/\bThen\s*$/gm), count(/^\s*End If/gm));
  for (const [, m] of body.matchAll(/\.([A-Za-z]\w*)/g)) assert.ok(KNOWN.has(m), `${m} is in no interface`);
  for (const l of code) for (const open of ['(']) assert.equal(l.split(open).length, l.split(')').length, l);
  // Every step that is used was made before.
  const made = new Set(); for (const l of code) { for (const [, v] of l.replace(/^\s*Set (\w+) =/, '').matchAll(/\b((?:F|E|P|Sketch|Plane|Axis)\d+(?:_\w+)?)\b/g)) assert.ok(made.has(v), `${v} is used before it is made: ${l}`); const m = l.match(/^\s*Set (\w+) =/); if (m) made.add(m[1]); }
});
test('the calls that CATIA ran in the harvest are written the same way', () => {
  const harvest = readFileSync(new URL('../../examples/harvest/K_harvest.CATScript', import.meta.url), 'latin1');
  for (const part of ['AddNewSolidEdgeFilletWithConstantRadius(', 'AddNewChamfer(', 'AddNewHoleFromPoint(']) assert.ok(harvest.includes(part));
  assert.match(all.dress, /AddNewSolidEdgeFilletWithConstantRadius\(Part\.CreateReferenceFromName\(""\), 1, 3\.0\)/);
  assert.match(all.cut, /AddNewChamfer\(Part\.CreateReferenceFromName\(""\), 0, 0, 0, 2\.0, 3\.0\)/);
  assert.match(all.holes, /F4\.Type = 3/); assert.match(all.holes, /F4\.ThreadDiameter\.Value = 10\.0/);
});
test('an imported solid and a broken feature are refused', () => {
  const K = new Kernel(oc), doc = { name: 'x', parameters: [], features: [...block, { id: 'F', type: 'fillet', name: 'F', radius: 300, edges: [top] }] };
  assert.throws(() => macroFor(K, doc, K.build(doc)), /not built/);
  const L = new Kernel(oc), brep = L.brep(L.build({ features: block, parameters: [] }).state.body.shape), solid = { name: 'y', parameters: [], features: [{ id: 'B', type: 'solid', name: 'Box', brep }] }; assert.throws(() => macroFor(L, solid, L.build(solid)), /Box: an imported solid has no steps/);
});
