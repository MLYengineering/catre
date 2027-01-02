// catre CAD: the document, the tree, the dialogs and the files.
import { View } from './view.js';
import { Sketcher, TOOLS, trace } from './sketcher.js';
import { FEATURES, PART_BAR, SKETCH_BAR, MATERIALS, THREADS, icon, MORE, bodiesOf, workAfter } from './features.js';
import { EXAMPLES } from './examples.js';
import { evaluate, scopeOf } from './expr.js';
import { were, kindOf } from './words.js';
import { wordOf } from './solver.js';
import { PLANES, to3 } from './geom.js';
import { table, curve } from './profile.js';
import { sheet, toSVG, toPDF, toDXF, SHEETS, SCALES, ratio, runs, measured } from './drawing.js';

const $ = id => document.getElementById(id);
// Makes an element. Text is always text, never markup.
const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(props)) { if (v === undefined || v === null || v === false) continue; if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'html') e.innerHTML = v; else if (k in e && typeof v !== 'string') e[k] = v; else e.setAttribute(k, v === true ? '' : v); } e.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false)); return e; };
const fmt = (v, d = 3) => Number.isFinite(v) ? v.toLocaleString('en-US', { maximumFractionDigits: d }) : '–';
let serial = 0;
const uid = p => `${p}${Date.now().toString(36)}${(serial++).toString(36)}`;
const blank = () => ({ schema: 'catre.cad/1', name: 'Part1', material: 'Steel', parameters: [], features: [] });

// ------------------------------------------------------------ workers
class Service {
  constructor(file, onProgress) { this.file = file; this.onProgress = onProgress; this.open = new Map(); this.n = 0; }
  start() {
    if (this.w) return this;
    this.w = new Worker(new URL(this.file, import.meta.url), { type: 'module' });
    this.w.onmessage = ({ data }) => { if ('progress' in data) { this.onProgress?.(data.progress); return; } const p = this.open.get(data.id); this.open.delete(data.id); if (p) data.error ? p[1](new Error(data.error)) : p[0](data.result); };
    this.w.onerror = e => { for (const p of this.open.values()) p[1](new Error(e.message || 'A part of the program did not load.')); this.open.clear(); };
    return this;
  }
  ask(call, args) { this.start(); const id = ++this.n; return new Promise((ok, no) => { this.open.set(id, [ok, no]); this.w.postMessage({ id, call, args }); }); }
}
const kernel = new Service('./kernel.worker.js', p => { $('waitbar').value = p; if (p >= 1) $('waitbar').removeAttribute('value'); });
const python = new Service('./catpart.worker.js', p => { const b = $('pyload'); if (b) { if (p < 1) b.value = p; else b.removeAttribute('value'); } });

// ------------------------------------------------------------ state
let doc = blank(), built = { errors: {}, frames: {}, planes: {}, scope: {} }, selected = [], editing = null, active = null, past = [], future = [], settled = '', upto = null;
let view;
try { view = new View($('view')); } catch (e) { $('waittext').textContent = 'This browser shows no 3D graphics (WebGL). The program needs it. Switch on hardware acceleration or try another browser.'; $('waitbar').hidden = true; throw e; }
const intro = $('intro');
const app = {
  value: v => evaluate(v, scopeOf(doc.parameters).scope),
  edited(why) { if (why) { remember(); sketchPanel(); } }, changed(what) { if (what === 'tool') bar(); if (active) { hint(TOOLS[sk.tool].hint); sketchPanel(); } },
  status(p) { $('coords').textContent = p ? `H ${fmt(p.x, 2)}   V ${fmt(p.y, 2)}` : ''; },
  say: t => say(t),
  askValue(c, at) { inline(at, c.value, text => sk.setValue(c, /^[-+]?[\d.,]+$/.test(text.trim()) ? parseFloat(text.replace(',', '.')) : text.trim())); },
  askNumber(label, value, then, at) { inline(at, value, text => { try { app.value(text); then(text); return true; } catch (e) { say(e.message); return false; } }, label); },
};
const sk = new Sketcher(app, view);
window.catreCAD = { get doc() { return doc; }, get built() { return built; }, view, sketcher: sk, open: openDocument, plan: () => kernel.ask('plan'), python, kernel };

const feature = id => doc.features.find(f => f.id === id);
const nameFor = (type, list = doc.features) => { const d = FEATURES[type], base = type === 'sketch' ? 'Sketch' : d.short || d.label.replace(/\s.*/, ''); let n = 1; while (list.some(f => f.name === `${base}.${n}`)) n++; return `${base}.${n}`; };
const usedSketches = () => new Set(doc.features.flatMap(f => f.type === 'sketch' ? [] : [f.sketch, f.path, ...(f.sketches || [])]));

function remember() {
  const now = JSON.stringify(doc); if (now === settled) return;
  if (settled) past.push(settled); if (past.length > 200) past.shift();
  future = []; settled = now; store();
}
function store() { try { localStorage.setItem('catre.cad', settled); $('saved').textContent = 'Saved in this browser'; } catch { $('saved').textContent = ''; } }
function travel(from, to) { if (!from.length) return; const keep = active, last = doc.features; to.push(settled); settled = from.pop(); doc = JSON.parse(settled); upto = app.back = workAfter(last, upto, doc.features); store(); closePanel(); if (keep && feature(keep.id)) { active = feature(keep.id); sk.feature = active; sk.solve(); sk.picked = []; sketchPanel(); sk.paint(); tree(); } else { if (active) leaveSketch(false); rebuild(); } $('title').value = doc.name; }

// ------------------------------------------------------------ building
let queue = null, running = false;
function rebuild(limit = upto) { queue = { limit }; if (!running) run(); return app.idle = app.idle || new Promise(r => { app.free = r; }); }
async function run() {
  running = true;
  while (queue) {
    const { limit } = queue; queue = null;
    try {
      const r = await kernel.ask('build', { document: doc, upto: limit ?? undefined });
      if (queue) continue;
      built = r; view.show(r.mesh, r); $('wait').hidden = true;
      if (app.first !== false) { app.first = false; view.fit(); }
    } catch (e) { $('wait').hidden = true; say(e.message); }
    scenery(); tree(); marks(); facts(); panelErrors();
  }
  running = false; app.free?.(); app.idle = null;
}
function facts() {
  const p = built.props; $('facts').textContent = p ? `${fmt(p.volume, 1)} mm³ · ${fmt(p.volume * 1e-9 * (MATERIALS[doc.material] || 1000) * 1000, 1)} g ${doc.material}` : '';
}
function scenery() {
  const planes = [...Object.entries(PLANES).map(([id, frame]) => ({ id, frame })), ...Object.entries(built.planes || {}).map(([id, frame]) => ({ id, frame }))]
    .filter(p => !built.mesh || p.id.length > 2 || wantsPlane() || doc.showPlanes).map(p => ({ ...p, hot: selected.some(s => s.k === 'plane' && s.id === p.id) }));
  const used = usedSketches(), sketches = doc.features.filter(f => f.type === 'sketch' && f !== active && built.frames[f.id] && (!used.has(f.id) || selected.some(s => s.k === 'feature' && s.id === f.id) || editing?.draft && [editing.draft.sketch, editing.draft.path, ...(editing.draft.sketches || [])].includes(f.id)))
    .map(f => ({ hot: selected.some(s => s.id === f.id), curves: lines3(f) }));
  view.scenery({ planes: active ? [] : planes, sketches });
}
function lines3(f) { const t = table(f), fr = built.frames[f.id]; return f.entities.filter(e => e.type !== 'point').flatMap(e => { try { return [trace(curve(e, t)).map(p => to3(fr, ...p))]; } catch { return []; } }).concat(f.entities.filter(e => e.hole).flatMap(e => { const s = 2; return [[to3(fr, e.x - s, e.y), to3(fr, e.x + s, e.y)], [to3(fr, e.x, e.y - s), to3(fr, e.x, e.y + s)]]; })); }

// ------------------------------------------------------------ messages
let quiet;
function hint(t) { $('hint').className = ''; $('hint').textContent = t || ''; app.hint = t; }
function say(t) { $('hint').className = 'say'; $('hint').textContent = t; clearTimeout(quiet); quiet = setTimeout(() => hint(app.hint), 5200); }
function inline(at, value, done, label) {
  document.querySelector('.inline')?.remove();
  const i = el('input', { value: String(value), 'aria-label': label || 'Value', autocomplete: 'off' }), box = el('form', { class: 'inline' }, label && el('span', { class: 'note', style: 'align-self:center' }, label), i, el('button', { class: 'primary' }, 'OK'));
  box.style.left = `${Math.max(6, Math.min(view.w - 250, at[0] + 10))}px`; box.style.top = `${Math.max(6, Math.min(view.h - 60, at[1] + 10))}px`;
  box.addEventListener('submit', e => { e.preventDefault(); if (done(i.value) !== false) box.remove(); });
  box.addEventListener('keydown', e => { e.stopPropagation(); if (e.key === 'Escape') box.remove(); });
  box.addEventListener('pointerdown', e => e.stopPropagation());
  $('view').append(box); i.focus(); i.select();
}
function dialog(title, ...kids) { const d = $('box'); d.replaceChildren(el('h2', {}, title), ...kids.flat().filter(Boolean)); if (!d.open) d.showModal(); d.scrollTop = 0; return d; }
const closeButton = (label = 'Close') => el('button', { type: 'button', class: 'plain', onclick: () => $('box').close() }, label);

// ------------------------------------------------------------ menus and tools
const MENUS = {
  File: () => [['New', () => fresh()], ['Open…', () => $('file').click(), 'Ctrl+O'], ['Examples…', welcome], 0, ['Save design', saveDesign, 'Ctrl+S'], ['Save CATPart…', () => catpart()], ['Save CATPart as one solid…', solidPart], ['Change the opened CATPart itself…', retune, , !held], ['Save CATIA macro…', exportMacro], ['Export FreeCAD', exportFreecad], ['Export SolidCraft', exportSolidcraft], ['Export STEP', () => exportStep()], ['Export STL', () => exportStl()], ['Save picture', picture], 0, ['Drawing…', drawing]],
  Edit: () => [['Undo', () => travel(past, future), 'Ctrl+Z', !past.length], ['Redo', () => travel(future, past), 'Ctrl+Y', !future.length], 0, ['Delete', removeSelected, 'Del', !selected.some(s => s.k === 'feature')], ['Parameters…', parameters], 0, ['Work in the selected body', () => workIn(chosenBody()), , !chosenBody()]],
  Insert: () => PART_BAR.flatMap((g, i) => [...(i ? [0] : []), ...g.map(t => [t === 'sketch' ? 'Sketch' : FEATURES[t].label, () => start(t)])]),
  View: () => [['Fit all', () => view.fit(), 'F'], ['Isometric', () => view.preset('iso')], ['Shading with edges', () => view.style('edges')], ['Shading', () => view.style('shaded')], ['Transparent', () => view.style('glass')], ['Wireframe', () => view.style('wire')], 0, ['Section…', section], [doc.showPlanes ? 'Hide origin planes' : 'Show origin planes', () => { doc.showPlanes = !doc.showPlanes; scenery(); }], [document.documentElement.dataset.look === 'dark' ? 'Light colors' : 'Dark colors', () => look(document.documentElement.dataset.look === 'dark' ? 'light' : 'dark')]],
  Tools: () => [['Measure…', measure], ['Material and mass…', mass], ['Parameters…', parameters], 0, ['Keys and mouse', help], ['What a CATPart holds', about]],
};
function menus() {
  $('menus').replaceChildren(...Object.entries(MENUS).map(([name, items]) => {
    const b = el('button', { 'aria-expanded': 'false', 'aria-haspopup': 'true', onclick: e => { e.stopPropagation(); const was = b.getAttribute('aria-expanded') === 'true'; shut(); if (was) return; b.setAttribute('aria-expanded', 'true'); const m = el('div', { class: 'menu' }, items().map(i => i ? el('button', { disabled: !!i[3], onclick: () => { shut(); i[1](); } }, i[0], i[2] && el('kbd', {}, i[2])) : el('hr'))); b.parentNode.append(m);
      const box = m.getBoundingClientRect(), over = box.right - innerWidth + 6; if (over > 0) m.style.left = `${-Math.min(over, box.left - 6)}px`; m.style.maxHeight = `${innerHeight - box.top - 8}px`; } }, name);
    return el('div', {}, b);
  }));
}
function shut() { document.querySelectorAll('.menu').forEach(m => m.remove()); document.querySelectorAll('#menus [aria-expanded=true]').forEach(b => b.setAttribute('aria-expanded', 'false')); }
function look(name) { document.documentElement.dataset.look = name; try { localStorage.setItem('catre.look', name); } catch { /* not kept */ } if (built.mesh) view.show(built.mesh, built); scenery(); marks(); sk.paint(); }
function bar() {
  const groups = active ? SKETCH_BAR : PART_BAR.map(g => g.filter(t => !MORE.has(t))).filter(g => g.length);
  $('bar').replaceChildren(...groups.map(g => el('div', { class: 'group' }, g.map(t => {
    const label = t === 'exit' ? 'Exit sketch' : t === 'sketch' ? 'Sketch' : active ? TOOLS[t].label : FEATURES[t].label, short = { crect: 'Centered', slot: active ? 'Slot' : 'Slot', arc: 'Arc', corner: 'Corner', trim: 'Trim', project: 'Project', rect: 'Rectangle', loft: 'Sections', removedloft: 'Remove s.', rectpattern: 'Rect. pattern', circpattern: 'Circ. pattern', draft: 'Draft', fillet: 'Fillet' }[t] || label;
    return el('button', { class: t === 'exit' ? 'exit' : undefined, title: label + (active && TOOLS[t] ? `. ${TOOLS[t].hint}` : ''), 'aria-label': label, 'aria-pressed': String(active ? sk.tool === t : editing?.draft?.type === t), html: icon(t, !!active), 'data-tool': t, onclick: () => active ? (t === 'exit' ? leaveSketch() : sk.use(t)) : start(t) }, short);
  }))), active ? '' : el('div', { class: 'group' }, el('button', { title: 'More features', 'aria-haspopup': 'true', html: icon('more'), 'data-tool': 'more', onclick: e => { e.stopPropagation(); if (document.querySelector('.menu')) return shut(); const r = e.currentTarget.getBoundingClientRect(); document.body.append(el('div', { class: 'menu', style: `position:fixed;right:${Math.max(8, innerWidth - r.right)}px;left:auto;top:${r.bottom + 4}px` }, PART_BAR.flat().filter(t => MORE.has(t)).map(t => el('button', { html: icon(t), 'data-tool': t, onclick: () => { shut(); start(t); } }, el('span', {}, FEATURES[t].label))))); } }, 'More')));
}

