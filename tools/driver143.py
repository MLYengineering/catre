"""H-143. Read one final through Hole from the R21 specification and history."""
from math import isfinite

from catre.bore56 import PLANE, SECTION
from catre.scope import need
from catre.spec_stream import ref
from catre.synchro import State
from tools import key80, motion115, solver77, table61
from tools.mixed55 import Experiment


def _limits(e, cut):
    pad, hole = e.chain[0].operation, e.chain[-1].operation
    end = e.link(pad, 'EndLimit', 'Limit')
    start = e.link(hole, 'StartLimit', 'HoleLimit')
    tags = table61.evidence(e, hole)
    need(tags['thread']['state'] == 'smooth'
         and tags['limit']['ea'] == e.link(start, 'Type', 'HoleLimitType')
         and bytes.fromhex(tags['limit']['tail']) ==
         b'\x81\x92\x82'+ref(e.w, 'HoleLimitType')+b'\x84\x81I', 'Up To Last signature')
    height = e.length(end, 'Length', 'Length')['mm']
    need(isfinite(height) and cut['length'].get('evidence') == 'roster only'
         and cut['length']['mm'] == height, 'Pad and through limit')
    # The detached depth has no binding. Signed placement comes from the
    # sketch, never from display_parameter_mode keys on older free-point parts.
    bound = {e.fields(end)['Length']: pad, e.fields(start)['Length']: hole,
             e.fields(hole)['Diameter']: hole}
    parameters = [r for r in key80.bindings(e.s, strict='offsets' in cut)
                  if r['kind'] == 'MFparameter']
    for target, owner in bound.items():
        need([e.owners[r['ea']] for r in parameters if r['target'] == target] == [owner],
             'missing or duplicated feature parameter')
    return height, start, end


def read(raw):
    """Report signed point, positive distances and through extent in millimetres."""
    e = Experiment(raw)
    records = e.run()['records']
    need([r['kind'] for r in records] in (['Pad', 'Hole'], ['Pad', 'Hole', 'Hole'],
                                          ['Pad', 'Pocket', 'Hole']), 'unsupported chain')
    cut, = [r for r in records if len(r.get('section_points', ())) == 2]
    need(cut is records[-1], 'expected one terminal through Hole')
    height, start, end = _limits(e, cut)
    xy = cut['point']['xy']
    radius = cut['diameter']['mm']/2
    need(radius > 0 and isfinite(radius), 'invalid radius')
    # Inspect also checks the section line against both local endpoints.
    sketches = solver77.Sketches(e.s, e.base)
    pos = cut.get('offsets') or sketches.inspect(cut['position']['ea'])
    sec = sketches.inspect(cut['section']['ea'])
    support = pos['support']
    plane = e.fields(support)['GenerElts']
    need(e.rows[plane].role == 'xy-plane'
         and e.nodes[support].refs['GenerElts'] == e.node(plane, 'GSMPlane').ident
         and motion115.packet(e, support, PLANE, 9)[0] == (1, 0, 0, 0, 1, 0, 0, 0, 0)
         and motion115.packet(e, sec['support'], SECTION, 9)[0] == (0, 0, 1, 1, 0, 0, *xy, 0),
         'position or section frame')
    dims = pos['dimensions']
    if dims:
        need([r[1] for r in solver77.ordinals(e)] == list(range(1, 12)), 'solver ordinals')
        need(pos['types'] == [33, 33] and pos['indexed']
             and [d['targets'] for d in dims] == [[a, cut['point']['ea']] for a in pos['axes'][:0:-1]]
             and [d['mm'] for d in dims] == list(map(abs, xy)), 'driving distances')
    state = State(e.s, e.rows, e.w)
    synced = [i for step in e.chain for i in (step.operation, step.result)]
    for sk in (pos, sec):
        synced.extend([sk['sketch'], sk['solver'], *sk['constraints']])
    need(all(state.role(i) == 'synced' and not state.stale(i) for i in (*synced, start, end)),
         'pending specification')
    return dict(xy_mm=xy, radius_mm=radius, z_mm=[0, height],
                axis_distances_mm=[d['mm'] for d in dims])
