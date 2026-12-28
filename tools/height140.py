"""H-140. Raise one R21 Pad and propagate only its proven dependencies in memory."""
from math import dist, pi
from struct import pack, pack_into

from catre.check_document import read_regions
from catre.scope import first_pad, need
from catre.spec_stream import ref
from catre.synchro import State
from tools import cgm140, combine139, display140, hole58, shift135, thread138
from tools.mixed55 import Experiment


def _slots(raw, height):
    """Return two bound lengths and one separate counterfactual, also on generated K18."""
    e = Experiment(raw)
    records = e.run()['records']
    pad = records[0]['operation']['ea']
    end = e.link(pad, 'EndLimit', 'Limit')
    stock = e.length(end, 'Length', 'Length')
    cut, = [v for v in records if v['kind'] == 'Hole' and len(v['section_points']) == 2]
    op = cut['operation']['ea']
    start = e.link(op, 'StartLimit', 'HoleLimit')
    mode = e.link(start, 'Type', 'HoleLimitType')
    state = State(e.s, e.rows, e.w)
    need(all(not state.stale(i) and state.role(i) == 'synced' for i in (pad, end, op, start))
         and not state.stale(mode), 'pending limit')
    p = e.rows[mode].end
    need(e.s[p-7:p] == b'\x81\x92\x82'+ref(e.w, 'HoleLimitType')+b'\x84\x81I',
         'Up To Last signature')
    need([v['xy'] for v in cut['section_points']] == [[12, 5], [0, 5]]
         and cut['length']['evidence'] == 'roster only', 'through section')
    # H-058. Keep this unowned group separate even if its Depth equals stock.
    groups = hole58.inspect(raw)[0]['detached']
    need(len(groups) == len(e.group('Hole')) and groups[1] == [97, 98, 99, 100],
         'unknown detached limit')
    detached = groups[1][0]

    def at(parent, owner, tag, role):
        target = e.fields(parent)['Length']
        n = e.node(target, 'LENGTH')
        need(e.owners[target] == parent and n.role == role and n.payload is not None,
             'length ownership')
        bindings = [j for j in e.group('MFparameter') if e.fields(j).get('MAvalue') == target]
        if owner is None:
            need(not bindings, 'unexpected detached binding')
        else:
            need(len(bindings) == 1 and e.owners[bindings[0]] == owner
                 and e.fields(bindings[0]) == {'MAvalue': target}, 'length parameter')
            need(not state.stale(target) and n.value == height, 'stale bound length')
        tail = bytes((tag, 0x96, 0x82))+ref(e.w, 'LENGTH')+b'\xe6'+pack('<d', n.value)+b'\x81I'
        stop = e.rows[target].end
        need(n.payload == stop-10 and e.s[stop-len(tail):stop] == tail, 'length encoding')
        return e.base+n.payload

    a, b = at(end, pad, 0x84, 'Length'), at(start, op, 0x96, 'Depth')
    c = at(detached, None, 0x84, 'Depth')
    need((a, b) == (stock['offset'], cut['length']['offset']) and a+8 <= c <= b-8,
         'unexpected length slots')
    return a, b, c


def _replace(raw, slots, old, new):
    out = bytearray(raw)
    for p in slots:
        need(out[p:p+8] == pack('<d', old), 'unexpected length')
        pack_into('<d', out, p, new)
    return bytes(out)


def _inspect(raw, height):
    info, chain, pocket, plate = shift135._inspect(raw, height=height)
    thread = thread138._inspect(raw, height=height)
    regions = read_regions(raw)
    rows = Experiment(raw).rows
    dims = first_pad(regions[20].payload, regions[23].payload,
                     {i: r.kind for i, r in rows.items()})['stored_mm']
    need(dims == plate['plate_candidate_mm'], 'stored Pad')
    need((info['xy'], thread[0].mm) in ((combine139.SOURCE, 10), (combine139.TARGET, 12)),
         'unsupported plate variant')
    return info, chain, pocket, plate['pocket'], thread, _slots(raw, height)