// ------------------------------------------------------------ the tree
function tree() {
  const used = usedSketches(), on = id => selected.some(s => s.id === id), sel = s => e => { select(s, e.ctrlKey || e.metaKey); };
  const node = (label, ic, { id, extra, cls = '', pick, open } = {}) => el('button', { class: `node ${cls} ${id && on(id) ? 'on' : ''}`, html: icon(ic), 'data-id': id, onclick: pick, ondblclick: open, oncontextmenu: e => { e.preventDefault(); pick?.(e); if (feature(id)) treeMenu(e, feature(id)); else if (id === 'main') bodyMenu(e); } }, el('span', {}, label), extra && el('i', {}, extra));
  const row = f => {
    const bad = built.errors[f.id], n = doc.features.indexOf(f);
    return node(f.name, f.type, { id: f.id, cls: `${bad ? 'bad' : ''} ${f.suppressed || (upto !== null && n >= upto) ? 'off' : ''} ${upto === n + 1 || (several && built.at === f.id) ? 'now' : ''}`, extra: bad ? '!' : '', pick: sel({ k: 'feature', id: f.id }), open: () => edit(f) });
  };
  const several = built.bodies?.length > 1 || (built.at && built.at !== 'main');
  const kids = f => [f.sketch, f.path, ...(f.sketches || [])].filter(Boolean).map(feature).filter(Boolean);
  // What a body holds stands below it. An operation with a body leads back to the PartBody.
  const groups = new Map([['main', []], ...doc.features.filter(f => f.type === 'body' && !f.body).map(f => [f.id, []])]), home = bodiesOf(doc.features);
  for (const f of doc.features) if (f.type !== 'sketch' || !used.has(f.id)) groups.get(home.get(f.id)).push(f);
  const items = list => list.map(f => el('li', {}, row(f), kids(f).length ? el('ul', {}, kids(f).map(s => el('li', {}, row(s)))) : null, groups.get(f.id)?.length ? el('ul', {}, items(groups.get(f.id))) : null));
  $('tree').replaceChildren(el('ul', {},
    el('li', {}, node(doc.name, 'part')),
    el('ul', {}, ['XY', 'YZ', 'ZX'].map(p => el('li', {}, node(`${p.toLowerCase()} plane`, 'plane', { id: p, pick: sel({ k: 'plane', id: p }) })))),
    doc.parameters.length ? el('li', {}, node('Parameters', 'dim', { pick: parameters, extra: String(doc.parameters.length) })) : null,
    el('li', {}, node('PartBody', 'body', { id: 'main', cls: several && built.at === 'main' ? 'now' : '', pick: sel({ k: 'body', id: 'main' }) })),
    el('ul', {}, items(groups.get('main')))));
  if (upto !== null) $('tree').append(el('button', { class: 'plain', style: 'margin:8px', onclick: () => { upto = null; rebuild(); } }, 'Back to the last feature'));
}
// Features go into the last body. This leads back to another one, and is a step of the design like any other.
function workIn(id) {
  let at = upto ?? doc.features.length; const now = () => bodiesOf([...doc.features.slice(0, at), { id: '', type: 'pad' }]).get(''), name = feature(id)?.name || 'PartBody';
  if (now() === id) { say('New features go into this body already.'); return; }
  if (doc.features[at - 1]?.type === 'body' && doc.features[at - 1].body) { doc.features.splice(--at, 1); if (upto !== null) upto--; }
  if (now() !== id) { let own = `Work in ${name}`, n = 2; while (doc.features.some(f => f.name === own)) own = `Work in ${name}.${n++}`; doc.features.splice(at, 0, { id: uid('f'), type: 'body', name: own, body: id }); if (upto !== null) upto++; }
  remember(); rebuild(); hint(`New features go into ${name} now.`);
}
function popup(e, list) { shut(); document.body.append(el('div', { class: 'menu', style: `position:fixed;left:${Math.min(e.clientX, innerWidth - 270)}px;top:${Math.min(e.clientY, innerHeight - 42 * list.length)}px` }, list.map(q => el('button', { disabled: !!q[3], onclick: () => { shut(); q[1](); } }, q[0])))); }
const bodyMenu = e => popup(e, [['Work in this body', () => workIn('main')]]);
function treeMenu(e, f) {
  const i = doc.features.indexOf(f); popup(e, [
    f.type === 'body' && !f.body && ['Work in this body', () => workIn(f.id)], ['Edit', () => edit(f)], ['Rename…', () => rename(f)], [f.suppressed ? 'Activate' : 'Deactivate', () => { f.suppressed = !f.suppressed; if (!f.suppressed) delete f.suppressed; remember(); rebuild(); }], ['Define in work object', () => { upto = i + 1 === doc.features.length ? null : i + 1; rebuild(); }],
    ['Move up', () => move(i, -1), , !canMove(i, -1)], ['Move down', () => move(i, 1), , !canMove(i, 1)], ['Delete', () => remove([f.id])],
  ].filter(Boolean));
}
const chosenBody = () => selected.map(s => s.k === 'body' ? s.id : feature(s.id)?.type === 'body' ? feature(s.id).body || s.id : null).find(Boolean);
const needs = f => JSON.stringify({ ...f, id: 0 });
function canMove(i, d) { const a = doc.features[i], b = doc.features[i + d]; if (!b) return false; const [first, then] = d < 0 ? [b, a] : [a, b]; return !needs(then).includes(`"${first.id}"`); }
function move(i, d) { const [f] = doc.features.splice(i, 1); doc.features.splice(i + d, 0, f); remember(); rebuild(); }
function rename(f) { const i = el('input', { value: f.name, 'aria-label': 'Name' }); dialog('Rename', el('form', { onsubmit: e => { e.preventDefault(); const n = i.value.trim(); if (n && !doc.features.some(g => g !== f && g.name === n)) { f.name = n; remember(); tree(); rebuild(); $('box').close(); } } }, i, el('div', { class: 'buttons' }, closeButton('Cancel'), el('button', { class: 'primary' }, 'OK')))); i.select(); }
function remove(ids) {
  const gone = new Set(ids), home = bodiesOf(doc.features);
  // A body goes with everything in it.
  for (const f of doc.features) if (gone.has(home.get(f.id))) gone.add(f.id);
  for (const f of doc.features) if (gone.has(f.id) && f.type !== 'sketch') for (const s of [f.sketch, f.path, ...(f.sketches || [])]) if (s && !doc.features.some(g => !gone.has(g.id) && [g.sketch, g.path, ...(g.sketches || [])].includes(s))) gone.add(s);
  for (let again = true; again;) { again = false; for (const f of doc.features) if (!gone.has(f.id)) { const t = needs(f); if ([f.sketch, f.path, f.body, f.into, f.support, f.ref, f.mode === 'middle' && f.ref2, f.plane, f.neutral, f.dir1, f.dir2, f.axis, ...(f.sketches || [])].some(r => typeof r === 'string' && gone.has(r))) { gone.add(f.id); again = true; } void t; } }
  doc.features = doc.features.filter(f => !gone.has(f.id)); doc.features.forEach(f => { if (f.features) f.features = f.features.filter(i => !gone.has(i)); });
  selected = []; upto = null; closePanel(); remember(); rebuild();
  if (gone.size > ids.length) hint(`${gone.size} elements were deleted together, because they belong to each other. Ctrl+Z brings them back.`);
}
function removeSelected() { const ids = selected.filter(s => s.k === 'feature').map(s => s.id); if (ids.length) remove(ids); }

