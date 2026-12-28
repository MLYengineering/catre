"""H-143. Read one vertical through cut from the result shell and its two cap loops."""
from math import dist, isfinite, pi
from struct import pack, unpack

from catre.cgm_check import counted, decode_targets, face_cycles, payload
from catre.check_document import read_regions
from catre.scope import need
from tools.bore56 import EPS, trims
from tools.motion115 import Geometry


def _caps(geo):
    """Select the visible solid by history. Both plate faces have an outer rectangle."""
    result, = [s for s in geo.scopes.values() if s.flag and s.inputs]
    book = geo.book
    (domain,), bounds = counted(result.body, payload(book, result.body, 91))
    (region,), _ = counted(domain, payload(book, domain, 101))
    (shell,), _ = counted(region, payload(book, region, 96))
    roster, _ = counted(shell, payload(book, shell, 97))
    cells = [geo.cells[i].details for i in result.nodes]
    need(all(d[-9:-5] == b'\x01\x00\x04\x00' and d[-1] == 0 for d in cells)
         and sorted(int.from_bytes(d[-5:-1], 'little') for d in cells) == sorted(roster)
         and len(set(roster)) == len(roster), 'result shell')
    caps = {}
    for face in roster:
        (plane, outer), *holes = face_cycles(book, face)
        if book[plane][0] != 39 or len(outer) != 4 or book[plane][1][24] != 0xee:
            continue
        x, y, z, _, u, v = unpack('<3dB2d', payload(book, plane, 39))
        need((x, y, u, v) == (0, 0, 1, 1) and isfinite(z) and z not in caps, 'plate plane')
        caps[z] = holes
    low, high = sorted(caps)
    need(low == 0 < high and len(bounds) == 31 and
         bounds[21:29] == pack('<2f', -.1, high+.1), 'plate extent')
    return roster, caps


def _opening(geo, wall, loops, edges):
    """Every half trim must meet the planar circle on the same topological edge."""
    (plane, loop), = [(s, path) for s, path in loops if {e for e, *_ in path} == set(edges)]
    need(len(loop) == len(edges) == 2, 'opening coverage')
    spans = []
    r = wall['radius']
    for edge, _, _, curve, direction in loop:
        trim = edges[edge]
        (support,), data = decode_targets(curve, payload(geo.book, curve, 25), 1)
        x, y, radius, lo, hi, sense, phase = unpack('<5dBd', data)
        need(support == plane and direction == 2 and sense == 1 and phase == lo == 0
             and abs(hi-2*pi*r) < EPS
             and dist((x, y), wall['xy']) < EPS and abs(radius-r) < EPS,
             'cap circle')
        mapping, chart, (a, b) = geo.incidence(edge)
        pair, _ = counted(mapping, payload(geo.book, mapping, 36))
        need(chart == curve and len(pair) == 2 and set(pair) == {trim, curve}
             and lo-EPS <= a < b <= hi+EPS and abs(b-a-pi*r) < EPS, 'opening span')
        spans.append((a, b))
    (a, b), (c, d) = sorted(spans)
    need(dist((a, b, c, d), (0, pi*r, pi*r, 2*pi*r)) < EPS, 'opening gap')


def read(raw: bytes) -> dict:
    """Independent of the parameter stream and stored tessellation."""
    geo = Geometry(read_regions(raw))
    roster, caps = _caps(geo)
    levels = sorted(caps)
    wall, = [w for w in trims(raw) if dist(w['trim_z'], levels) < EPS
             and all(f['tag'] in roster for f in w['faces'])]
    need(dist(wall['domain_z'], levels) < EPS, 'wall height')
    rims = {z: {} for z in levels}
    half = pi*wall['radius']
    seams = {}
    for face in wall['faces']:
        (_, cycle), = face_cycles(geo.book, face['tag'])
        for edge, _, _, trim, _ in cycle:
            _, data = decode_targets(trim, payload(geo.book, trim, 24), 1)
            mode, u, a, b = unpack('<H3d', data)
            if trim in face['curves']:
                # Both halves share the same local trim. The cap chart uses
                # separate intervals for the first and second half.
                need(mode == 2 and dist((a, b), (0, half)) < EPS, 'rim domain')
                level = levels[face['curves'].index(trim)]
                rims[level][edge] = trim
            else:
                _, _, interval = geo.incidence(edge)
                need(mode == 1 and isfinite(u) and dist(interval, (a, b)) < EPS
                     and dist((a+wall['z'], b+wall['z']), levels) < EPS, 'seam extent')
                seams.setdefault(edge, []).append(u)
    periodic, opposite = sorted(map(sorted, seams.values()))
    need(dist(periodic, (0, 2*half)) < EPS and dist(opposite, (half, half)) < EPS,
         'seam pair')
    for level, edges in rims.items():
        _opening(geo, wall, caps[level], edges)
    return dict(xy_mm=wall['xy'], radius_mm=wall['radius'], z_mm=levels)
