"""H-132. Display of the three reference planes with an empty body branch."""
from math import sqrt

from .archive import Entry, LE, SHORT, pack
from .check_document import read_regions
from .display import floats
from .results import roster
from .scope import count, need, read_graph
from .spec_stream import parse


def _node(tag, active=True, bounds=None):
    if bounds is None:
        bounds = floats(0, 11, 0, 0, 0)
    return bytes((0, 4, 4, 253, 255, 0, 0, 0, active, 0)) + bounds + LE(tag)


def _children(n):
    return bytes((255, 3, 1, 0, 0, 255)) + LE(n)


def _plane(feature, body, axis):
    # The two diagonal directions of each 15 mm plane symbol, in XY, YZ, ZX order.
    def diagonal(sign):
        v = (1/sqrt(2), sign/sqrt(2), 0)
        return v[-axis:] + v[:-axis]

    glyph = _node(body) + bytes((255, 255, 2, 0, 1, 0x56)) + LE(body-1) + SHORT(0)
    glyph += floats(0, 0, 0, *diagonal(1), *diagonal(-1), 15)
    glyph += SHORT(0) + bytes((0x14, 4)) + bytes([255])*5
    # Fixed R21 plane record prefix. Its signed length is only observed for this glyph.
    return _node(feature) + _children(1) + bytes((0, 0x64, 255)) + LE(2**32-102) + b'\0' + glyph


def _components(regions, history):
    nested = read_regions(regions[36].payload)
    header = nested[9].payload
    need(nested.keys() == set(range(2, 14)) and len(header) == 63
         and header[27:51] == floats(-70, -40, 0, 70, 40, 16)
         and nested[13].name == 'SurfacicReps', 'expected K5.13 plate display')
    rows = parse(regions[16].payload).rows
    pocket, = (r.serial for r in rows if r.kind == 'Pocket')
    planes = [(r.serial, r.role) for r in rows if r.kind == 'GSMPlane']
    need(planes == [(9, 'xy-plane'), (11, 'yz-plane'), (13, 'zx-plane')], 'plane order')
    visible = [(s.feature, s.body) for s in read_graph(history)[0].values() if s.flag]
    need(visible == [(9, 2), (11, 35), (13, 68)], 'expected only the three reference planes')
    original = nested[12].payload
    need(original[:2] == bytes((0xa3, 255)) and count(original, 2) == len(original)-2
         and original[25:37] == floats(0, 0, 8) and count(original, 37) == 2,
         'expected the original plate bounds')
    # The enclosing body retains its former sphere. The root and header lose their extents.
    body_bounds = original[17:21] + floats(0, 0, 0, 8)
    branch = bytes((0, 0x62, 0))
    data = b'\0' + _node(2) + _children(4)
    for axis, (feature, body) in enumerate(visible):
        data += branch + _plane(feature, body, axis)
    data += branch + _node(3, False, body_bounds) + _children(1)
    data += branch + _node(pocket, False, floats(1, 0, 0, 0, 0)) + _children(0) + floats(1)
    scene = bytes((0xa3, 255)) + LE(len(data)+4) + data
    return nested, roster([body for _, body in visible]), header[:27]+bytes(24)+header[51:], scene


def build(regions, history):
    """From the generated K5.13 and its new history, emit only the two display streams."""
    need(any(r.kind == 'MechanicalTool' for r in parse(regions[16].payload).rows),
         'generated body required')
    source, bodies, header, scene = _components(regions, history)
    edits = {9: header, 12: scene}
    entries = [Entry(r.name, r.parent, edits.get(i, r.payload) if r.kind == 2 else None, r.marker)
               for i, r in source.items() if i != 13]
    cache = pack(entries, source[2].name, 0, nested=True,
                 region_stamps={i: r.times for i, r in source.items()})
    return {26: bodies, 36: cache}


def check(before, after):
    """Compare the two displays by content. A native resave can renew its cache time."""
    source, bodies, header, scene = _components(before, after[23].payload)
    result = read_regions(after[36].payload)
    need(result.keys() == source.keys() - {13} and after[26].payload == bodies,
         'unexpected surfacic representations or visibility')
    need(all((v.name, v.parent, v.kind) == (source[i].name, source[i].parent, source[i].kind)
             for i, v in result.items() if i != 2)
         and all(result[i].payload == source[i].payload for i in (3, 5, 6, 8, 11)),
         'changed display descriptors')
    h = result[9].payload
    need(h[:5] == header[:5] and h[9:] == header[9:] and result[12].payload == scene,
         'unexpected empty scene')
    return dict(visible_planes=count(bodies, 0), scene_bytes=len(scene), surfacic_reps=13 in result)