// ------------------------------------------------------------ selecting
function select(ref, more) {
  if (editing?.field) { give(ref); return; }
  const same = s => s.k === ref?.k && (ref.id ? s.id === ref.id : s.i === ref.i), had = ref && selected.some(same);
  selected = !ref ? [] : more ? (had ? selected.filter(s => !same(s)) : [...selected, ref]) : [ref];
  marks(); scenery(); tree(); describe();
}
function describe() {
  const s = selected[selected.length - 1]; if (!s) { hint(doc.features.length ? '' : 'Choose Sketch and then a plane to begin.'); return; }
  const i = s.info; $('status').textContent = s.k === 'vertex' ? `Corner at ${s.at.map(x => fmt(x)).join(', ')}` : s.k === 'edge' ? (i.kind === 'line' ? `Edge, length ${fmt(i.length)} mm` : i.kind === 'circle' ? `Circular edge, radius ${fmt(i.r)} mm, length ${fmt(i.length)} mm` : `Edge, length ${fmt(i.length)} mm`) : s.k === 'face' ? (i.kind === 'cylinder' ? `Cylindrical face, radius ${fmt(i.r)} mm, area ${fmt(i.area)} mm²` : `${i.kind === 'plane' ? 'Flat' : 'Curved'} face, area ${fmt(i.area)} mm²`) : feature(s.id)?.name || (s.k === 'body' ? 'PartBody' : `${s.id} plane`);
}
function marks() {
  const list = selected.filter(s => s.k === 'face' || s.k === 'edge' || s.k === 'vertex').map(ref => ({ ref, color: '--pick' }));
  for (const s of selected) if ((s.k === 'feature' || s.k === 'body') && built.mesh) built.mesh.faces.forEach((f, i) => { if (f.name.startsWith(s.id + ':') || f.b === s.id) list.push({ ref: { k: 'face', i, f: f.name }, color: '--pick' }); });
  if (editing) for (const d of FEATURES[editing.draft.type]?.fields || []) { const v = editing.draft[d.key]; for (const ref of [].concat(v || [])) if (ref?.k) list.push({ ref, color: '--pick' }); if (v?.ref?.k) list.push({ ref: v.ref, color: '--pick' }); }
  if (app.over) list.push({ ref: app.over, color: '--hover' });
  view.mark(list);
}
const wantsPlane = () => editing?.field?.kind === 'plane' || editing?.field?.kind === 'axis' || editing?.kind === 'support' || editing?.field?.kind === 'limit';
const here = e => { const b = $('view').getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
let press = null;
$('view').addEventListener('pointerdown', e => { if (e.button === 0 && !active) press = here(e); });
$('view').addEventListener('pointerup', e => {
  if (e.button !== 0 || active || !press || view.dragged || e.target.closest('button,form')) return;
  const p = here(e), ok = Math.hypot(p[0] - press[0], p[1] - press[1]) < 6; press = null; if (!ok) return;
  select(view.pick(p, editing?.field?.want || { face: true, edge: true, plane: true, vertex: !editing }), e.ctrlKey || e.metaKey || e.shiftKey);
});
$('view').addEventListener('pointermove', e => { if (active || e.buttons || e.pointerType === 'touch') return; const o = view.pick(here(e), editing?.field?.want || { face: true, edge: true, plane: true, vertex: !editing }), key = o && `${o.k}${o.i}${o.id}`; if (key !== app.overKey) { app.overKey = key; app.over = o && o.k !== 'plane' ? o : null; marks(); } });
$('view').addEventListener('dblclick', () => { const s = selected[0]; if (active || editing || !s?.f || s.k !== 'face') return; const f = feature(s.f.replace(/^.*@/, '').split(/[:.]/)[0]) || feature(s.f.split(':')[0]); if (f) edit(f); });

// ------------------------------------------------------------ features and their dialog
function start(type) {
  if (active) leaveSketch();
  if (type === 'sketch') return startSketch();
  const d = FEATURES[type], f = { id: uid('f'), type, name: nameFor(type), ...d.make() }, faces = selected.filter(s => s.k === 'face').map(plain), edges = selected.filter(s => s.k === 'edge').map(plain), corners = selected.filter(s => s.k === 'vertex').map(plain), picked = selected.filter(s => s.k === 'feature').map(s => feature(s.id)).filter(Boolean);
  const used = usedSketches(), sks = doc.features.filter(g => g.type === 'sketch'), chosen = picked.filter(g => g.type === 'sketch'), free = [...sks].reverse().find(g => !used.has(g.id)), own = picked.filter(g => g.type !== 'sketch' && g.type !== 'plane').map(g => g.id);
  for (const q of d.fields) {
    if (q.kind === 'sketch') f[q.key] = (q.key === 'path' ? chosen[1] || sks.filter(g => !used.has(g.id) && g.id !== f.sketch).pop() : chosen[0] || (q.key === 'sketch' && free && type.match(/rib|slot/) ? sks.filter(g => !used.has(g.id))[0] : free))?.id || '';
    if (q.kind === 'sketches') f[q.key] = (chosen.length > 1 ? chosen : sks.filter(g => !used.has(g.id))).map(g => g.id);
    // What was selected before goes to the fields in their order, as many as each one holds.
    if (q.kind === 'refs') { const most = q.one ? 1 : q.most; f[q.key] = q.want.vertex ? corners.splice(0, most) : most ? faces.splice(0, most) : [...(q.want.edge ? edges : []), ...(q.want.face ? faces : [])]; }
    if (q.kind === 'features' && own.length) f[q.key] = own;
    if (q.kind === 'plane') { const p = selected.find(s => s.k === 'plane') || selected.find(s => s.k === 'face' && s.kind === 'plane'); if (p) f[q.key] = p.k === 'plane' ? p.id : plain(p); }
  }
  if (d.fields[0]?.kind === 'sketch' && !f.sketch) { say(`${d.label} needs a sketch. Choose Sketch, pick a plane or a flat face, and draw the outline.`); return; }
  // A pocket or hole drawn on an origin plane cuts to the side where the solid is.
  if (['pocket', 'hole'].includes(type) && f.sketch && built.cog && built.frames[f.sketch]) { const fr = built.frames[f.sketch], c = built.cog; if ((c[0] - fr.o[0]) * fr.n[0] + (c[1] - fr.o[1]) * fr.n[1] + (c[2] - fr.o[2]) * fr.n[2] > 1e-6) f.reverse = true; }
  selected = []; open(f, true);
}
const plain = ({ k, f, at, kind }) => ({ k, f, at, ...(kind ? { kind } : {}) });
function edit(f) { if (!f) return; if (f.type === 'sketch') return enterSketch(f); if (active) leaveSketch(); open(f, false); }
function open(f, isNew) {
  closePanel();
  const before = JSON.stringify(doc); if (isNew) { const at = upto ?? doc.features.length; doc.features.splice(at, 0, f); if (upto !== null) upto++; }
  const at = doc.features.indexOf(f); editing = { draft: f, isNew, before, field: null, upto }; void at;
  const fs = FEATURES[f.type].fields, first = fs.find(q => q.kind === 'refs'); if (first && !(f[first.key] || []).length) editing.field = first;
  panel(); bar(); rebuild();
}
function closePanel(cancel) {
  if (!editing) { $('panel').hidden = true; return; }
  const e = editing; editing = null; $('panel').hidden = true; app.over = null;
  if (cancel && e.before) { doc = JSON.parse(e.before); upto = e.isNew && e.upto !== null ? e.upto - 1 : e.upto; }
  bar(); hint('');
}
const change = () => { clearTimeout(app.later); app.later = setTimeout(() => rebuild(), 130); };
function panel() {
  const { draft: f } = editing, d = FEATURES[f.type];
  $('panel').hidden = false;
  $('panel').replaceChildren(el('form', { id: 'def', onsubmit: e => { e.preventDefault(); accept(); } }, el('h2', {}, `${d.label} definition`), el('label', { class: 'row' }, el('span', {}, 'Name'), el('input', { value: f.name, onchange: e => { const n = e.target.value.trim(); if (n && !doc.features.some(g => g !== f && g.name === n)) f.name = n; else e.target.value = f.name; tree(); } })),
    d.fields.filter(q => (!q.when || q.when(f)) && (!q.unless || !q.unless(f))).map(q => field(q, f)), d.text && el('p', { class: 'note' }, typeof d.text === 'function' ? d.text(f) : d.text), el('p', { class: 'error', id: 'deferr' }), el('div', { class: 'buttons' }, el('button', { type: 'button', onclick: () => { closePanel(true); rebuild(); } }, 'Cancel'), el('button', { class: 'primary' }, 'OK'))));
  panelErrors(); hint(editing.field?.kind === 'refs' ? `Click the ${editing.field.label.toLowerCase()} in the view. Click again to take one away.` : '');
}
function accept() { clearTimeout(app.later); closePanel(); remember(); selected = []; rebuild(); }
function panelErrors() { const p = $('deferr'); if (p && editing) p.textContent = built.errors[editing.draft.id] || ''; }
function numberInput(get, set, unit, label) {
  const i = el('input', { value: String(get() ?? ''), 'aria-label': label, autocomplete: 'off', inputmode: 'text', oninput: () => { const t = i.value.trim(); let ok = true; try { app.value(t); } catch { ok = false; } i.classList.toggle('wrong', !ok); i.title = ok && !/^[-+\d.,]+$/.test(t) ? `= ${fmt(app.value(t))}` : ''; if (ok) { set(/^[-+]?[\d.,]+$/.test(t) ? parseFloat(t.replace(',', '.')) : t); change(); } } });
  return el('span', { class: 'unit' }, i, el('em', {}, unit || ''));
}
function field(q, f) {
  const row = (...k) => el('div', { class: 'row' }, el('span', {}, q.label), el('div', { class: 'two' }, k)), set = v => { f[q.key] = v; change(); }, redo = v => { f[q.key] = v; panel(); change(); };
  const choose = (value, options, then) => el('select', { 'aria-label': q.label, onchange: e => then(e.target.value) }, options.map(([v, t]) => el('option', { value: v, selected: v === value }, t)));
  const picker = (text, on = editing.field?.key === q.key) => el('button', { type: 'button', class: `pick ${on ? 'on' : ''}`, 'data-pick': q.key, onclick: () => { editing.field = on ? null : q; panel(); scenery(); marks(); } }, text);
  const before = doc.features.slice(0, doc.features.indexOf(f)), datum = [['XY', 'xy plane'], ['YZ', 'yz plane'], ['ZX', 'zx plane'], ...before.filter(g => g.type === 'plane').map(g => [g.id, g.name])];
  switch (q.kind) {
    case 'num': return row(numberInput(() => f[q.key] ?? q.start, v => { f[q.key] = v; }, q.unit, q.label));
    case 'bool': return el('div', { class: 'row checks' }, el('span'), el('label', {}, el('input', { type: 'checkbox', checked: !!f[q.key], onchange: e => redo(e.target.checked) }), q.label));
    case 'choice': return row(choose(f[q.key] || q.options[0][0], q.options, v => { if (f.type === 'plane' && v === 'fixed' && !f.at && built.planes[f.id]) { const p = built.planes[f.id]; f.at = [...p.o]; f.normal = [...p.n]; } redo(v); }));
    case 'sketch': return row(choose(f[q.key], [['', q.key === 'path' && f.along ? 'The curve in space it came with' : 'Choose a sketch'], ...before.filter(g => g.type === 'sketch').map(g => [g.id, g.name])], set), f[q.key] && el('button', { type: 'button', class: 'plain', onclick: () => { const s = feature(f[q.key]); accept(); enterSketch(s); } }, 'Edit sketch'));
    case 'sketchaxis': return row(choose(f[q.key] || '', [['', 'Axis of the sketch'], ['H', 'Horizontal axis'], ['V', 'Vertical axis']], set));
    case 'sketches': return row(el('div', { class: 'checks' }, before.filter(g => g.type === 'sketch').map(g => el('label', {}, el('input', { type: 'checkbox', checked: f[q.key].includes(g.id), onchange: e => set(e.target.checked ? [...f[q.key], g.id] : f[q.key].filter(i => i !== g.id)) }), g.name))));
    case 'features': return row(el('div', { class: 'checks' }, before.filter(g => ['pad', 'pocket', 'shaft', 'groove', 'hole', 'rib', 'slot', 'loft', 'removedloft', 'combine', 'stiffener', 'rectpattern', 'circpattern', 'userpattern', 'solid'].includes(g.type)).map(g => el('label', {}, el('input', { type: 'checkbox', checked: (f[q.key] || []).includes(g.id), onchange: e => redo(e.target.checked ? [...(f[q.key] || []), g.id] : f[q.key].filter(i => i !== g.id)) }), g.name))), el('span', { class: 'note' }, (f[q.key] || []).length ? '' : `Nothing chosen: ${q.all.toLowerCase()}`));
    case 'plane': return row(choose(typeof f[q.key] === 'string' ? f[q.key] : 'face', [...datum, ...(typeof f[q.key] === 'object' ? [['face', 'Selected face']] : [])], v => v !== 'face' && redo(v)), picker(editing.field?.key === q.key ? 'Click a plane or flat face' : 'Pick in the view'));
    case 'axis': return row(choose(typeof f[q.key] === 'string' ? f[q.key] : 'ref', [...(q.none ? [['', 'None']] : []), ['X', 'X axis'], ['Y', 'Y axis'], ['Z', 'Z axis'], ...(typeof f[q.key] === 'object' ? [['ref', f[q.key].k === 'edge' ? 'Selected edge' : 'Selected face']] : [])], v => v !== 'ref' && redo(v)), picker(editing.field?.key === q.key ? 'Click an edge or a round face' : 'Pick in the view'));
    case 'refs': return row(picker(`${(f[q.key] || []).length || 'No'} selected`), (f[q.key] || []).length ? el('div', { class: 'chips' }, f[q.key].map((r, i) => el('button', { type: 'button', title: 'Take away', onclick: () => redo(f[q.key].filter((_, j) => j !== i)) }, `${{ edge: 'Edge', vertex: 'Corner' }[r.k] || 'Face'} ${i + 1} ×`))) : null);
    case 'limit': {
      const l = f[q.key] || (f[q.key] = { mode: 'dim', value: 0 }), modes = [['dim', 'Dimension'], ['last', 'Up to last'], ['next', 'Up to next'], ['plane', 'Up to plane']].filter(m => !q.modes || q.modes.includes(m[0]));
      return row(choose(l.mode || 'dim', modes, v => redo({ ...l, mode: v, ...(v === 'plane' && !l.ref ? { ref: 'XY', value: 0 } : {}) })), l.mode === 'plane' && choose(typeof l.ref === 'string' ? l.ref : 'face', [...datum, ...(typeof l.ref === 'object' ? [['face', 'Selected face']] : [])], v => v !== 'face' && redo({ ...l, ref: v })), l.mode === 'plane' && picker(editing.field?.key === q.key ? 'Click a flat face' : 'Pick in the view'), !['last', 'next'].includes(l.mode) && numberInput(() => l.value, v => { l.value = v; }, 'mm', `${q.label}, ${l.mode === 'plane' ? 'offset' : 'length'}`));
    }
    case 'body': { const open = before.filter(g => g.type === 'body' && !g.body && !before.some(h => h.type.startsWith('bool') && h.body === g.id && !h.suppressed)); if (!f[q.key] && open.length) { f[q.key] = open[open.length - 1].id; change(); } return row(choose(f[q.key], [['', 'Choose a body'], ...open.map(g => [g.id, g.name])], set)); }
    case 'pitch': { const t = f.faces?.[0] && built.mesh?.faces.find(g => g.name === f.faces[0].f), d = t?.r ? 2 * t.r : 0, fit = Object.entries(THREADS).filter(([k, v]) => d && Math.min(Math.abs(Number(k.slice(1)) - d), Math.abs(v[1] - d)) < 0.02); return row(numberInput(() => f.pitch, v => { f.pitch = v; }, 'mm', q.label), d && el('span', { class: 'note' }, `Diameter ${fmt(d)}${fit.length ? `, fits ${fit[0][0]} × ${fit[0][1][0]}` : ''}`)); }
    case 'thread': {
      const t = f.thread?.designation || ''; return row(choose(t, [['', 'No thread'], ...Object.keys(THREADS).map(k => [k, `${k} × ${THREADS[k][0]}`])], v => { if (v) { f.thread = { designation: v, pitch: THREADS[v][0], depth: f.thread?.depth ?? (['last', 'next'].includes(f.limit.mode) ? 10 : f.limit.value) }; f.diameter = THREADS[v][1]; } else delete f.thread; panel(); change(); }), t && numberInput(() => f.thread.depth, v => { f.thread.depth = v; }, 'mm', 'Thread depth'));
    }
  }
}
// A click in the view answers the field that waits for one.
function give(ref) {
  const { field: q, draft: f } = editing; if (!ref || ref.k === 'body') return;
  if (q.kind === 'support') { q.then(ref); return; }
  if (q.kind === 'refs') { if (!(q.want[ref.k])) return; const r = plain(ref), same = s => s.k === r.k && JSON.stringify(s.f) === JSON.stringify(r.f) && (r.k === 'face' || !s.at || Math.hypot(...s.at.map((x, i) => x - r.at[i])) < 0.01), old = f[q.key] || []; f[q.key] = old.some(same) ? old.filter(s => !same(s)) : q.one ? [r] : q.most && old.length >= q.most ? [...old.slice(1), r] : [...old, r]; if (q.most && f[q.key].length === q.most) editing.field = FEATURES[f.type].fields.find(g => g.kind === 'refs' && g !== q && (!g.when || g.when(f)) && !(f[g.key] || []).length) || q; if (f.type === 'thread' && ref.info?.r && f[q.key].length) { const fit = Object.entries(THREADS).find(([k, v]) => Math.min(Math.abs(Number(k.slice(1)) - 2 * ref.info.r), Math.abs(v[1] - 2 * ref.info.r)) < 0.02); if (fit) f.pitch = fit[1][0]; } }
  else if (q.kind === 'plane' || q.kind === 'limit') { if (ref.k === 'edge' || (ref.k === 'face' && ref.kind !== 'plane')) { say('This has to be flat.'); return; } const v = ref.k === 'plane' ? ref.id : plain(ref); if (q.kind === 'limit') f[q.key] = { ...f[q.key], ref: v }; else f[q.key] = v; editing.field = null; }
  else if (q.kind === 'axis') { f[q.key] = ref.k === 'plane' ? { YZ: 'X', ZX: 'Y', XY: 'Z' }[ref.id] || f[q.key] : plain(ref); editing.field = null; }
  panel(); change(); marks();
}

// ------------------------------------------------------------ sketches
function startSketch() {
  const p = selected.find(s => s.k === 'plane' || (s.k === 'feature' && feature(s.id)?.type === 'plane')) || selected.find(s => s.k === 'face' && s.kind === 'plane');
  const go = ref => { const support = ref.k === 'face' ? plain(ref) : ref.id, f = { id: uid('s'), type: 'sketch', name: nameFor('sketch'), support, entities: [], constraints: [] }; if (ref.k === 'edge' || (ref.k === 'face' && ref.kind !== 'plane')) { say('A sketch needs a plane or a flat face.'); return; } const at = upto ?? doc.features.length; doc.features.splice(at, 0, f); if (upto !== null) upto++; editing = null; enterSketch(f); };
  if (p) return go(p);
  closePanel(); selected = []; editing = { draft: { type: 'none' }, kind: 'support', field: { kind: 'support', want: { face: true, plane: true }, then: go } };
  $('panel').hidden = false; $('panel').replaceChildren(el('h2', {}, 'Where to sketch'), el('p', { class: 'note' }, 'Click a plane or a flat face in the view, or choose one here.'), el('div', { class: 'kinds' }, ['XY', 'YZ', 'ZX'].map(q => el('button', { 'data-plane': q, onclick: () => go({ k: 'plane', id: q }) }, `${q.toLowerCase()} plane`)), doc.features.filter(f => f.type === 'plane').map(f => el('button', { onclick: () => go({ k: 'plane', id: f.id }) }, f.name))), el('div', { class: 'buttons' }, el('button', { onclick: () => { closePanel(); scenery(); } }, 'Cancel')));
  scenery(); hint('Click a plane or a flat face.');
}
async function enterSketch(f) {
  closePanel(); if (active) leaveSketch(false);
  selected = []; marks(); const n = doc.features.indexOf(f); app.back = upto;
  await rebuild(n + 1); if (!built.frames[f.id]) { say(built.errors[f.id] || 'The plane of this sketch is gone.'); rebuild(app.back); return; }
  active = f; f.constraints ||= []; app.size = [view.size, view.target]; sk.open(f, built.frames[f.id]); if (!built.mesh && !f.entities.length) { view.size = 160; view.target = [...built.frames[f.id].o]; } bar(); tree(); scenery(); sketchPanel(); hint(TOOLS[sk.tool].hint);
}
function leaveSketch(keep = true) {
  const f = active; active = null; sk.close(); $('panel').hidden = true; app.status(null); document.querySelector('.inline')?.remove();
  if (keep && !f.entities.length) doc.features = doc.features.filter(g => g !== f);
  remember(); bar(); hint(''); view.preset('iso'); upto = app.back ?? null; selected = keep && f.entities.length && !usedSketches().has(f.id) ? [{ k: 'feature', id: f.id }] : [];
  rebuild(upto); if (selected.length) hint('The sketch is selected. Choose Pad, Pocket, Shaft or Hole.');
}
function sketchPanel() {
  if (!active) return;
  const st = sk.state || {}, c = sk.closed(), offers = sk.offers(), one = sk.picked.length === 1 && sk.ents.find(e => e.id === sk.picked[0]);
  const line = st.ok === false ? el('p', { class: 'error' }, `Not solved: ${st.why}`) : st.free === 0 && active.entities.length ? el('p', { class: 'good' }, 'Fully constrained') : el('p', { class: 'note' }, active.entities.length ? `${st.free} degrees of freedom left` : 'Draw an outline, then set its dimensions.');
  const label = r => r === 'O' ? 'origin' : r === 'H' ? 'H axis' : r === 'V' ? 'V axis' : ({ point: 'point', line: 'line', circle: 'circle', arc: 'arc', spline: 'spline', ellipse: 'ellipse' })[sk.ents.find(e => e.id === r)?.type] || '?';
  $('panel').hidden = false; $('panel').replaceChildren(...[el('h2', {}, active.name), line,
    c.branch ? el('p', { class: 'note' }, 'More than two curves meet at one point.') : c.open ? el('p', { class: 'note' }, `${c.open === 1 ? 'One outline is' : `${c.open} outlines are`} still open.`) : c.loops ? el('p', { class: 'note' }, `${c.loops} closed outline${c.loops > 1 ? 's' : ''}`) : null,
    sk.picked.length ? el('div', {}, el('h3', {}, 'Constraints for the selection'), offers.length ? el('div', { class: 'kinds' }, offers.map(t => el('button', { 'data-constraint': t, onclick: () => { const k = sk.constrain(t); if (k && wordOf(k).dim) app.askValue(k, sk.dimPlace(k)); } }, wordOf({ type: t }).label))) : el('p', { class: 'note' }, 'Nothing fits this selection.'),
      el('div', { class: 'kinds', style: 'margin-top:8px' }, one && one.type !== 'point' && el('button', { onclick: () => sk.toggle('construction') }, one.construction ? 'Make standard' : 'Make construction'), one?.type === 'point' && el('button', { onclick: () => sk.toggle('hole') }, one.hole ? 'No hole here' : 'Hole position'), el('button', { onclick: () => sk.remove(sk.picked) }, 'Delete'))) : null,
    active.constraints.length ? el('div', {}, el('h3', {}, 'All constraints'), el('ul', { class: 'cons' }, active.constraints.map(k => el('li', { class: `${sk.picked.includes(k.id) ? 'on' : ''} ${st.bad?.[k.id] ? 'bad' : ''} ${st.redundant?.has(k.id) ? 'twice' : ''}` }, el('button', { title: k.refs.map(label).join(', '), onclick: () => { sk.picked = [k.id]; sk.paint(); sketchPanel(); if (wordOf(k).dim) app.askValue(k, sk.dimPlace(k)); } }, wordOf(k).label + (wordOf(k).dim ? ` ${k.value}` : '')), el('button', { 'aria-label': 'Delete constraint', onclick: () => sk.remove([k.id]) }, '×'))))) : null,
    el('div', { class: 'row checks' }, el('label', { style: 'grid-column:1/-1' }, el('input', { type: 'checkbox', checked: sk.grid, onchange: e => { sk.grid = e.target.checked; sk.paint(); } }), 'Snap to grid')), el('div', { class: 'buttons' }, el('button', { class: 'primary', onclick: () => leaveSketch() }, 'Exit sketch'))].filter(Boolean));
}

// ------------------------------------------------------------ dialogs
// Every key of a feature that takes a value, from the table the dialogs are made of.
const NUMBERS = Object.values(FEATURES).flatMap(d => d.fields).filter(q => ['num', 'pitch'].includes(q.kind)).map(q => q.key);
function parameters() {
  const body = el('tbody'), { scope, errors } = scopeOf(doc.parameters);
  const draw = () => { const { scope, errors } = scopeOf(doc.parameters); body.replaceChildren(...doc.parameters.map((p, i) => el('tr', {}, el('td', {}, el('input', { value: p.name, 'aria-label': 'Name', onchange: e => { const n = e.target.value.trim(); if (/^[A-Za-zÄÖÜäöüß_][\wÄÖÜäöüß]*$/.test(n) && !doc.parameters.some(q => q !== p && q.name === n)) { swap(p.name, n); p.name = n; } draw(); } })), el('td', {}, el('input', { value: String(p.value), 'aria-label': 'Value or formula', onchange: e => { const t = e.target.value.trim(); p.value = /^[-+]?[\d.,]+$/.test(t) ? parseFloat(t.replace(',', '.')) : t; draw(); } })), el('td', { class: 'n' }, errors[p.name] ? el('span', { class: 'error' }, errors[p.name]) : fmt(scope[p.name])), el('td', {}, el('button', { class: 'plain', 'aria-label': `Delete ${p.name}`, onclick: () => { doc.parameters.splice(i, 1); draw(); } }, '×'))))); };
  void scope; void errors;
  const swap = (a, b) => { const re = new RegExp(`(?<![\\w])${a}(?![\\w])`, 'g'), walk = o => { for (const k in o) if (typeof o[k] === 'object' && o[k]) walk(o[k]); else if (['value', 'radius', 'diameter', 'depth', 'length', 'length2', 'angle', 'angle1', 'angle2', 'count', 'count1', 'count2', 'step1', 'step2', 'offset', 'thickness', 'outside', 'headDiameter', 'headDepth', 'headAngle', 'bottomAngle', ...NUMBERS].includes(k) && typeof o[k] === 'string') o[k] = o[k].replace(re, b); }; walk(doc.features); walk(doc.parameters); };
  draw();
  const d = dialog('Parameters', el('p', { class: 'note' }, 'Use these names in any value, for example Width/2 + 3. Functions such as sin, sqrt and max work too.'), el('table', {}, el('thead', {}, el('tr', {}, ['Name', 'Value or formula', 'Result', ''].map(t => el('th', {}, t)))), body),
    el('div', { class: 'buttons' }, el('button', { onclick: () => { let n = 1; while (doc.parameters.some(p => p.name === `Length${n}`)) n++; doc.parameters.push({ name: `Length${n}`, value: 10 }); draw(); } }, 'Add parameter'), el('button', { class: 'primary', onclick: () => d.close() }, 'Done')));
  d.addEventListener('close', () => { resolveSketches(); remember(); rebuild(); }, { once: true });
}
// Sketch dimensions may depend on parameters.
function resolveSketches() { const keep = sk.feature; for (const f of doc.features) if (f.type === 'sketch' && f.constraints?.some(c => typeof c.value === 'string')) { sk.feature = f; sk.solve(); } sk.feature = keep; if (active) { sk.feature = active; sk.solve(); sk.paint(); sketchPanel(); } }
function mass() {
  const p = built.props; if (!p) return say('There is no solid yet.'); const rho = MATERIALS[doc.material] || 1000, m = p.volume * 1e-9 * rho, g = m * 1000, row = (a, b) => el('tr', {}, el('th', {}, a), el('td', { class: 'n' }, b));
  dialog('Material and mass', built.bodies.length > 1 && el('p', { class: 'note' }, `${built.bodies.length} bodies, measured together. Where they overlap, the material counts twice.`), el('label', { class: 'row' }, el('span', {}, 'Material'), el('select', { onchange: e => { doc.material = e.target.value; remember(); facts(); mass(); } }, Object.entries(MATERIALS).map(([n, r]) => el('option', { selected: n === doc.material, value: n }, `${n}, ${r} kg/m³`)))), el('table', {}, row('Volume', `${fmt(p.volume)} mm³`), row('Surface area', `${fmt(p.area)} mm²`), row('Mass', `${fmt(g)} g`), row('Center of gravity', p.cog.map(x => fmt(x)).join(', ') + ' mm'), row('Moments of inertia there', p.inertia.map(x => fmt(x * 1e-9 * rho, 2)).join(', ') + ' kg·mm²'), row('Size', p.box[1].map((x, i) => fmt(x - p.box[0][i])).join(' × ') + ' mm')), el('div', { class: 'buttons' }, closeButton()));
}
function measure() {
  const s = selected.filter(q => q.info), row = (a, b) => el('tr', {}, el('th', {}, a), el('td', { class: 'n' }, b)); if (!s.length) { say('Select a corner, an edge or a face, or two of them with Ctrl, then choose Measure.'); return; }
  const t = s.flatMap((q, n) => { const i = q.info, w = s.length > 1 ? ` ${n + 1}` : ''; return [q.k === 'vertex' ? null : q.k === 'edge' ? row(`Length${w}`, `${fmt(i.length)} mm`) : row(`Area${w}`, `${fmt(i.area)} mm²`), i.r && row(`Radius${w}`, `${fmt(i.r)} mm`), row(`${{ edge: 'Middle', vertex: 'Corner' }[q.k] || 'Center'}${w}`, i.at.map(x => fmt(x)).join(', '))]; });
  if (s.length === 2) { const [a, b] = s.map(q => q.info), c = q => q.c || q.o || q.at, d = c(b).map((x, i) => x - c(a)[i]), dir = q => q.n || q.d, u = dir(a), v = dir(b); t.push(row(s.every(q => q.k === 'vertex') ? 'Distance' : 'Between centers', `${fmt(Math.hypot(...d))} mm`), row('Along X, Y, Z', d.map(x => fmt(x)).join(', '))); if (u && v) { const k = Math.abs(u[0] * v[0] + u[1] * v[1] + u[2] * v[2]); t.push(row('Angle', `${fmt(Math.acos(Math.min(1, k)) * 180 / Math.PI)}°`)); if (k > 1 - 1e-9 && a.n) t.push(row('Distance along the normal', `${fmt(Math.abs(d[0] * u[0] + d[1] * u[1] + d[2] * u[2]))} mm`)); } }
  dialog('Measure', el('table', {}, t), el('div', { class: 'buttons' }, closeButton()));
}
function section() {
  const b = view.bounds; if (!b) return say('There is no solid yet.'); closePanel(); let ax = 1, flip = false; const mid = i => (b[0][i] + b[1][i]) / 2, r = el('input', { type: 'range', step: 'any', 'aria-label': 'Position', oninput: () => show() }), show = () => view.section({ n: [0, 1, 2].map(i => +(i === ax)), at: +r.value, flip }), set = i => { ax = i; r.min = b[0][i]; r.max = b[1][i]; r.value = mid(i); show(); };
  $('panel').hidden = false; $('panel').replaceChildren(el('h2', {}, 'Section'), el('div', { class: 'kinds' }, ['X', 'Y', 'Z'].map((n, i) => el('button', { onclick: () => set(i) }, `Across ${n}`)), el('button', { onclick: () => { flip = !flip; show(); } }, 'Other side')), el('div', { style: 'margin:14px 0' }, r), el('div', { class: 'buttons' }, el('button', { onclick: () => { view.section(null); $('panel').hidden = true; } }, 'End section'))); set(1);
}
function help() {
  const row = (a, b) => el('tr', {}, el('th', {}, a), el('td', {}, b));
  dialog('Keys and mouse', el('table', {}, row('Turn', 'Drag with the right button, or hold the middle and then the left or right button as in CATIA'), row('Move', 'Drag with the middle button'), row('Zoom', 'Wheel'), row('Touch', 'One finger turns, two fingers move and zoom'), row('Select more', 'Ctrl and click'), row('Edit a feature', 'Double click it in the tree or on the solid. Right click it for more.'), row('In a sketch', 'P profile, L line, R rectangle, C circle, D dimension, T trim, Esc ends a tool, Del deletes'), row('Undo and redo', 'Ctrl+Z and Ctrl+Y'), row('Fit all', 'F')), el('div', { class: 'buttons' }, closeButton()));
}
function about() {
  dialog('What a CATPart holds', el('p', {}, 'catre writes the file format of CATIA V5R21 itself, in your browser. There is no CATIA behind it and your design is not sent anywhere.'),
    el('p', {}, 'The writer knows pads, pockets and holes with outlines of lines, arcs, splines and ellipses on any plane, ribs and slots along a sketch, holes with threads, heads and pointed bottoms, shafts and grooves, fillets and chamfers on the edges of pads and pockets, shells, mirrors, rows along X or Y, circular patterns and threads on round pads and pockets. For everything else there is the CATIA macro: CATIA runs it and builds each feature itself.'),
    el('p', {}, 'A plate with a centered pocket and holes is stored complete, with solid and display. Parts of these families were opened, edited and saved by CATIA V5R21 on one installation.'),
    el('p', {}, 'Every other design is stored as its feature tree. CATIA has to build it with Update. That way of writing has been checked offline and has not been opened in CATIA yet. Please do not use it for production.'),
    el('p', {}, el('a', { href: '../create-catpart-without-catia.html', target: '_blank' }, 'What goes into the file and what is open'), ' · ', el('a', { href: 'https://github.com/MLYengineering/catre/blob/main/docs/CAD.md', target: '_blank', rel: 'noopener' }, 'All limits')), el('p', { class: 'note' }, 'Independent project, not affiliated with Dassault Systèmes. Modeller: Open CASCADE (LGPL-2.1).'), el('div', { class: 'buttons' }, closeButton()));
}
function welcome() {
  // The text of the page itself moves into the dialog, so that there is one of it.
  const box = dialog('catre CAD', el('div', { class: 'cards' }, el('button', { 'data-new': true, onclick: () => { $('box').close(); fresh(true); } }, 'New part', el('small', {}, 'Start with a sketch')), el('button', { onclick: () => { $('box').close(); $('file').click(); } }, 'Open a file', el('small', {}, 'Design, CATPart, FreeCAD, SolidCraft or STEP')), Object.keys(EXAMPLES).map(n => el('button', { onclick: () => { $('box').close(); openDocument({ ...blank(), name: n, ...structuredClone(EXAMPLES[n]) }); } }, n, el('small', {}, 'Example')))), el('div', { class: 'buttons' }, closeButton()));
  box.querySelector('h2').replaceWith(intro);
}

// ------------------------------------------------------------ files
const safe = () => doc.name.replace(/[^\w.-]+/g, '_') || 'Part1';
function download(name, data, type = 'application/octet-stream') { const a = el('a', { href: URL.createObjectURL(new Blob([data], { type })), download: name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }
function openDocument(d, at = null) { if (active) leaveSketch(false); closePanel(); doc = { ...blank(), ...d }; doc.features.forEach(f => { if (f.type === 'sketch') f.constraints ||= []; }); selected = []; upto = at; app.first = true; $('title').value = doc.name; view.section(null); view.preset('iso'); resolveSketches(); remember(); hint(''); return rebuild(); }
function fresh(quiet) { const go = () => { openDocument(blank()); hint('Choose Sketch and then a plane to begin.'); }; if (!doc.features.length || quiet) go(); else dialog('New part', el('p', {}, 'The open design is replaced. Undo brings it back.'), el('div', { class: 'buttons' }, closeButton('Cancel'), el('button', { class: 'primary', onclick: () => { $('box').close(); go(); } }, 'New part'))); }
function saveDesign() { if (active) remember(); download(`${safe()}.catre.json`, JSON.stringify(doc, null, 1), 'application/json'); }
async function exportStep() { try { download(`${safe()}.step`, await kernel.ask('step', { name: doc.name })); } catch (e) { say(e.message); } }
async function exportMacro() {
  if (active) leaveSketch(); closePanel();
  try {
    const text = await kernel.ask('macro');
    dialog('CATIA macro', el('p', {}, 'CATIA runs this macro and builds the whole feature tree itself: sketches with constraints, pads, shafts, holes with threads, fillets, shells, patterns and the rest. Save the part from CATIA afterwards.'),
      el('p', {}, 'In CATIA V5 choose Tools, Macro, Macros, open the file and run it. At the end it compares the volume with this program.'),
      el('p', { class: 'note' }, 'Many of its calls ran in CATIA V5R21 in an earlier macro of this project. This macro as a whole has not run there yet. Start it in an empty session.'),
      el('div', { class: 'buttons' }, closeButton(), el('button', { class: 'primary', id: 'getmacro', onclick: () => download(`${safe()}.CATScript`, Uint8Array.from(text, c => c.charCodeAt(0) & 255)) }, 'Download macro')));
  } catch (e) { say(e.message); }
}
async function exportFreecad() {
  if (active) leaveSketch(); closePanel();
  try {
    const { bytes, notes } = await kernel.ask('freecad');
    download(`${safe()}.FCStd`, bytes);
    dialog('FreeCAD file saved', el('p', {}, 'The file holds a Part Design body with sketches, constraints and features. Values that were formulas arrive as numbers. FreeCAD asks for a recompute when it opens the file.'), notes.length ? el('ul', {}, notes.map(n => el('li', {}, n))) : null, el('div', { class: 'buttons' }, closeButton()));
  } catch (e) { say(e.message); }
}
async function exportSolidcraft() {
  if (active) leaveSketch(); closePanel();
  try {
    const { bytes, notes } = await kernel.ask('solidcraft');
    download(`${safe()}.sc`, bytes);
    dialog('SolidCraft file saved', el('p', {}, 'The file holds the sketches, their constraints and the features. It was written after the published format and has not been opened in SolidCraft by this project yet.'), notes.length ? el('ul', {}, notes.map(n => el('li', {}, n))) : null, el('div', { class: 'buttons' }, closeButton()));
  } catch (e) { say(e.message); }
}
async function exportStl() {
  try {
    const { positions: p, indices: t } = await kernel.ask('mesh', { tol: 0.02 }), n = t.length / 3, d = new DataView(new ArrayBuffer(84 + 50 * n)); d.setUint32(80, n, true);
    for (let i = 0; i < n; i++) { const v = [0, 1, 2].map(k => [0, 1, 2].map(c => p[3 * t[3 * i + k] + c])), a = v[1].map((x, c) => x - v[0][c]), b = v[2].map((x, c) => x - v[0][c]), q = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], l = Math.hypot(...q) || 1; [...q.map(x => x / l), ...v.flat()].forEach((x, k) => d.setFloat32(84 + 50 * i + 4 * k, x, true)); }
    download(`${safe()}.stl`, d.buffer, 'model/stl');
  } catch (e) { say(e.message); }
}
// A drawing of the part, with a preview. What was chosen stays with the design.
async function drawing() {
  if (active) leaveSketch(false); if (!built.props) return say('There is no solid yet.');
  const how = { third: false, hidden: true, iso: true, across: '', at: null, dimensions: true, format: 'auto', scale: 'auto', by: '', tolerance: 'ISO 2768-m', own: [], hide: [], after: {}, ...structuredClone(doc.drawing || {}) }, b = view.bounds, mass = built.props.volume * 1e-9 * (MATERIALS[doc.material] || 1000), paper = el('div', { class: 'paper', role: 'img', 'aria-label': 'Preview of the drawing' }), fact = el('p', { class: 'note', 'aria-live': 'polite' }); let made = null, asked = 0;
  const lay = data => { made = sheet(data, { format: how.format, scale: how.scale === 'auto' ? 'auto' : +how.scale, dimensions: how.dimensions, own: how.own, hide: how.hide, after: how.after, title: { name: doc.name, material: doc.material, by: how.by, tolerance: how.tolerance, mass: mass >= 1 ? `${fmt(mass, 2)} kg` : `${fmt(mass * 1000, 1)} g`, date: new Date().toISOString().slice(0, 10) } }); paper.innerHTML = toSVG(made) + `<svg class="over" viewBox="0 0 ${made.w} ${made.h}"></svg>`; marked(); fact.textContent = `${made.form}, ${ratio(made.scale)}. Lengths in millimetres.${made.left ? ` ${made.left === 1 ? 'One step or hole has' : `${made.left} steps or holes have`} no dimension here, there are too many.` : ''}${made.lost ? ` ${made.lost === 1 ? 'One dimension of yours has' : `${made.lost} dimensions of yours have`} lost the place they stood on and are not drawn.` : ''}`; };
  // Dimensions by hand. Two places and where the number stands, or a circle and where its number stands. A click on a number changes it.
  let adding = null, held = null; const more = el('div', { class: 'held' }), inner = items => toSVG({ w: made.w, h: made.h, items }).split('\n').slice(2, -1).join(''), over = () => paper.querySelector('.over'), at = e => { const r = over().getBoundingClientRect(); return [(e.clientX - r.left) / r.width * made.w, made.h - (e.clientY - r.top) / r.height * made.h]; }, off = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
  const nearest = (p, points) => { let best = null; for (const [view, q] of Object.entries(made.snaps)) { for (const x of q.points) { const d = off(made.P[view](x), p); if (d < 2.5 && (!best || d < best.d)) best = { d, view, point: x }; } if (!points) for (const c of q.circles) { const d = Math.abs(off(made.P[view](c.c), p) - c.r * made.scale); if (d < 1.5 && (!best || d < best.d - 1)) best = { d: d + 1, view, circle: c }; } } return best; };
  const wanted = p => { const { view, circle, a, b } = adding; if (circle) return { view, kind: 'round', c: circle.c, r: circle.r, full: circle.full, off: made.P[view](circle.c).map((x, i) => p[i] - x) }; const [u, v] = [a, b].map(made.P[view]); return { view, kind: runs(u, v, p), a, b, off: u.map((x, i) => p[i] - x) }; };
  const ask = () => { more.replaceChildren(...(adding ? [el('p', { class: 'note' }, adding.circle || adding.b ? 'Click where the number stands.' : adding.a ? 'Click the second place.' : 'Click a corner, a centre or a circle in the drawing.'), el('button', { type: 'button', class: 'plain', onclick: () => { adding = null; ask(); marked(); } }, 'Cancel')] : held ? [el('label', { class: 'row' }, el('span', {}, 'After the number'), el('input', { 'data-key': 'after', placeholder: '±0.1 or H7', value: how.after[held] || '', onchange: e => { if (e.target.value.trim()) how.after[held] = `${/^[±(]/.test(e.target.value.trim()) ? '' : ' '}${e.target.value.trim()}`; else delete how.after[held]; draw(false); } })), el('div', { class: 'buttons' }, el('button', { type: 'button', class: 'plain', 'data-do': 'away', onclick: () => { if (how.own.some(o => o.id === held)) how.own = how.own.filter(o => o.id !== held); else how.hide = [...how.hide, held]; delete how.after[held]; held = null; ask(); draw(false); } }, 'Take it away'))]
    : [el('div', { class: 'buttons' }, how.hide.length ? el('button', { type: 'button', class: 'plain', onclick: () => { how.hide = []; draw(false); ask(); } }, `Show ${how.hide.length} hidden`) : null, el('button', { type: 'button', class: 'plain', 'data-do': 'add', onclick: () => { adding = {}; held = null; ask(); marked(); } }, 'Add dimension')), el('p', { class: 'note' }, 'Click a number to add a tolerance or to take it away.')]).filter(Boolean)); };
  function marked(p) {
    const o = over(); if (!o || !made) return; o.classList.toggle('adding', !!adding); const dot = q => `<circle cx="${q[0]}" cy="${made.h - q[1]}" r="1.4" class="snap"/>`; let out = '';
    if (adding) { if (adding.a) out += dot(made.P[adding.view](adding.a)); if (adding.b) out += dot(made.P[adding.view](adding.b)); if (p && (adding.circle || adding.b)) { const items = []; measured({ P: made.P[adding.view] }, wanted(p), made.scale, (w, x) => items.push({ w, ...x })); out += inner(items); } else if (p) { const q = nearest(p, !!adding.a); if (q && (!adding.view || q.view === adding.view)) out += q.point ? dot(made.P[q.view](q.point)) : `<circle cx="${made.P[q.view](q.circle.c)[0]}" cy="${made.h - made.P[q.view](q.circle.c)[1]}" r="${q.circle.r * made.scale}" class="ring"/>`; } }
    else out = made.items.filter(i => i.t === 'text' && i.id).map(i => { const w = i.text.length * i.h * .6 + 2, [x, y] = [i.at[0], made.h - i.at[1]]; return `<rect data-id="${i.id}" class="${held === i.id ? 'on' : ''}" x="${x - (i.align ? w / 2 : 1)}" y="${y - i.h - .8}" width="${w}" height="${i.h + 2}" rx=".8"${i.turn ? ` transform="rotate(${-i.turn} ${x} ${y})"` : ''}/>`; }).join(''); o.innerHTML = out;
  }
  paper.addEventListener('pointermove', e => { if (adding && made) marked(at(e)); });
  paper.addEventListener('click', e => {
    if (!made) return; if (!adding) { held = e.target.dataset?.id || null; ask(); marked(); return; } const p = at(e);
    if (adding.circle || adding.b) { how.own = [...how.own, { id: `own:${Date.now().toString(36)}`, ...wanted(p) }]; adding = null; ask(); draw(false); return; }
    const q = nearest(p, !!adding.a); if (!q || adding.view && q.view !== adding.view || adding.a && q.point && off(q.point, adding.a) < 1e-4) return; adding = { ...adding, view: q.view, ...(q.circle ? { circle: q.circle } : adding.a ? { b: q.point } : { a: q.point }) }; ask(); marked(p);
  });
  let data = null; const draw = async fresh => { doc.drawing = { ...how }; const mine = ++asked; try { if (fresh || !data) { const got = await kernel.ask('drawing', { third: how.third, hidden: how.hidden, iso: how.iso, section: how.across ? { across: how.across, at: how.at } : null }); if (mine !== asked) return; data = got; } lay(data); } catch (e) { made = null; fact.textContent = `No drawing: ${e.message}`; } };
  const pick = (label, key, options, fresh) => el('label', { class: 'row' }, el('span', {}, label), el('select', { 'data-key': key, onchange: e => { how[key] = e.target.value; if (key === 'across') { how.at = null; place(); } draw(fresh); } }, options.map(([v, t]) => el('option', { value: v, selected: String(how[key]) === String(v) }, t)))), tick = (label, key, fresh) => el('label', {}, el('input', { type: 'checkbox', 'data-key': key, checked: how[key], onchange: e => { how[key] = e.target.checked; draw(fresh); } }), label), word = (label, key) => el('label', { class: 'row' }, el('span', {}, label), el('input', { 'data-key': key, value: how[key], oninput: e => { how[key] = e.target.value; draw(false); } }));
  const where = el('label', { class: 'row' }), place = () => { const i = how.across ? 'XYZ'.indexOf(how.across) : -1; where.style.display = i < 0 ? 'none' : ''; if (i < 0) return; const mid = (b[0][i] + b[1][i]) / 2; where.replaceChildren(el('span', {}, `Place along ${how.across}`), el('input', { type: 'range', 'aria-label': 'Place of the section', step: 'any', min: b[0][i] + (b[1][i] - b[0][i]) * .002, max: b[1][i] - (b[1][i] - b[0][i]) * .002, value: how.at ?? mid, onchange: e => { how.at = +e.target.value; draw(true); } })); }; place();
  const save = (end, type, write) => el('button', { type: 'button', class: end === 'pdf' ? 'primary' : 'plain', 'data-save': end, onclick: () => made && download(`${safe()}.${end}`, write(made), type) }, end.toUpperCase());
  const d = dialog('Drawing', el('div', { class: 'draft' }, paper, el('div', { class: 'choices' }, pick('Sheet', 'format', [['auto', 'Automatic'], ...Object.keys(SHEETS).map(k => [k, k])]), pick('Scale', 'scale', [['auto', 'Automatic'], ...SCALES.map(k => [k, ratio(k)])]), pick('Section', 'across', [['', 'None'], ...['X', 'Y', 'Z'].map(k => [k, `Across ${k}`])], true), where,
    el('div', { class: 'checks' }, tick('Dimensions', 'dimensions', false), tick('Hidden edges', 'hidden', true), tick('Picture of the part', 'iso', true), tick('Third angle projection', 'third', true)), word('Drawn by', 'by'), word('Tolerances', 'tolerance'), more, fact, el('p', { class: 'note' }, 'The dimensions come from the faces of the part. Check that nothing is missing before it is made from this sheet. CATIA imports DXF as a drawing. This one has not been tried there.'), el('div', { class: 'buttons' }, closeButton(), save('svg', 'image/svg+xml', toSVG), save('dxf', 'image/vnd.dxf', toDXF), save('pdf', 'application/pdf', s => Uint8Array.from(toPDF(s), c => c.charCodeAt(0)))))));
  d.classList.add('broad'); d.addEventListener('close', () => { d.classList.remove('broad'); remember(); }, { once: true }); ask(); await draw(true);
}
function picture() { view.render(); view.r.domElement.toBlob(b => download(`${safe()}.png`, b, 'image/png')); }
async function openFile(file) {
  const bytes = new Uint8Array(await file.arrayBuffer()), name = file.name.replace(/(\.catre)?\.[^.]+$/i, ''), ext = file.name.split('.').pop().toLowerCase();
  try {
    if (ext === 'json') { const d = JSON.parse(new TextDecoder().decode(bytes)); if (d.schema !== 'catre.cad/1' || !Array.isArray(d.features)) throw new Error('This is not a design of catre CAD.'); openDocument(d); return; }
    dialog(`Opening ${file.name}`, el('progress', { id: 'pyload' }), el('p', { class: 'note' }, 'Files stay on this computer.'));
    held = ext === 'catpart' ? { bytes, name } : null;
    if (ext === 'catpart') {
      const list = (title, n) => n.length ? el('div', {}, el('p', {}, title), el('ul', {}, n.map(t => el('li', {}, t)))) : null;
      let tree = null, solid = null, data = null, mesh = null, unread = '', empty = false, why = [], made = null;
      try { const r = await python.ask('read', { bytes }); why = r.notes; if (r.plan.operations.length) tree = r.plan; } catch (e) { why = [e.message]; }
      // The stored solid is wanted where the tree is not fully understood, and as a check where it is.
      try { data = await python.ask('solid', { bytes }); solid = await kernel.ask('importSolid', { data, name }); } catch (e) { unread = e.message; if (!(empty = !!tree?.pending && /it shows no volume$/.test(unread)) && (!tree || why.length)) why.push(e.message); }
      // Where that does not read, what the part displays can tell as well.
      if (tree && !solid) try { mesh = await python.ask('mesh', { bytes }); } catch { /* then nothing is compared */ }
      // Where the tree leaves a side open, the reading that gives the stored solid is taken.
      if (tree) try { made = await kernel.ask('importPlan', { plan: tree, data: solid && data, mesh }); } catch (e) { if (!solid) throw e; why.push(e.message); tree = null; }
      if (made?.same) why = why.filter(t => !t.endsWith('The stored solid decides'));
      if (made) why.push(...made.doubts);
      // Nothing stands on an imported solid that was not built. Then the solid that is shown is taken, where it reads.
      if (made?.errors && (solid || !made.imported) && tree.operations.some(o => o.kind === 'solid')) why.push(...made.why);
      // Solids without features, such as an import. CATIA has no steps for them either, so nothing is missing.
      const solids = tree ? tree.operations.filter(o => o.kind === 'solid').length : 0, several = n => n === 1 ? 'one imported solid' : `${n} imported solids`;
      if (made?.imported && !made.errors) {
        const layers = tree.operations.length === 1 && solid?.how === 'features', keep = () => { openDocument({ ...blank(), name, features: made.features }); $('box').close(); }; openDocument({ ...blank(), name, features: layers ? solid.features : made.features });
        dialog('CATPart opened', el('p', {}, `The part holds ${several(solids)} and no features. CATIA has no steps for ${solids === 1 ? 'it' : 'them'} either.`), el('p', {}, layers ? `The solid is a stack of layers. It was rebuilt as ${solid.count} features with editable sketches, and the result has the same shape.` : 'You can add features, measure it, and save it as one solid in a CATPart, or as STEP or STL.'), list('Not taken over:', why),
          el('div', { class: 'buttons' }, layers && el('button', { class: 'plain', onclick: keep }, 'Keep it as one solid'), closeButton()));
      } else if (made?.imported && !solid) throw new Error(`Nothing in this part can be taken over yet. ${[...why, ...made.why].join('. ')}`);
      // A part that waits for an Update stores the solid from before. It cannot tell a side, so the first reading stands and is named.
      else if (tree && (made.same || !(why.length && solid) || tree.pending && why.every(t => t.endsWith('The stored solid decides')))) {
        openDocument({ ...blank(), name, features: made.features, parameters: made.parameters || [] }, made.upto);
        const count = tree.operations.length - solids, one = count === 1, off = tree.operations.filter(o => o.off).length, gives = one ? 'It gives' : 'They give';
        dialog('CATPart opened', el('p', {}, `${were(count)} read from the specification tree.${solids ? ` ${one ? 'It stands' : 'They stand'} on ${several(solids)}, for which CATIA has no steps either.` : ''}${made.same ? ` ${gives} the solid that is ${made.by === 'mesh' ? 'displayed' : 'stored'} in the part.` : ''}${off ? ` ${one ? 'It is' : off === 1 ? 'One of them is' : `${off} of them are`} switched off, as in the part.` : ''}${made.upto ? ` The work object of the part is ${tree.current}. What follows it is in the tree and not built.` : ''}`), solid && !made.same ? el('p', {}, `${gives} ${fmt(made.volume, 1)} mm³, the solid stored in the part has ${fmt(solid.volume, 1)} mm³. That is normal for a part that waits for an Update in CATIA. Otherwise a feature was understood wrongly.`) : null, !solid && !made.same && el('p', { class: 'note' }, made.judged ? 'The part displays another shape. That is normal for a part that waits for an Update in CATIA. Otherwise a feature was understood wrongly.' : empty ? 'The part shows no solid yet. CATIA builds it at Update.' : `The solid stored in the part was not compared: ${unread}`), list(tree.pending && why.length && why.every(t => t.endsWith('The stored solid decides')) ? 'Taken in one of two ways. The part waits for an Update, so its stored solid cannot tell:' : 'Not taken over:', why), made.tied || made.untied ? el('p', { class: 'note', id: 'tied' }, `${made.tied ? `The sketches keep ${made.tied === 1 ? 'one constraint' : `${made.tied} constraints`} of the part.` : 'No constraint of its sketches was taken over.'}${made.untied ? ` ${made.untied === 1 ? 'One more does' : `${made.untied} more do`} not fit the drawing or ${made.untied === 1 ? 'is' : 'are'} not known here.` : ''}`) : null, made.driven || made.undriven || made.parameters?.length ? el('p', { class: 'note', id: 'driven' }, `${made.parameters?.length ? `${made.parameters.length === 1 ? 'One parameter' : `${made.parameters.length} parameters`} and ${made.driven === 1 ? 'one formula' : `${made.driven} formulas`} came along.` : ''}${made.undriven ? ` ${made.undriven === 1 ? 'One formula of the part is' : `${made.undriven} formulas of the part are`} not taken over. The dimensions have the values they gave. Changing the file itself keeps them.` : ''}`) : null, list('Switched off in the part and left out. They change nothing:', tree.left_out || []), el('div', { class: 'buttons' }, solid && !made.same && !tree.pending && el('button', { class: 'plain', id: 'storedsolid', onclick: () => { openDocument({ ...blank(), name, features: solid.features }); $('box').close(); } }, 'Take the stored solid instead'), el('button', { class: 'plain', id: 'retune', title: 'Change numbers and switch features in the file itself, and keep everything else', onclick: retune }, 'Change the file itself'), closeButton()));
      } else if (solid) {
        openDocument({ ...blank(), name, features: solid.features });
        dialog('CATPart opened', el('p', {}, solid.how === 'features' ? `The solid stored in the part was read and rebuilt as ${solid.count} features with editable sketches.` : 'The solid stored in the part was read. You can add features, measure it, and save it as one solid in a CATPart, or as STEP or STL.'), el('p', {}, 'Its own feature tree is not understood completely, so it was left out. If the part waited for an Update in CATIA, this is the shape before it.'), data?.bodies > 1 && el('p', { class: 'note' }, `The part shows ${data.bodies} bodies side by side. They came in as one.`), list('What stopped the tree:', why),
          tree && el('p', { class: 'note' }, 'The part could also be opened from its tree, without the features named above.'), el('div', { class: 'buttons' }, tree && el('button', { class: 'plain', onclick: () => { openDocument({ ...blank(), name, features: made.features, parameters: made.parameters || [] }, made.upto); $('box').close(); } }, 'Use the tree'), closeButton()));
      } else throw new Error(`Nothing in this part can be taken over yet. ${why.join('. ')}`);
    } else if (ext === 'fcstd') {
      const { features, notes } = await kernel.ask('importFreecad', { bytes, name }); openDocument({ ...blank(), name, features });
      dialog('FreeCAD file opened', el('p', {}, `${were(features.filter(f => f.type !== 'sketch' && f.type !== 'plane').length)} read. Each one was compared with the shape that FreeCAD stored for it.`), notes.length ? el('ul', {}, notes.map(n => el('li', {}, n))) : null, el('div', { class: 'buttons' }, closeButton()));
    } else if (ext === 'sc' || ext === 'solidcraft') {
      const { features, parameters, notes } = await kernel.ask('importSolidcraft', { bytes }); openDocument({ ...blank(), name, features, parameters });
      dialog('SolidCraft file opened', el('p', {}, `${were(features.filter(f => f.type !== 'sketch' && f.type !== 'plane').length)} read.`), notes.length ? el('ul', {}, notes.map(n => el('li', {}, n))) : null, el('div', { class: 'buttons' }, closeButton()));
    } else {
      const r = await kernel.ask('importStep', { bytes, name }); openDocument({ ...blank(), name, features: r.features });
      dialog('STEP opened', el('p', {}, r.how === 'features' ? `The solid is a stack of layers. It was rebuilt as ${r.count} features with editable sketches, and the result has the same shape.` : 'The solid came in as one body. You can add features to it. Its own faces cannot be taken apart into features. Into a CATPart it goes as one solid.'), el('div', { class: 'buttons' }, closeButton()));
    }
  } catch (e) { dialog('This file could not be opened', el('p', {}, e.message), el('div', { class: 'buttons' }, held && el('button', { class: 'plain', id: 'retune', onclick: retune }, 'Change the file itself'), closeButton())); }
}
// The dimensions of the CATPart as it was opened. The file keeps everything else, also what this program cannot read.
let held = null;
async function retune() {
  const from = held; if (!from) return; const d = dialog('Change the CATPart itself', el('p', { class: 'note' }, 'Reading the numbers of the file'), el('progress', {}));
  try {
    const { dimensions: all, others, why, features: parts = [] } = await python.ask('dimensions', { bytes: from.bytes }); if (!d.open) return;
    if (!all.length && !parts.length) return void dialog('Change the CATPart itself', el('p', {}, `No dimension of this file can be changed in place.${why.length ? ` ${why.join('. ')}.` : ''}`), el('div', { class: 'buttons' }, closeButton()));
    const short = p => p.name ? p.name.split('\\').slice(1).filter((q, i) => i || q !== 'PartBody').join(' › ') : p.label, fields = new Map(all.map(p => [p.id, el('input', { value: String(+p.value.toFixed(6)), 'aria-label': short(p), inputmode: 'decimal', size: 9 })])), boxes = new Map(parts.map(q => [q.serial, el('input', { type: 'checkbox', checked: q.on, 'aria-label': `${q.name} is on` })])), out = el('p', { class: 'note', id: 'tuned' });
    const go = async () => {
      const values = {}; for (const p of all) { const t = fields.get(p.id).value.trim().replace(',', '.'), v = Number(t); if (!t || !Number.isFinite(v)) { out.textContent = `${short(p)}: a number is needed`; return; } if (Math.abs(v - p.value) > 5e-7) values[p.id] = v; }
      const switches = Object.fromEntries(parts.filter(q => boxes.get(q.serial).checked !== q.on).map(q => [q.serial, boxes.get(q.serial).checked])), turned = Object.keys(switches).length;
      if (!Object.keys(values).length && !turned) { out.textContent = 'Nothing is another way yet.'; return; } out.textContent = 'Writing and checking the file';
      try {
        const { bytes, report } = await python.ask('change', { bytes: from.bytes, values, switches }), pending = /pending/.test(report.state);
        dialog('CATPart changed', el('p', { class: 'good' }, pending ? `${turned ? report.changes.length ? 'Numbers and features are changed.' : 'The features are switched.' : 'The numbers are changed.'} CATIA builds the shape at Update` : 'Complete: features, solid and display are changed'), el('ul', {}, report.changes.map(c => el('li', {}, `${short(all.find(p => p.id === c.id))}: ${fmt(c.old)} → ${fmt(c.new)} ${c.unit === 'deg' ? '°' : 'mm'}`)), (report.switched || []).map(q => el('li', {}, `${q.name}: switched ${q.on ? 'on' : 'off'}`))),
          el('p', {}, pending ? `Open the file in CATIA and choose Update (Ctrl+U). Until then it shows the shape from before. Everything else in the file stays as it was. ${report.changes.length ? 'CATIA took one such edit of a number, on one installation. ' : ''}${turned ? 'CATIA read features that were switched off this way in two parts, on one installation, and built them when they were switched on. ' : ''}This file was checked offline.` : 'CATIA confirmed 31 of 32 edits of this kind, all on parts of this project and on one installation. This file was checked offline.'),
          el('div', { class: 'buttons' }, closeButton(), el('button', { class: 'plain', onclick: retune }, 'Back'), el('button', { class: 'primary', id: 'gettuned', onclick: () => download(`${from.name}_changed.CATPart`, bytes) }, 'Download CATPart')));
      } catch (e) { out.textContent = e.message; }
    };
    dialog('Change the CATPart itself', el('p', {}, `The numbers and features of ${from.name}.CATPart as it was opened. What you draw here is not in them. All other features, names and data of the file stay, also those this program does not understand.`),
      parts.length ? el('p', {}, 'Features. One that is switched off stays in the tree and does nothing, as with Deactivate in CATIA.') : null, parts.length ? el('div', { class: 'checks', id: 'switches' }, parts.map(q => el('label', {}, boxes.get(q.serial), ` ${q.name}`))) : null,
      all.length && el('table', { id: 'tune' }, el('tr', {}, ['Dimension', 'Value', ''].map(t => el('th', {}, t))), all.map(p => el('tr', {}, el('td', {}, short(p)), el('td', {}, fields.get(p.id)), el('td', {}, p.unit === 'deg' ? '°' : 'mm')))),
      others ? el('p', { class: 'note' }, `${others === 1 ? 'One more number cannot' : `${others} more numbers cannot`} be changed in place.`) : null, out, el('div', { class: 'buttons' }, closeButton(), el('button', { class: 'primary', id: 'tune_go', onclick: go }, 'Change')));
  } catch (e) { dialog('Change the CATPart itself', el('p', {}, e.message), el('div', { class: 'buttons' }, closeButton())); }
}
// The finished shape as one solid without features, the way CATIA keeps what it imported. This needs no feature to have a counterpart.
async function solidPart() {
  if (active) leaveSketch(); closePanel(); if (!built.props) return say('There is no solid yet.');
  const d = dialog('Save as one solid', el('p', {}, 'Writing the solid. The first time this loads the writer, about 11 MB.'), el('progress', { id: 'pyload' }));
  try {
    const given = doc.features.find(f => f.type === 'solid'), { bytes, report } = await python.ask('solidPart', { data: await kernel.ask('neutral'), name: safe(), called: given?.name || 'Solid.1' }); if (!d.open) return;
    dialog('CATPart ready', el('p', { class: 'good' }, 'One solid without features, with its display'),
      el('p', {}, `CATIA keeps an imported part this way. The file holds ${report.faces} faces and ${fmt(report.volume)} mm³, the same as here. It was read back before it was offered. Walls and circles that close on themselves are in two halves, as CATIA has them.`),
      el('p', {}, 'The features of your design are not in this file, so nothing in it can be changed by a number. No CATIA has opened a file of this kind from here yet.'),
      el('div', { class: 'buttons' }, closeButton(), el('button', { class: 'primary', id: 'getsolid', onclick: () => download(`${safe()}.CATPart`, bytes) }, 'Download CATPart')));
  } catch (e) { if (d.open) dialog('The solid was not written', el('p', {}, e.message), el('p', {}, 'This way takes one closed solid of planes, cylinders, cones and rings, with straight and circular edges. STEP takes every other shape into CATIA.'), el('div', { class: 'buttons' }, closeButton(), el('button', { class: 'primary', onclick: () => { d.close(); exportStep(); } }, 'Export STEP'))); }
}
async function catpart(simple) {
  if (active) leaveSketch(); closePanel(); if (!built.props) return say('There is no solid yet.');
  const d = dialog('Save CATPart', el('p', { id: 'pystep' }, 'Comparing the feature tree with the solid'), el('progress', { id: 'pyload' })), solid = doc.features.some(f => f.type === 'solid' && !f.suppressed), fail = (title, ...k) => { if (d.open) dialog(title, ...k, el('div', { class: 'buttons' }, closeButton(), el('button', { class: 'plain', onclick: () => { d.close(); exportStep(); } }, 'Export STEP'), el('button', { class: solid ? 'primary' : 'plain', id: 'assolid', onclick: () => { d.close(); solidPart(); } }, 'One solid in a CATPart'), !solid && el('button', { class: 'primary', onclick: () => { d.close(); exportMacro(); } }, 'CATIA macro'))); };
  try {
    let r = await kernel.ask('plan', { simple: simple === true, upto }); if (!r.plan) return fail('This design cannot be written as a CATPart yet', !r.bodies && el('p', {}, 'The writer knows pads, pockets, holes, shafts and grooves with outlines of lines, arcs, splines and ellipses, ribs and slots along a sketch, fillets, chamfers and shells on pads and pockets, mirrors, rows along X or Y, circular patterns, planes, and bodies that are added or taken away.'), el('ul', {}, r.tried.map(t => el('li', {}, t))), el('p', {}, solid ? 'An imported solid has no features to write. It can go into a CATPart as the one solid it is, or into STEP.' : 'Two other ways into CATIA: a macro that asks CATIA to build every feature itself, or STEP, which arrives as one solid without features.'));
    if ($('pystep')) $('pystep').textContent = 'Writing the file. The first time this loads the writer, about 11 MB.';
    const route = simple === 'formulas' ? 'specification' : undefined; let made, picture = null; try { picture = view.picture(130, 110, [52, 51, 102]); } catch { /* the file goes without one */ }
    try { made = await python.ask('write', { plan: r.plan, route, picture }); } catch (e) {
      // The writer knows more reasons than the plan, such as a face that two features share. Then the finished shape is written from pads, pockets and holes.
      if (r.how !== 'features' || simple === true) throw e;
      const other = await kernel.ask('plan', { simple: true }); if (!other.plan) throw e; r = { ...other, because: e.message }; made = await python.ask('write', { plan: r.plan, picture });
    }
    const { bytes, report } = made; if (!d.open) return;
    const used = new Set(doc.features.filter(f => f.type !== 'sketch').flatMap(f => [f.sketch, f.path])), ties = doc.features.filter(f => f.type === 'sketch' && used.has(f.id)).reduce((n, f) => n + f.constraints.filter(c => !c.reference).length, 0);
    const full = report.route === 'complete', threads = doc.features.some(f => f.thread && !f.suppressed) && !r.plan.operations.some(o => o.thread), outer = r.plan.left?.length, fancy = r.plan.operations.some(o => !['pad', 'pocket', 'hole'].includes(o.kind)), taken = r.plan.operations.filter(o => o.kind === 'solid').length, bare = taken && r.plan.operations.every(o => o.kind === 'solid' || o.kind === 'body');
    // The same shape from pads, pockets and holes can have a form that is written with its solid, where the features have none.
    let whole = false; if (!full && fancy) try { const s = await kernel.ask('plan', { simple: true }); whole = !!s.plan && !s.plan.left?.length && await python.ask('complete', { plan: s.plan }); } catch { /* it stays as it is */ }
    dialog('CATPart ready', el('p', { class: 'good' }, full ? 'Complete part: features, solid and display' : bare ? 'What was imported, with its display' : taken ? 'What was imported, and the features behind it, to be built by CATIA' : 'Complete feature tree, to be built by CATIA'),
      el('p', {}, full ? 'CATIA shows the finished part when it opens. Plates with a round pocket, with one or two holes, with a round pocket and one hole, with one counterbored or metric blind hole, or with a centred rectangular pocket and round ones behind it were opened, edited and saved by CATIA V5R21 on one installation. Other combinations and this file were not.' : bare ? 'CATIA keeps an imported part this way. No CATIA has opened a file of this kind from here yet.' : `Open the file in CATIA V5R21 (later releases are untested) and choose Update (Ctrl+U). Until then CATIA shows ${taken ? 'what was imported, without the features behind it' : 'no solid'}. This way of writing has been checked offline only. No CATIA has opened such a part yet.`),
      r.how === 'solid' ? el('p', {}, `Your features could not be taken over one to one (${r.because}). The tree was rebuilt from the shape of the part.`) : null, upto !== null ? el('p', { id: 'workobject' }, r.plan.current ? `The work object is ${r.plan.current}. The features behind it are in the file, and CATIA shows them once you define the last one in work object.` : 'The work object is the last feature in this file.') : null, report.edges_without_a_rule ? el('p', { id: 'norule' }, `${report.edges_without_a_rule === 1 ? 'One edge of a fillet or chamfer lies' : `${report.edges_without_a_rule} edges of fillets and chamfers lie`} between two features, or in a hole or groove. CATIA names such an edge by its left and its right face, and public parts show no rule for which is which. If CATIA does not find one of them at Update, pick it again there.`) : null, report.constraints_not_taken ? el('p', { id: 'ties' }, `The constraints of your sketches are not in the file (${report.constraints_not_taken}). It has the ones this program gives every outline. They change no shape.`) : ties > report.constraints && !full ? el('p', { id: 'ties' }, `Your sketches have ${ties} constraints, the file holds ${report.constraints}. What is missing changes no shape. CATIA lets those elements move when you edit the sketch.`) : null, doc.parameters?.length ? el('p', { id: 'params' }, report.parameters ? `${report.parameters === 1 ? 'One parameter' : `${report.parameters} parameters`} and ${report.formulas === 1 ? 'one formula' : `${report.formulas} formulas`} are in the file.${report.formulas_left ? ` As numbers only: ${report.formulas_left.join('. ')}.` : ''}` : `The file holds the numbers your parameters and formulas give, and not the formulas.${report.parameters_not_taken ? ` ${report.parameters_not_taken}.` : ''}${full && r.plan.parameters ? ' Choose "With parameters and formulas" for a feature tree that has them and that CATIA builds at Update.' : ''}`) : null, threads ? el('p', {}, 'Threads are left out. The holes have the tapping size.') : null, outer ? el('p', {}, `${r.plan.left.join(', ')}: this thread is not in the file. The macro writes it.`) : null, report.dimensioned?.length ? el('p', {}, `${report.dimensioned.join(', ')}: nothing held the place here. In the file two distances or the axes of the sketch hold it.`) : null, report.not_dimensioned?.length ? el('p', {}, `${report.not_dimensioned.join(', ')}: the place has no dimensions in the file. It is where you put it.`) : null, r.plan.asleep?.length ? el('p', {}, `${r.plan.asleep.join(', ')}: switched off here and left out. ${r.plan.asleep.length === 1 ? 'It has' : 'They have'} no counterpart in the file yet.`) : null,
      whole || report.complete_with_single_holes ? el('p', { id: 'asholes' }, 'From pads, pockets and holes alone this part can be written complete, with its solid and display, so that CATIA shows it without an Update. Choose "Pads, pockets and holes only" for that file.') : null,
      el('table', {}, el('tr', {}, ['Feature', 'Kind', 'From', 'To'].map((t, i) => el('th', { class: i > 1 ? 'n' : undefined }, t))), r.plan.operations.slice(0, 60).map(o => el('tr', {}, el('td', {}, o.name), el('td', {}, kindOf(o)), el('td', { class: 'n' }, o.to === undefined ? '' : fmt(o.from)), el('td', { class: 'n' }, o.to === undefined && o.kind !== 'hole' ? '' : o.kind === 'hole' ? (o.depth === null ? 'through' : fmt(o.depth)) : fmt(o.to))))),
      el('p', { class: 'note' }, `The tree was built again and compared with your part: ${fmt(r.proof.volume)} mm³ against ${fmt(r.proof.planned)} mm³. The file was read back and holds the same design.`),
      el('div', { class: 'buttons' }, closeButton(), full && r.plan.parameters && el('button', { class: 'plain', id: 'withformulas', onclick: () => catpart('formulas') }, 'With parameters and formulas'), !full && el('button', { class: 'plain', id: 'alsosolid', title: 'The finished shape without features, which CATIA shows without an Update', onclick: () => solidPart() }, 'One solid, no features'), fancy && el('button', { class: 'plain', id: 'simple', title: 'The same shape from pads, pockets and holes alone', onclick: () => catpart(true) }, 'Pads, pockets and holes only'), el('button', { class: 'primary', id: 'getpart', onclick: () => download(`${safe()}.CATPart`, bytes) }, 'Download CATPart')));
  } catch (e) { fail('The CATPart was not written', el('p', {}, e.message)); }
}

// ------------------------------------------------------------ start
menus(); bar(); tree();
$('compass').append(...[['iso', 'Iso'], ['front', 'Front'], ['top', 'Top'], ['right', 'Right'], ['left', 'Left'], ['back', 'Back']].map(([k, t]) => el('button', { onclick: () => active && k === 'iso' ? view.aim(sk.frame) : view.preset(k) }, active ? t : t)), el('button', { onclick: () => view.fit() }, 'Fit'), el('button', { class: 'treebtn', onclick: () => document.body.classList.toggle('tree') }, 'Tree'));
$('makepart').onclick = () => catpart(); $('title').value = doc.name; $('title').onchange = e => { doc.name = e.target.value.trim() || 'Part1'; remember(); tree(); if (!active) rebuild(); };
$('file').onchange = e => { const f = e.target.files[0]; e.target.value = ''; if (f) openFile(f); };
addEventListener('click', e => { if (!e.target.closest('.menu')) shut(); });
addEventListener('dragover', e => e.preventDefault()); addEventListener('drop', e => { e.preventDefault(); if (e.dataTransfer.files[0]) openFile(e.dataTransfer.files[0]); });
addEventListener('keydown', e => {
  const typing = e.target.closest?.('input,select,textarea,dialog'), k = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && k === 's') { e.preventDefault(); saveDesign(); return; } if ((e.ctrlKey || e.metaKey) && k === 'o') { e.preventDefault(); $('file').click(); return; }
  if (typing) return;
  if ((e.ctrlKey || e.metaKey) && (k === 'z' || k === 'y')) { e.preventDefault(); k === 'y' || e.shiftKey ? travel(future, past) : travel(past, future); return; }
  if (active) { if (sk.key(e)) e.preventDefault(); return; }
  if (e.key === 'Escape') { if (editing) { const c = !editing.kind; closePanel(c); scenery(); if (c) rebuild(); } else select(null); } if (e.key === 'Delete') removeSelected(); if (k === 'f' && !e.ctrlKey) view.fit();
});
try { const l = localStorage.getItem('catre.look'); if (l) document.documentElement.dataset.look = l; } catch { /* default colors */ }
let old = null; try { old = JSON.parse(localStorage.getItem('catre.cad')); } catch { /* nothing kept */ }
if (old?.features?.length) openDocument(old); else { openDocument({ ...blank(), name: 'Flange with bolt circle', ...structuredClone(EXAMPLES['Flange with bolt circle']) }); welcome(); }
