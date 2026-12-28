"""H-140. Raise one R21 Pad and the Up To Last wall in its stored CGM only."""
from struct import pack, pack_into, unpack, unpack_from

from catre.cgm_check import check_solid, counted, decode_targets, face_cycles, payload
from catre.check_document import read_regions
from catre.scope import need
from tools.motion115 import Geometry
from tools.shape88 import _faces


def _seam(g, edge, lines, height, put, bore):
    """Match both incident charts, the edge map and both endpoint parameters."""
    mapper, chart, span = g.incidence(edge)
    links, data = counted(mapper, payload(g.book, mapper, 36))
    need(chart in lines and set(links) == lines and len(links) == len(lines), 'seam charts')
    (_, _, start, stop), _ = decode_targets(edge, payload(g.book, edge, 94), 4)
    if not bore:
        need(len(lines) == 2 and data == pack('<BH5d', 11, 1, -1e7, 1e7, 0, 0, height)
             and span == [0, height], 'Pad vertical map')
        put(mapper, 8, height)
        ends = [(stop, height, 1)]
    else:
        # The longitudinal trims point down. Their support extends beyond
        # the physical endpoints. Keep the existing overrun and residuals.
        middle, extent = bore
        if len(lines) == 2:
            need(len(data) == 51 and data[:3] == b'\x0a\x01\x00', 'periodic map')
            put(mapper, 48, -1e7+middle, .5)
            put(mapper, 40, 1e7+middle, .5)
            back = 24
        else:
            need(len(data) == 17 and data[0] == 15, 'single map')
            back = 16
        put(mapper, back, -extent, -.5)
        put(mapper, back-8, extent, .5)
        ends = [(start, -height/2, -.5), (stop, height/2, .5)]
    for tag, value, rate in ends:
        # Geometry.incidence has already required the two values to agree.
        put(tag, 24, value, rate)
        put(tag, 12, value, rate)


def _walls(g, faces, rim, height, put, bore=None):
    """Separate the upper edge set from the stationary entry and the seams."""
    seams, seen, curves = {}, set(), set()
    for face, surface in faces.items():
        (_, cycle), = face_cycles(g.book, face)
        for edge, _, _, curve, _ in cycle:
            (target,), data = decode_targets(curve, payload(g.book, curve, 24), 1)
            need(target == surface, 'trim support')
            mode, = unpack_from('<H', data)
            if mode == 2:
                _, z, lo, hi = unpack('<H3d', data)
                base = -.1 if bore else 0
                need(lo < hi, 'rim interval')
                if edge in rim:
                    seen.add(edge)
                    put(curve, 24, height+base)
                else:
                    need(z == base, 'bottom trim')
                continue
            seams.setdefault(edge, set()).add(curve)
            if curve in curves:
                continue
            curves.add(curve)
            if bore:
                middle, extent = bore
                _, _, _, du, dv, _, _ = unpack('<H6d', data)
                need(mode == 0 and (du, dv) == (0, -1), 'cylinder seam direction')
                put(curve, 40, middle, .5)
                put(curve, 16, -extent, -.5)
                put(curve, 8, extent, .5)
            else:
                need(mode == 1 and len(data) == 26, 'Pad vertical trim')
                put(curve, 8, height)
    need(seen == rim and len(seams) == len(rim), 'incomplete vertical chart')
    for edge, lines in seams.items():
        _seam(g, edge, lines, height, put, bore)


def _section(g, body, x, y, radius):
    """H-063. The generating line is a 12 mm segment even on a through cut."""
    (wire,), _ = counted(body, payload(g.book, body, 91))
    (edge,), _ = counted(wire, payload(g.book, wire, 92))
    mapper, line, span = g.incidence(edge)
    (curve,), _ = counted(mapper, payload(g.book, mapper, 36))
    (plane,), data = decode_targets(line, payload(g.book, line, 24), 1)
    need(curve == line and span == [-6, 6]
         and unpack('<H6d', data) == (0, 6, radius, -1, 0, -6, 6)
         and unpack('<3dB2d', payload(g.book, plane, 39)) == (x, y, 0, 0xf3, 1, 1),
         'through section')


