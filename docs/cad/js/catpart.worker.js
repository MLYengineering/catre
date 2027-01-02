// Runs the Python writer and reader of this repository beside the page. Nothing leaves the browser.
import { unpacked } from './load.js';

const here = p => new URL(p, import.meta.url), dir = here('../vendor/pyodide/');
let py;
const ready = (async () => {
  const wasm = await unpacked(new URL('pyodide.asm.wasm.gz', dir), p => postMessage({ progress: p })), plain = self.fetch.bind(self);
  self.fetch = (url, ...more) => String(url?.url || url).endsWith('pyodide.asm.wasm') ? Promise.resolve(new Response(wasm, { headers: { 'content-type': 'application/wasm' } })) : plain(url, ...more);
  const { loadPyodide } = await import(new URL('pyodide.mjs', dir));
  py = await loadPyodide({ indexURL: dir.href, lockFileURL: new URL('pyodide-lock.json', dir).href });
  await py.loadPackage('numpy', { messageCallback() {} });
  for (const [file, to] of [[new URL('scipy-delaunay.zip', dir), '/lib/python3.14/site-packages'], [here('../py/catre.zip'), '/app']]) {
    const r = await plain(file);
    if (!r.ok) throw new Error(`${file.pathname.split('/').pop()} did not load (${r.status})`);
    py.FS.writeFile('/tmp/in.zip', new Uint8Array(await r.arrayBuffer()));
    py.runPython(`import zipfile; zipfile.ZipFile('/tmp/in.zip').extractall(${JSON.stringify(to)})`);
  }
  py.runPython("import sys, json, importlib; importlib.invalidate_caches(); sys.path.insert(0, '/app'); from catre import studio");
})();

const calls = {
  write({ plan, route, picture }) {
    py.globals.set('_in', JSON.stringify([plan, route || null])); py.FS.writeFile('/tmp/picture', picture || new Uint8Array());
    const report = JSON.parse(py.runPython("raw, report = studio.pictured(*studio.saved(*json.loads(_in)), open('/tmp/picture', 'rb').read()); open('/tmp/out', 'wb').write(raw); json.dumps(report)"));
    return { bytes: py.FS.readFile('/tmp/out'), report };
  },
  solidPart({ data, name, called }) {
    py.globals.set('_in', JSON.stringify([data, name, called]));
    const report = JSON.parse(py.runPython("raw, report = studio.one_solid(*json.loads(_in)); open('/tmp/out', 'wb').write(raw); json.dumps(report)"));
    return { bytes: py.FS.readFile('/tmp/out'), report };
  },
  complete({ plan }) {
    py.globals.set('_in', JSON.stringify(plan));
    return JSON.parse(py.runPython('json.dumps(studio.complete(json.loads(_in)))'));
  },
  dimensions({ bytes }) {
    py.FS.writeFile('/tmp/in', bytes);
    return JSON.parse(py.runPython("json.dumps(studio.dimensions(open('/tmp/in', 'rb').read()))"));
  },
  change({ bytes, values, switches }) {
    py.FS.writeFile('/tmp/in', bytes); py.globals.set('_in', JSON.stringify([values, switches || {}]));
    const report = JSON.parse(py.runPython("raw, report = studio.changed(open('/tmp/in', 'rb').read(), *json.loads(_in)); open('/tmp/out', 'wb').write(raw); json.dumps(report)"));
    return { bytes: py.FS.readFile('/tmp/out'), report };
  },
  solid({ bytes }) {
    py.FS.writeFile('/tmp/in', bytes);
    return JSON.parse(py.runPython("json.dumps(studio.solid(open('/tmp/in', 'rb').read()))"));
  },
  mesh({ bytes }) {
    py.FS.writeFile('/tmp/in', bytes);
    return JSON.parse(py.runPython("json.dumps(studio.shown(open('/tmp/in', 'rb').read()))"));
  },
  read({ bytes }) {
    py.FS.writeFile('/tmp/in', bytes);
    return JSON.parse(py.runPython("plan, notes = studio.read(open('/tmp/in', 'rb').read()); json.dumps(dict(plan=plan, notes=notes))"));
  },
};
onmessage = async ({ data: { id, call, args } }) => {
  try { await ready; postMessage({ id, result: calls[call](args) }); }
  catch (e) { const t = String(e.message || e).trim().split('\n'); postMessage({ id, error: t[t.length - 1].replace(/^[\w.]*(Refused|Error|ValueError): /, '') }); }
};
