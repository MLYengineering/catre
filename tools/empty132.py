"""H-132. Offline all-off K5.13 experiment. No previously saved CATIA part is edited."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from catre import empty_display, empty_geometry, empty_history
from catre.body_modes import modes
from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.graph import decode
from catre.mounting_io import load, publish
from catre.pocket import read_plate
from catre.scope import count, need, read_graph
from catre.spec_stream import parse
from catre.synchro import State
from tools import ablate129, audit84, k24, k513, returned, saved122, sketch_links94

RESULTS = (20, 23, 26, 36)


def _activity(spec, *, active):
    """Check both named fields. Return the all-off specification used by A5."""
    layout = saved122.layout(spec)
    rows = [r for r in layout['rows'] if r.kind in ('Pad', 'Pocket')]
    need([r.kind for r in rows] == ['Pad', 'Pocket'], 'operation sequence')
    expected = ablate129.ACTIVE if active else ablate129.INACTIVE
    data = bytearray(spec)
    for row in rows:
        attrs = saved122.items(spec, row, layout['words'])
        lo, hi = saved122.frame(spec, row)
        need([v for k, v in attrs if k == 'NewActivity'] == [expected]
             and spec[lo:hi].count(expected) == 1, 'operation activity')
        start = spec.index(expected, lo, hi)
        data[start:start+len(expected)] = ablate129.INACTIVE
    return bytes(data)


def _streams(regions):
    spec = regions[16].payload
    history = empty_history.build(regions[23].payload, spec)
    plate = read_plate(spec, blind=True)
    geometry = empty_geometry.build(plate, regions[20].payload, history)
    return {16: _activity(spec, active=True), 20: geometry, 23: history,
            **empty_display.build(regions, history)}


def _design(regions, *, expected_radius=15):
    """Compare the driving inputs even when the saved R15 geometry is stale."""
    spec = regions[16].payload
    stream = parse(spec)
    rows = {r.serial: r for r in stream.rows}
    lengths = [(r.role, node.value) for r in rows.values() if r.kind == 'LENGTH'
               and (node := decode(spec, r.offset, r.end, stream.words)) is not None
               and node.value is not None]
    need(sorted(lengths) == [('Depth', 10), ('Length', 16), ('Radius', expected_radius)],
         'driving lengths')
    state = State(spec, rows, stream.words)
    headers = k24.headers(SimpleNamespace(s=spec, rows=rows, w=stream.words))
    vectors = audit84.vectors(regions[30].payload)
    for key, serials in [('objects', vectors['roots'] + vectors['serials']),
                         ('support_ids', vectors['supports']), ('geometry_ids', vectors['geometry'])]:
        need(vectors[key] == [-1 if i == -1 else headers.get(i) for i in serials],
             'mode identifier mismatch')
    return (state.links, state.opaque, {i: state.stale(i) for i in state.fields},
            [vectors[k] for k in audit84.SERIAL])


def _facts(before, after, *, native=False):
    """Independently follow retained bodies, sketch geometry and display references."""
    _activity(after[16].payload, active=False)
    if native:
        need(_design(before) == _design(after), 'changed links, flags or modes')
    history = after[23].payload
    need(history == empty_history.build(before[23].payload, before[16].payload), 'unexpected history')
    scopes, cells, _ = read_graph(history)
    geometry = empty_geometry.check(before[20].payload, after[20].payload, history, native=native)
    display = empty_display.check(before, after)
    return dict(stream_bytes={str(i): len(after[i].payload) for i in RESULTS},
                scopes=len(scopes), cells=len(cells), **geometry, **display)


def _verify(before, candidate, edits):
    regions = read_regions(candidate)
    need(modes(regions[16].payload) == regions[30].payload, 'mode or roster mismatch')
    facts = _facts(before, regions)
    need(candidate == k24.assemble(before, edits), 'unexpected document change')
    return dict(hypothesis='H-132', native_edit_verified=False,
                generated=dict(bytes=len(candidate), sha256=sha256(candidate).hexdigest(), **facts))


def _make(source, uid):
    original = k513.build(uid=uid)[0]
    if source is not None:
        need(isinstance(source, bytes) and source == original, 'canonical K5.13 required')
    before = read_regions(original)
    edits = _streams(before)
    candidate = k24.assemble(before, edits)
    return candidate, _verify(before, candidate, edits)


def build(source=None, *, uid=k513.IDENTITY):
    """Only the complete synchronized K5.13 at R15 and depth 10 is a valid source."""
    return _make(source, uid)[0]


def check(candidate, *, uid=k513.IDENTITY):
    """Reject mixed cases, including A5 with its complete saved solid."""
    before = read_regions(k513.build(uid=uid)[0])
    return _verify(before, candidate, _streams(before))


def _history_layout(regions):
    """Match every history link by ordered allocation, feature and node position."""
    history = regions[23].payload
    scopes, cells, end = read_graph(history)
    order = {tag: i for i, tag in enumerate(objects(regions[20].payload))}
    keys = {k: (s.feature, i) for s in scopes.values() for i, k in enumerate(s.nodes)}
    return ([(s.feature, order[s.body], s.marker, s.flag, [keys[i] for i in s.nodes], s.inputs, s.extra)
             for s in scopes.values()],
            [(keys[k], cell.parents, cell.details[:-5],
              order[count(cell.details, len(cell.details)-5)], cell.details[-1]) for k, cell in cells.items()],
            history[end:])


def observe_twin(folder, candidate):
    """Compare local authorized siblings and export only aggregate measurements."""
    check(candidate)

    def read(stage):
        raw = returned.read(folder/f'twin_{stage}.CATPart', 1024*1024)
        need(isinstance(raw, bytes), 'local twin pair required')
        scan = sketch_links94.scan(raw)
        need(not scan['unsupported'] and len(scan['sketches']) == 2, 'twin sketches')
        return read_regions(raw), scan['sketches']

    before, profiles = read('resave')
    after, retained = read('all_off')
    need(profiles == retained, 'changed sketch or constraint')
    _activity(before[16].payload, active=True)
    observed = _facts(before, after, native=True)
    generated = read_regions(candidate)
    left, right = [empty_geometry.projection(r[20].payload, r[23].payload)
                   for r in (generated, after)]
    need(left == right, 'different retained geometry')
    need(_history_layout(generated) == _history_layout(after),
         'different retained history')
    return dict(**observed, matching_allocations=len(left),
                predicted_history_bytes=len(after[23].payload))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--twin', type=Path, help='local step1_twin folder for read-only comparison')
    mode.add_argument('--output', type=Path, help='new synthetic offline experiment file')
    mode.add_argument('--check', type=Path, help='validate the default synthetic experiment')
    args = cli.parse_args(argv)
    try:
        if args.check:
            need(not args.check.is_symlink(), 'regular input required')
            result = check(load(args.check))
        else:
            candidate, result = _make(None, k513.IDENTITY)
            if args.twin:
                result['native_pair'] = observe_twin(args.twin, candidate)
            if args.output:
                publish(args.output, candidate)
    except returned.ERRORS + (OSError,):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