def _plan(raw, height):
    """Map absolute scalar starts to format and distance per mm of stock."""
    regions = read_regions(raw)
    g = Geometry(regions)
    scopes = {s.serial: s for s in g.scopes.values()}
    last, = [s for s in scopes.values() if s.flag and len(s.inputs) == 2]
    stages = [last]
    for _ in range(6):
        tool, prior = stages[-1].inputs
        need(scopes[tool].inputs[0] == prior, 'result order')
        stages.append(scopes[prior])
    stages.reverse()
    need(len(stages[0].inputs) == 1, 'expected seven stages')
    results = [_faces(g.book, s.body) for s in stages]
    pad, final = results[0], results[-1]
    check_solid(regions[20].payload, stages[0].body)
    sides = {f: t for f, t in pad.items() if len(payload(g.book, t, 39)) == 73}
    need(len(pad) == 6 and len(sides) == 4, 'Pad sides')
    bottom, top = sorted(set(pad.values())-set(sides.values()),
                         key=lambda t: unpack_from('<d', g.book[t][1], 16))
    upper, = [f for f, t in final.items() if t == top]
    (_, outer), (_, inner) = face_cycles(g.book, upper)
    need(len(outer) == 4 and len(inner) == 2, 'one through opening')
    # Stage three introduces the two through half-faces. From then on,
    # the subsequent cuts retain both halves and the same perforated top.
    tool = scopes[stages[2].inputs[0]]
    faces = _faces(g.book, tool.body)
    need({bottom, top} <= set(faces.values()), 'through caps')
    walls = {f: t for f, t in faces.items() if t not in (bottom, top)}
    cylinder, = set(walls.values())
    need(len(walls) == 2, 'through wall')
    for i, result in enumerate(results):
        need(sides.items() <= result.items() and {bottom, top} <= set(result.values()),
             'lost Pad support')
        if i < 2:
            need(cylinder not in result.values() and upper not in result, 'premature opening')
        else:
            need(walls.items() <= result.items() and result.get(upper) == top, 'lost opening')
    x, y, z, mode, su, sv, r, _, _, low, high, _ = unpack('<3dB7dB', payload(g.book, cylinder, 40))
    need((z, mode, su, sv, r) == (.1, 46, 1, 1, 5) and
         abs(low+.41) < 1e-8 and abs(high+low+2*z-height) < 1e-10, 'through domain')
    _section(g, scopes[tool.inputs[1]].body, x, y, r)
    slots = {}

    def put(tag, back, value, rate=1):
        need(8 <= back <= len(g.book[tag][1]), 'outside payload')
        p = g.end[tag]-back
        need(p not in slots and abs(unpack_from('<d', raw, p)[0]-value) < 1e-10,
             'inconsistent CGM field')
        slots[p] = ('d', rate)

    put(top, len(g.book[top][1])-16, height)
    for plane in sides.values():
        put(plane, 8, height)
    put(cylinder, 9, high)
    _walls(g, sides, {e[0] for e in outer}, height, put)
    _walls(g, walls, {e[0] for e in inner}, height, put, (height/2-z, (high-low)/2))
    # The 12 mm generating section has its own bounds and does not change.
    for scope in stages+[tool]:
        body = scope.body
        _, data = counted(body, payload(g.book, body, 91))
        xy = (x-r, x+r, y-r, y+r) if scope is tool else (-90, 90, -50, 50)
        box = pack('<6f', xy[0]-.1, xy[1]+.1, xy[2]-.1, xy[3]+.1, -.1, height+.1)
        need(len(data) == 31 and data[4] == 1 and data[5:29] == box, 'body bounds')
        slots[g.end[body]-6] = ('f', 1)
    end = regions[20].offset
    for pos, (fmt, _) in sorted(slots.items()):
        need(pos >= end, 'overlapping CGM fields')
        end = pos + (8 if fmt == 'd' else 4)
    need(end <= regions[20].offset+len(regions[20].payload), 'outside CGM region')
    return slots


def rebuild(raw: bytes, old: float, new: float) -> bytes:
    """Internal 25 ↔ 27 mm trial. The caller handles the spec and display."""
    need((old, new) in ((25, 27), (27, 25)), 'expected 25 to 27 mm or inverse')
    slots = _plan(raw, old)
    out = bytearray(raw)
    for p, (fmt, rate) in slots.items():
        value, = unpack_from('<'+fmt, raw, p)
        pack_into('<'+fmt, out, p, value+rate*(new-old))
    result = bytes(out)
    need(_plan(result, new) == slots, 'CGM slots changed')
    return result