def _project(raw, old, new):
    """Rediscover both bound fields and all geometry on either side of the edit."""
    state = _inspect(raw, old)
    a, b, c = state[-1]
    need(raw[c:c+8] == pack('<d', 25), 'unexpected detached depth')
    spec = _replace(raw, (a, b), old, new)
    shape = cgm140.rebuild(spec, old, new)
    result = display140.rebuild(shape, old, new)
    need(_inspect(result, new) == state, 'sibling or lineage drift')
    # Reject any changes outside the three payloads, including history or preview.
    regions = read_regions(raw)
    end = 0
    for i, trial in ((16, spec), (20, shape), (36, result)):
        r = regions[i]
        stop = r.offset+len(r.payload)
        need(end <= r.offset and result[end:r.offset] == raw[end:r.offset]
             and result[r.offset:stop] == trial[r.offset:stop] != r.payload, 'region drift')
        end = stop
    need(result[end:] == raw[end:], 'unexpected trailing change')
    return result


def _verify(raw, candidate):
    # Recompute the inverse without original bytes. This also catches extra edits
    # (including a blind floor) that can survive topology and mesh tests.
    need(_project(candidate, 27, 25) == raw, 'inexact height inverse')
    return display140.verify(raw, candidate, 25, 27)


def _solids(before, after, xy):
    from tools import stage135
    from tools.audit47 import delta

    results = []
    for i, (a, b, left, right, count) in enumerate(zip(
            stage135._stages(before), stage135._stages(after),
            stage135._targets(xy, 25), stage135._targets(xy, 27),
            [6, 9, 11, 17, 20, 23, 26], strict=True)):
        missing = 50*pi if i >= 2 else 0
        gain = 36000-missing
        va, vb = a.Volume(), b.Volume()
        need(len(a.Faces()) == len(b.Faces()) == count and
             max(abs(va-left.Volume()), abs(vb-right.Volume()), abs(vb-va-gain),
                 abs(delta(a, b)-gain), delta(a, left), delta(b, right)) < 1e-6,
             'stored stage or increment')
        # First moment of the added slab. Volume alone cannot locate its opening.
        centroid = ((b.Center()*vb - a.Center()*va)*(1/gain)).toTuple()
        expected = (-xy[0]*missing/gain, -xy[1]*missing/gain, 26)
        need(dist(centroid, expected) < 1e-7, 'increment centroid')
        results.append(dict(faces=count, volume_mm3=round(vb, 6), gain_mm3=round(vb-va, 6),
                            increment_center_mm=[round(v, 7) or 0. for v in centroid]))
    return results


def _changed(before, after):
    return sum(a != b for a, b in zip(before, after, strict=True))


def _case(raw, solid, cadmpeg):
    after = _project(raw, 25, 27)
    mesh = _verify(raw, after)
    info, *_, thread, slots = _inspect(raw, 25)
    left, right = read_regions(raw), read_regions(after)
    changes = {str(i): _changed(left[i].payload, right[i].payload) for i in (16, 20, 36)}
    result = dict(xy_mm=list(info['xy']), thread_depth_mm=thread[0].mm,
                  changed_bytes_by_region=changes, exact_undo=True, display=mesh)
    if solid:
        result['stages'] = _solids(raw, after, info['xy'])
    if cadmpeg:
        from tools.reader140 import compare
        alternative = _replace(after, slots[2:], 25, 27)
        result['cadmpeg'] = compare(cadmpeg, raw, after, alternative, thread[0].mm)
    return result


def report(folder, *, solid=False, cadmpeg=None):
    raw, pending = shift135.inputs(folder)
    try:
        _project(pending, 25, 27)
    except ValueError as exc:
        need(str(exc) == 'pending operation', 'unexpected pending refusal')
    else:
        raise ValueError('accepted pending input')
    both = thread138._edit(combine139._move(raw), 12)
    return dict(hypothesis='H-140', native_edit_verified=False, pending_refused=True,
                stock_mm=[25, 27], through_mm=[25, 27], detached_mm=[25, 25],
                original=_case(raw, solid, cadmpeg), combined=_case(both, solid, cadmpeg))


if __name__ == '__main__':
    raise SystemExit(combine139.run(report, __doc__))
